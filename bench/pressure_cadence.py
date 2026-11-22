"""Separate closing geometry, repeated ejection and final pressure placement."""
import argparse
from contextlib import contextmanager
import ctypes as ct
from hashlib import sha256
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from contact_audit import HOP_ANCHOR
from contact_delivery import extend_body, start
from flick_loading import stocks
from lift_gesture_replay import receiver_actions
from live_squeeze import EVENT
from material_grid import regrid
from pair_sweep import GEOMETRIES, continuum, run as pair_sweep
from relief_displacement import kernel
from second_pull import study
from shoreline_contact import digest, plane, read_study
from tip_to_coat import setup
from track_takeover import travel
from wet_tile import Engine, NATIVE_ID, ROOT, check_ledger, save


TOTALS = (
    "geometric_closing", "closing_where_workable", "older_ejected", "fresh_ejected",
    "self_returned", "received_at_ejecting_cells",
)
ARMS = {
    "Pressure before transfer": (False, False, 0.),
    "Transfer before pressure": (True, False, 0.),
    "Profile before transfer": (False, True, 0.),
    "Profile after transfer": (True, True, 0.),
    "Retain a 1 µm film": (False, False, 1.),
    "Retain a 3 µm film": (False, False, 3.),
}
SAMPLES = ((4, 1.), (4, .5), (4, .25), (8, 1.), (8, .5))
PAINTING = ROOT / "bench/fixtures/thaw-ii-shoreline.json.gz"

HOOKS = [
    ("struct Engine {", """struct Engine {
    std::array<double,6> trial_pressure_totals{};
    double trial_motion_step=1.,trial_residual_film_um=0.;
    bool trial_delivery_first=false,trial_pressure_profile=false;
"""),
    (HOP_ANCHOR, "            int n = std::max(1, int(std::ceil(sweep / (.72 * trial_motion_step))));"),
    ("            if (closing>0 && wet>0) {", """            if (closing>0) {
                trial_pressure_totals[0]+=closing*cell_area;
                if (wet>0) trial_pressure_totals[1]+=closing*cell_area;
            }
            if (closing>0 && wet>0) {"""),
    ("""                field.source[k]=closing;
                loaded=true;""",
     """                double assigned=closing;
                if (trial_residual_film_um>0 && paint_unit_um>0) {
                    // Leave a continuous film in the source column. Neither
                    // the bristle transfer nor the receiver's pressure boundary changes.
                    assigned=std::min(closing,std::max(0.,wet-trial_residual_film_um/paint_unit_um));
                }
                field.source[k]=assigned;
                loaded|=assigned>0;"""),
    ("            field.source[i]=p.older.amount+p.fresh.amount;",
     """            field.source[i]=p.older.amount+p.fresh.amount;
            trial_pressure_totals[2]+=p.older.amount*cell_area;
            trial_pressure_totals[3]+=p.fresh.amount*cell_area;"""),
    ("""    double draw_pressure_layers(int x,int y,double demand,bool covered,Layers &drawn,
                                float t,float distance,float width) {
        Cell &c=canvas[size_t(y)*w+x];
        if (mobile_depth(c,t)<=0) return 0.;
        expose(c,t,distance,width);""",
     """    double draw_pressure_layers(int x,int y,double demand,bool covered,Layers &drawn,
                                float t,float distance,float width,bool make_current=true) {
        Cell &c=canvas[size_t(y)*w+x];
        if (mobile_depth(c,t)<=0) return 0.;
        if (make_current) expose(c,t,distance,width);
        else settle_workable(c,t);"""),
    ("            take_displacement(x0+i%nx,y0+i/nx,field.source[i],t,p.older,p.fresh);",
     """            int x=x0+i%nx,y=y0+i/nx;
            if (trial_pressure_profile) {
                Layers drawn{};
                const bool own=canvas[size_t(y)*w+x].contact==stroke_number;
                draw_pressure_layers(x,y,field.source[i],true,drawn,t,distance,width,false);
                p.older=drawn[0];
                p.older.add_fraction(drawn[1],1.);
                if (own) p.fresh=drawn[2];
                else p.older.add_fraction(drawn[2],1.);
            } else take_displacement(x,y,field.source[i],t,p.older,p.fresh);"""),
    ("            if (share<0 || (pressure_set_underpaint && share==0)) continue;",
     """            if (share<0 || (pressure_set_underpaint && share==0)) continue;
            if (field.source[i]>0) {
                // A directed pressure graph cannot return a parcel upstream.
                // Only this cell's own share can short-circuit back here.
                trial_pressure_totals[4]+=share*field.source[i]*cell_area;
                trial_pressure_totals[5]+=share*(batches[i].older.amount+batches[i].fresh.amount)*cell_area;
            }"""),
    ("        squeezed_volume=squeezed_donor=0;",
     "        squeezed_volume=squeezed_donor=0;\n        trial_pressure_totals.fill(0.);"),
    ("""            if (squeeze_depth>0) squeeze(solids,t,distance,b.width);
            for (const auto &s : sweeps) exchange(s);""",
     """            if (trial_delivery_first) for (const auto &s : sweeps) exchange(s);
            if (squeeze_depth>0) squeeze(solids,t,distance,b.width);
            if (!trial_delivery_first) for (const auto &s : sweeps) exchange(s);"""),
]
ABI = """
extern "C" void cadence_settings(Engine *e,double move_step,int delivery_first,int depth_profile,double residual_film) {
    e->trial_motion_step=move_step;
    e->trial_delivery_first=delivery_first!=0;
    e->trial_pressure_profile=depth_profile!=0;
    e->trial_residual_film_um=residual_film;
}
extern "C" void cadence_totals(const Engine *e,double *out) {
    std::copy(e->trial_pressure_totals.begin(),e->trial_pressure_totals.end(),out);
}
extern "C" void cadence_column_control(double *out) {
    Engine e(4,4,13,0xffffff,60,false,1);
    Cell &c=e.canvas[0];
    c.exposed.add(2.,{0,0,1,1});
    c.pass.add(3.,{1,0,0,0});
    Engine::Layers drawn{};
    out[0]=e.draw_pressure_layers(0,0,.5,true,drawn,0,0,8,false);
    out[1]=drawn[1].tag;
    out[2]=RidgeFlow::height(c);
}
"""


