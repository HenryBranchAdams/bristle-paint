"""Compare refill with and without a wet coat, and audit tip traversal order."""
import argparse
from contextlib import contextmanager
import ctypes as ct
from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import traceback

import numpy as np

import contact_audit as audit
from contact_delivery import start
from engine import Engine, NATIVE_ID
from flick_loading import stocks
from group_release_replay import profile
from material_grid import regrid
from normal_relaxation import measure
from relief_displacement import kernel
from rework_trials import ROOT, save
from second_pull import study
from shoreline_contact import CASES, FIXTURES, digest, read_study, receiver_actions
from tip_affinity import sheet
from track_takeover import travel


ARMS = (
    ("Oil-fast", 1., 0., False),
    ("Unconditional refill", 2., 0., False),
    ("Refill below .12 coat", 2., .12, False),
    ("Refill below .24 coat", 2., .24, False),
)
TRAVERSAL = (ARMS[0], ("Reverse tip order", 1., 0., True))
SAMPLES = ((4, 1.), (4, .5), (8, 1.))
ADVANCE = "                b.feed.exchange_at_partial_fill(fraction, a.belly, a.tip, a.belly_capacity, a.tip_capacity);"
OBSERVE = "            b.feed.exchange_at_partial_fill(relaxation, belly, tip, a.belly_capacity, a.tip_capacity);"
HOOKS = [
    ("    bool audit_active=false;", """    bool audit_active=false;
    double trial_coat_limit=0.;
    bool trial_reverse_tips=false;
    void trial_refill(const Brush &brush, const Hair &a, double fraction,
                      Paint &belly, Paint &tip) const {
        BrushFeed feed=brush.feed;
        if (trial_coat_limit>0.) {
            // Use total exterior stock. The skin and pocket can exchange
            // paint while the brush rests, without changing this target.
            float coat=float((double(a.skin.amount)+a.pocket.amount)/(trial_coat_limit*a.skin_capacity));
            feed.tip_affinity=1.+(feed.tip_affinity-1.)*(1.-ease(coat));
        }
        if (feed.tip_affinity==1.)
            BrushFeed::exchange(belly,tip,a.belly_capacity,a.tip_capacity,fraction);
        else
            feed.exchange_at_partial_fill(fraction,belly,tip,a.belly_capacity,a.tip_capacity);
    }
"""),
    (ADVANCE, "                trial_refill(b, a, fraction, a.belly, a.tip);"),
    (OBSERVE, "            e->trial_refill(b, a, relaxation, belly, tip);"),
    ("        if (swept_pressure) {\n            advance_swept_pressure(sweeps,stamp,t,distance,b.width);",
     "        if (trial_reverse_tips) std::reverse(sweeps.begin(),sweeps.end());\n"
     "        if (swept_pressure) {\n            advance_swept_pressure(sweeps,stamp,t,distance,b.width);"),
]
ABI = """
extern "C" void bp_trial_refill_coat(Engine *e, double limit, int reverse) {
    e->trial_coat_limit=limit;
    e->trial_reverse_tips=reverse!=0;
}
"""


@contextmanager
def instrument():
    with kernel(audit.ABI + ABI, [*audit.HOOKS, *HOOKS]) as lib:
        audit.bind(lib)
        lib.bp_trial_refill_coat.argtypes = [ct.c_void_p, ct.c_double, ct.c_int]
        lib.bp_trial_refill_coat.restype = None
        yield lib


def setup(doc):
    profile(doc)
    doc["canvas"]["ground_map"]["surface_response"] = "local_relief"
    doc.pop("leveling", None)


def arm(brush, step, affinity, coat_limit, reverse):
    lib = brush.lib
    lib.bp_audit_contact_step(brush.handle, step)
    lib.bp_set_tip_affinity(brush.handle, brush.brushes["flat"], affinity)
    lib.bp_trial_refill_coat(brush.handle, coat_limit, reverse)


def summary(rows):
    return [tuple(round(r[k], 4) for k in ("laid", "picked", "donor", "remaining"))
            + (r["strong_resumptions"],) for r in rows]


def clean(output, arms, samples, *, configure=arm, read_stroke=measure, refine_wipes=("Wipe left",), prepare=setup):
    cases = (("Wipe left", .58, "alternating angle", .36),
             ("Even", .20, "straight", .20),
             ("Loaded", .58, "straight", .86))
    result = {}
    for support in ("prepared", "smooth"):
        base, tint = study(.86, support)
        prepare(base)
        for grid, step in samples:
            doc = regrid(base, grid)
            ratio = grid // 4
            modes = {}
            for wipe, pressure, path, charge in cases:
                name = f"{wipe}-{pressure:g}-{path}"
                if (grid, step) != SAMPLES[0] and wipe not in refine_wipes:
                    continue
                with Engine(doc) as brush:
                    brush.apply(dict(doc["actions"][0], amount=charge))
                    target = stocks(brush).sum()
                scales = [None] * 3
                modes[name] = readings = {}
                panels = []
                with TemporaryDirectory(dir=output) as scratch:
                    for label, *settings in arms:
                        rows, frames = [], []
                        with Engine(doc) as brush:
                            start(brush, doc["actions"][0], wipe, target)
                            configure(brush, step, *settings)
                            for i, motion in enumerate(doc["actions"][1:4]):
                                gesture = travel(motion, pressure, path, 1)
                                crop = (0, i * 100 * ratio, 300 * ratio, 100 * ratio)
                                window = (slice(40 * ratio, 61 * ratio), slice(76 * ratio, 208 * ratio), tint)
                                tape = Path(scratch) / "transfers.npz" if wipe == "Wipe left" else None
                                row, rgb = read_stroke(brush, gesture, crop, step, scales[i], tape, window)
                                if label == arms[0][0]:
                                    scales[i] = row["scale"]
                                rows.append(row)
                                frames.append(rgb)
                        readings[label] = rows
                        panels.append((label, frames))
                        print(support, grid, step, name, label, summary(rows), flush=True)
                if (grid, step) == SAMPLES[0]:
                    sheet(output / f"{support}-{name}.png", panels)
            result[f"{support}/{grid}/{step:g}"] = modes
            save(output / "clean.json", dict(kernel=NATIVE_ID, arms=arms, results=result))


