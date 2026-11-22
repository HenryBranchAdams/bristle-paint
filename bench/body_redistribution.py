"""Withhold and redistribute direct paint during matched Counterweight pulls."""
import argparse
import ctypes as ct
import json
import os
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

import counterweight_tooth as painting
from group_release_replay import profile
from terminal_lift import BRUSH, deposit_grid, donor_balance, follow_action, native_grid, routes, trace

SCHEDULES = (
    ((.81, .25, 0), (1.23, .39, 2), (1.73, .29, 1), (2.18, .34, 3),
     (2.56, .25, 0), (3.08, .49, 2), (3.63, .32, 1), (3.91, .18, 3)),
    ((.83, .24, 1), (1.24, .36, 3), (1.66, .22, 0), (2.13, .41, 1),
     (2.59, .28, 2), (3.02, .33, 3), (3.51, .37, 0), (3.93, .21, 2)),
)
BODY = (85, 1040)  # Constant-pressure interval in the diagnostic pulls.
GATE = f"current_pose_ms > {BODY[0]} && current_pose_ms <= {BODY[1]}"

TABLES = ",\n".join("    {" + ", ".join("{%ff,%ff,%d}" % entry for entry in schedule) + "}" for schedule in SCHEDULES)
HOOKS = [
    ("    double current_pose_ms=0;", "    double current_pose_ms=0;\n    int trial_track_schedule=-1;\n    float trial_track_gain=1;\n    bool trial_match_quota=false;"),
    ("        float tip_budget = a.tip.amount, tip_share = 1.f, swept_tip = 0;", """        float trial_direct=1.f;
        if (trial_track_schedule >= 0 && """ + GATE + """) {
            struct Pause {float center, span; int group;};
            static constexpr Pause paths[2][8] = {
""" + TABLES + """
            };
            float advance = distance/width;
            const int group = std::min(3, int(2.f*(a.u+1.f)));
            for (const auto &p : paths[trial_track_schedule]) {
                const float phase = 2.f*std::abs(advance-p.center)/p.span;
                if (phase>1.f) continue;
                float off = .93f*ease((1.f-phase)/.42f);
                trial_direct = group==p.group ? 1.f-off : 1.f+off/3.f;
                break;
            }
            trial_direct *= trial_track_gain;
            wanted *= trial_direct;
        }
        float tip_budget = a.tip.amount, tip_share = 1.f, swept_tip = 0;"""),
    ("            tip_share = std::min(1.f, tip_budget / wanted);",
     "            if (trial_match_quota) tip_budget=std::min(a.tip.amount,tip_budget*trial_direct);\n"
     "            tip_share = std::min(1.f, tip_budget / wanted);"),
]
ABI = """
extern "C" void bp_test_body_break(Engine *e, int schedule, float gain, bool match_quota) {
    e->trial_track_schedule=schedule;
    e->trial_track_gain=gain;
    e->trial_match_quota=match_quota;
}
"""


def fork_json(path, callback):
    pid = os.fork()
    if pid == 0:
        try:
            path.write_text(json.dumps(callback(), indent=2) + "\n")
        except BaseException:
            import traceback
            traceback.print_exc()
            os._exit(1)
        os._exit(0)
    _, status = os.waitpid(pid, 0)
    if status:
        raise RuntimeError(f"Failed fork: {path.name}")
    return json.loads(path.read_text())


def metrics(mask, physical_pitch):
    edges = np.diff(np.pad(mask.astype(int), ((0, 0), (1, 1))), axis=1)
    starts = np.argwhere(edges == 1)
    stops = np.argwhere(edges == -1)
    assert np.array_equal(starts[:, 0], stops[:, 0])
    runs = (stops[:, 1] - starts[:, 1]) * physical_pitch
    kept = runs >= .2
    internal = kept & (starts[:, 1] > 0) & (stops[:, 1] + 4 < mask.shape[1])
    surviving_nearby = 0
    for (row, stop) in stops[internal]:
        nearby = mask[max(0, row - 4):min(mask.shape[0], row + 5)]
        before = nearby[:, stop - 3:stop].sum(axis=1)
        after = nearby[:, stop:stop + 4].sum(axis=1)
        surviving_nearby += int(((before >= 2) & (after >= 3)).any())
    return dict(
        area=float(mask.sum() * physical_pitch**2),
        median_run_mm=float(np.median(runs[kept])) if kept.any() else None,
        p90_mm=float(np.quantile(runs[kept], .9)) if kept.any() else None,
        long_runs=int((runs >= 2.).sum()), internal_breaks=surviving_nearby,
    )


