"""Trace the source of the pressure ripple and compare saved integration scopes."""

from argparse import ArgumentParser
from contextlib import contextmanager
import ctypes as ct
from hashlib import sha256
from pathlib import Path
import sys
from tempfile import TemporaryFile
from time import process_time

import numpy as np
from PIL import Image, ImageDraw

import contact_audit as audit
from edge_lean import EDGE_LEAN, lanes, lean_pull, matched_pressures
from engine import Engine, NATIVE_ID, TRANSFER_KINDS
from flick_loading import stocks
from live_squeeze import EVENT
from material_grid import regrid
from pressure_cadence import wet_document
from relief_displacement import kernel
from restart import native_stream
from second_pull import image_at, study
from selective_wipe import wipe_across
from shoreline_contact import FIXTURES, digest, read_study
from support_handoff import check_ledger, surface
from tip_affinity import sheet
from tip_to_coat import setup
from track_takeover import travel
from wet_tile import ROOT, save


STOCK = "Oil-fast"
THIN = "Thin-film sweep"
ALL = "Full sweep"
WITHOUT = "Displacement off"
SWEPT_TIP = "Swept footprint"
MORE_STAMPS = "Four transfer stamps"
LIGHT_ARMS = (STOCK, WITHOUT, SWEPT_TIP, MORE_STAMPS, ALL, THIN)
CHECK_ARMS = (STOCK, ALL, THIN)
SAMPLES = ((4, 1.), (8, 1.), (4, .5))


@contextmanager
def instrument():
    hops = "            int hops = std::max(1, int(std::ceil(travel / .78f)));"
    draw = "        auto &batches=displacement_parcels;\n        batches.clear();"
    reset = "        squeezed_volume=squeezed_donor=0;"
    hooks = [
        ("    double swept_pressure_px=0;", """    double swept_pressure_px=0;
    int audit_stamp_count=1;
    int audit_pressure_solves=0;"""),
        (hops, hops + "\n            if (!entering) hops*=audit_stamp_count;"),
        (draw, "        ++audit_pressure_solves;\n" + draw),
        (reset, reset + "\n        audit_pressure_solves=0;"),
    ]
    abi = """
extern "C" void bp_audit_stamp_count(Engine *e,int count) { e->audit_stamp_count=count; }
extern "C" int bp_audit_pressure_solves(const Engine *e) { return e->audit_pressure_solves; }
extern "C" void bp_audit_scoped_pair(int tips,int thick,int held,double *out,double *height) {
    Engine e(84,40,9,0xffffff,60,false,4);
    e.swept_pressure_px=1.;
    e.squeeze_depth=.25f;
    e.pressure_rim=true;
    Color color=pigment(rgb(0x24548f));
    color.tracer=1;
    const float depth=thick ? .4f : .018f;
    for (auto &cell:e.canvas) cell.exposed={depth,color};
    SqueezePatch::Tip from{30.25,19.65,3.7,.16};
    SqueezePatch::Tip to=from;
    if (!held) to.x+=2.88;
    e.previous_solids.assign(tips,from);
    e.previous_patch.raster(e.previous_solids,e.w,e.h,true);
    e.next_solids.assign(tips,to);
    bool refine=e.thin_pressure_interval(0.f);
    if (refine) {
        struct Sweep { int hops; };
        e.advance_swept_pressure(std::vector<Sweep>{},[](const Sweep &,int) {},0.f,0.f,15.f);
    } else {
        e.squeeze(e.next_solids,0.f,0.f,15.f);
    }
    out[0]=refine ? 1. : 0.;
    out[1]=e.squeezed_volume;
    for (size_t i=0;i<e.canvas.size();++i) height[i]=RidgeFlow::height(e.canvas[i]);
    out[2]=bp_canvas_donor(&e)-double(depth)*e.w*e.h*e.cell_area;
}
"""
    with kernel(audit.ABI + abi, [*audit.HOOKS, *hooks]) as lib:
        audit.bind(lib)
        lib.bp_audit_stamp_count.argtypes = (ct.c_void_p, ct.c_int)
        lib.bp_audit_stamp_count.restype = None
        lib.bp_audit_pressure_solves.argtypes = (ct.c_void_p,)
        lib.bp_audit_pressure_solves.restype = ct.c_int
        pointer = ct.POINTER(ct.c_double)
        lib.bp_audit_scoped_pair.argtypes = (ct.c_int, ct.c_int, ct.c_int, pointer, pointer)
        lib.bp_audit_scoped_pair.restype = None
        yield lib


