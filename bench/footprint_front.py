"""Compare pressure-only first wetting on the prepared S-turn.

The optional pair test checks overlapping tips on prewetted and initially dry
surfaces. The wet crossing follows blue paint into two subsequent prints. Each
test compiles temporary hooks against the shipping pressure solver. Film depths
and footprint scales are empirical controls.
"""
import argparse
import ctypes as ct
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from blue_lanes import chroma
from coat_pulses import FINE
from contact_delivery import gesture, start
from curved_contact import ARMS, CASES, curved_path, prepared_fixture, transverse_grid
from flick_loading import stocks
from live_squeeze import EVENT
from relief_displacement import kernel
from second_pull import image_at
from support_handoff import check_ledger
from tip_support_loss import scan
from track_reference import regions
from wet_tile import Engine, NATIVE_ID
from wipe_delivery import frame


HOOKS = [
    ("struct Engine {", """struct Engine {
    int trial_front_mode=0;
    double trial_front_um=0;
    mutable std::vector<int> trial_pressure_only,trial_first_route;"""),
    ("    void date_deposit(Cell &c, float added, float t) const {",
     """    void date_deposit(Cell &c, float added, float t) const {
        if (!trial_first_route.empty() && added>0) {
            size_t i=&c-canvas.data();
            int current=int(stroke_number);
            if (std::abs(trial_first_route[i])!=current) trial_first_route[i]=-current;
            trial_pressure_only[i]=0;
        }"""),
    ("        if (parcel.amount==0) return;\n        Cell &c=canvas[size_t(y)*w+x];",
     """        if (parcel.amount==0) return;
        size_t i=size_t(y)*w+x;
        Cell &c=canvas[i];
        if (!trial_first_route.empty() && share>0 && mobile_depth(c,t)<=0) {
            int current=int(stroke_number);
            if (std::abs(trial_first_route[i])!=current) trial_first_route[i]=current;
            trial_pressure_only[i]=current;
        }"""),
    ("            if (closing>0 && wet>0) {",
     """            if (trial_front_mode>0 && !(closing>0 && wet>0)) {
                size_t cell=size_t(y)*w+x;
                // An exactly dry site can receive the displaced paint.
                // Under a footprint it still needs liquid before it relays.
                const bool compressed=current_patch.at(x,y)>0;
                if (wet<=0 && trial_front_mode<3) field.dry_edge[k]=true;
                if (wet>0 && trial_pressure_only[cell]==int(stroke_number) &&
                    (trial_front_mode!=4 || !compressed)) {
                    // For this effective receiver model, the volume needed
                    // to open an exposed film scales with the projected open
                    // area. Saturating the compressed part is a conservative
                    // terminal receiver until the following solve.
                    double aperture=trial_front_mode>=2
                        ? std::max(.25,current_patch.open_fraction(x,y)) : 1.;
                    if (wet*paint_unit_um<=trial_front_um*aperture)
                        field.dry_edge[k]=true;
                }
            }
            if (closing>0 && wet>0) {"""),
]
ABI = r"""
extern "C" void bp_trial_foot_front(Engine *e,int mode,double um) {
    e->trial_front_mode=mode;
    e->trial_front_um=um;
    e->trial_pressure_only.assign(e->canvas.size(),0);
    e->trial_first_route.assign(e->canvas.size(),0);
}
extern "C" void bp_trial_foot_front_read(Engine *e,signed char *out) {
    int current=int(e->stroke_number);
    for (int v : e->trial_first_route)
        *out++=v==current ? 1 : v==-current ? -1 : 0;
}
"""

# Temporary topology mode, accumulation depth in µm, public exterior cutoff.
ARMS_TO_RUN = {
    "Stock": (0, 0., 0.),
    "Exterior 1um": (0, 0., 1.),
    "Pressure-only 1um": (1, 1., 0.),
    "Footprint + pressure-only 1um": (2, 1., 0.),
    "Footprint + pressure-only 4um": (2, 4., 0.),
    "Dry cells collect": (1, 0., 0.),
    "Pressure-only 4um": (1, 4., 0.),
    "Pressure-only 4um, stock dry interior": (3, 4., 0.),
    "Exterior pressure-only 4um": (4, 4., 0.),
}
DEFAULT_ARMS = ("Stock", "Exterior 1um", "Pressure-only 4um, stock dry interior",
                "Exterior pressure-only 4um")


