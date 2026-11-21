"""Registered wet-oil checks against the prior metered release on identical gestures."""
import argparse
from pathlib import Path
import tempfile
import numpy as np

from preparation import FEED, OUT, PLAN_DATA, SETTINGS, donor_selection, engine, experiment, selection, study
from crossing_trials import compare


def run(scale, mode):
    fraction = selection() if mode == "common" else donor_selection()
    receiver = fraction if mode == "common" else 0
    marks = PLAN_DATA["regression_marks" if scale == 2 else "scale_marks"]
    def pair_documents(pair,fit,scale):
        revised=study(pair,fit,scale,fraction,receiver)
        if mode=="film":
            revised["wet_exchange"]="coated_contact"
        return study(pair,fit,scale,0,0), revised
    with experiment.archive() as archive, tempfile.TemporaryDirectory() as tmp:
        rows = [compare(archive,i,experiment.fitted(),scale,Path(tmp),SETTINGS,mode,
                        studies=pair_documents,baseline=FEED/"evidence/discharge",output=OUT) for i in marks]
    summary = {}
    for section in ("near","far"):
        summary[section] = {metric: {label: float(np.mean([r[section][metric][label] for r in rows]))
                                      for label in rows[0][section][metric]}
                            for metric in ("blue","mae","amount","tracer","donor_volume_fraction")}
    summary["donor_rms"] = {k: float(np.mean([r["donor_rms"][k] for r in rows])) for k in ("before","after")}
    tails = [r["path"][-1]["pale"] for r in rows if r["path"][-1]["samples"]]
    summary["pale_ending"] = {k:float(np.mean([t[k] for t in tails])) for k in tails[0]}
    experiment.save(OUT/f"{mode}-crossings-{scale}x.json",dict(kernel=engine.NATIVE_ID,marks=marks,scale=scale,
                    donor_fraction=fraction,receiver_fraction=receiver,original_six_fields_reproduced=True,means=summary,rows=rows))
    print(scale,summary,flush=True)


if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("scale",type=int,choices=(1,2,4))
    p.add_argument("--mode",choices=("common","donor","film"),default="film")
    args=p.parse_args()
    run(args.scale,args.mode)