def track_window(brush, action, crop):
    width = brush.config["brushes"][BRUSH]
    points = np.asarray(action["points"])
    columns = np.arange(crop[0], crop[0] + crop[2])
    lo = points[0, 1] + .76 * width
    hi = points[-2, 1] - .23 * width
    idx = np.flatnonzero((columns >= lo) & (columns < hi))
    centers = np.interp(columns[idx], points[:, 1], points[:, 2]) - crop[1]
    lateral = np.arange(-int(width * .45), int(width * .45) + 1)
    rows = np.rint(centers[None, :] + lateral[:, None]).astype(int)
    return rows.clip(0, crop[3] - 1), idx


def assess(brush, action, crop, before_rgb, before_tag, tape):
    support = brush.config["canvas"]["ground_map"]
    unit_um = support["paint_unit_um"]
    pitch_mm = support["mm_per_unit"] / brush.pixels_per_unit
    fresh = (native_grid(brush, "tracer", crop) - before_tag) * unit_um
    after = painting.image_at(brush, crop).copy()
    direct = deposit_grid(tape, crop, brush.pixels_per_unit, unit_um, [1])
    yy, xx = track_window(brush, action, crop)
    blue = after[:, :, 2].astype(float) - after[:, :, 0]
    old_blue = before_rgb[:, :, 2].astype(float) - before_rgb[:, :, 0]
    # Require both a blue final pixel and a sufficient blueward color change.
    appearance = blue[yy, xx]
    gain = (blue - old_blue)[yy, xx]
    return dict(
        visible_blue={str(level): metrics((appearance >= level) & (gain >= 16), pitch_mm)
                      for level in (16, 28, 40, 52, 68)},
        tagged_um={str(level): metrics(fresh[yy, xx] >= level, pitch_mm)
                   for level in (1, 3, 5, 8, 10)},
        direct_tag_um={str(level): metrics(direct[yy, xx] >= level, pitch_mm)
                       for level in (1, 3, 5, 8)},
        body_columns_px=[int(xx.min() + crop[0]), int(xx.max() + crop[0])],
        tag_height_quantiles=np.quantile(fresh[yy, xx], [.5, .9, .95, .99]).tolist(),
    ), after


def first(brush, lib, action, mode, gain, match_quota):
    lib.bp_test_body_break(brush.handle, mode, gain, match_quota)
    tape = trace(brush, action, None)
    lib.bp_test_body_break(brush.handle, -1, 1., False)
    return tape, tape[(tape["ms"] > BODY[0]) & (tape["ms"] <= BODY[1])]


def transfer(tape):
    traced = routes(tape)
    deposited, tagged = (sum(traced[key].values()) - traced[key]["pickup"] for key in ("volume", "donor"))
    return dict(gross=deposited, tag=tagged, routes=traced)


def painting_state(brush):
    stats = brush.stats()
    balance = stats["balance_error"]
    tagged = donor_balance(brush)
    assert abs(balance) < .01 and abs(tagged) < .01
    return dict(balance=balance, tag_balance=tagged,
                pressure=stats["last_stroke"]["displaced_volume"],
                stores=brush.brush_inventory(BRUSH)["stores"])


def replay(brush, lib, action, crop, mode, gain, match_quota, image_path):
    original = painting.image_at(brush, crop).copy()
    initial = native_grid(brush, "tracer", crop).copy()
    tape, window = first(brush, lib, action, mode, gain, match_quota)
    applied = painting_state(brush)
    measured, after = assess(brush, action, crop, original, initial, tape)
    Image.fromarray(after).save(image_path)
    receivers = []
    for y in (392, 506):
        local = (30, y - 44, 245, 89)
        assert float(native_grid(brush, "tracer", local).max()) < 1e-7
        result = transfer(trace(brush, follow_action(y), None))
        receivers.append(dict(**result, **painting_state(brush)))
    return dict(mode=mode, gain=gain, matches_quota=match_quota, whole=transfer(tape),
                body=transfer(window), measurement=measured, receivers=receivers, **applied)


def fit(brush, lib, action, schedule, match_quota, desired, receipt):
    lo, hi = .65, 2. if match_quota else 1.8
    trials = []
    for _ in range(9):
        gain = (lo + hi) * .5
        def dose():
            _, window = first(brush, lib, action, schedule, gain, match_quota)
            return {"dose": routes(window)["volume"]["tip"]}
        actual = fork_json(receipt, dose)["dose"]
        trials.append((abs(actual - desired), gain))
        if abs(actual / desired - 1) < .002:
            break
        if actual > desired:
            hi = gain
        else:
            lo = gain
    return min(trials)[1]


