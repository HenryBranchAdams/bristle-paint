"""Check the recommended oil setup as a sequence from two loads on one flat."""
import copy
import hashlib
import json

import numpy as np
from PIL import Image

from rework_trials import ROOT, Engine, NATIVE_ID,save

OUT = ROOT/"outputs/paint-physics/evidence/ordered-aging"
STUDY = ROOT/"studies/oil-flat.json"


def run(label,original):
    doc=copy.deepcopy(original)
    if label=="quarter red load":
        doc["actions"][3]["amount"]*=.25
    if label=="twice crossing speed":
        for pose in doc["actions"][4]["points"]:
            pose[0]/=2
    if label=="wipe after crossing":
        doc["actions"].insert(5,{"op":"wipe","brush":"flat"})
    if label=="historical aging":
        doc["format"]="bristle-paint/1"
        doc.get("wet_rework", {}).pop("drying_clock", None)
    records=[]
    with Engine(doc) as b:
        w,h,blank=b.pixels()
        ground=np.frombuffer(blank,dtype=np.uint8).astype(float).reshape(h,w,3)
        for action in doc["actions"]:
            b.apply(action)
            if action["op"]!="stroke":
                continue
            _,_,data=b.pixels()
            amount=np.array(b.surface("amount")).reshape(h,w)
            donor=np.array(b.surface("tracer")).reshape(h,w)
            rgb=np.frombuffer(data,dtype=np.uint8).astype(float).reshape(h,w,3)
            entry=np.s_[86:120,48:75]
            change=np.max(np.abs(rgb[entry]-ground[entry]),axis=-1)
            state=b.stats()
            records.append(dict(stroke=len(records)+1,paint_on_canvas=state["on_paper"],brush_paint=state["brushes"]["flat"]["load"],
                deposit=state["last_stroke"]["deposited"],pickup=state["last_stroke"]["picked_up"],
                contrast_fraction_in_entry=float((change>26).mean()),mean_entry_depth=float(amount[entry].mean()),
                donor_in_prints=[float(donor[126:193,x:x+78].sum()/16) for x in (326,474)],
                supplied=state["supplied"],balance_error=state["balance_error"]))
            assert abs(state["balance_error"])<4e-6*state["supplied"]
        if label=="recommended":
            Image.frombytes("RGB",(w,h),data).save(OUT/"Oil-flat.png")
        return dict(strokes=records,decoded_sha256=hashlib.sha256(data).hexdigest())


if __name__=="__main__":
    OUT.mkdir(parents=True,exist_ok=True)
    source=json.loads(STUDY.read_text())
    modes=("recommended","quarter red load","twice crossing speed","wipe after crossing","historical aging")
    result={label:run(label,source) for label in modes}
    wet=result["recommended"]["strokes"]
    assert wet[1]["contrast_fraction_in_entry"]>.5
    assert wet[1]["donor_in_prints"]==[0,0] and min(wet[-1]["donor_in_prints"])>0
    assert result["wipe after crossing"]["strokes"][-1]["donor_in_prints"]==[0,0]
    save(OUT/"operating-checks.json",dict(kernel=NATIVE_ID,config_sha256=hashlib.sha256(STUDY.read_bytes()).hexdigest(),cases=result))