def overlap(lib):
    rows = []
    for thick in (False, True):
        for held in (False, True):
            images = []
            totals = []
            for count in (1, 2):
                values = (ct.c_double * 3)()
                field = (ct.c_double * (84 * 40))()
                lib.bp_audit_scoped_pair(count, thick, held, values, field)
                assert bool(values[0]) == (not thick)
                assert (values[1] == 0.) == held
                assert abs(values[2]) < 1e-5
                images.append(np.ctypeslib.as_array(field).copy())
                totals.append(list(values))
            np.testing.assert_array_equal(*images)
            assert totals[0] == totals[1]
            rows.append(dict(thick_film=thick, held=held, refined=bool(totals[0][0]),
                             moved=totals[0][1], blue_error=totals[0][2], coincident_match=True))
    return rows


def settings(doc, name):
    rework = dict(doc["wet_rework"])
    result = dict(doc, wet_rework=rework)
    if name == WITHOUT:
        rework["squeeze_depth"] = 0.
    if name == SWEPT_TIP:
        result["footprint"] = "swept_cell_integral"
    if name in (THIN, ALL):
        rework["swept_pressure_um"] = 50
    if name == THIN:
        rework["swept_pressure_scope"] = "thin_film"
    return result


def measures(brush, action, crop, step):
    x, y, width, height = crop
    before = surface(brush, "amount", crop).astype(float)
    donor_before = surface(brush, "tracer", crop).astype(float)
    volume = np.zeros((len(TRANSFER_KINDS), height, width))
    tagged = np.zeros_like(volume)
    scale = brush.pixels_per_unit**2
    ground = brush.config["canvas"]["ground_map"]
    unit = ground["paint_unit_um"]
    mm2 = (ground["mm_per_unit"] / brush.pixels_per_unit)**2

    def read_transfer(block):
        tape = np.frombuffer(block, EVENT)
        tape = tape[tape["kind"] < len(TRANSFER_KINDS)]
        position = (tape["kind"], tape["y"] - y, tape["x"] - x)
        np.add.at(volume, position, tape["volume"])
        np.add.at(tagged, position, tape["donor"])

    brush.lib.bp_audit_contact_begin(brush.handle, step)
    try:
        brush.apply(action, transfer_sink=read_transfer, transfer_crop=crop)
    finally:
        address = ct.POINTER(ct.c_double)()
        count = brush.lib.bp_audit_contact_end(brush.handle, ct.byref(address))
    tape = np.ctypeslib.as_array(address, shape=(count, len(audit.FIELDS))).copy()
    paths = tape[:, [audit.FIELDS.index(name) for name in ("ms", "hair", "supported", "x", "y")]]
    amount = surface(brush, "amount", crop).astype(float)
    donor = surface(brush, "tracer", crop).astype(float)
    net = volume[1:].sum(axis=0) - volume[0]
    net_blue = tagged[1:].sum(axis=0) - tagged[0]
    displaced = amount - before - net * scale
    displaced_blue = donor - donor_before - net_blue * scale
    change = (amount - before) * unit
    stats = brush.stats()
    tool = action["brush"]
    transfer, tracer = stats["last_stroke"], stats["tracer"]
    _, error = check_ledger(brush)
    result = dict(laid=transfer["deposited"], pickup=transfer["picked_up"], moved=transfer["displaced_volume"],
                  blue_picked=tracer["last_picked_up"], blue_laid=tracer["last_deposited"],
                  blue_held=tracer["on_brushes"][tool], held=stats["brushes"][tool]["load"], balance_error=error,
                  positive_displaced=float(np.maximum(displaced, 0.).sum() / scale),
                  positive_tagged_displaced=float(np.maximum(displaced_blue, 0.).sum() / scale),
                  signed_displacement=float(displaced.sum() / scale),
                  signed_tagged_displacement=float(displaced_blue.sum() / scale),
                  new_five_um_mm2=float((change >= 5).sum() * mm2),
                  lost_five_um_mm2=float((change <= -5).sum() * mm2),
                  pressure_solves=brush.lib.bp_audit_pressure_solves(brush.handle))
    return result, paths, (amount * unit, volume[1] * scale * unit, displaced * unit)


