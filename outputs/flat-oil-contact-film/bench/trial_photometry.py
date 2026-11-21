"""Apply the public backing test to a frozen weighed straight pull and both registered receiver coupons."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import sys
import zipfile

import numpy as np

from lift_photometry import ROOT, backings, engine, save
import paint
sys.path.append(str(ROOT.parent / "paint-physics/bench"))
from trial_prediction import apply_weighing, snapshot


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def run(design_path, archive_path, destination):
    if destination.resolve() in (design_path.resolve(), archive_path.resolve()):
        raise ValueError("use a separate destination for the optical observations")
    design_bytes = design_path.read_bytes()
    design = json.loads(design_bytes)
    with zipfile.ZipFile(archive_path) as archive:
        prediction = json.loads(archive.read("prediction.json"))
        if (prediction["design_sha256"] != digest(design_bytes) or prediction["engine"] != engine.ENGINE_ID
                or prediction["kernel"] != engine.NATIVE_ID):
            raise ValueError("the frozen prediction and this design or engine differ")
        studies = {}
        for name in ("calibration","straight","crossing"):
            raw = (design_path.parent/design[name]["study"]).read_bytes()
            if digest(raw) != prediction["input_sha256"][name]:
                raise ValueError(f"the {name} input changed after the prediction")
            studies[name] = json.loads(raw)
        if "reservoir_calibration" in design:
            apply_weighing(list(studies.values()),design["reservoir_calibration"],design["brush"],design["material"],
                           design["density_mg_per_mm3"],design["donor_density_mg_per_mm3"])
        scale = prediction["scale"]
        depth_um = scale["paint_unit_um"]
        stages = [("straight", prediction["straight"], "straight.npz")]
        stages.extend((row["stage"],row,row["stage"]+".zip") for row in prediction["crossing"]["landings"])
        results=[]
        for stage, record, member in stages:
            block = archive.read(member)
            if digest(block) != prediction["member_sha256"][member]:
                raise ValueError(f"the stored material field for {stage} has changed")
            stage_study = "straight" if stage == "straight" else "crossing"
            doc = snapshot(studies[stage_study], depth_um)
            if stage=="straight":
                rev, crop = record["revision"], None
                with np.load(io.BytesIO(block)) as planes:
                    if str(planes["sample_id"]) != record["sample_id"] or planes["model_time_s"][0] != 0:
                        raise ValueError("the straight relief must start at release on the registered coupon")
                    expected = planes["paint_height_um"][0]
                expected_donor = None
            else:
                rev = record["read_revision"]
                with zipfile.ZipFile(io.BytesIO(block)) as bundle:
                    meta = json.loads(bundle.read("metadata.json"))
                    crop = meta["crop_xywh"]
                    expected = depth_um * np.load(io.BytesIO(bundle.read("amount.npy"))).astype(float)
                    expected_donor = np.load(io.BytesIO(bundle.read("tracer.npy")))
                    if meta["revision_id"] != record["revision_id"]:
                        raise ValueError(f"incorrect release identity for {stage}")
            p = backings.observe(doc, at=rev, crop=crop)
            chain = paint.revision_id(engine.ENGINE_ID,engine.encode(p["config"]))
            for act in doc["actions"][:rev]:
                chain = paint.revision_id(chain,engine.encode(act))
            if chain != record["revision_id"]:
                raise ValueError(f"{stage} was observed at the wrong physical state")
            width, height = p["crop"][2:]
            amount = np.asarray(p["amount"], dtype=float).reshape(height,width)
            donor = np.asarray(p["donor"], dtype=float).reshape(height,width)
            np.testing.assert_allclose(amount*depth_um,expected,rtol=3e-6,atol=.00001)
            if expected_donor is not None:
                np.testing.assert_array_equal(donor,expected_donor)
            area = (scale["mm_per_material_unit"] / p["config"]["canvas"].get("pixels_per_unit",1))**2
            wet = amount.ravel() > 0
            ratio, difference = (np.asarray(a) for a in backings.response(p))
            row = dict(stage=stage, sample_id=record["sample_id"], original_revision_id=chain,
                       native_state_sha256=p["state"], crop_xywh=p["crop"], read_revision=rev,
                       occupied_area_mm2=float(wet.sum()*area), mean_depth_on_painted_area_um=float(amount.ravel()[wet].mean()*depth_um),
                       painted_area_ratio_quantiles=np.quantile(ratio[wet],[.1,.5,.9]).tolist(),
                       painted_area_backing_difference_quantiles=np.quantile(difference[wet],[.1,.5,.9]).tolist(),
                       donor_mg=float(donor.sum()*area*depth_um/1000*design["donor_density_mg_per_mm3"]))
            results.append(row)
    save(destination,dict(prediction_sha256=digest(archive_path.read_bytes()),
         design_sha256=digest(design_bytes), material=design["material"], calibrated_um_per_depth=depth_um,
         meaning="Two optical renderings of the original deposited material. Quantiles are 10%, median and 90% over occupied native cells.",
         readings=results))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    for key in ("design","prediction","output"):
        parser.add_argument(key,type=Path)
    a=parser.parse_args()
    run(a.design,a.prediction,a.output)
