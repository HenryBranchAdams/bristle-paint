"""Test transient shear of neighboring wet bristle tips during a turn.

Strengths above one amplify the geometric correction as a sensitivity test.
The wet-film model's thresholds and relaxation are empirical.
"""
import argparse
import ctypes as ct
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from coat_pulses import FINE
from contact_delivery import gesture, start
from engine import HAIR_FIELDS
from flick_loading import stocks
from neck_trial import fixture, view
from relief_displacement import kernel
from support_handoff import check_ledger
from track_reference import interruption
from track_takeover import travel
from wet_tile import Engine, NATIVE_ID
from wipe_delivery import frame


MECHANICS = r"""
    void shear_bridges(Brush &b, const Pose &p,float cs,float sn,float splay,float dt) {
        for (Hair &h : b.hairs) h.trial_shift_x=h.trial_shift_y=0;
        for (size_t i=1; i<b.hairs.size(); ++i) {
            Hair &a=b.hairs[i-1], &c=b.hairs[i];
            const float across=.5f*b.width*splay*(c.u-a.u);
            const float front=.041f*b.width*(c.v-a.v);
            const float dx=cs*across-sn*front, dy=sn*across+cs*front;
            const float wet=std::sqrt(a.film*c.film);
            const float radius=std::min(a.radius,c.radius);
            const float limit=trial_limit*radius*(.4f+.6f*wet);
            const float step=c.trial_ready && dt>0
                ? std::hypot(dx-c.trial_previous_x,dy-c.trial_previous_y)*trial_tau/dt : 0.f;
            c.trial_previous_x=dx;
            c.trial_previous_y=dy;
            c.trial_ready=true;
            const bool eligible=p.pressure>0 && a.down && c.down && a.supported() && c.supported() && wet>.16f;
            if (!eligible) {
                c.trial_attached=false;
                continue;
            }
            if (c.trial_attached && std::hypot(dx-c.trial_anchor_x,dy-c.trial_anchor_y)>limit) {
                c.trial_attached=false;
                ++trial_breaks;
                continue;
            }
            if (!c.trial_attached) {
                const bool near=std::hypot(c.x-a.x,c.y-a.y)<1.1f*(a.radius+c.radius);
                if (!near || step>.55f*limit) continue;
                c.trial_attached=true;
                c.trial_anchor_x=dx;
                c.trial_anchor_y=dy;
                ++trial_attachments;
            }
            // Stress relaxes in elapsed time. Pull equally in opposite
            // directions along the pair's relative tangential strain.
            const float relax=-std::expm1(-dt/trial_tau);
            const float sx=trial_strength*.5f*(dx-c.trial_anchor_x);
            const float sy=trial_strength*.5f*(dy-c.trial_anchor_y);
            c.trial_anchor_x=blend(c.trial_anchor_x,dx,relax);
            c.trial_anchor_y=blend(c.trial_anchor_y,dy,relax);
            a.trial_shift_x+=sx;
            a.trial_shift_y+=sy;
            c.trial_shift_x-=sx;
            c.trial_shift_y-=sy;
        }
    }
"""

HOOKS = [
    ("    bool bridged_left = false;", """    bool bridged_left = false;
    bool trial_attached=false, trial_ready=false;
    float trial_previous_x=0,trial_previous_y=0,trial_anchor_x=0,trial_anchor_y=0;
    float trial_shift_x=0,trial_shift_y=0;"""),
    ("struct Engine {", """struct Engine {
    float trial_strength=0,trial_limit=.22f,trial_tau=.055f;
    int trial_breaks=0,trial_attachments=0;"""),
    ("    void wet_bundles(Brush &b,", MECHANICS + "\n    void wet_bundles(Brush &b,"),
    ("        wet_bundles(b, p, cs, sn, splay, delta, side_drive, unloading, airborne ? dt : -1.f, dt);",
     """        wet_bundles(b, p, cs, sn, splay, delta, side_drive, unloading, airborne ? dt : -1.f, dt);
        if (trial_strength>0) shear_bridges(b,p,cs,sn,splay,dt);"""),
    ("            if (peel > 0) {\n                float fan", """            if (trial_strength>0) {
                target_x+=a.trial_shift_x;
                target_y+=a.trial_shift_y;
            }
            if (peel > 0) {
                float fan"""),
    ("        previous_solids.clear();\n        for (Hair &a : b.hairs) {\n            a.down = false;",
     """        previous_solids.clear();
        for (Hair &a : b.hairs) {
            a.trial_attached=a.trial_ready=false;
            a.down = false;"""),
]
ABI = r"""
extern "C" void bp_trial_shear(Engine *e, float strength,float limit,float relaxation) {
    e->trial_strength=strength; e->trial_limit=limit; e->trial_tau=relaxation;
    e->trial_breaks=e->trial_attachments=0;
}
extern "C" void bp_trial_shear_states(Engine *e,int brush,double *out) {
    for (const auto &h:e->brushes[brush].hairs) {
        *out++=h.trial_attached;
        *out++=h.trial_shift_x*e->pixels_per_unit;
        *out++=h.trial_shift_y*e->pixels_per_unit;
    }
}
extern "C" void bp_trial_shear_counts(Engine *e,double *out) {
    *out++=e->trial_breaks; *out++=e->trial_attachments;
}
"""

