"""Measure native work and wait-splitting error over the first second on rough ground."""
import argparse
import json
from pathlib import Path
import platform
from time import process_time

import numpy as np

from coupons import ROOT, atlas, document, load, plane, pull, stroke
from engine import Engine, NATIVE_ID


def trace(study, waits):
    start = process_time()
    records = []
    with Engine(study) as engine:
        for action in study["actions"]:
            engine.apply(action)
        for seconds in waits:
            if seconds:
                engine.apply(dict(op="wait", seconds=seconds))
            state = engine.stats()
            height = plane(engine, "amount")
            records.append(dict(model_seconds=state["time_seconds"], cpu_seconds=process_time() - start,
                                peak_depth=float(height.max()), **state["leveling"]))
        return records, height, plane(engine, "tracer")


def compare(study):
    divided, split_depth, split_donor = trace(study, (0, .25, .75))
    single, whole_depth, whole_donor = trace(study, (0, 1.0))
    assert divided[-1]["model_seconds"] == single[-1]["model_seconds"]
    total = float(whole_depth.sum())
    return dict(split=divided, single=single,
                depth_relative_l1=float(abs(whole_depth - split_depth).sum() / total),
                donor_relative_l1=float(abs(whole_donor - split_donor).sum() / whole_donor.sum()),
                peak_cell_difference=float(abs(whole_depth - split_depth).max()),
                deposited_volume_relative_change=float((split_depth.sum() - total) / total))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--scale", type=int, choices=(1, 2, 4), required=True)
    a = parser.parse_args()
    with np.load(ROOT / "evidence/cotton-grounds.npz") as bundle:
        ground = bundle["plain_relief_um"]
    sample = document(ground, "plain", a.scale, [load(.75), pull(pressure=.58)])
    donor = document(atlas(ground, 3), "three adjoining cotton coupons", a.scale,
                     [load(.8), stroke([[0, 35, 11, .64, 90], [530, 35, 64, .64, 90]])], width=225)
    result = dict(kernel=NATIVE_ID, native_scale=a.scale, machine=platform.machine(),
                  steady_pull=compare(sample), donor_stripe=compare(donor))
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