def ripple(depth, pitch):
    window = np.hanning(depth.shape[1])
    centered = (depth - depth.mean(axis=1, keepdims=True)) * window
    power = np.square(np.abs(np.fft.rfft(centered, axis=1))).sum(axis=0)
    total = np.square(np.abs(np.fft.rfft(depth * window, axis=1))).sum()
    frequencies = np.fft.rfftfreq(depth.shape[1], d=pitch)
    original = (frequencies >= 6.8) & (frequencies <= 7.1)
    return dict(stamp_frequency=float(np.sqrt(power[original].sum() / max(total, 1e-30))),
                above_four_per_mm=float(np.sqrt(power[frequencies >= 4].sum() / max(total, 1e-30))),
                area_at_least_one_um_mm2=float((depth >= 1.).sum() * pitch**2))


def compare(doc, prefix, crop, arms, samples, *, light_wipe=False):
    rows, panels = {}, []
    for grid in sorted({grid for grid, _ in samples}):
        sample = regrid(doc, grid)
        factor = grid // 4
        window = tuple(n * factor for n in crop)
        tool = sample["actions"][prefix]["brush"]
        with TemporaryFile() as cache, Engine(sample) as start:
            if light_wipe:
                load = sample["actions"][0]
                with Engine(sample) as tared:
                    tared.apply(dict(load, amount=.20))
                    retained = stocks(tared).sum()
                start.apply(load)
                wipe_across(start, "Even", retained)
                before = sample["actions"][1:prefix]
            else:
                before = sample["actions"][:prefix]
            for action in before:
                start.apply(action)
            start.tracer_in_use = True
            initial = digest(start, tool)
            native_stream(start, cache, writing=True)
            for _, step in (item for item in samples if item[0] == grid):
                group = rows[f"{grid}/{step:g}"] = {}
                contacts = []
                for name in arms if step == 1. else (STOCK, THIN):
                    with Engine(settings(sample, name)) as brush:
                        cache.seek(0)
                        native_stream(brush, cache, writing=False)
                        brush.tracer_in_use = True
                        assert digest(brush, tool) == initial
                        brush.lib.bp_audit_stamp_count(brush.handle, 4 if name == MORE_STAMPS else 1)
                        captures, pictures = [], []
                        for i, action in enumerate(sample["actions"][prefix:]):
                            row, paths, fields = measures(brush, action, window, step)
                            captures.append(row)
                            if name == STOCK:
                                contacts.append(paths)
                            else:
                                a = contacts[i]
                                np.testing.assert_array_equal(a[:, :2], paths[:, :2])
                                delta = np.linalg.norm(a[:, 3:] - paths[:, 3:], axis=1)
                                row["path_delta_p99_px"] = float(np.quantile(delta, .99))
                                row["support_state_changes"] = int(np.count_nonzero(a[:, 2] != paths[:, 2]))
                            if light_wipe and i == 0:
                                region = np.s_[22*factor:75*factor, 88*factor:628*factor]
                                pitch = sample["canvas"]["ground_map"]["mm_per_unit"] / grid
                                for key, field in zip(("final", "direct_tip", "displacement"), fields, strict=True):
                                    row[key] = ripple(field[region], pitch)
                                if name == WITHOUT:
                                    assert row["moved"] == 0. and np.max(np.abs(fields[2])) < .0001
                            if grid == 4 and step == 1.:
                                pictures.append(image_at(brush, window))
                        group[name] = captures
                        traced = digest(brush, tool)
                    if grid == 4 and step == 1. and name in (STOCK, THIN):
                        with Engine(settings(sample, name)) as brush:
                            cache.seek(0)
                            native_stream(brush, cache, writing=False)
                            brush.tracer_in_use = True
                            began = process_time()
                            for action in sample["actions"][prefix:]:
                                brush.apply(action)
                            seconds = process_time() - began
                            assert digest(brush, tool) == traced
                            captures[-1]["untraced_sequence_cpu_s"] = seconds
                    if pictures:
                        panels.append((name, pictures))
                    print(grid, step, name, [round(row["laid"], 4) for row in captures], flush=True)
    return rows, panels


