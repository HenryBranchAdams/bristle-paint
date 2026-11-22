"""Separate location and ordering of pickup from the amount left on the canvas."""

from argparse import ArgumentParser
from contextlib import contextmanager
import ctypes as ct
from hashlib import sha256
import json
from pathlib import Path

import numpy as np

import coated_refill as trials
from contact_audit import HOP_ANCHOR
from engine import NATIVE_ID
from flank_inclination import passage
from material_grid import regrid
from pressure_cadence import stock_revisions, wet_document
from relief_displacement import kernel
from rework_trials import save
from shoreline_contact import crop_fields, image, path_length, plane, score
from support_handoff import check_ledger
from terminal_lift import routes, trace
from thaw_shoreline import FIXTURES, read_study
from tip_to_coat import setup


ARMS = (
    ("Oil-fast", 0., False),
    ("Pickup ahead", .5, False),
    ("Pickup behind", -.5, False),
    ("Deposit shields", 0., True),
)
SAMPLES = ((4, 1.), (4, .5), (8, 1.))
RAKING = dict(azimuth_deg=135., elevation_deg=25., ambient=.4)

HOOKS = [
    ("struct Engine {", """struct Engine {
    float trial_pickup_shift=0.f;
    bool trial_shield=false;
    double trial_pickup_step=1.;"""),
    (HOP_ANCHOR, "            int n = std::max(1, int(std::ceil(sweep / (.72 * trial_pickup_step))));"),
    ("            int hops = std::max(1, int(std::ceil(travel / .78f)));",
     "            int hops = std::max(1, int(std::ceil(travel / (.78f * float(trial_pickup_step)))));"),
    ("std::pair<float,float> reachable(const Cell &c,float contact) const {",
     "std::pair<float,float> reachable(const Cell &c,float contact,float pending=0.f) const {"),
    ("float reach=std::max(0.f,full_rework_depth*contact-c.pass.amount);",
     "float reach=std::max(0.f,full_rework_depth*contact-c.pass.amount-pending);"),
    ("                auto [top,deep]=reachable(c,contact);", """
                const float pending=trial_shield ? float((qt+qs+qb)/cell_area) : 0.f;
                auto [top,deep]=reachable(c,contact,pending);"""),
    ("        if (separate_pickup) extent = std::max(extent, pickup_radius);", """
        const float shift=trial_pickup_shift*pickup_radius;
        const float pickup_x=shift*ux, pickup_y=shift*uy;
        if (separate_pickup || shift!=0.f)
            extent=std::max(extent,pickup_radius+std::abs(shift));"""),
    ("                    pickup_shape = stripe == 0 && !separate_pickup ? shape : pickup_norm *",
     """                    const float px=rx-pickup_x, py=ry-pickup_y;
                    pickup_shape = stripe == 0 && !separate_pickup && shift==0.f ? shape : pickup_norm *"""),
    ("integrate_footprint ? pickup_area.mean<false>(rx, ry, pitch)",
     "integrate_footprint ? pickup_area.mean<false>(px, py, pitch)"),
    ("1.f - (rx * rx + ry * ry) / (pickup_radius * pickup_radius)",
     "1.f - (px * px + py * py) / (pickup_radius * pickup_radius)"),
    ("""pickup_shape *= contact_ground.elliptical<false>(ix,iy,x,y,zero,
                                                                        a.tip_overlap*full_indent_um,pickup_area);""",
     """pickup_shape *= contact_ground.elliptical<false>(ix,iy,x+pickup_x,y+pickup_y,zero,
                                                                        a.tip_overlap*full_indent_um,pickup_area);"""),
]

ABI = """
extern "C" void bp_trial_pickup_placement(Engine *e,double step,float shift,int shield) {
    e->trial_pickup_step=step;
    e->trial_pickup_shift=shift;
    e->trial_shield=shield!=0;
}

extern "C" void bp_trial_pickup_uniform(int scale,int tips,float shift,float direction,double *out) {
    Engine e(20*scale,20*scale,13,0xffffff,60,false,scale);
    e.trial_pickup_shift=shift;
    e.integrate_footprint=true;
    e.full_rework_depth=.75f;
    constexpr float depth=.32f;
    for (auto &c : e.canvas) c.exposed.amount=depth;
    e.add_brush(60,0);
    const float center=10.f+.5f*e.pitch;
    for (int i=0;i<tips;++i) {
        Hair a=e.brushes[0].hairs.front();
        a.grip=1.f;
        a.exterior_share=0.f;
        a.radius=1.f/(.64f+.49f*.64f);
        // Two tips overlap across the paint bed. They sample the same
        // locally depleted film in their shared area.
        const float y=center+.50f*(i-.5f*(tips-1));
        e.touch(a,center,y,.6f,.6f,.64f,1.f,60.f,0.f,0.f,0.f,.64f,direction,0.f,0.f,1.f);
    }
    double removed=0., moment=0.;
    for (int y=0;y<e.h;++y)
        for (int x=0;x<e.w;++x) {
            double change=double(depth)-e.canvas[y*e.w+x].exposed.amount;
            removed+=change;
            moment+=((x+.5)*e.pitch-center)*change;
        }
    out[0]=removed*e.cell_area;
    out[1]=moment/removed;
}
"""