def compare(doc, prefix, crop, step, plate, arms, *, configure=arm, read_stroke=measure, compare_pixels=False):
    actions = doc["actions"]
    comparison = actions[prefix:]
    if not comparison or any(action["op"] != "stroke" for action in comparison):
        raise ValueError("Expected a sequence of comparison strokes from one brush state")
    scales = [None] * len(comparison)
    rows, panels = {}, []
    with TemporaryDirectory(dir=plate.parent) as scratch, Engine(doc) as brush:
        for action in actions[:prefix]:
            brush.apply(action)
        parent = digest(brush, "flat")
        for i, (label, *settings) in enumerate(arms):
            out = Path(scratch) / f"arm-{i}"
            pid = os.fork()
            if pid == 0:
                try:
                    assert digest(brush, "flat") == parent
                    configure(brush, step, *settings)
                    readings, frames = [], []
                    for j, action in enumerate(comparison):
                        reading, rgb = read_stroke(brush, action, crop, step, scales[j], None)
                        readings.append(reading)
                        frames.append(rgb)
                    save(out.with_suffix(".json"), readings)
                    np.save(out.with_suffix(".npy"), frames)
                except BaseException:
                    traceback.print_exc()
                    os._exit(1)
                os._exit(0)
            _, status = os.waitpid(pid, 0)
            if status:
                raise RuntimeError(f"{label} replay failed ({os.waitstatus_to_exitcode(status)})")
            readings = json.loads(out.with_suffix(".json").read_bytes())
            frames = np.load(out.with_suffix(".npy"), allow_pickle=False)
            if i == 0:
                scales = [row["scale"] for row in readings]
            if compare_pixels and i:
                for row, before, after in zip(readings, panels[0][1], frames, strict=True):
                    delta = np.abs(before.astype(np.int16) - after).max(axis=2)
                    row["rgb_difference"] = dict(pixels=int(delta.size),
                                                pixels_with_five_code_difference=int((delta >= 5).sum()),
                                                maximum_code_difference=int(delta.max()))
            rows[label] = readings
            panels.append((label, frames))
            print(step, label, summary(readings), flush=True)
    sheet(plate, panels)
    return rows


def wet(output, arms, samples=SAMPLES, *, configure=arm, read_stroke=measure, prepare=setup):
    doc = json.loads((ROOT / "studies/artist-flat.json").read_bytes())
    prepare(doc)
    doc["actions"] = doc["actions"][:5] + receiver_actions(doc)
    result = {}
    for grid, step in samples:
        crop = tuple(v * grid // 4 for v in (10, 21, 584, 260))
        result[f"{grid}/{step:g}"] = compare(regrid(doc, grid), 4, crop, step, output / f"wet-{grid}-{step:g}.png", arms,
                                             configure=configure, read_stroke=read_stroke, compare_pixels=arms == TRAVERSAL)
        save(output / "wet.json", dict(kernel=NATIVE_ID, arms=arms, results=result))
    return result


def painting(output, sound):
    if sound is None:
        filename, prefix, crop = CASES["thaw-ii"]
        path = FIXTURES / filename
    else:
        path, prefix, crop = sound, 128, (274, 189, 241, 102)
    doc = read_study(path)
    setup(doc)
    doc["actions"] = doc["actions"][:prefix + 3]
    result = {}
    for step in (1., .5):
        result[f"{step:g}"] = compare(doc, prefix, crop, step, output / f"painting-{step:g}.png", ARMS)
        save(output / "painting.json", dict(kernel=NATIVE_ID, arms=ARMS, fixture=path.name,
                                            fixture_sha256=sha256(path.read_bytes()).hexdigest(), results=result))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("test", choices=("clean", "wet", "painting"))
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--sound", type=Path, help="Use the 131-action Last Light on the Sound study")
    parser.add_argument("--reverse-order", action="store_true", help="Compare forward and reverse tip traversal")
    args = parser.parse_args()
    if args.reverse_order and args.test == "painting":
        parser.error("the traversal control uses the clean and wet coupon fixtures")
    args.output.mkdir(parents=True, exist_ok=True)
    arms = TRAVERSAL if args.reverse_order else ARMS
    with instrument():
        if args.test == "painting":
            painting(args.output, args.sound)
        elif args.test == "wet":
            wet(args.output, arms)
        else:
            clean(args.output, arms, SAMPLES[:1] if args.reverse_order else SAMPLES)
