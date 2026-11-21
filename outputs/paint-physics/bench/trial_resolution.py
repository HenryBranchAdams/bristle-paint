"""Replay the same held specimens at three grids against one development fit and observation file."""
import copy
import argparse
import io
import json
from pathlib import Path
import zipfile

import numpy as np

from score_profile import store
from trial_prediction import prediction
from trial_score import score

OUT=Path(__file__).resolve().parents[1]/"evidence/flat-brush-trials"
EXAMPLE=OUT/"manufactured"


def resize(study,scale):
    canvas=study["canvas"]
    for key in ("width","height"):
        canvas[key]*=scale
    canvas["pixels_per_unit"]*=scale
    study["brushes"]={name:w*scale for name,w in study["brushes"].items()}
    for action in study["actions"]:
        for point in action.get("points",[]):
            point[1]*=scale
            point[2]*=scale
    return study


def donor_maps(path,scale):
    fields=[]
    with zipfile.ZipFile(path) as pack:
        for stage in ("first","second"):
            with zipfile.ZipFile(io.BytesIO(pack.read(stage+".zip"))) as crop:
                field=np.load(io.BytesIO(crop.read("tracer.npy"))).astype(float)
            h,w=field.shape
            common=field.reshape(h//scale,scale,w//scale,scale).mean(axis=(1,3))
            fields.append(common/common.sum())
    return fields


def measure(archived=False):
    records=[]
    config=json.loads((EXAMPLE/"design.json").read_text())
    base_width=base_maps=base_scale=None
    work=OUT/"resolution"
    work.mkdir(exist_ok=True)
    for scale in (1,2,4):
        packed=EXAMPLE/"prediction.zip" if scale==1 else work/f"prediction-{scale}x.zip"
        if scale>1 and not archived:
            design=copy.deepcopy(config)
            design["calibration"]["study"]="../manufactured/"+config["calibration"]["study"]
            for name in ("straight","crossing"):
                source=json.loads((EXAMPLE/config[name]["study"]).read_text())
                path=work/f"{name}-{scale}x.json"
                path.write_text(json.dumps(resize(source,scale)))
                design[name]["study"]=path.name
            manifest=work/f"design-{scale}x.json"
            manifest.write_text(json.dumps(design,indent=2)+"\n")
            prediction(manifest,packed)
        result=score(packed,EXAMPLE/"observations.json")
        s=result["straight"]
        width=np.array([r["predicted_effective_width_mm"] for r in s["width_and_depletion"]["bins"]])
        maps=donor_maps(packed,scale)
        if scale==1:
            base_width,base_maps,base_scale=width,maps,result["scale"]
        assert result["scale"]==base_scale
        tv=[float(.5*np.abs(m-b).sum()) for m,b in zip(maps,base_maps)]
        records.append(dict(grid=scale,common_calibration_revision=base_scale["calibration_revision"],
            prediction_sha256=result["prediction_sha256"],straight_mass_mg=s["mass"]["predicted_mg"],effective_width_mm=width.tolist(),
            width_mae_vs_1x_mm=float(abs(width-base_width).mean()),
            ridge_rmse_against_offset_fixture_um=s["ridge_profiles"][0]["point_rmse_um"],
            donor_mass_mg=[r["predicted_donor_mg"] for r in result["crossing"]["landings"]],
            donor_shape_tv_vs_1x=tv))
    assert records[0]["donor_shape_tv_vs_1x"]==[0.,0.] and records[0]["width_mae_vs_1x_mm"]==0
    return dict(evidence="Same numerical specimens, one 1× development fit, fixed physical paths and scans. Donor shape errors compare native mass on a common area grid after matching total donor.",
                kernel=result["kernel"],depth_unit_um=base_scale["paint_unit_um"],records=records)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--score-saved",action="store_true",help="score the existing prediction archives")
    store(OUT/"held-grid-comparison.json",measure(p.parse_args().score_saved))