@contextmanager
def instrument():
    with kernel(ABI, HOOKS) as lib:
        lib.bp_trial_pickup_placement.argtypes = [ct.c_void_p, ct.c_double, ct.c_float, ct.c_int]
        lib.bp_trial_pickup_placement.restype = None
        lib.bp_trial_pickup_uniform.argtypes = [ct.c_int, ct.c_int, ct.c_float, ct.c_float, ct.POINTER(ct.c_double)]
        lib.bp_trial_pickup_uniform.restype = None
        yield lib


def configure(brush, step, shift, shield):
    brush.lib.bp_trial_pickup_placement(brush.handle, step, shift, int(shield))


def uniform(lib):
    measurements = []
    for grid in (4, 8):
        for tips in (1, 2):
            pair = (ct.c_double * 2)()
            lib.bp_trial_pickup_uniform(grid, tips, 0., 1., pair)
            baseline = tuple(pair)
            assert baseline[0] > .1
            if tips == 1:
                single = baseline[0]
            else:
                assert single < baseline[0] < 2.*single
            for direction, shift in ((1., .5), (1., -.5), (-1., .5), (-1., -.5)):
                lib.bp_trial_pickup_uniform(grid, tips, shift, direction, pair)
                np.testing.assert_allclose(pair[0], baseline[0], atol=2e-7, rtol=0.)
                np.testing.assert_allclose(pair[1]-baseline[1], shift*direction, atol=2e-7, rtol=0.)
                measurements.append(dict(grid=grid, tips=tips, direction=direction, shift=shift,
                                         volume=pair[0], baseline_volume=baseline[0], center=pair[1]))
    return measurements


def read_stroke(brush, action, crop, step, scale, tape, target=None):
    canvas = (0, 0, brush.width, brush.height)
    before = crop_fields(brush, canvas, ("amount", "mobile", "tracer"))
    before_rgb = image(brush, crop)
    events = trace(brush, action, None)
    after = crop_fields(brush, canvas, ("amount", "tracer"))
    rgb = image(brush, crop)
    stats = brush.stats()
    stroke, tag = stats["last_stroke"], stats["tracer"]
    _, error = check_ledger(brush)
    deposited, picked = events[events["kind"]>0], events[events["kind"]==0]
    route = routes(events)
    paint = route["volume"]
    np.testing.assert_allclose([sum(q for k,q in paint.items() if k!="pickup"),paint["pickup"]],
                               [stroke["deposited"],stroke["picked_up"]],rtol=0.,atol=.002)
    area = 1./brush.pixels_per_unit**2
    unit = brush.config["canvas"]["ground_map"]["paint_unit_um"]
    net = (after["amount"].astype(np.float64)-before["amount"])*area
    donor = (after["tracer"].astype(np.float64)-before["tracer"])*area
    exchange = plane(deposited, deposited["volume"], canvas)-plane(picked, picked["volume"], canvas)
    pressure = net-exchange
    assert abs(pressure.sum()) < .002
    np.testing.assert_allclose(donor.sum(),tag["last_deposited"]-tag["last_picked_up"],atol=.002,rtol=0.)
    regions = {}
    for name, mask in (("initially bare",before["amount"]==0),
                       ("initially set", (before["amount"]>0) & (before["mobile"]==0)),
                       ("initially wet",before["mobile"]>0)):
        regions[name] = dict(net_volume=float(net[mask].sum()), net_tag=float(donor[mask].sum()),
                             direct_net=float(exchange[mask].sum()), pressure_net=float(pressure[mask].sum()),
                             positive_pressure=float(np.maximum(0., pressure[mask]).sum()),
                             cells_gaining_five_um=int(((net[mask]*unit/area)>=5.).sum()),
                             cells_losing_five_um=int(((net[mask]*unit/area)<=-5.).sum()))
    times, distance = path_length(action)
    segments = np.minimum(3, (4*np.interp(events["ms"],times,distance)/distance[-1]).astype(int))
    quarters = [
        dict(placed=float(events["volume"][(segments==q)&(events["kind"]>0)].sum()),
             picked=float(events["volume"][(segments==q)&(events["kind"]==0)].sum()))
        for q in range(4)]
    x,y,w,h = crop
    sl = np.s_[y:y+h,x:x+w]
    body = score(before_rgb,rgb,before["amount"][sl],after["amount"][sl],action,scale,
                 brush.config["brushes"][action["brush"]],crop)
    return dict(laid=stroke["deposited"], picked=tag["last_picked_up"], donor=tag["last_deposited"],
                moved=stroke["displaced_volume"], remaining=stats["brushes"][action["brush"]]["load"],
                held=tag["on_brushes"][action["brush"]], pickup=stroke["picked_up"],
                net_volume=float(net.sum()), net_tag=float(donor.sum()), routes=route, regions=regions,
                quarters=quarters, ledger_error=error, scale=body["scale"],
                strong_resumptions=body["body"]["0.65"]["break_then_resume"],
                rgb_sha256=sha256(rgb).hexdigest()), rgb