@contextmanager
def instrument():
    pair_source = Path(__file__).with_name("pair_sweep.cpp").read_text()
    anchor = "    e.pressure_rim=true;"
    assert pair_source.count(anchor)==1
    pair_source = pair_source.replace(anchor, anchor+"""
    e.paint_unit_um=40.;
    e.trial_pressure_profile=cadence_pair_profile;
    e.trial_residual_film_um=cadence_pair_floor;
""")
    pair_controls = """static bool cadence_pair_profile=false;
static double cadence_pair_floor=0.;
extern "C" void cadence_profile_pair(int profile,double floor_um) {
    cadence_pair_profile=profile!=0;
    cadence_pair_floor=floor_um;
}
"""
    with kernel(ABI+pair_controls+pair_source, HOOKS) as lib:
        lib.cadence_settings.argtypes = [ct.c_void_p, ct.c_double, ct.c_int, ct.c_int, ct.c_double]
        lib.cadence_settings.restype = None
        lib.cadence_totals.argtypes = [ct.c_void_p, ct.POINTER(ct.c_double)]
        lib.cadence_totals.restype = None
        lib.cadence_column_control.argtypes = [ct.POINTER(ct.c_double)]
        lib.cadence_column_control.restype = None
        result = (ct.c_double * 3)()
        lib.cadence_column_control(result)
        np.testing.assert_allclose(result, [.5, .5*.4**2*(3.-2.*.4), 4.5], rtol=1e-12, atol=0.)
        yield lib


