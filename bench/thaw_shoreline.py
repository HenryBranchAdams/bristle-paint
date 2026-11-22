"""Replay the archived Thaw at Dusk shoreline from one identical live prefix."""
import argparse
import ctypes as ct
from hashlib import sha256
import gzip
import json
import os
import traceback
from tempfile import TemporaryDirectory
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from relief_displacement import kernel
from second_pull import image_at
from terminal_lift import donor_balance, trace, routes
from track_reference import interruption
from wet_tile import Engine, NATIVE_ID


PREFIX = 133
CROP = (155, 423, 331, 197)
LABELS = ("Wet crossing", "First later pull", "Second later pull")
FIXTURES = Path(__file__).resolve().parent / "fixtures"
REFERENCE = json.loads((FIXTURES/"thaw-shoreline-windows.json").read_text())
# Individual relief scale, exclude fresh ridges, prescribed pair control, pressure step, group relief knee.
# Lengths are measured in micrometres. These trial scales are empirical.
ARMS = {
    "Stock": (0., False, 0, 0., 0.),
    "Core relief 18 um": (18., False, 0, 0., 0.),
    "Core relief 8 um": (8., False, 0, 0., 0.),
    "Exclude fresh ridges": (0., True, 0, 0., 0.),
    "Hold pair core": (0., False, 1, 0., 0.),
    "Hold pair direct": (0., False, 2, 0., 0.),
    "Swept pressure 25 um": (0., False, 0, 25., 0.),
    "Relief-linked pairs 9 um": (0., False, 0, 0., 9.),
    "Relief-linked pairs 16 um": (0., False, 0, 0., 16.),
}
TRANSFER = "                qs *= 1.f - flank;"
HOPS = "            int n = std::max(1, int(std::ceil(sweep / .72)));"
ANCHOR = "                a.tip_overlap = std::max(0.f, -gap);"
HOOKS = [
    ("    bool bridged_left = false;", """    bool bridged_left = false;
    double trail_firm_um = 0;
    double trial_recession_um = 0;
    float core_open = 1.f, trial_pair_open = 1.f;"""),
    ("struct Engine {", """struct Engine {
    double trial_core_drop_um = 0;
    double trial_movement_step = 1;
    double trial_core_withheld = 0;
    double trial_core_offered = 0;
    bool trial_fixed_receiver = false;
    double trial_group_knee_um = 0;
    int trial_hold_hair=-10, trial_pair_mode=0;
    double trial_hold_from=0., trial_hold_until=0., trial_skin_withheld=0.;"""),
    (ANCHOR, ANCHOR + """
                if (trial_core_drop_um > 0 || trial_group_knee_um > 0) {
                    // Follow solid relief across a hair-sized trailing contact.
                    // Primer, set paint and a filled valley may change the firm
                    // profile. Internal tip paint can remain held when that
                    // profile drops away, while exterior exchange continues.
                    const double firm = surfaces.first;
                    if (!a.down) a.trail_firm_um = firm;
                    else {
                        double advance = std::hypot(px - a.x, py - a.y);
                        double portion = -std::expm1(-advance / std::max(.05, double(2*a.radius)));
                        a.trail_firm_um = std::max(firm, a.trail_firm_um +
                                                        (firm - a.trail_firm_um)*portion);
                    }
                    a.trial_recession_um = std::max(0., a.trail_firm_um - firm);
                    if (trial_core_drop_um > 0)
                        a.core_open = 1.f - .92f * ease(float(a.trial_recession_um/trial_core_drop_um));
                }"""),
    (TRANSFER, TRANSFER + """
                if ((trial_core_drop_um > 0 || trial_group_knee_um > 0) && qt+qs > 0) {
                    // An existing wet coat can span the gap. Keep separate
                    // pickup, pressure, flank and peeling routes.
                    float dry = (1.f-ease(float(wet_face * paint_unit_um / 12.))) * (1.f-peel);
                    float held = qt * (1.f-a.core_open*a.trial_pair_open) * dry;
                    float held_skin = qs * (1.f-a.trial_pair_open) * dry;
                    trial_core_offered += qt;
                    trial_core_withheld += held;
                    trial_skin_withheld += held_skin;
                    qt -= held;
                    qs -= held_skin;
                    if (contact_feed.active()) swept_tip -= held;
                }
                // A prescribed positive control. The stocks themselves are
                // touched only when paint actually leaves the bristle.
                if (trial_pair_mode && a.ordinal >= trial_hold_hair && a.ordinal < trial_hold_hair+2 &&
                    current_pose_ms >= trial_hold_from && current_pose_ms < trial_hold_until) {
                    trial_core_offered += qt;
                    trial_core_withheld += qt;
                    if (contact_feed.active()) swept_tip -= qt;
                    qt=0;
                    if (trial_pair_mode==2) {
                        trial_skin_withheld += qs;
                        qs=0;
                    }
                }"""),
    ("""        if (swept_pressure) {
            advance_swept_pressure(sweeps,stamp,t,distance,b.width);""",
     """        if (trial_group_knee_um > 0) {
            for (Hair &a : b.hairs)
                a.trial_pair_open=1.f;
            // A locally supported pair may share a narrow supply film. Use
            // the larger firm setback on that pair to reduce direct exchange
            // until the firm profile is reached again.
            for (size_t i=1; i<b.hairs.size(); ++i) {
                Hair &a=b.hairs[i-1], &right=b.hairs[i];
                if (!right.bridged_left || !a.supported() || !right.supported())
                    continue;
                double setback=std::max(a.trial_recession_um,right.trial_recession_um);
                float available=1.f-.94f*ease(float((setback-trial_group_knee_um)/8.));
                a.trial_pair_open=right.trial_pair_open=available;
                ++i;
            }
        }
        if (swept_pressure) {
            advance_swept_pressure(sweeps,stamp,t,distance,b.width);"""),
    (HOPS, """            int n = std::max(1, int(std::ceil(sweep / (.72 * trial_movement_step))));"""),
    ("""        double neighbors = free_surface_um(canvas[i - dx]) + free_surface_um(canvas[i + dx]) +
                           free_surface_um(canvas[i - dy]) + free_surface_um(canvas[i + dy]);
        double relief = (free_surface_um(c) - neighbors * .25) / 180.;""",
     """        auto receiving_relief = [&](const Cell &cell) {
            double height = free_surface_um(cell);
            if (trial_fixed_receiver && cell.contact == stroke_number)
                height -= paint_unit_um * RidgeFlow::upper(cell);
            return height;
        };
        double neighbors = receiving_relief(canvas[i - dx]) + receiving_relief(canvas[i + dx]) +
                           receiving_relief(canvas[i - dy]) + receiving_relief(canvas[i + dy]);
        double relief = (receiving_relief(c) - neighbors * .25) / 180.;"""),
]
ABI = r"""
extern "C" void thaw_receiving_trial(Engine *e, double drop, bool fixed_receiver, double step, double group_knee) {
    e->trial_core_drop_um=drop;
    e->trial_movement_step=step;
    e->trial_fixed_receiver=fixed_receiver;
    e->trial_group_knee_um=group_knee;
}
extern "C" void thaw_receiving_pair(Engine *e, int mode, int first, double start, double until) {
    e->trial_pair_mode=mode;
    e->trial_hold_hair=first;
    e->trial_hold_from=start;
    e->trial_hold_until=until;
    e->trial_core_offered=e->trial_core_withheld=e->trial_skin_withheld=0.;
}
extern "C" void thaw_receiving_totals(Engine *e, double *out) {
    out[0]=e->trial_core_offered;
    out[1]=e->trial_core_withheld;
    out[2]=e->trial_skin_withheld;
}
"""