def bind(lib):
    lib.bp_trial_foot_front.argtypes = [ct.c_void_p, ct.c_int, ct.c_double]
    lib.bp_trial_foot_front.restype = None
    lib.bp_trial_foot_front_read.argtypes = [ct.c_void_p, np.ctypeslib.ndpointer(dtype=np.int8, flags="C_CONTIGUOUS")]
    lib.bp_trial_foot_front_read.restype = None


def activate(brush, lib, name):
    mode, depth, exterior = ARMS_TO_RUN[name]
    brush.lib.bp_min_conducting_film(brush.handle, exterior)
    lib.bp_trial_foot_front(brush.handle, mode, depth)


def route_counts(first_route, depth):
    return dict(pressure_first=int((first_route == 1).sum()),
                direct_first=int((first_route == -1).sum()), absent=int((first_route == 0).sum()),
                bare_sites=int((depth == 0).sum()))


def clipping_rectangle(brush, action, width):
    center = round(action["points"][0][2])
    margin = round(.82 * width)
    right = min(brush.width, round(action["points"][-1][1] + .5 * width))
    return (0, center-margin, right, 2*margin)


def stroke_balance(brush):
    return dict(brush.stats()["last_stroke"], balance=check_ledger(brush)[1])


def prepare_first(brush, action, arc, paint, stock):
    if not stock:
        brush.apply(action)
        return None
    times, hairs, blocks = [], [], []

    def observe(ms):
        times.append(ms)
        hairs.append(frame(brush).copy())

    full = (0, 0, brush.width, brush.height)
    blank = image_at(brush, full)
    brush.apply(action, observer=observe, interval_ms=2, transfer_sink=lambda tape: blocks.append(bytes(tape)))
    tape = np.frombuffer(b"".join(blocks), EVENT)
    final = image_at(brush, full)
    result, tubes = scan(brush, np.asarray(times), np.asarray(hairs), action, arc, tape, blank, final, paint)
    return [(result[i], y, x) for i, y, x in tubes]


def first_report(brush, lib, action, arc, angles, width, paint, blank, scale, tubes):
    ppu = brush.pixels_per_unit
    cap = (0,0,brush.width,round(4.25*width))
    rgb = image_at(brush, cap)
    amount = np.asarray(brush.surface("amount")).reshape(brush.height, brush.width)
    um = amount * brush.config["canvas"]["ground_map"]["paint_unit_um"]
    first = np.empty(amount.shape, np.int8)
    lib.bp_trial_foot_front_read(brush.handle, first)
    assert np.all((first!=0)|(amount==0))
    stations, valid, sample = transverse_grid(action, arc, angles, width, cap)
    normalized = (chroma(rgb)-chroma(blank))/(chroma(paint)-chroma(blank))
    contrast = sample(normalized)
    body = (stations >= 2.1*width) & (stations <= 8*width)
    if scale is None:
        scale = float(np.quantile(contrast[body & valid.any(axis=1)], .95))
    visible = regions(contrast/scale, valid, stations, float(arc[-1]), width)
    occupancy = route_counts(first, um)
    tube_report = []
    for previous,y,x in tubes:
        color = normalized[y, x]
        tube = route_counts(first[y, x], um[y, x])
        tube.update(hair=previous["hair"], native_sites=len(x),
                    mean_depth_um=float(um[y, x].mean()), near_paper_sites=int((color < .2).sum()),
                    strong_sites=int((color >= .65).sum()),
                    final_native_volume=float(amount[y, x].sum(dtype=float) / ppu**2))
        tube_report.append(tube)
    report = dict(stroke=stroke_balance(brush), visible=visible, arrival=occupancy, tubes=tube_report)
    return report, Image.fromarray(rgb), scale