PTR = np.ctypeslib.ndpointer(dtype=np.float64, flags="C_CONTIGUOUS")
CONTACT = HAIR_FIELDS.index("contact")
RADIUS = HAIR_FIELDS.index("radius_px")
TIP = slice(HAIR_FIELDS.index("x_px"), HAIR_FIELDS.index("y_px") + 1)
ATTACHED = len(HAIR_FIELDS)


def bind(lib):
    lib.bp_trial_shear.argtypes = [ct.c_void_p, ct.c_float, ct.c_float, ct.c_float]
    lib.bp_trial_shear_states.argtypes = [ct.c_void_p, ct.c_int, PTR]
    lib.bp_trial_shear_counts.argtypes = [ct.c_void_p, PTR]
    lib.bp_trial_shear.restype = lib.bp_trial_shear_states.restype = lib.bp_trial_shear_counts.restype = None


def capture(brush, lib, action):
    count = len(brush.tip_profile("flat"))
    rows = []
    times = []

    def observe(ms):
        state = frame(brush)
        side = np.empty((count, 3), dtype=np.float64)
        lib.bp_trial_shear_states(brush.handle, brush.brushes["flat"], side)
        np.testing.assert_allclose(side[:, 1:].sum(axis=0), (0., 0.), rtol=0, atol=2e-6)
        rows.append(np.column_stack((state, side[:, 0])))
        times.append(ms)

    brush.apply(action, observer=observe, interval_ms=4)
    return np.asarray(times), np.asarray(rows)


def geometric_change(stock, candidate, action):
    np.testing.assert_array_equal(stock[0], candidate[0])
    time = stock[0]
    points = np.asarray(action["points"])
    x = np.interp(time, points[:, 0], points[:, 1])
    pressure = np.interp(time, points[:, 0], points[:, 3])
    start_x, end_x = points[0, 1], points[-1, 1]
    progress = (x - start_x) / (end_x - start_x)
    body = (progress > .12) & (progress < .88)
    peak = np.max(points[:, 3])
    lift = (progress > .88) & (pressure > .10 * peak) & (pressure < .98 * peak)
    a, b = stock[1], candidate[1]
    a_support = np.isin(a[:, :, CONTACT], (1., 3.))
    b_support = np.isin(b[:, :, CONTACT], (1., 3.))
    live = a_support & b_support
    in_pairs = live[:, :-1] & live[:, 1:]
    delta_tip = np.linalg.norm(b[:, :, TIP] - a[:, :, TIP], axis=2) / a[:, :, RADIUS]
    gap_a = np.linalg.norm(np.diff(a[:, :, TIP], axis=1), axis=2)
    gap_b = np.linalg.norm(np.diff(b[:, :, TIP], axis=1), axis=2)
    delta_gap = (gap_b - gap_a) / (a[:, :-1, RADIUS] + a[:, 1:, RADIUS])
    chain = b[:, 1:, ATTACHED].astype(bool)
    diff_states = a_support != b_support
    out = {}
    for label, zone in (("body", body), ("lift", lift)):
        tip = delta_tip[zone[:, None] & live]
        paired = zone[:, None] & in_pairs
        gap = delta_gap[paired]
        out[label] = dict(
            observations=int(zone.sum()), paired_positions=len(gap),
            candidate_pair_attached_fraction=float(chain[paired].mean()) if len(gap) else None,
            tip_delta_radii=np.percentile(tip, [50, 95, 100]).tolist() if len(tip) else None,
            pair_gap_abs_delta_radii=np.percentile(abs(gap), [50, 95, 100]).tolist() if len(gap) else None,
            pair_gap_increased_over_tenth=float((gap > .1).mean()) if len(gap) else None,
            pair_gap_decreased_over_tenth=float((gap < -.1).mean()) if len(gap) else None,
            contact_disagreed_fraction=float(diff_states[zone].mean()) if zone.any() else None,
        )
    return out


def render_change(stock, trial):
    delta = abs(stock.astype(np.int16) - trial.astype(np.int16)).max(axis=2)
    return dict(pixels=int(delta.size), changed_by_more_than_five=int((delta > 5).sum()),
                mean_max_channel_delta=float(delta.mean()), max_channel_delta=int(delta.max()))