def bind(lib):
    lib.thaw_receiving_trial.argtypes = [ct.c_void_p, ct.c_double, ct.c_bool, ct.c_double, ct.c_double]
    lib.thaw_receiving_trial.restype = None
    lib.thaw_receiving_pair.argtypes = [ct.c_void_p, ct.c_int, ct.c_int, ct.c_double, ct.c_double]
    lib.thaw_receiving_pair.restype = None
    lib.thaw_receiving_totals.argtypes = [ct.c_void_p, ct.POINTER(ct.c_double)]
    lib.thaw_receiving_totals.restype = None


def field(brush, name):
    return np.asarray(brush.surface(name, CROP)).reshape(CROP[3], CROP[2])


def imprint(brush):
    return dict(rgb_sha256=sha256(brush.pixels()[2]).hexdigest(),
                amount_sha256=sha256(brush.surface("amount")).hexdigest(),
                tags_sha256=sha256(brush.surface("tracer")).hexdigest(),
                hair_sha256=sha256(brush.hair_states("middle")).hexdigest(),
                stats=brush.stats())


def contact_strip(action, width, crop=CROP):
    """Use the same smoothed path frame and material pixels for all arms."""
    xy = np.array(action["points"])[:, 1:3]
    length = np.r_[0, np.sqrt(np.sum(np.diff(xy, axis=0)**2, axis=1)).cumsum()]
    stations = np.arange(.5, length[-1])
    offsets = np.arange(-int(.8*width), int(.8*width)+1)

    def at(s):
        return np.column_stack([np.interp(s, length, c) for c in xy.T])

    center = at(stations)
    tangent = at(stations+.42*width)-at(stations-.42*width)
    normal = tangent[:, ::-1] * [-1, 1]
    normal /= np.linalg.norm(normal,axis=1)[:, None]
    points = center[:, None] + normal[:, None] * offsets[None,:,None]
    points -= [crop[0]+.5, crop[1]+.5]
    valid = ((points[...,0] >= 0) & (points[...,0] < crop[2]-1) &
             (points[...,1] >= 0) & (points[...,1] < crop[3]-1))
    xx, yy = points[...,0].clip(0,crop[2]-1), points[...,1].clip(0,crop[3]-1)
    x0,y0 = xx.astype(int), yy.astype(int)
    x1,y1 = (x0+1).clip(0,crop[2]-1), (y0+1).clip(0,crop[3]-1)
    u,v = xx-x0, yy-y0

    def sample(a):
        return ((a[y0,x0]*(1-u)+a[y0,x1]*u)*(1-v) +
                (a[y1,x0]*(1-u)+a[y1,x1]*u)*v)

    return stations/length[-1], valid, sample