def observe(brush, action):
    assert "leveling" not in brush.config
    crop = (0, 0, brush.width, brush.height)
    def field(name):
        return np.asarray(brush.surface(name), dtype=float).reshape(crop[3], crop[2])
    before = [field(name) for name in ("amount", "tracer")]
    blocks = []
    brush.apply(action, transfer_sink=lambda block: blocks.append(bytes(block)))
    tape = np.frombuffer(b"".join(blocks), dtype=EVENT)
    totals = (ct.c_double * len(TOTALS))()
    brush.lib.cadence_totals(brush.handle, totals)
    counts = dict(zip(TOTALS, totals))
    stats = brush.stats()
    stroke, tracer = stats["last_stroke"], stats["tracer"]
    np.testing.assert_allclose(counts["older_ejected"]+counts["fresh_ejected"], stroke["displaced_volume"],
                               atol=1e-10, rtol=1e-10)
    np.testing.assert_allclose(tape["volume"][tape["kind"]>0].sum(), stroke["deposited"], atol=.002, rtol=0)
    _, tag_balance = check_ledger(brush)
    volume_per_cell = 1/brush.pixels_per_unit**2
    signs = np.where(tape["kind"]==0, -1., 1.)
    positive, residuals, after = {}, {}, []
    for name, weight, prior in zip(("amount", "tracer"), ("volume", "donor"), before):
        final = field(name)
        after.append(final)
        pressure = (final-prior)*volume_per_cell-plane(tape, tape[weight]*signs, crop)
        assert abs(pressure.sum()) < .002, (name, pressure.sum())
        positive[name] = float(np.maximum(pressure, 0.).sum())
        residuals[name] = pressure
    received = plane(tape[tape["kind"]>0], tape["volume"][tape["kind"]>0], crop)
    bare = before[0]==0
    pressure_only = bare & (received==0) & (after[0]>0)
    unit = brush.config["canvas"]["ground_map"]["paint_unit_um"]
    area_mm2 = (brush.config["canvas"]["ground_map"]["mm_per_unit"]/brush.pixels_per_unit)**2
    report = dict(**counts, gross_displaced=stroke["displaced_volume"],
                  gross_displaced_donor=stroke["displaced_donor"], net_displaced=positive["amount"],
                  net_displaced_donor=positive["tracer"], placed_from_brush=stroke["deposited"],
                  recovered_donor=tracer["last_picked_up"], printed_donor=tracer["last_deposited"],
                  held_donor=tracer["on_brushes"][action["brush"]], paint_remaining=stats["brushes"][action["brush"]]["load"],
                  ledger_error=tag_balance, pressure_only_area_mm2=float(pressure_only.sum()*area_mm2),
                  pressure_only_at_least_one_um_mm2=float((pressure_only & (after[0]*unit>=1.)).sum()*area_mm2),
                  pressure_only_volume=float(after[0][pressure_only].sum()*volume_per_cell))
    return report, residuals["amount"] / volume_per_cell, after[0]


def compare(doc, prefix, crop, samples, arms, *, prepare=None, configure=None, read=observe):
    result, all_views, fields_by_sample = {}, {}, {}
    unit = doc["canvas"]["ground_map"]["paint_unit_um"]
    tool = doc["actions"][prefix]["brush"]
    for pitch, step in samples:
        run = regrid(doc, pitch)
        ratio = pitch // 4
        view_crop = [n*ratio for n in crop]
        x,y,w,h = view_crop
        views = {}
        pristine = None
        rows = {}
        for label in arms:
            with Engine(run) as brush:
                if prepare:
                    prepare(brush, run)
                for action in run["actions"][:prefix]:
                    brush.apply(action)
                initial = digest(brush, tool)
                if pristine is None:
                    pristine = initial
                assert initial == pristine
                if configure:
                    configure(brush, step, label)
                else:
                    brush.lib.cadence_settings(brush.handle, step, *ARMS[label])
                reports, fields = [], []
                for action in run["actions"][prefix:]:
                    row, pressure, film = read(brush, action)
                    reports.append(row)
                    rgb = np.frombuffer(brush.pixels(view_crop)[2], dtype=np.uint8).reshape(h,w,3)
                    fields.append((pressure[y:y+h,x:x+w].copy(), film[y:y+h,x:x+w].copy(), rgb))
                views[label] = fields
                rows[label] = reports
                if pitch==4:
                    all_views[step, label] = Image.fromarray(fields[-1][2])
        key = f"{pitch}/{step:g}"
        result[key] = dict(rows=rows, prefix_amount_sha256=pristine["amount"], prefix_hairs_sha256=pristine["hair"])
        fields_by_sample[pitch, step] = views
        print(pitch, step, *[f"{label}: {rows[label][0]['net_displaced']:.2f}" for label in arms], flush=True)
    for (pitch, step), views in fields_by_sample.items():
        finest = min(s for grid,s in fields_by_sample if grid==pitch)
        standard = views[arms[0]]
        for label, scenes in views.items():
            reference = fields_by_sample[pitch, finest][label]
            rows = result[f"{pitch}/{step:g}"]["rows"][label]
            for row, current, stock, finer in zip(rows, scenes, standard, reference, strict=True):
                for name, field, baseline, refined in zip(("pressure", "depth"), current[:2], stock[:2], finer[:2], strict=True):
                    row[f"roi_{name}_vs_stock_um_rms"] = float(np.sqrt(np.square((field-baseline)*unit).mean()))
                    row[f"roi_{name}_vs_finer_um_rms"] = float(np.sqrt(np.square((field-refined)*unit).mean()))
                rgb_delta = np.abs(current[2].astype(np.int16)-stock[2]).max(axis=2)
                row["roi_pixels_different_by_five_codes"] = int((rgb_delta>=5).sum())
    return result, all_views