def rows_image(output, case, pairs):
    height = sum(img.height+18 for _, img in pairs)
    width = max(img.width for _, img in pairs)
    sheet = Image.new("RGB",(width,height),"#f8f3e7")
    draw = ImageDraw.Draw(sheet)
    top = 0
    for label,img in pairs:
        draw.text((4,top+3),label,fill="black")
        sheet.paste(img,(0,top+18))
        top += img.height+18
    sheet.save(output/f"{case.lower().replace(' ','-')}.png")


def run(args):
    args.output.mkdir(parents=True, exist_ok=True)
    result = {}
    with kernel(ABI, [*HOOKS, *(FINE if args.fine else [])]) as lib:
        bind(lib)
        doc, paint = prepared_fixture("prepared", args.grid)
        width = doc["brushes"]["flat"]
        load, command, *receivers = doc["actions"]
        with Engine(doc) as brush:
            brush.apply(dict(load, amount=.36))
            target = stocks(brush).sum()
        for (case, pressure), lean in zip(CASES, (.82,-.82), strict=True):
            action, arc, angles = curved_path(command,width,pressure,ARMS[2],lean)
            cap = (0,0,doc["canvas"]["width"],round(4.25*width))
            baseline = scale = stock = None
            result[case] = {}
            panels = []
            tubes = []
            for name in args.arm:
                with Engine(doc) as brush:
                    start(brush,load,case,target)
                    if stock is None:
                        stock = stocks(brush)
                    else:
                        np.testing.assert_array_equal(stocks(brush), stock)
                    activate(brush,lib,name)
                    blank = image_at(brush,cap)
                    found = prepare_first(brush,action,arc,paint,name=="Stock")
                    if found is not None:
                        tubes = found
                    row, image, scale = first_report(brush,lib,action,arc,angles,width,paint,blank,scale,tubes)
                    rgb = np.asarray(image).astype(np.int16)
                    if baseline is None:
                        baseline = rgb
                    delta = abs(rgb-baseline).max(axis=2)
                    row["pixel_change"] = dict(pixels=delta.size, over_five=int((delta>5).sum()),
                                                mean_max_channel=float(delta.mean()))
                    row["next_pulls"] = []
                    for receiver in receivers:
                        brush.apply(gesture(receiver,pressure))
                        row["next_pulls"].append(stroke_balance(brush))
                    result[case][name] = row
                    panels.append((name,image))
                    print(case,name,[round(r["deposited"],3) for r in (row["stroke"],*row["next_pulls"])],
                          row["pixel_change"]["over_five"],
                          [(q["hair"],q["bare_sites"],round(q["mean_depth_um"],3)) for q in row["tubes"]],flush=True)
            rows_image(args.output,case,panels)
    save = dict(kernel=NATIVE_ID, fine=args.fine, grid=args.grid,
                settings=arm_settings(args.arm), cases=result)
    (args.output / "receipts.json").write_text(json.dumps(save, indent=2) + "\n")


def arm_settings(arms):
    settings = {}
    for name in arms:
        mode, film, exterior = ARMS_TO_RUN[name]
        settings[name] = dict(mode=mode, accumulated_film_um=film, public_exterior_um=exterior)
    return settings


PAIR_SETTINGS = r"""
static int pair_mode=0;
static double pair_depth=0,pair_exterior=0;
extern "C" void select_front_for_pair(int mode,double depth,double exterior) {
    pair_mode=mode; pair_depth=depth; pair_exterior=exterior;
}
"""


