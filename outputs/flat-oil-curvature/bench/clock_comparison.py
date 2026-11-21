"""Separate curvature from the explicit clock on the same wet crossing donor stripe."""
import argparse
from time import process_time
import numpy as np
from series import ROOT, GROUND, coupons, engine, save, settings


def compare(scale):
    with np.load(GROUND / "evidence/cotton-grounds.npz") as data:
        ground = data["plain_relief_um"]
    cases, amounts = {}, {}
    # The short hold keeps a thick, freshly applied donor stripe mobile.
    for geometry, clock, fraction in (("small", "peak", 1.), ("small", "faces", 1.), ("graph", "peak", 1.),
                                       ("graph", "faces", 1.), ("graph", "faces", .5), ("graph", "faces", .25)):
        coupons.SETTINGS = settings(geometry, clock, fraction)
        study = coupons.document(coupons.atlas(ground, 3), "three adjoining cotton coupons", scale,
            [coupons.load(.8), coupons.stroke([[0, 35, 11, .64, 90], [530, 35, 64, .64, 90]])], width=225)
        started = process_time()
        with engine.Engine(study) as brush:
            for action in study["actions"]:
                brush.apply(action)
            brush.apply(dict(op="wait", seconds=.10))
            key = f"{geometry}-{clock}-{fraction:g}"
            amounts[key] = coupons.plane(brush, "amount")
            cases[key] = dict(cpu_s=process_time()-started, **brush.stats()["leveling"], **coupons.audit(brush))
    comparisons = {}
    for a, b in [("small-peak-1","small-faces-1"), ("graph-peak-1","graph-faces-1"),
                 ("small-peak-1","graph-peak-1"), ("small-faces-1","graph-faces-1"),
                 ("graph-faces-1","graph-faces-0.25"), ("graph-faces-0.5","graph-faces-0.25")]:
        delta = np.abs(amounts[a] - amounts[b])
        comparisons[f"{a} vs {b}"] = dict(relative_l1=float(delta.sum()/amounts[b].sum()),
                                           peak_cell_depth_difference=float(delta.max()))
    assert comparisons["graph-faces-0.5 vs graph-faces-0.25"]["relative_l1"] < comparisons["graph-faces-1 vs graph-faces-0.25"]["relative_l1"]
    return dict(kernel=engine.NATIVE_ID, scale=scale, hold_s=.10, cases=cases, comparisons=comparisons)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--scale", type=int, choices=(1,2,4), required=True)
    scale = p.parse_args().scale
    save(ROOT/f"evidence/clock-{scale}x.json", compare(scale))
