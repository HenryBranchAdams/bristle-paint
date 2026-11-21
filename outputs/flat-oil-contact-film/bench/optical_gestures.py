"""Run the A–F gestures on both backings and compare the inventories with the stored native trials."""
import argparse
import json
from pathlib import Path
import sys

import numpy as np

from lift_photometry import ROOT, DEST, backings, engine, save
sys.path.insert(1, str(ROOT.parent / "flat-oil-color-texture/bench"))
import roadmap


def controls(scale, bare):
    coupons = roadmap.coupons
    coupons.SETTINGS = roadmap.settings("graph", "faces")
    folder = ROOT / f"evidence/roadmap/{scale}x"
    read = lambda name: json.loads((folder / f"{name}-{scale}x.json").read_text())
    pulls, rest = read("pulls"), read("rest")
    yield "A-straight", coupons.document(bare, "plain", scale, [coupons.load(.14), coupons.pull()]), pulls["pulls"]["plain"]
    for label, doc in coupons.contact_studies(bare, scale).items():
        name = "B-lift" if label == "pressure_and_lift" else "C-turn"
        yield name, doc, pulls["contacts"][label]["ledger"]
    yield "D-depletion", coupons.depletion_study(bare, scale), read("depletion")["no_reload"]
    for case in ("wet", "skim", "wipe"):
        yield "E-" + case, coupons.landing_study(bare, scale, case), read("landings")["cases"][case][-1]
    doc = coupons.document(bare, "plain", scale, [coupons.load(.75), coupons.pull(pressure=.58)])
    doc["actions"] += [dict(op="wait", seconds=10), dict(op="wait", seconds=50)]
    yield "F-60s", doc, rest["rest"][-1]


def run(scale):
    result=[]
    with np.load(roadmap.GROUND / "evidence/cotton-grounds.npz") as ground:
        for label, doc, reference in controls(scale, ground["plain_relief_um"]):
            doc["footprint"] = "cell_integral"
            doc["canvas"]["ground_map"]["contact_sampling"] = "source_area"
            doc["wet_exchange"] = "film_split"
            p = backings.observe(doc)
            w, h = p["crop"][2:]
            amount = np.asarray(p["amount"]).reshape(h,w)
            donor = np.asarray(p["donor"]).reshape(h,w)
            # The older audit uses the native integrated stock, while these arrays are float32 samples.
            for key, array in (("paint_on_canvas",amount), ("donor_on_canvas",donor)):
                assert np.isclose(array.sum(dtype=float)/scale**2,reference[key],rtol=4e-7,atol=1e-6), (label,key)
            ratio, remaining = map(np.asarray, backings.response(p))
            wet = amount.ravel() > 0
            assert np.allclose(remaining[~wet], 1.) and np.isfinite(remaining).all()
            row = dict(gesture=label, material_sha256=p["state"], stored_native_paint=reference["paint_on_canvas"],
                       replayed_paint=float(amount.sum(dtype=float) / scale**2),
                       occupied_cells=int(wet.sum()), mean_coated_backing_difference=float(remaining[wet].mean()),
                       mean_coated_brightness_ratio=float(ratio[wet].mean()))
            if label.startswith("E-"):
                sums = [float(donor[:, a*75*scale:(a+1)*75*scale].sum(dtype=float)/scale**2) for a in (1,2)]
                np.testing.assert_allclose(sums, [reference["first_landing"], reference["second_landing"]], rtol=2e-7, atol=1e-8)
                row["two_landing_donor_volumes"] = sums
            if label == "F-60s":
                with np.load(ROOT / f"evidence/roadmap/{scale}x/rest-{scale}x.npz") as source:
                    np.testing.assert_array_equal(amount, source["amount_60"])
                row["exact_wet_height_field_at_60s"] = True
            if label == "D-depletion":
                bins = amount.reshape(75*scale,10,75*scale).sum(axis=(0,2),dtype=float)/scale**2
                np.testing.assert_allclose(bins,reference["deposit_per_15mm"],rtol=6e-7)
                row["deposit_per_15mm"] = bins.tolist()
            result.append(row)
            print(scale, label, flush=True)
    save(DEST / f"gestures-{scale}x.json", dict(kernel=engine.NATIVE_ID, scale=scale, records=result))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("scale", type=int, choices=(1,2,4))
    run(p.parse_args().scale)