def run_pairs(output, arms):
    from pair_sweep import run as measure

    output.mkdir(parents=True, exist_ok=True)
    cpp = Path(__file__).with_name("pair_sweep.cpp").read_text()
    start = "    bp_rework_depth(&e,2);"
    assert cpp.count(start) == 1
    cpp = cpp.replace(start, start + """
    e.paint_unit_um=40;
    bp_trial_foot_front(&e,pair_mode,pair_depth);
    bp_min_conducting_film(&e,pair_exterior);
""")
    deposit = "                        e.receive_displacement(x,y,incoming,1.,true,0,0,16);"
    assert cpp.count(deposit) == 1
    # In the pair fixture, the prescribed red supply counts as direct contact.
    cpp = cpp.replace(deposit, deposit + """
                        e.date_deposit(e.canvas[size_t(y)*w+x],float(q),0);
""")
    ptr = np.ctypeslib.ndpointer(np.float64, flags="C_CONTIGUOUS")
    rows = {}
    with kernel(ABI + PAIR_SETTINGS + cpp, HOOKS) as lib:
        lib.pair_sweep.argtypes = [ct.c_int] * 4 + [ptr, ptr]
        lib.pair_sweep.restype = None
        lib.select_front_for_pair.argtypes = [ct.c_int, ct.c_double, ct.c_double]
        lib.select_front_for_pair.restype = None
        for name in arms:
            lib.select_front_for_pair(*ARMS_TO_RUN[name])
            rows[name] = []
            for film in ("wet", "wet and fed", "dry and fed"):
                for steps in (24, 96, 384):
                    values, _, _ = measure(lib, "overlap", film, steps, "after")
                    rows[name].append(values)
                    print(name, film, steps,
                          [round(float(values[k]), 4) for k in ("expelled", "front_pile", "side_pile")],
                          flush=True)
    report = dict(kernel=NATIVE_ID, settings=arm_settings(arms), rows=rows)
    (output / "overlap-piles.json").write_text(json.dumps(report, indent=2) + "\n")


def run_wet_carry(output, arms, finer_grid):
    from counterweight_tooth import difference
    from group_release_replay import profile
    from lift_gesture_replay import receiver_actions
    from material_grid import regrid
    from relay_wet_carry import arm, prefix
    from wet_tile import ROOT

    doc = json.loads((ROOT / "studies/artist-flat.json").read_text())
    doc["actions"] = [*doc["actions"][:5], *receiver_actions(doc)]
    doc.pop("leveling")
    doc["wet_rework"].pop("swept_pressure_um", None)
    doc["wet_rework"].pop("min_conducting_film_um", None)
    profile(doc)
    scale = 2 if finer_grid else 1
    if finer_grid:
        doc = regrid(doc, 8)
    output.mkdir(parents=True, exist_ok=True)
    rows = {}
    common = baseline_rgb = None
    with kernel(ABI, HOOKS) as lib:
        bind(lib)
        for name in arms:
            with Engine(doc) as brush:
                for action in doc["actions"][:4]:
                    brush.apply(action)
                if common is None:
                    common = prefix(brush)
                assert prefix(brush) == common
                activate(brush, lib, name)
                receipt, material = arm(brush, ARMS_TO_RUN[name][2], doc["actions"][4:], scale, common)
                rgb = material["rgb"]
                if baseline_rgb is None:
                    baseline_rgb = rgb
                receipt["rgb_change"] = difference(baseline_rgb, rgb)
                rows[name] = receipt
            print(name, [round(step["tracer"]["deposited"], 5) for step in receipt["steps"]], flush=True)
    report = dict(kernel=NATIVE_ID, pitch_um=50 / scale, prefix=common,
                  settings=arm_settings(arms), rows=rows)
    (output / "wet-carry.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--arm", choices=ARMS_TO_RUN, nargs="+", default=DEFAULT_ARMS,
                        help="Use one or more named numerical controls after Stock")
    parser.add_argument("--fine", action="store_true", help="Halve the movement step on the prepared turn")
    parser.add_argument("--grid", action="store_true", help="Use 25 µm material cells")
    comparison = parser.add_mutually_exclusive_group()
    comparison.add_argument("--pair", action="store_true", help="Run the separate overlapping-tip pile fixture")
    comparison.add_argument("--wet-carry", action="store_true", help="Use a wet stripe followed by two clean prints")
    options = parser.parse_args()
    if options.arm[0] != "Stock":
        parser.error("the first arm must be Stock to set the common scale and support-loss tubes")
    if options.pair:
        if options.fine or options.grid:
            parser.error("the pair fixture uses its own three movement cadences at 50 µm")
        run_pairs(options.output, options.arm)
    elif options.wet_carry:
        if options.fine:
            parser.error("wet carry uses the recorded stripe's movement cadence")
        run_wet_carry(options.output, options.arm, options.grid)
    else:
        run(options)