def clean(arms, samples, **observations):
    cases = {}
    for support in ("prepared", "smooth"):
        for name, wipe, motion in (("Loaded", "Loaded", "straight"), ("Firm wiped", "Wipe left", "alternating angle")):
            doc, _ = study(.86, support)
            setup(doc)
            charge = dict(doc["actions"][0], tracer=1)
            # Save the short landings before extending only the first stroke.
            follow = doc["actions"][2:4]
            doc["actions"] = doc["actions"][:2]
            extend_body(doc)
            doc["actions"] = [travel(action, .58, motion, 1) for action in [doc["actions"][1], *follow]]
            def prepare(brush, run):
                with Engine(run) as target:
                    target.apply(dict(charge, amount=.36))
                    stock = stocks(target).sum()
                start(brush, charge, wipe, stock)
            case, views = compare(doc, 0, (0,0,doc["canvas"]["width"],300), samples, arms,
                                  prepare=prepare, **observations)
            cases[f"{support}, {name}"] = case, views
    return cases


def wet_document(set_donor=False):
    doc = json.loads((ROOT / "studies/artist-flat.json").read_bytes())
    setup(doc)
    doc["actions"] = doc["actions"][:5] + receiver_actions(doc)
    prefix = 4
    if set_donor:
        doc["actions"].insert(2, dict(op="wait", seconds=13*doc["open_seconds"]))
        prefix += 1
    return doc, prefix


def stock_revisions(doc, prefix, traced=False):
    revisions = []
    with Engine(doc) as brush:
        for index, action in enumerate(doc["actions"]):
            if traced and index>=prefix:
                observe(brush, action)
            else:
                brush.apply(action)
            revisions.append(digest(brush, "flat"))
    return revisions


def wet(arms, samples, set_donor, **observations):
    doc, prefix = wet_document(set_donor)
    result, views = compare(doc, prefix, (10,21,584,260), samples, arms, **observations)
    if set_donor:
        for sample in result.values():
            for strokes in sample["rows"].values():
                assert all(row["recovered_donor"] == row["printed_donor"] == row["gross_displaced_donor"] == 0
                           for row in strokes)
    return result, views


def painting(arms):
    doc = read_study(PAINTING)
    setup(doc)
    # Three water glints from the 0.85 mm edge after two pulls from a shared
    # charge. Freeze an earlier mauve layer as the tagged donor.
    prefix = 119
    doc["actions"] = doc["actions"][:prefix+3]
    doc["actions"][109]["tracer"] = 1
    assert doc["actions"][116]["op"]=="load"
    assert all(a["op"]=="stroke" and a["brush"]=="edge" for a in doc["actions"][117:])
    rows, views = compare(doc, prefix, (515,355,193,105), SAMPLES[:2], arms)
    return dict(source=PAINTING.name, fixture_sha256=sha256(PAINTING.read_bytes()).hexdigest(), prefix=prefix,
                first_comparison_revision=prefix+1, tagged_load_revision=110, samples=rows), views