def light(output):
    _, pressures = matched_pressures(lanes("smooth"))
    rows, panels = {}, []
    for support in ("smooth", "prepared"):
        doc = lanes(support)
        load, *motions = doc["actions"]
        poses = [lean_pull(motion, pressures[lean], lean)
                 for motion, lean in zip(motions, (EDGE_LEAN, EDGE_LEAN, -EDGE_LEAN, EDGE_LEAN, EDGE_LEAN), strict=True)]
        doc["actions"] = [load, *poses]
        rows[support], crops = compare(doc, 3, (0, 200, 810, 300), LIGHT_ARMS, SAMPLES, light_wipe=True)
        panels.extend((f"{support.title()}, {name}", views[0][:100])
                      for name, views in crops if name in (STOCK, WITHOUT, ALL, THIN))
    page = Image.new("RGB", (1062, 117 * len(panels)), "#f7f3ec")
    draw = ImageDraw.Draw(page)
    for i, (label, rgb) in enumerate(panels):
        top = 117 * i
        draw.text((8, top + 1), label, fill="#26221f")
        draw.text((832, top + 1), "Late body at native size", fill="#26221f")
        page.paste(Image.fromarray(rgb), (0, top + 17))
        page.paste(Image.fromarray(rgb[21:75, 490:714]), (832, top + 31))
    page.save(output / "Pressure-ripple.png")
    return rows


def loaded(output):
    rows = {}
    for support in ("smooth", "prepared"):
        doc, _ = study(.86, support)
        setup(doc)
        load, *actions = doc["actions"][:4]
        doc["actions"] = [dict(load, tracer=1.), *(travel(a, .58, "alternating angle", 1) for a in actions)]
        rows[support], panels = compare(doc, 1, (0, 0, 300, 300), (STOCK, THIN), SAMPLES[:2])
        sheet(output / f"Loaded-{support}.png", panels)
    return rows


def wet(output):
    doc, prefix = wet_document()
    setup(doc)
    crop = (0, 0, doc["canvas"]["width"], doc["canvas"]["height"])
    rows, panels = compare(doc, prefix, crop, CHECK_ARMS, SAMPLES)
    sheet(output / "Wet-crossing.png", panels)
    return rows


def relief(output):
    sys.path.insert(0, str(ROOT / "outputs/paint-physics/bench"))
    from crossing_relief import compare as score, freeze

    doc, prefix = wet_document()
    setup(doc)
    time = doc["actions"][prefix]["points"][2][0]
    crop = (85, 49, 44, 105)
    def physical(dimensions):
        return [value * .05 for value in dimensions]

    spec = dict(crop_xywh_mm=physical(crop), stroke_ms=time, maximum_offset_ms=1e-6,
        bands_xywh_mm={"front": physical((107, 70, 20, 63)),
                       "left": physical((87, 49, 19, 20)), "right": physical((87, 133, 19, 20))})
    rows = {}
    for grid in (4, 8):
        sample = regrid(doc, grid)
        ground = sample["canvas"]["ground_map"]
        window = tuple(value * grid // 4 for value in crop)
        for name in CHECK_ARMS:
            with Engine(settings(sample, name)) as brush:
                for action in sample["actions"][:prefix]:
                    brush.apply(action)
                path = output / ".relief-interval.npz"
                entry = freeze(brush, sample["actions"][prefix], window, ground["mm_per_unit"] / grid,
                               ground["paint_unit_um"], spec, path)
                with np.load(path, allow_pickle=False) as data:
                    rows.setdefault(str(grid), {})[name] = score(entry, data, None, None)
                path.unlink()
    return dict(specimen=spec, results=rows)


def painting(output):
    path = FIXTURES / "thaw-ii-shoreline.json.gz"
    doc = read_study(path)
    setup(doc)
    prefix, last = 156, 159
    doc["actions"] = doc["actions"][:last]
    load, *passes = doc["actions"][prefix-1:]
    assert load["op"] == "load" and load["brush"] == "edge"
    assert all(a["op"] == "stroke" and a["brush"] == "edge" for a in passes)
    load["tracer"] = 1.
    crop = (215, 450, 288, 188)
    rows, panels = compare(doc, prefix, crop, (STOCK, THIN), ((4, 1.), (4, .5)))
    sheet(output / "Thaw.png", panels)
    return dict(source_sha256=sha256(path.read_bytes()).hexdigest(),
                revisions=list(range(prefix+1, last+1)), crop=crop, results=rows)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    cases = {action.__name__: action for action in (light, loaded, wet, relief, painting)}
    parser.add_argument("case", choices=(*cases, "overlap"))
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    with instrument() as lib:
        result = overlap(lib) if args.case == "overlap" else cases[args.case](args.output)
        save(args.output / f"{args.case}.json", dict(kernel=NATIVE_ID, results=result))