def run(args):
    args.output.mkdir(parents=True, exist_ok=True)
    report = {}
    trial_name = "Wet pair shear" if args.strength <= 1 else f"{args.strength:g}x position sensitivity"
    with kernel(ABI, [*HOOKS, *(FINE if args.fine else [])]) as lib:
        bind(lib)
        doc, load, target = fixture(args.support, args.grid)
        width = doc["brushes"]["flat"]
        for case in args.case:
            first, *prints = doc["actions"][1:4]
            first = travel(first, args.pressure, args.gesture, 1)
            actions = [first, *[gesture(p, args.pressure) for p in prints]]
            arms = {}
            scale = None
            initial_stock = None
            for name, strength in (("Stock", 0.), (trial_name, args.strength)):
                with Engine(doc) as brush:
                    start(brush, load, case, target)
                    if initial_stock is None:
                        initial_stock = stocks(brush)
                    else:
                        np.testing.assert_array_equal(stocks(brush), initial_stock)
                    ledgers = []
                    images = []
                    geometries = []
                    for action in actions:
                        lib.bp_trial_shear(brush.handle, strength, args.limit, args.relaxation)
                        state = capture(brush, lib, action)
                        geometries.append(state)
                        rgb, body = view(brush, action, width)
                        images.append(rgb)
                        if scale is None:
                            scale = float(np.quantile(body, .95))
                        contrast = (body / scale).T
                        counts = np.empty(2, dtype=np.float64)
                        lib.bp_trial_shear_counts(brush.handle, counts)
                        stats = brush.stats()["last_stroke"]
                        _, ledger = check_ledger(brush)
                        endpoint = round(action["points"][-1][1])
                        center = round(action["points"][0][2])
                        margin = round(.7 * width)
                        start_x = endpoint - round(.25 * width)
                        ending = (start_x, center - margin, round(.75 * width), 2 * margin)
                        tail = np.asarray(brush.surface("tracer", ending), dtype=float)
                        row = dict(deposit=stats["deposited"], displaced=stats["displaced_volume"],
                                   tail_donor=float(tail.sum() / brush.pixels_per_unit**2),
                                   picked_up=stats["picked_up"], balance_error=ledger,
                                   rupture_count=int(counts[0]), form_count=int(counts[1]),
                                   breaks={str(cut): interruption(contrast, np.isfinite(contrast), width, cut)
                                           for cut in (.40, .65)})
                        ledgers.append(row)
                arms[name] = (ledgers, images, geometries)
            stock, trial = arms.values()
            report[case] = dict(stock=stock[0], trial=trial[0],
                                path_change=[geometric_change(a, b, action)
                                             for a, b, action in zip(stock[2], trial[2], actions)],
                                render_change=[render_change(a, b) for a, b in zip(stock[1], trial[1])])
            plate(args.output, case, arms)
            print(case, [(name, [(round(x["deposit"], 3), x["rupture_count"]) for x in result[0]])
                         for name, result in arms.items()], flush=True)
    params = dict(strength=args.strength, amplified_sensitivity=args.strength > 1,
                  shear_radius_fraction=args.limit, relaxation_seconds=args.relaxation,
                  support=args.support, gesture=args.gesture, pressure=args.pressure, fine=args.fine, grid=args.grid)
    result = dict(kernel=NATIVE_ID, parameters=params, cases=report)
    (args.output / "comparison.json").write_text(json.dumps(result, indent=2) + "\n")


def plate(output, case, arms):
    images = next(iter(arms.values()))[1]
    height, width, _ = images[0].shape
    labels = 18
    sheet = Image.new("RGB", (width * len(arms), 3 * height + labels), "#f8f3e7")
    draw = ImageDraw.Draw(sheet)
    for i, (name, (_, images, _)) in enumerate(arms.items()):
        draw.text((i * width + 5, 3), name, fill="black")
        for j, rgb in enumerate(images):
            sheet.paste(Image.fromarray(rgb), (i * width, j * height + labels))
    sheet.save(output / (case.lower().replace(" ", "-") + ".png"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--strength", type=float, default=1.)
    parser.add_argument("--limit", type=float, default=.22)
    parser.add_argument("--relaxation", type=float, default=.055)
    parser.add_argument("--support", choices=("prepared", "smooth"), default="prepared")
    parser.add_argument("--gesture", choices=("alternating angle", "straight"), default="alternating angle")
    parser.add_argument("--pressure", type=float, default=.58)
    parser.add_argument("--case", nargs="+", choices=("Loaded", "Wipe left"), default=("Loaded", "Wipe left"))
    parser.add_argument("--fine", action="store_true")
    parser.add_argument("--grid", action="store_true")
    run(parser.parse_args())
