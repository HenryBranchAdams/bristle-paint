"""Freeze a measured-charge straight and both receiver landings with a single brush-feed calibration."""
import argparse
import json
import sys
import zipfile

import numpy as np

from experiment import OUT, PHYSICS, PREVIOUS, ROOT, engine, save, selected
sys.path.insert(1,str(PHYSICS/"bench"))
from trial_prediction import prediction
from trial_resolution import donor_maps
from trial_score import score


def run(scale):
    prior = PREVIOUS/f"evidence/receivers/{scale}x"
    folder = OUT/f"joined/{scale}x"
    folder.mkdir(parents=True,exist_ok=True)
    design = json.loads((prior/"design.json").read_text())
    design["engine_release"] = ROOT.name
    for stage in ("calibration","straight","crossing"):
        file = design[stage]["study"]
        doc = json.loads((prior/file).read_text())
        doc["brush_feed"] = selected()
        save(folder/file,doc)
    save(folder/"design.json",design)
    new = folder/"prediction.zip"
    old = prior/"prediction.zip"
    meta = prediction(folder/"design.json",new)
    assert meta["common_settings"]["brush_feed"]==selected() and meta["kernel"]==engine.NATIVE_ID
    with zipfile.ZipFile(old) as z:
        baseline=json.loads(z.read("prediction.json"))
    assert baseline["reservoir_calibration"]==meta["reservoir_calibration"]
    truth=ROOT.parent/"flat-oil-charge/evidence/joined-trial/observations.json"
    modes={}
    for key,file in (("before",old),("after",new)):
        r=score(file,truth)
        modes[key]=dict(initial_brush_mg=r["straight"]["paint_on_brush"]["before"]["predicted_mg"],
            straight_mg=r["straight"]["mass"]["predicted_mg"],
            receiving_donor_mg=[x["predicted_donor_mg"] for x in r["crossing"]["landings"]],
            receiving_net_mg=[x["predicted_net_mg"] for x in r["crossing"]["landings"]])
    assert modes["before"]["initial_brush_mg"]==modes["after"]["initial_brush_mg"]
    shapes=[float(abs(a-b).sum()/2) for a,b in zip(donor_maps(old,scale),donor_maps(new,scale))]
    save(folder/"result.json",dict(scale=scale,kernel=engine.NATIVE_ID,feed=selected(),modes=modes,
         donor_shape_total_variation=shapes,
         evidence="Numerical measured-charge fixture. The physical paint lot, timed profile and two donor assays remain to be captured."))
    print(scale,modes["after"],flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("scale",type=int,choices=(1,2,4))
    run(p.parse_args().scale)
