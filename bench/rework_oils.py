"""Compare the fixed-depth reworking law on the same two-pass photographed crossings."""
import argparse
import json
from pathlib import Path
import sys
import tempfile
import numpy as np
from rework_trials import DIP, OUT, REWORK, ROOT, NATIVE_ID, save
sys.path.insert(1,str(DIP/"bench"))
from preparation import PLAN_DATA, donor_selection, experiment, study
from crossing_trials import compare
from paired import trial


def pair_docs(pair,fit,scale):
    before=dict(study(pair,fit,scale,donor_selection(),0),wet_exchange="coated_contact")
    return before,dict(before,wet_rework=REWORK)


def run(scale):
    marks=PLAN_DATA["regression_marks" if scale==2 else "scale_marks"]
    fit=experiment.fitted()
    with experiment.archive() as z,tempfile.TemporaryDirectory() as temp:
        rows=[compare(z,i,fit,scale,Path(temp),None,"rework",studies=pair_docs,baseline=DIP/"evidence/film",output=OUT)
              for i in marks]
        reserved=[]
        if scale==2:
            reserved=[trial(z,i,fit,[0,1],candidate=lambda p,f,mode:pair_docs(p,f,2)[mode]) for i in PLAN_DATA["reserved_red_marks"]]
    summary={s:{k:{v:float(np.mean([r[s][k][v] for r in rows])) for v in rows[0][s][k]} for k in ("blue","mae","tracer","amount")}
             for s in ("near","far")}
    pool=[r["path"][-1]["pale"] for r in rows if r["path"][-1]["samples"]]
    summary["pale_ending"]={k:float(np.mean([r[k] for r in pool])) for k in pool[0]}
    if reserved:
        summary["four_reserved_wake_rms"]={key:float(np.sqrt(np.mean([r["lengths"][idx]["wake_mse"] for r in reserved])))
                                          for idx,key in (("0","before"),("1","after"))}
    save(OUT/f"oil-{scale}x.json",dict(kernel=NATIVE_ID,scale=scale,means=summary,rows=rows,reserved=reserved))
    print(scale,summary["far"],flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("scale",type=int,choices=(1,2,4))
    run(p.parse_args().scale)
