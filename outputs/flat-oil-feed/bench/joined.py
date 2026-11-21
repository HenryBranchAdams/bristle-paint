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


def run(scale, *, release=ROOT, source=None, brush_feed=None, tip_fraction=None, coat_fraction=None, wet_exchange=None):
    prior = source if source is not None else PREVIOUS/f"evidence/receivers/{scale}x"
    folder = release/f"evidence/joined/{scale}x"
    folder.mkdir(parents=True,exist_ok=True)
    design = json.loads((prior/"design.json").read_text())
    design["engine_release"] = release.name
    inputs = selected() if brush_feed is None else brush_feed
    for stage in ("calibration","straight","crossing"):
        file = design[stage]["study"]
        doc = json.loads((prior/file).read_text())
        doc["brush_feed"] = inputs
        if wet_exchange is not None:
            doc["wet_exchange"]=wet_exchange
        for action in doc["actions"]:
            if action["op"]=="load":
                if tip_fraction is not None:
                    action["tip_fraction"] = tip_fraction
                if coat_fraction is not None:
                    action["coat_fraction"] = coat_fraction
        save(folder/file,doc)
    save(folder/"design.json",design)
    new = folder/"prediction.zip"
    old = prior/"prediction.zip"
    meta = prediction(folder/"design.json",new)
    assert meta["common_settings"]["brush_feed"]==inputs and meta["kernel"]==engine.NATIVE_ID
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
    initial=[modes[key]["initial_brush_mg"] for key in ("before","after")]
    if tip_fraction is None and coat_fraction is None:
        assert initial[0] == initial[1]
    else:
        # Different float32 compartments round independently when the dose is redistributed.
        np.testing.assert_allclose(initial[1],initial[0],rtol=3e-7,atol=1e-8)
    shapes=[float(abs(a-b).sum()/2) for a,b in zip(donor_maps(old,scale),donor_maps(new,scale))]
    save(folder/"result.json",dict(scale=scale,kernel=engine.NATIVE_ID,feed=inputs,modes=modes,
         donor_shape_total_variation=shapes,
         evidence="Numerical measured-charge fixture. The physical paint lot, timed profile and two donor assays remain to be captured."))
    print(scale,modes["after"],flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("scale",type=int,choices=(1,2,4))
    run(p.parse_args().scale)
