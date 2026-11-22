"""Experimental moving-film supply and footprint using the touching tip and exterior coat."""
import argparse
import ctypes as ct
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import counterweight_tooth as painting
from group_release_replay import profile
from terminal_lift import BRUSH, TERMINAL_START_MS, draw_plate, run_arms


# The terminal benchmark reserves the low three bits for individual bridge routes.
SUPPLY_MODES = (("stock", 0), ("connected-flow", 1), ("narrow-foot", 2),
                ("connected-narrow", 3), ("no-belly-bypass", 7))
ROOM_MODES = (("stock", 0), ("connected-flow", 1), ("narrow-foot", 2),
              ("fresh-film-room", 8), ("mobile-film-room", 16), ("narrow-with-room", 10))
ABI = f"""
extern "C" void bp_trial_connected_sheet(Engine *e, int mode, double from_ms) {{
    e->trial_sheet_mode = mode;
    e->trial_sheet_start = from_ms;
}}
extern "C" void trial_bridges(Engine *e, int mode) {{
    bp_trial_connected_sheet(e, mode >> 3, {TERMINAL_START_MS:g});
}}
"""
HOOKS = [
    ("    double current_pose_ms=0;",
     "    double current_pose_ms=0;\n    int trial_sheet_mode=0;\n    double trial_sheet_start=0;"),
    ("        float sheet_norm = 3.f / (pi * sheet_x * sheet_y);", """
        int sheet_trial = current_pose_ms > trial_sheet_start ? trial_sheet_mode : 0;
        float film_supply = 1;
        float film_head_depth = .075f;
        if (sheet_trial && peel > 0) {
            float coating_length = 2.f * a.radius + .38f * width * contact;
            float outer_depth = a.skin.amount / (2.f * pi * a.radius * coating_length);
            float tip_depth = a.tip.amount / (pi * tip_along * tip_across);
            // The wet outer coat has an exposed surface. Tip paint can
            // join a moving film only while it overlaps the receiving bed.
            float connected_depth = outer_depth + contact * contact * tip_depth;
            film_head_depth += connected_depth;
            film_supply = connected_depth / film_head_depth;
            if (sheet_trial & 2) {
                sheet_x = blend(tip_along, sheet_x, film_supply);
                sheet_y = blend(tip_across, sheet_y, film_supply);
            }
        }
        float sheet_norm = 3.f / (pi * sheet_x * sheet_y);"""),
    ("        // An external coat is already outside", """
        if (sheet_trial & 1)
            sheet_flux *= film_supply;
        // An external coat is already outside"""),
    ("                    sheet *= .70f + .32f * exposed_tooth;", """
                    sheet *= .70f + .32f * exposed_tooth;
                    if (sheet_trial & 8)
                        sheet *= film_head_depth / (film_head_depth + c.pass_film);
                    if (sheet_trial & 16)
                        sheet *= film_head_depth / (film_head_depth + mobile_depth(c, t));"""),
    ("                    qb = contact_feed.active() ? 0.f", """
                    if (sheet_trial & 4)
                        film_tip = std::min(tip_left - qt, sheet - surface);
                    qb = contact_feed.active() || (sheet_trial & 4) ? 0.f"""),
]


def configure(lib):
    lib.trial_bridges.argtypes = (ct.c_void_p, ct.c_int)
    lib.trial_bridges.restype = None
    lib.bp_trial_connected_sheet.argtypes = (ct.c_void_p, ct.c_int, ct.c_double)
    lib.bp_trial_connected_sheet.restype = None


def select(lib, brush, enabled, mode=8):
    lib.bp_trial_connected_sheet(brush.handle, mode if enabled else 0, 0)


def sweep(archive, output, modes):
    doc, actions, _, roi = painting.document(archive, painting.CROP)
    profile(doc)
    with TemporaryDirectory() as temp, painting.kernel(ABI, HOOKS) as lib, painting.engine.Engine(doc) as paint:
        scratch = Path(temp)
        configure(lib)
        for i, action in enumerate(actions[:painting.PASSAGE[0]], 1):
            paint.apply(action)
            if i % 100 == 0:
                print(f"Replayed shared action {i}", flush=True)
        paint.apply(dict(op="wipe", brush=BRUSH))
        paint.apply(dict(op="load", brush=BRUSH, color="#315d97", amount=.76, tracer=1.))
        first, second, third = painting.gradual_pulls(roi, BRUSH)
        x, y, w, _ = roi
        crop = (x + 18, y + 31, w - 18, 91)
        arms = tuple((name, False, mode << 3) for name, mode in modes)
        loaded = run_arms(paint, lib, scratch, arms, third, crop, "loaded")
        paint.apply(dict(op="wipe", brush=BRUSH, range=[0., .58], feather=.08))
        paint.apply(dict(op="wipe", brush=BRUSH, fraction=.28))
        paint.apply(first)
        paint.apply(second)
        depleted = run_arms(paint, lib, scratch, arms, third, crop, "depleted")
        groups = dict(depleted=depleted, loaded=loaded)
        for rows in groups.values():
            for row in rows.values():
                row.pop("skin_supply")
        result = dict(native=painting.engine.NATIVE_ID, crop=crop, gesture=third,
                      terminal_start_ms=TERMINAL_START_MS, settings=dict(modes), results=groups)
        (output / "comparison.json").write_text(json.dumps(result, indent=2) + "\n")
        draw_plate(output / "comparison.png", scratch, groups, ("rgb", "bridges", "final"), crop)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, help="Original Counterweight stroke-record ZIP")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--room", action="store_true", help="Compare acceptance where paint has already collected")
    args = parser.parse_args()
    args.output.mkdir(exist_ok=True, parents=True)
    sweep(args.archive, args.output, ROOM_MODES if args.room else SUPPLY_MODES)


if __name__ == "__main__":
    main()
