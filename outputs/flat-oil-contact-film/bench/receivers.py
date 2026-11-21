"""Follow the same weighed pickup through both clean receivers at a fixed physical scale."""
import argparse
import json
from pathlib import Path
import sys
import zipfile

import numpy as np

ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT.parent/"flat-oil-charge/evidence/joined-trial"
sys.path.insert(0,str(ROOT.parent/"paint-physics/bench"))
from trial_prediction import prediction
from trial_resolution import donor_maps
from trial_score import score


def save(path,data):
    path.write_text(json.dumps(data,indent=2,allow_nan=False)+"\n")


def run(scale):
    suffix="" if scale==1 else f"-{scale}x"
    folder=ROOT/"evidence/receivers"/f"{scale}x"
    folder.mkdir(parents=True,exist_ok=True)
    design=json.loads((BASE/f"design{suffix}.json").read_text())
    design["engine_release"]="flat-oil-contact-film"
    for name in ("calibration","straight","crossing"):
        doc=json.loads((BASE/design[name]["study"]).read_text())
        doc["wet_exchange"]="film_split"
        design[name]["study"]=name+".json"
        save(folder/design[name]["study"],doc)
    save(folder/"design.json",design)
    archive=folder/"prediction.zip"
    meta=prediction(folder/"design.json",archive)
    assert meta["common_settings"]["wet_exchange"]=="film_split"
    obs=BASE/"observations.json"
    actual=score(archive,obs)
    old_file=BASE/f"prediction{suffix}.zip"
    old=score(old_file,obs)
    with zipfile.ZipFile(old_file) as pack:
        original=json.loads(pack.read("prediction.json"))
    assert meta["reservoir_calibration"]==original["reservoir_calibration"]
    stages={}
    for label,report,path in (("before",old,old_file),("after",actual,archive)):
        stages[label]=dict(straight_mg=report["straight"]["mass"]["predicted_mg"],
            before_pull_mg=report["straight"]["paint_on_brush"]["before"]["predicted_mg"],
            donor_mg=[r["predicted_donor_mg"] for r in report["crossing"]["landings"]],
            total_mg=[r["predicted_net_mg"] for r in report["crossing"]["landings"]])
    a,b=(donor_maps(p,scale) for p in (old_file,archive))
    stages["same_grid_donor_shape_change"]=[float(abs(x-y).sum()/2) for x,y in zip(a,b)]
    save(folder/"result.json",dict(scale=scale,evidence="Manufactured same-load, same-pose transfer. Receiver mass is a prediction.",
                                  kernel=meta["kernel"],settings=meta["common_settings"],stages=stages))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("scale",type=int,choices=[1,2,4])
    run(p.parse_args().scale)
