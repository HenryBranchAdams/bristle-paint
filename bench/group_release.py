"""Short-range yield of a mechanically supported wet bristle group."""
from contextlib import nullcontext
from pathlib import Path
import argparse
import ctypes as ct
import json

import numpy as np
from PIL import Image, ImageDraw

from coat_pulses import FINE
from contact_delivery import start
from live_squeeze import EVENT
from material_grid import regrid
from medium_wipe_turn import phases, pull
from relief_displacement import kernel
from rolling_withdrawal import setup
from second_pull import image_at
from support_handoff import check_ledger
from track_takeover import travel
from wet_tile import Engine, NATIVE_ID
from wipe_delivery import frame

HOOKS = [
    ("    int ordinal = 0;\n    float u, v, radius",
     "    int ordinal = 0;\n    float group_strain = 0, group_rebound = 0, group_unload = 0;\n"
     "    float u, v, radius"),
    ("    float open_seconds;\n    float last_sample_time",
     "    float open_seconds;\n    float trial_snap = 0, trial_trip = .8f, trial_return = .22f, trial_gain = 1;\n"
     "    bool trial_one_side = true, trial_relief = false, trial_hold_force = false;\n"
     "    int trial_yields = 0;\n    float last_sample_time"),
    ("                     float side_velocity, float unloading, float airborne_seconds, float dt) {",
     "                     float side_velocity, float unloading, float airborne_seconds, float dt, float ux, float uy) {"),
    ("        wet_bundles(b, p, cs, sn, splay, delta, side_drive, unloading, airborne ? dt : -1.f, dt);",
     "        wet_bundles(b, p, cs, sn, splay, delta, side_drive, unloading, airborne ? dt : -1.f, dt, ux, uy);"),
    ("            float grip = force * film * (.27f + .95f * pickup);",
     """
            if (trial_snap > 0 && (!trial_one_side || center >= 0)) {
                float strain = 0, rebound = 0;
                for (size_t j = start; j <= end; ++j) {
                    strain += hairs[j].group_strain;
                    rebound += hairs[j].group_rebound;
                }
                strain /= float(end - start + 1);
                rebound /= float(end - start + 1);
                // Tangential displacement loads the sticking fiber roots.
                // More compliant groups can accommodate more travel.
                float motion = advance / b.width;
                const float relief = trial_return;
                if (airborne_seconds >= 0) {
                    rebound = std::max(0.f, rebound - airborne_seconds * 4.f);
                    strain *= std::exp(-airborne_seconds * 10.f);
                } else {
                    float recovered = std::min(rebound, motion);
                    rebound -= recovered;
                    motion -= recovered;
                    float drive = (.36f + .88f * film + .42f * pickup) * force / .58f;
                    if (trial_relief && full_indent_um > 0) {
                        // Climbing the local firm surface increases tangential
                        // resistance. The look-ahead is 0.135 mm for this 3 mm flat.
                        const float d = b.width * .045f;
                        const double front = interfaces_at(x+d*ux,y+d*uy,last_sample_time).first;
                        const double back = interfaces_at(x-d*ux,y-d*uy,last_sample_time).first;
                        drive *= .10f + 3.8f * ease(float((front-back)/35.));
                    }
                    const float limit = trial_trip * (.58f + .42f * flex);
                    if (drive > 0 && strain + drive * motion >= limit) {
                        float before_yield = std::max(0.f, (limit - strain) / drive);
                        rebound = std::max(0.f, relief - (motion - before_yield));
                        strain = 0;
                        ++trial_yields;
                    } else {
                        strain += drive * motion;
                    }
                }
                const float unload = trial_snap * ease(rebound / relief);
                for (size_t j = start; j <= end; ++j) {
                    hairs[j].group_strain = strain;
                    hairs[j].group_rebound = rebound;
                    hairs[j].group_unload = unload;
                }
            } else if (trial_snap > 0) {
                for (size_t j = start; j <= end; ++j)
                    hairs[j].group_unload = hairs[j].group_rebound = hairs[j].group_strain = 0;
            }
            float grip = force * film * (.27f + .95f * pickup);
"""),
    ("        for (Hair &a : b.hairs) {\n            bool prior_solid",
     """        float drive_shift = 0;
        if (trial_snap > 0 && trial_hold_force && pressure > 0) {
            // Quasi-static actuator correction. A linear normal spring for
            // each hair estimates the total reaction at the previous tip sites.
            float upper = 0;
            for (const Hair &a : b.hairs) upper = std::max(upper,a.group_unload);
            if (upper > 0) {
                std::vector<float> approach;
                approach.reserve(b.hairs.size());
                float original = 0;
                for (const Hair &a : b.hairs) {
                    float nominal = pressure + float(p.lean) * a.u * .56f - a.recess;
                    if (full_indent_um > 0)
                        nominal += float(interfaces_at(a.x,a.y,t).first / full_indent_um);
                    approach.push_back(nominal);
                    original += std::max(0.f,nominal)/a.flex;
                }
                float lower = 0;
                for (int i=0; i<12; ++i) {
                    float shift = .5f*(lower+upper);
                    float reaction = 0;
                    for (size_t j=0; j<b.hairs.size(); ++j) {
                        const Hair &a = b.hairs[j];
                        reaction += std::max(0.f,approach[j]+shift-a.group_unload)/a.flex;
                    }
                    if (reaction < original) lower = shift;
                    else upper = shift;
                }
                drive_shift = .5f * (lower+upper);
            }
        }
        for (Hair &a : b.hairs) {
            bool prior_solid"""),
    ("            float force = unit((pressure + float(p.lean) * a.u * .56f - a.recess) / (1.f - a.reach));",
     """            float nominal = pressure + float(p.lean) * a.u * .56f - a.recess;
            if (trial_snap > 0) nominal += drive_shift - a.group_unload;
            float force = unit(nominal / (1.f - a.reach));"""),
    ("            float gap = a.recess - pressure - float(p.lean) * a.u * .56f;",
     """            float gap = a.recess - pressure - float(p.lean) * a.u * .56f;
            if (trial_snap > 0) gap += a.group_unload - drive_shift;"""),
    ("        float tip_budget = a.tip.amount, tip_share = 1.f, swept_tip = 0;",
     """        if (trial_snap > 0) wanted *= trial_gain;
        float tip_budget = a.tip.amount, tip_share = 1.f, swept_tip = 0;"""),
]
ABI = """
extern "C" void bp_trial_group_release(Engine *e, float snap, float trip, float recovery, int one_side,
                                       int from_relief, int hold_force, float gain) {
    e->trial_snap = snap;
    e->trial_trip = trip;
    e->trial_return = recovery;
    e->trial_one_side = bool(one_side);
    e->trial_relief = bool(from_relief);
    e->trial_hold_force = bool(hold_force);
    e->trial_gain = gain;
    e->trial_yields = 0;
}
extern "C" int bp_trial_group_yields(Engine *e) { return e->trial_yields; }
extern "C" void bp_trial_group_unload(Engine *e, int brush, float *out) {
    for (const Hair &a : e->brushes[brush].hairs) *out++ = a.group_unload;
}
"""
VARIANTS = (
    ("reference", 0., .62, .23, 1, 0, 0),
    ("one-sided short release", .53, .62, .16, 1, 0, 0),
    ("one-sided longer release", .60, .62, .27, 1, 0, 0),
    ("all groups longer release", .60, .62, .27, 0, 0, 0),
    ("relief-driven one-sided release", .53, .62, .16, 1, 1, 0),
    ("relief-driven and reaction held", .53, .62, .16, 1, 1, 1),
)