def wet(output):
    readings = {}
    for set_donor in (False, True):
        doc, start = wet_document(set_donor)
        label = "set" if set_donor else "wet"

        def read(brush, action, crop, step, scale, tape):
            row, rgb = read_stroke(brush, action, crop, step, scale, tape)
            configure(brush, step, 0., False)
            return row, rgb

        for grid, step in (SAMPLES[:1] if set_donor else SAMPLES):
            crop = tuple(val*grid//4 for val in (10,21,584,260))
            key = f"{label}-{grid}-{step:g}"
            readings[key] = trials.compare(regrid(doc,grid),start,crop,step,output/f"{key}.png",
                                           ARMS,configure=configure,read_stroke=read,compare_pixels=True)
        if set_donor:
            assert all(r["donor"]==r["picked"]==0. for rows in readings["set-4-1"].values() for r in rows)
    return readings


def clean(output):
    trials.clean(output,ARMS,SAMPLES,prepare=setup,configure=configure,
                 refine_wipes=("Loaded","Wipe left"),read_stroke=read_stroke)
    raw = json.loads((output/"clean.json").read_bytes())["results"]
    checks = {}
    for sample, gestures in raw.items():
        checks[sample] = {}
        for name, arms in gestures.items():
            original = arms["Oil-fast"]
            delta = 0.
            for rows in arms.values():
                for base, row in zip(original,rows,strict=True):
                    for key in ("rgb_sha256", "net_volume", "laid", "pickup", "regions"):
                        assert base[key] == row[key], (sample,name,key)
                    delta = max(delta,abs(row["moved"]-base["moved"]))
            checks[sample][name] = dict(matched=len(arms), net=[row["net_volume"] for row in original],
                                        rgb_sha256=[row["rgb_sha256"] for row in original],
                                        largest_displacement_change=delta)
    return checks


def paint(output, held_out, raking):
    if held_out:
        source = FIXTURES/"thaw-shoreline.json.gz"
        doc = read_study(source)
        load, start, crop = 67, 69, (10,365,840,245)
        doc["actions"] = doc["actions"][:start+3]
        setup(doc)
        assert doc["actions"][load]["op"]=="load" and all(
            a["op"]=="stroke" and a["brush"]=="flat" for a in doc["actions"][load+1:])
        metadata = dict(source_sha256=sha256(source.read_bytes()).hexdigest(), load_index=load,
                        strokes=list(range(start,start+3)))
    else:
        doc,start,crop,metadata = passage()

    def mark(brush, step, shift, shield):
        configure(brush,step,shift,shield)
        assert brush.lib.bp_begin_origin(brush.handle,0,0,brush.width,brush.height,0)
        brush.tracer_in_use = True

    def read(brush, action, crop, step, scale, tape):
        row, rgb = read_stroke(brush, action, crop, step, scale, tape)
        if raking:
            w,h,raw = brush.pixels(crop,light=RAKING)
            rgb = np.frombuffer(raw,np.uint8).reshape(h,w,3)
            row["raking_rgb_sha256"] = sha256(rgb).hexdigest()
        return row, rgb

    rows = {f"{step:g}":trials.compare(doc,start,crop,step,output/f"painting-{step:g}.png",ARMS,
                                      configure=mark,read_stroke=read,compare_pixels=True)
            for step in (1.,.5)}
    return dict(**metadata,rows=rows,light=RAKING if raking else None)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("case",choices=("controls","wet","clean","painting","held-out"))
    parser.add_argument("output",type=Path)
    parser.add_argument("--side-light",action="store_true",help="Render native relief for a painting comparison")
    args=parser.parse_args()
    if args.side_light and args.case not in ("painting","held-out"):
        parser.error("--side-light needs a painting comparison")
    args.output.mkdir(parents=True,exist_ok=True)
    if args.case=="wet":
        doc,start=wet_document()
        expected=stock_revisions(doc,start)
    with instrument() as lib:
        if args.case=="controls":
            rows=uniform(lib)
        elif args.case=="wet":
            assert stock_revisions(doc,start)==expected
            rows=wet(args.output)
        elif args.case=="clean":
            rows=clean(args.output)
        else:
            rows=paint(args.output,args.case=="held-out",args.side_light)
    save(args.output/f"{args.case}.json",dict(kernel=NATIVE_ID,arms=ARMS,results=rows))


if __name__=="__main__":
    main()
