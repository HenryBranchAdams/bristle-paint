"""Replay A–F on the same measured cotton and audit the new brush and the wet surface."""
import argparse
import json
import sys

import numpy as np

from experiment import OUT, PREVIOUS, engine, save, selected
sys.path.insert(1, str(PREVIOUS / "bench"))
from optical_gestures import controls, roadmap


def run(scale, group, *, implementation=engine, destination=OUT, brush_feed=None, tip_fraction=None, coat_fraction=None,
        wet_exchange="film_split", wet_rework=None, prepare_landings=None):
    folder = destination / f"gestures/{scale}x"
    folder.mkdir(parents=True, exist_ok=True)
    inputs = selected() if brush_feed is None else brush_feed
    rows = []
    coupons = roadmap.coupons
    base_path = PREVIOUS / f"evidence/roadmap/{scale}x"
    with np.load(roadmap.GROUND / "evidence/cotton-grounds.npz") as g:
        bare = g["plain_relief_um"]
        def trials():
            yield from controls(scale, bare)
            if group == "controls":
                old = json.loads((base_path / f"landings-{scale}x.json").read_text())["cases"]
                for case in ("absent", "set"):
                    yield "E-" + case, coupons.landing_study(bare, scale, case), old[case][-1]
        for label, doc, reference in trials():
            expected_group = "rest" if label == "F-60s" else "controls" if label in ("E-absent","E-set") else "strokes"
            if expected_group != group:
                continue
            doc.update(brush_feed=inputs, wet_exchange=wet_exchange, footprint="cell_integral")
            if wet_rework is not None:
                doc["wet_rework"]=wet_rework
            doc["canvas"]["ground_map"]["contact_sampling"] = "source_area"
            for action in doc["actions"]:
                if action["op"] == "load":
                    if tip_fraction is not None:
                        action["tip_fraction"] = tip_fraction
                    if coat_fraction is not None:
                        action["coat_fraction"] = coat_fraction
            row = dict(gesture=label, before=reference["paint_on_canvas"])
            starts=(75*scale,150*scale)
            first_print=None
            if prepare_landings and label.startswith("E-"):
                starts=prepare_landings(doc,scale)
                first_print=[a for a in doc["actions"] if a["op"]=="stroke"][-2]
                row["coupon_starts_px"]=starts
            with implementation.Engine(doc) as brush:
                history = []
                heights = {}
                first_mass = None
                for a in doc["actions"]:
                    if a is first_print:
                        donor=coupons.plane(brush,"tracer")
                        prior=[float(donor[:,x:x+75*scale].sum()/scale**2) for x in starts]
                        assert max(prior)<1e-7,prior
                        row["donor_before_prints"]=prior
                    brush.apply(a)
                    if a["op"] == "load" and first_mass is None:
                        first_mass = brush.stats()["supplied"]
                    if group == "rest" and a["op"] in ("stroke", "wait"):
                        elapsed = (0, 10, 60)[len(history)]
                        height = coupons.plane(brush, "amount")
                        with np.load(base_path / f"rest-{scale}x.npz") as base:
                            old_height = base[f"amount_{elapsed}"]
                        heights[f"amount_{elapsed}"] = height.astype("f4")
                        history.append(dict(seconds=elapsed, mass=float(height.sum()/scale**2),
                          relative_l1_height_difference=float(abs(height-old_height).sum()/old_height.sum()),
                          peak=float(height.max()), transverse_at_midpoint=height[:,height.shape[1]//2].tolist()))
                row.update(coupons.audit(brush))
                amount = coupons.plane(brush, "amount")
                row["starting_load"] = first_mass
                if label.startswith("E-"):
                    donor = coupons.plane(brush, "tracer")
                    landings = [float(donor[:,x:x+75*scale].sum()/scale**2) for x in starts]
                    row["donor_two_landings"] = landings
                    row["before_two_landings"] = [reference["first_landing"],reference["second_landing"]]
                    if label in ("E-wet","E-skim"):
                        assert min(landings) > 0
                    else:
                        assert max(landings) < 1e-7
                if label == "D-depletion":
                    row["deposit_per_15mm"] = amount.reshape(75*scale,10,75*scale).sum(axis=(0,2)).tolist()
                    row["deposit_per_15mm"] = [x/scale**2 for x in row["deposit_per_15mm"]]
                    row["before_per_15mm"] = reference["deposit_per_15mm"]
                if history:
                    row["wet_relief"] = history
                    np.testing.assert_allclose([h["mass"] for h in history],history[0]["mass"],rtol=2e-6)
                    np.savez_compressed(folder / "rest-fields.npz", **heights)
            rows.append(row)
            print(scale, label, flush=True)
    record = dict(kernel=implementation.NATIVE_ID, scale=scale, feed=inputs, rows=rows)
    if tip_fraction is not None:
        record["load_tip_fraction"] = tip_fraction
    if coat_fraction is not None:
        record["load_coat_fraction"] = coat_fraction
        record["wet_exchange"] = wet_exchange
    if wet_rework is not None:
        record["wet_rework"]=wet_rework
    save(folder / (group + ".json"), record)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("scale", type=int, choices=(1, 2, 4))
    p.add_argument("group", choices=("strokes","rest","controls"))
    a = p.parse_args()
    run(a.scale, a.group)