def overlapping(lib):
    pointer = np.ctypeslib.ndpointer(np.float64, flags="C_CONTIGUOUS")
    lib.pair_sweep.argtypes = [ct.c_int]*4 + [pointer, pointer]
    lib.pair_sweep.restype = None
    lib.cadence_profile_pair.argtypes = [ct.c_int,ct.c_double]
    lib.cadence_profile_pair.restype = None
    lib.swept_closure.argtypes = [ct.c_int]*3
    lib.swept_closure.restype = ct.c_double
    data = {}
    arms = ("Pressure before transfer", "Profile before transfer", "Retain a 1 µm film", "Retain a 3 µm film")
    for label in arms:
        _, profile, residual = ARMS[label]
        lib.cadence_profile_pair(profile,residual)
        rows = []
        for film in ("wet", "wet and fed", "dry and fed"):
            for order in ("before", "after"):
                for steps in (24, 96, 384):
                    row, _, _ = pair_sweep(lib, "overlap", film, steps, order)
                    rows.append(row)
        single, base, _ = pair_sweep(lib, "single", "wet", 96, "after")
        duplicate, repeated, _ = pair_sweep(lib, "duplicate", "wet", 96, "after")
        held, _, _ = pair_sweep(lib, "hold", "wet", 96, "after")
        np.testing.assert_array_equal(base, repeated)
        assert single["expelled"]==duplicate["expelled"] and held["expelled"]==0
        data[label] = dict(rows=rows, coincident_match=True, held=held)
    geometry = GEOMETRIES.index("overlap")
    closing = {steps: {f"{50/scale:.4g} um": lib.swept_closure(geometry, scale, steps)
                       for scale in (1, 6)} for steps in (12,24,96,192)}
    return dict(pressure=data, geometric_closing=closing, continuum_closing=continuum("overlap"))


def panel(path, views):
    if not views:
        return
    w,h = next(iter(views.values())).size
    steps = sorted({step for step, _ in views}, reverse=True)
    labels = list(dict.fromkeys(label for _, label in views))
    plate = Image.new("RGB", (len(labels)*(w+12), len(steps)*(h+25)), "#f9f7f2")
    draw = ImageDraw.Draw(plate)
    for j, step in enumerate(steps):
        for i, label in enumerate(labels):
            x,y = i*(w+12)+6, j*(h+25)
            draw.text((x,y+4), f"{label.replace('µ','u')} / movement step {step:g}", fill="black")
            plate.paste(views[step,label], (x,y+21))
    plate.save(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=("clean", "wet", "set", "painting", "overlap"))
    parser.add_argument("output", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--depth-profile", action="store_true")
    mode.add_argument("--residual-film", action="store_true")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    verification = {}
    if args.case=="wet":
        frozen, prefix = wet_document()
        ordinary = stock_revisions(frozen, prefix)
    stock, order, profile, profile_order, thin, thick = ARMS
    clean_arms = ((stock,thin,thick) if args.residual_film else
                  (stock,profile) if args.depth_profile else (stock,order))
    with instrument() as lib:
        if args.case=="clean":
            cases = clean(clean_arms, SAMPLES)
        elif args.case=="painting":
            cases = {"painting": painting(clean_arms)}
        elif args.case=="overlap":
            cases = {"overlap": (overlapping(lib), {})}
        else:
            samples = SAMPLES[:1] if args.case=="set" else SAMPLES
            arms = (stock, order, profile, profile_order) if args.depth_profile else clean_arms
            cases = {args.case: wet(arms, samples, args.case=="set")}
            if args.case=="wet":
                assert stock_revisions(frozen, prefix, traced=True)==ordinary
                verification["stock_crossing_revisions_exact"] = len(ordinary)
    for name, (report, views) in cases.items():
        panel(args.output/(name.replace(", ", "-")+".png"), views)
    save(args.output/(args.case+".json"), dict(kernel=NATIVE_ID, cases={k:v[0] for k,v in cases.items()}, **verification))


if __name__ == "__main__":
    main()