def score(before, after, start_depth, after_depth, action, scale, width=40, crop=CROP):
    progress, valid, sample = contact_strip(action, width, crop)
    change = np.abs(after.astype(float)-before).max(axis=-1)
    contrast = sample(change)
    if scale is None:
        scale = max(1.,float(np.quantile(contrast[valid],.92)))
    windows = {}
    for label, region in (("body", (progress>=.12)&(progress<.76)), ("end", progress>=.68)):
        selected = contrast[region]/scale
        support = valid[region]
        windows[label] = {str(strong): interruption(selected, support, width, strong) for strong in (.40,.65)}
        windows[label]["strong_sites"]=int(((selected>=.65)&support).sum())
        windows[label]["absolute_contrast_mean"]=float(contrast[region][support].mean())
    windows["new_occupied_sites"] = int(((start_depth==0)&(after_depth>0)).sum())
    windows["scale"] = scale
    return windows


def window_score(lane, depth_delta, rgb_delta):
    rows = {}
    for name in ("lane", "neighbor"):
        points = np.array(lane[f"{name}_sites_xy"]) - CROP[:2]
        x,y = points.T
        depth = depth_delta[y,x]
        rgb = rgb_delta[y,x]
        rows[name] = dict(sites=len(points), mean_net_gain_um=float(depth.mean()),
                          median_net_gain_um=float(np.median(depth)), sites_with_net_gain_under_1um=int((depth<1.).sum()),
                          rgb_change_mean=float(rgb.mean()), rgb_change_over_five_codes=int((rgb>5).sum()))
    return rows


def measure_stroke(brush, action, lane, scale):
    before = image_at(brush, CROP).copy()
    old_depth = field(brush, "amount").copy()
    events = trace(brush, action, CROP)
    residual = donor_balance(brush)
    state = brush.stats()
    assert abs(residual) < .001 and abs(state["balance_error"]) < .008
    np.testing.assert_allclose(events["volume"][events["kind"] > 0].sum(),
                               state["last_stroke"]["deposited"], rtol=0, atol=.002)
    end = image_at(brush, CROP).copy()
    depth = field(brush, "amount")
    scores = score(before, end, old_depth, depth, action, scale)
    record = dict(stats=state["last_stroke"], brush=brush.brush_inventory("middle")["stores"],
                  tracer=state["tracer"], paint_residual=state["balance_error"], tracer_residual=residual,
                  transfer=routes(events), scores=scores, rgb_sha256=sha256(end).hexdigest())
    if lane:
        record["fixed_windows"] = window_score(lane, (depth-old_depth)*40,
                                                np.abs(end.astype(np.int16)-before).max(axis=-1))
    return record, end


def directions(brush, lib, actions, settings, scales, step):
    rows, images = [], []
    drop, fixed_receiver, pair_mode, pressure_um, group_knee = settings
    lib.thaw_receiving_trial(brush.handle, drop, fixed_receiver, step, group_knee)
    if pressure_um:
        lib.bp_swept_pressure(brush.handle, pressure_um/50)
    for n, action in enumerate(actions):
        lane = REFERENCE["windows"].get(str(PREFIX+n+1))
        if lane and pair_mode:
            lib.thaw_receiving_pair(brush.handle, pair_mode, lane["hair_pair"][0], *lane["ms"])
        else:
            lib.thaw_receiving_pair(brush.handle, 0, 0, 0., 0.)
        record, end = measure_stroke(brush, action, lane, scales[n])
        scales[n] = record["scores"]["scale"]
        totals = (ct.c_double * 3)()
        lib.thaw_receiving_totals(brush.handle, totals)
        record["tip_core_contact"] = dict(offered=totals[0], held=totals[1], direct_exterior_held=totals[2])
        rows.append(record)
        images.append(end)
    return rows, images


