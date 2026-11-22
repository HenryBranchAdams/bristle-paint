"""Split grain response between touch and fluid bridges on actual underpaint."""
import argparse
import ctypes as ct
import json
from pathlib import Path
from time import perf_counter

import numpy as np

import counterweight_tooth as base
from live_squeeze import EVENT
from painted_surfaces import ABI, HOOKS, bind


SCOPE_HOOKS = [
    (HOOKS[0][0], HOOKS[0][1] + "\n    int relative_scope = 3;"),
    (HOOKS[1][0], HOOKS[1][1].replace("const Cell &c)", "const Cell &c, int site)")
                               .replace("relative_tooth_scale>0", "(relative_scope & site) && relative_tooth_scale>0")),
    ("float exposed_tooth = surface_tooth(c);", "float exposed_tooth = surface_tooth(c, 1);"),
    ("float accessible = relative_release ? local_tip_tooth(c) : surface_tooth(c);\n                float head",
     "float accessible = relative_release ? local_tip_tooth(c) : surface_tooth(c, 2);\n                float head"),
    ("float accessible = relative_release ? local_tip_tooth(c) : surface_tooth(c);\n                    float q = volume",
     "float accessible = relative_release ? local_tip_tooth(c) : surface_tooth(c, 2);\n                    float q = volume"),
]
SCOPE_ABI = ABI.replace("e->surface_tooth(cell)", "e->surface_tooth(cell, 3)") + """
extern "C" void bp_trial_grain_scope(Engine *e, int scope) { e->relative_scope = scope; }
"""


def inspect(paint, action, roi):
    chunks = []
    started = perf_counter()
    paint.apply(action, transfer_sink=lambda block: chunks.append(bytes(block)))
    duration = perf_counter() - started
    stats = paint.stats()
    pose = action["points"]
    events = np.frombuffer(b"".join(chunks), dtype=EVENT)
    phase = np.searchsorted([pose[1][0], pose[-2][0]], events["ms"])
    routed = {}
    names = base.engine.TRANSFER_KINDS
    for i, period in enumerate(("entry", "body", "lift")):
        samples = events[phase == i]
        routed[period] = {
            key: dict(zip(names, np.bincount(samples["kind"], weights=samples[key], minlength=len(names)).tolist()))
            for key in ("volume", "donor")
        }
    gross_laid = sum(p["volume"][name] for p in routed.values() for name in names[1:])
    deposited = stats["last_stroke"]["deposited"]
    if abs(gross_laid - deposited) > .002:
        raise AssertionError((gross_laid, deposited))
    return dict(wall_s=duration, deposit=deposited, picked_up=stats["last_stroke"]["picked_up"],
                displaced=stats["last_stroke"]["displaced_volume"],
                lift=stats["last_stroke"]["lift_film_deposited"],
                held=stats["brushes"][action["brush"]]["load"], routes=routed,
                rgb=base.sha(base.image_at(paint, roi)))


def main(archive, output):
    from os import fork, waitpid, _exit
    output.mkdir(parents=True, exist_ok=True)
    doc, actions, _, roi = base.document(archive, base.CROP)
    with base.kernel(SCOPE_ABI, SCOPE_HOOKS) as lib, base.engine.Engine(doc) as paint:
        bind(lib)
        lib.bp_trial_grain_scope.argtypes = [ct.c_void_p, ct.c_int]
        lib.bp_trial_grain_scope.restype = None
        prefix = base.PASSAGE[0]-1
        for i, action in enumerate(actions[:prefix], 1):
            paint.apply(action)
            if i % 100 == 0:
                print(f"Replayed {i} common actions", flush=True)
        prefix_image = base.sha(base.image_at(paint, roi))
        rows = {}
        for label, mask in (("stock", 0), ("touch-only", 1), ("bridge-only", 2), ("full", 3)):
            receipt = output / f"{label}.json"
            pid = fork()
            if pid == 0:
                try:
                    lib.bp_trial_grain_scope(paint.handle, mask)
                    result = base.arm(lib, paint, label, 180., actions, roi, output, "flat15", observe_stroke=inspect)
                    base.write_report(receipt, result)
                except BaseException:
                    import traceback
                    traceback.print_exc()
                    _exit(1)
                _exit(0)
            _, status = waitpid(pid, 0)
            if status:
                raise RuntimeError(f"{label} branch failed ({status})")
            rows[label] = json.loads(receipt.read_text())
            print(f"Completed {label}", flush=True)
    base.write_report(output / "comparison.json", dict(
        native=base.engine.NATIVE_ID, gesture_sha256=base.GESTURE_SHA,
        prefix_rgb=prefix_image, results=rows))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    main(args.archive, args.output)