def comparison(brush, lib, action, crop, label, output):
    fit_receipt = output / "fitting.json"
    name = label + "-stock"
    ref = fork_json(output / (name + ".json"), lambda: replay(
        brush, lib, action, crop, -1, 1., False, output / (name + ".png")))
    desired = ref["body"]["routes"]["volume"]["tip"]
    results = {}
    for match_quota in (True, False):
        key = "dose_matched" if match_quota else "request_only"
        arms = {}
        for schedule in (0, 1):
            gain = fit(brush, lib, action, schedule, match_quota, desired, fit_receipt)
            tag = f"{label}-{key}-{schedule + 1}"
            arms[str(schedule)] = row = fork_json(output / (tag + ".json"), lambda: replay(
                brush, lib, action, crop, schedule, gain, match_quota, output / (tag + ".png")))
            actual = row["body"]["routes"]["volume"]["tip"]
            if match_quota:
                assert abs(actual / desired - 1) < .003, (label, schedule, desired, actual)
            print(tag, f"{desired:.4f} -> {actual:.4f}", flush=True)
        results[key] = arms
    fit_receipt.unlink()
    return dict(current=ref, starting_brush=brush.brush_inventory(BRUSH)["stores"],
                background_rgb_sha256=painting.sha(painting.image_at(brush, crop)), **results)


def case(doc, lib, actions, roi, overpainted, output):
    with painting.engine.Engine(doc) as brush:
        if overpainted:
            for i, act in enumerate(actions[:painting.PASSAGE[0]], 1):
                brush.apply(act)
                if i % 100 == 0:
                    print("Prefix", i, flush=True)
        first_pull, second_pull, third_pull = painting.gradual_pulls(roi, BRUSH)
        brush.apply(dict(op="wipe", brush=BRUSH))
        brush.apply(dict(op="load", brush=BRUSH, color="#315d97", amount=.76, tracer=1.))
        brush.apply(dict(op="wipe", brush=BRUSH, range=[0., .58], feather=.08))
        brush.apply(dict(op="wipe", brush=BRUSH, fraction=.28))
        for gesture in (first_pull, second_pull):
            brush.apply(gesture)
        x, y, width, _ = roi
        crop = (x + 55, y + 26, width - 65, 95)
        label = "overpaint" if overpainted else "clean"
        result = comparison(brush, lib, third_pull, crop, label, output)
        return dict(native=painting.engine.NATIVE_ID, gesture_sha256=painting.GESTURE_SHA,
                    brush=BRUSH, support="prepared", charge=.76, crop=crop, stroke=third_pull,
                    schedules=SCHEDULES, **result)


def plate(output, labels):
    with Image.open(output / (labels[0] + "-stock.png")) as source:
        width, height = source.size
    height -= 9  # The prior parallel pull is visible along the lower edge of the crop.
    band = height + 21
    board = Image.new("RGB", ((width + 4) * 3, band * len(labels)), "#f9f6ee")
    draw = ImageDraw.Draw(board)
    for index, label in enumerate(labels):
        for j, (arm, title) in enumerate((("stock", "Current"),
                                        ("dose_matched-1", "Matched interruptions A"),
                                        ("dose_matched-2", "Matched interruptions B"))):
            x, y = j * (width + 4), index * band
            draw.text((x + 4, y + 2), ("Overpaint" if label == "overpaint" else "Clean ground") + " · " + title,
                      fill="#29241f")
            with Image.open(output / (label + "-" + arm + ".png")) as source:
                board.paste(source.crop((0, 0, width, height)), (x, y + 18))
    board.save(output / "comparison.png")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, help="Original Counterweight stroke-record ZIP")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--clean-only", action="store_true")
    args = parser.parse_args()
    output = args.output
    output.mkdir(parents=True, exist_ok=True)
    doc, actions, _, roi = painting.document(args.archive, painting.CROP)
    profile(doc)
    with painting.kernel(ABI, HOOKS) as lib:
        lib.bp_test_body_break.argtypes = (ct.c_void_p, ct.c_int, ct.c_float, ct.c_bool)
        lib.bp_test_body_break.restype = None
        clean = case(doc, lib, actions, roi, False, output)
        (output / "clean.json").write_text(json.dumps(clean, indent=2) + "\n")
        if not args.clean_only:
            overpaint = case(doc, lib, actions, roi, True, output)
            (output / "overpaint.json").write_text(json.dumps(overpaint, indent=2) + "\n")
    plate(output, ("clean",) if args.clean_only else ("clean", "overpaint"))


if __name__ == "__main__":
    main()
