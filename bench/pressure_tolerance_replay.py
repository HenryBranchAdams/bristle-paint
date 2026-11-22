"""Check accumulated pressure-solver error, paint accounting, and wet carry."""
import argparse
import hashlib
import json
from pathlib import Path
import platform
import subprocess
from tempfile import TemporaryDirectory
from time import perf_counter
from unittest.mock import patch

import numpy as np
from PIL import Image

from counterweight import CROP, EVIDENCE, GESTURE_SHA, ROOT, document, peak_mib, write_report
from counterweight_pressure import FIELDS
from lift_gesture_replay import receiver_actions
from material_grid import regrid
from pressure_tolerance import FACTORS, delta, digest, instrument, probe, snapshot
import engine


CHECKPOINTS = (9, 75, 225, 465, 487)


def ledger(brush, stats):
    result = {key: stats[key] for key in ("supplied", "wiped", "on_paper", "balance_error")}
    result["on_brushes"] = sum(value["load"] for value in stats["brushes"].values())
    if "tracer" in stats:
        tracer = stats["tracer"]
        canvas = brush.lib.bp_canvas_donor(brush.handle)
        held = sum(tracer["on_brushes"].values())
        result["tagged"] = dict(supplied=tracer["supplied"], wiped=tracer["wiped"], on_paper=canvas,
                                on_brushes=held, balance_error=tracer["supplied"]-tracer["wiped"]-canvas-held)
    return result


def render(rgb, size, destination):
    Image.frombytes("RGB", size, rgb.tobytes()).save(destination)


def snapshots(lib, doc, actions, mode, checkpoints, print_crops=(), common_prefix=0):
    lib.bp_scratch_energy_factor(FACTORS["stock" if common_prefix else mode])
    timing = {op: 0. for op in ("stroke", "wait", "load", "wipe")}
    with patch.object(engine, "_BINDING", lib), engine.Engine(doc) as brush:
        states = {}
        for i, action in enumerate(actions, 1):
            if common_prefix and i == common_prefix + 1:
                lib.bp_scratch_energy_factor(FACTORS[mode])
            started = perf_counter()
            brush.apply(action)
            timing[action["op"]] += perf_counter() - started
            if i in checkpoints:
                state = snapshot(brush)
                stats = state["stats"]
                state["ledger"] = ledger(brush, stats)
                if print_crops:
                    state["brush_inventory"] = brush.brush_inventory("flat")
                    state["prints"] = [float(np.asarray(brush.surface("tracer", crop)).sum(dtype=np.float64) /
                                             brush.pixels_per_unit**2) for crop in print_crops]
                state["parts"] = dict(zip(FIELDS, probe(brush, lib).tolist()))
                states[i] = state
                print(mode, i, f"{sum(timing.values()):.2f} s", flush=True)
        return states, dict(operations_s=timing, action_count=len(actions), peak_process_mib=peak_mib())


def measurement(results):
    arms = {key: {str(i): dict(
        rgb=hashlib.sha256(state["rgb"]).hexdigest(), last_stroke=state["stats"]["last_stroke"],
        transfer=state["stats"].get("tracer"), ledger=state["ledger"], parts=state["parts"],
        **{item: state[item] for item in ("prints", "brush_inventory") if item in state})
                  for i, state in states.items()} for key, states in results.items()}
    changes = {str(i): delta(results["stock"][i], state) for i, state in results["loose"].items()}
    return dict(arms=arms, differences=changes)


def tagged(lib, output, scale):
    doc = json.loads((ROOT/"studies/artist-flat.json").read_text())
    doc.pop("leveling")
    doc["actions"] = [*doc["actions"][:5], *receiver_actions(doc)]
    if scale == 2:
        doc = regrid(doc, 8)
    crops = [tuple(v * scale for v in crop) for crop in ((282, 119, 156, 77), (438, 204, 156, 77))]
    results, timings = {}, {}
    for repeat in range(4):
        order = tuple(FACTORS)
        for mode in order if repeat % 2 == 0 else reversed(order):
            states, timing = snapshots(lib, doc, doc["actions"], mode, (4, 5, 6, 7), crops)
            if repeat == 0:
                results[mode] = states
                timings[mode] = []
            else:
                for i, state in states.items():
                    assert digest(state) == digest(results[mode][i]), (mode, i)
                    assert state["prints"] == results[mode][i]["prints"], (mode, i)
            timings[mode].append(timing)
    for mode in FACTORS:
        states = results[mode]
        assert max(states[5]["prints"]) == 0 and states[6]["prints"][1] == 0
        assert min(states[7]["prints"]) > 0 and states[5]["stats"]["last_stroke"]["displaced_donor"] > 0
        render(states[7]["rgb"], (doc["canvas"]["width"], doc["canvas"]["height"]),
               output/f"tagged-{scale}x-{mode}.png")
    common, _ = snapshots(lib, doc, doc["actions"], "loose", (4, 5, 6, 7), crops, common_prefix=4)
    assert digest(results["stock"][4]) == digest(common[4])
    common_prefix = measurement({"stock": results["stock"], "loose": common})
    del common_prefix["arms"]["stock"]
    return dict(**measurement(results), scale=scale, print_crops=crops, timings=timings,
                common_prefix=common_prefix)


def main(args):
    args.output.mkdir(parents=True, exist_ok=True)
    path = args.output/"tolerance-replay.json"
    record = dict(native=engine.NATIVE_ID, platform=platform.platform(),
                  commit=subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
                  compiler=subprocess.check_output(["c++", "--version"], text=True).splitlines()[0],
                  factors=FACTORS, gesture_sha256=GESTURE_SHA,
                  timing_scope="Native action time. Four interleaved tagged repeats and one Counterweight pair.")
    with TemporaryDirectory(prefix="bristle-pressure-tolerance-replay-") as folder:
        lib = instrument(Path(folder))
        record["tagged"] = [tagged(lib, args.output, 1)]
        write_report(path, record)
        record["tagged"].append(tagged(lib, args.output, 2))
        write_report(path, record)
        if not args.tagged_only:
            doc, actions, _, roi = document(args.archive, CROP)
            results, timings = {}, {}
            for mode in FACTORS:
                results[mode], timings[mode] = snapshots(lib, doc, actions, mode, CHECKPOINTS)
                render(results[mode][487]["rgb"], CROP[2:], args.output/f"counterweight-{mode}.png")
            x, y, width, height = roi
            image = results["stock"][487]["rgb"].reshape(CROP[3], CROP[2], 3)
            prior = json.loads((EVIDENCE/"fast.json").read_text())["end"]["rgb_sha256"]
            current = hashlib.sha256(image[y:y+height, x:x+width].tobytes()).hexdigest()
            record["counterweight"] = dict(
                **measurement(results), crop=CROP, timings=timings,
                startup_sha256=hashlib.sha256(engine.encode(doc).encode()).hexdigest(),
                actions_sha256=hashlib.sha256(engine.encode(actions).encode()).hexdigest(),
                stock_roi_sha256=dict(prior=prior, observed=current))
            write_report(path, record)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", nargs="?", type=Path)
    parser.add_argument("--output", type=Path, default=EVIDENCE/"pressure")
    parser.add_argument("--tagged-only", action="store_true")
    args = parser.parse_args()
    if args.archive is None and not args.tagged_only:
        parser.error("the Counterweight archive is required unless using --tagged-only")
    main(args)