def group_hooks(film_damping):
    if not film_damping:
        return HOOKS
    # A connected wet film can limit independent recoil of a well-loaded group.
    return [(anchor, body.replace("trial_snap * ease(rebound / relief)",
                                  "trial_snap * ease(rebound / relief) * ease((.68f-film)/.24f)"))
            for anchor, body in HOOKS]


def run(lib, support, variant, wipe, context, path_kind, gain=1., quick=False, sampling=1):
    doc, load, follow, path, width, span, rect, charge, scale = context
    name, *knobs = variant
    knobs.append(gain)
    with Engine(doc) as brush:
        lib.bp_trial_group_release(brush.handle, *knobs)
        start(brush, load, wipe, charge)
        tool = brush.brushes["flat"]
        dtype = np.ctypeslib.ndpointer(dtype=np.float32, flags="C_CONTIGUOUS")
        lib.bp_trial_group_unload.argtypes = [ct.c_void_p, ct.c_int, dtype]
        poses, events = [], []

        def observe(ms):
            state = frame(brush)
            unload = np.zeros(len(state), dtype=np.float32)
            lib.bp_trial_group_unload(brush.handle, tool, unload)
            poses.append((ms, state, unload))

        action = travel(path, .58, path_kind, 1)
        if quick:
            brush.apply(action)
            l,r = (int(round(span[0]+q*(span[1]-span[0]))) for q in (.70,.94))
            native_depth = np.asarray(brush.surface("amount",(l,0,r-l,100*sampling)))
            return float(native_depth.mean()*doc["canvas"]["ground_map"]["paint_unit_um"])
        brush.apply(action, observer=observe, interval_ms=5,
                    transfer_sink=lambda chunk: events.append(bytes(chunk)))
        trace = np.frombuffer(b"".join(events), EVENT)
        depth = np.asarray(brush.surface("amount", rect)).reshape(rect[3], rect[2]).copy()
        depth *= doc["canvas"]["ground_map"]["paint_unit_um"]
        rgb = image_at(brush, rect).copy()
        if sampling == 1:
            marks = phases(rgb, depth, span, width, scale)
        else:
            ww, hh = rect[2]//sampling, rect[3]//sampling
            averaged = depth.reshape(hh,sampling,ww,sampling).mean(axis=(1,3))
            rgb_bin = np.asarray(Image.fromarray(rgb).resize((ww,hh),Image.Resampling.BOX))
            marks = phases(rgb_bin, averaged, [v//sampling for v in span],width//sampling,scale)
        stats = brush.stats()
        deposit = stats["last_stroke"]["deposited"]
        np.testing.assert_allclose(trace["volume"][trace["kind"] > 0].sum(), deposit, atol=.002, rtol=0)
        _, error = check_ledger(brush)
        down = np.stack([np.isin(s[:, 4], [1, 3]) for _, s, _ in poses])
        unloading = np.stack([a for _, _, a in poses])
        times = np.asarray([t for t, _, _ in poses])
        body = (times > path["points"][1][0]) & (times < path["points"][-2][0])
        body_down = down[body]
        body_unload = unloading[body]
        release_rows = np.any((body_unload > .2) & ~body_down, axis=1)
        hold_rows = np.any((body_unload == 0) & body_down, axis=1)
        transfer_phase = np.searchsorted([path["points"][1][0], path["points"][-2][0]], trace["ms"])
        body_tip = trace[(transfer_phase==1) & (trace["kind"]==1)]
        tip_body = float(body_tip["volume"].sum())
        neighbor_deposit = 0
        body_times=times[body]
        for i in np.where(release_rows & hold_rows)[0]:
            t = body_times[i]
            close = body_tip[(body_tip["ms"] >= t-2.5)&(body_tip["ms"] < t+2.5)]
            valid = close["first_hair"] >= 0
            neighbors=(body_unload[i] == 0)&body_down[i]
            neighbor_deposit += bool(np.any(neighbors[close["first_hair"][valid]] & (close["volume"][valid]>0)))
        lift = float(trace["volume"][(transfer_phase==2)&(trace["kind"]>0)].sum())
        remaining = {k: round(float(stores),5) for k, stores in zip(
            ("tip", "belly", "skin", "pocket"), frame(brush)[:, [6,8,10,12]].sum(axis=0), strict=True)}
        first = dict(
            deposit=deposit, body_tip=tip_body, lift=lift, remaining=remaining, yield_count=lib.bp_trial_group_yields(brush.handle),
            down_quantiles=np.quantile(body_down.sum(axis=1), [0,.1,.5,.9,1]).tolist(),
            unloaded_and_neighbors_hold_fraction=float(np.mean(release_rows & hold_rows)),
            unloaded_and_neighbor_deposits_fraction=neighbor_deposit/len(body_times),
            pressure_volume=stats["last_stroke"]["displaced_volume"], balance=error, regions=marks)
        lib.bp_trial_group_release(brush.handle, 0., *knobs[1:])
        prints = [pull(brush, receiver, (0, 100*(i+1)*sampling, 300*sampling, 100*sampling))[0]
                  for i, receiver in enumerate(follow)]
    return dict(support=support, wipe=wipe, path=path_kind, arm=name, knobs=knobs, first=first, prints=prints), rgb


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--fine", action="store_true")
    p.add_argument("--fit", action="store_true")
    p.add_argument("--normal", action="store_true")
    p.add_argument("--film-damping", action="store_true", help="reduce independent rebound in more coated groups")
    p.add_argument("--all-groups", type=float, metavar="AMPLITUDE",
                   help="measure relief-driven release across the flat at the given normal release amplitude")
    p.add_argument("--pitch-um", type=int, choices=(50,25),default=50)
    p.add_argument("--frozen", type=Path)
    p.add_argument("--support", nargs="+", default=["prepared"])
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    if args.all_groups is not None and not 0 < args.all_groups <= 1:
        p.error("all-groups normal release must be greater than zero and at most one")
    args.output.mkdir(exist_ok=True, parents=True)
    all_rows = []
    frozen = json.loads(args.frozen.read_text())["rows"] if args.frozen else []
    with kernel(ABI, group_hooks(args.film_damping) + (FINE if args.fine else [])) as lib:
        lib.bp_trial_group_release.argtypes = [ct.c_void_p, ct.c_float, ct.c_float, ct.c_float, ct.c_int,ct.c_int,ct.c_int,ct.c_float]
        lib.bp_trial_group_release.restype = None
        lib.bp_trial_group_yields.argtypes = [ct.c_void_p]
        lib.bp_trial_group_yields.restype = ct.c_int
        lib.bp_trial_group_unload.restype = None
        for support in args.support:
            context = setup(support, True)
            doc, load, follow, path, width, span, rect, charge, scale = context
            doc["wet_rework"]["pressure_solver"] = "fast"
            doc["canvas"]["ground_map"]["tip_transfer"] = "local_relief"
            sampling=50//args.pitch_um
            if sampling>1:
                doc=regrid(dict(doc, actions=[path,*follow]),doc["canvas"]["pixels_per_unit"]*sampling)
                path,*follow=doc["actions"]
                context=(doc,load,follow,path,width*sampling,[v*sampling for v in span],
                         tuple(v*sampling for v in rect),charge,scale)
            images = []
            for wipe in ("Wipe left", "Loaded"):
                variants = VARIANTS[:-1]
                if args.fit or args.frozen:
                    variants = (VARIANTS[0], VARIANTS[1], VARIANTS[-2])
                if args.normal:
                    variants = (VARIANTS[0], *VARIANTS[-2:])
                if args.all_groups is not None:
                    variants = (VARIANTS[0], ("all groups, reaction held", args.all_groups, .62, .16, 0, 1, 1))
                for variant in variants:
                    if variant == VARIANTS[0]:
                        target = run(lib,support,variant,wipe,context,"straight",quick=True,sampling=sampling)
                    gain=1.
                    if args.fit and variant != VARIANTS[0]:
                        trial=[]
                        for g in np.linspace(.80,1.55,11):
                            measured=run(lib,support,variant,wipe,context,"straight",gain=g,quick=True,sampling=sampling)
                            trial.append((abs(measured/target-1.),g))
                        _,gain=min(trial)
                    if args.frozen:
                        prior=next(z for z in frozen if (z["support"],z["wipe"],z["arm"])==(support,wipe,variant[0]))
                        gain=prior["knobs"][-1]
                    row, rgb = run(lib, support, variant, wipe, context, "straight",gain=gain,sampling=sampling)
                    all_rows.append(row)
                    images.append((row, rgb))
                    first = row["first"]; late = first["regions"]["late"]
                    quality = late["translated_center"]["common_thresholds"]["5"]
                    print(support, wipe, variant[0], "deposit", first["deposit"], "median", quality["runs"]["median"],
                          "coverage",quality["coverage"],"supported",first["down_quantiles"][0],
                          "yields",first["yield_count"],flush=True)
            plate = Image.new("RGB", (images[0][1].shape[1], 88*len(images)), "#f8f5f0")
            label = ImageDraw.Draw(plate)
            for i,(row,rgb) in enumerate(images):
                y=88*i
                label.text((5,y+2), f"{row['wipe']} / {row['arm']}", fill="#24201c")
                plate.paste(Image.fromarray(rgb[18*sampling:84*sampling]), (0,y+17))
            plate.save(args.output / f"{support}.png")
    (args.output/"comparison.json").write_text(json.dumps(dict(native=NATIVE_ID, fine=args.fine, pitch_um=args.pitch_um,
                                                                film_damping=args.film_damping,
                                                                rows=all_rows), indent=2)+"\n")


if __name__=="__main__":
    main()