def plate(output, original, arms):
    names=list(arms)
    width, height = CROP[2:]
    page = Image.new("RGB",((width+8)*len(names)+8,(height+21)*4+17),"#f4ede0")
    drawing = ImageDraw.Draw(page)
    for i,name in enumerate(names):
        x = 8+i*(width+8)
        drawing.text((x,5),name, fill="#253139")
        page.paste(Image.fromarray(original),(x,34))
        for j,(label, rgb) in enumerate(zip(LABELS,arms[name],strict=True)):
            y=34+(j+1)*(height+21)
            drawing.text((x,y-14),label,fill="#253139")
            page.paste(Image.fromarray(rgb),(x,y))
    page.save(output)


def child(brush, lib, actions, name, step, scales, folder, trial, settings):
    pid = os.fork()
    if pid == 0:
        try:
            rows, images = trial(brush, lib, actions, settings, scales, step)
            summary = dict(rows=rows, scales=scales)
            (folder/"rows.json").write_text(json.dumps(summary, indent=2)+"\n")
            np.save(folder/"images.npy",images)
        except BaseException:
            traceback.print_exc()
            os._exit(1)
        os._exit(0)
    _, status = os.waitpid(pid,0)
    if status:
        raise RuntimeError(f"{name} failed with status {status}")
    return json.loads((folder/"rows.json").read_text()), np.load(folder/"images.npy")


def read_study(study):
    source = study.read_bytes()
    return json.loads(gzip.decompress(source) if study.suffix == ".gz" else source)


def replay(study, output, arms, steps, lib, trial):
    document = read_study(study)
    commands = document["actions"]
    assert document["canvas"]["width"] == 850 and document["brushes"]["middle"] == 40 and len(commands) >= PREFIX+3
    assert all(c["op"] == "stroke" and c["brush"] == "middle" for c in commands[PREFIX:PREFIX+3])
    output.mkdir(parents=True, exist_ok=True)
    receipts = {}
    with Engine(document) as brush, TemporaryDirectory() as scratch:
        for action in commands[:PREFIX]:
            brush.apply(action)
        print("Common prefix complete", flush=True)
        before = image_at(brush, CROP).copy()
        initial = imprint(brush)
        assert sha256(before).hexdigest() == REFERENCE["prefix_rgb_sha256"]
        for step in steps:
            rows, panels, scales = {}, {}, [None]*3
            for name, settings in arms.items():
                result, panels[name] = child(brush, lib, commands[PREFIX:PREFIX+3], name, step,
                                             scales, Path(scratch), trial, settings)
                if name == "Stock":
                    scales = result["scales"]
                    if step == 1.:
                        assert [r["rgb_sha256"] for r in result["rows"]] == REFERENCE["stroke_rgb_sha256"]
                rows[name] = result["rows"]
                print(step, name, [(round(r["stats"]["deposited"], 2), round(r["tracer"]["last_deposited"], 3),
                                    r["scores"]["body"]["0.65"]["breaks_with_neighbor"]) for r in rows[name]],
                      flush=True)
            plate(output/f"shoreline-{step:g}.png", before, panels)
            receipts[str(step)] = rows
    result = dict(native=NATIVE_ID, source_sha256=sha256(study.read_bytes()).hexdigest(), prefix=PREFIX, crop=CROP,
                  initial=initial, arms=arms, samplings=receipts)
    (output/"shoreline.json").write_text(json.dumps(result, indent=2)+"\n")
    return result


def run(study, output, arms, steps):
    with kernel(ABI, HOOKS) as lib:
        bind(lib)
        return replay(study, output, {name: ARMS[name] for name in arms}, steps, lib, directions)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("study",type=Path,nargs="?",default=FIXTURES/"thaw-shoreline.json.gz")
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--arms",nargs="+",choices=ARMS,default=tuple(ARMS))
    parser.add_argument("--half-movement",action="store_true",help="also halve the movement step during the three measured strokes")
    args=parser.parse_args()
    run(args.study,args.output,dict.fromkeys(["Stock",*args.arms]),(1.,.5) if args.half_movement else (1.,))
