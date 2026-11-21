"""Select the blue brush preparation solely from the original donor image bins."""
import json
from pathlib import Path
import numpy as np

from preparation import OUT, PLAN_DATA, engine, experiment, selection, study
from paired import trial


def run():
    selection()
    common = json.loads((OUT/"fit.json").read_text())
    options = PLAN_DATA["coating_fractions"]
    def choose(rows):
        return min(options,key=lambda f:np.mean([r["lengths"][str(f)]["donor_mse"] for r in rows]))
    dev = common["development"]
    chosen = choose(dev)
    rows = {}
    coated_rows = {}
    with experiment.archive() as archive:
        for name, ids in (("development",PLAN_DATA["fit_marks"]),("reserved_red",PLAN_DATA["reserved_red_marks"])):
            rows[name] = [trial(archive,i,experiment.fitted(),sorted({0,chosen}),
                                 candidate=lambda pair,fit,f:study(pair,fit,2,f,0)) for i in ids]
            coated_rows[name] = [trial(archive,i,experiment.fitted(),[chosen],
                                  candidate=lambda pair,fit,f:dict(study(pair,fit,2,f,0),wet_exchange="coated_contact")) for i in ids]
    summary = {name:{mode:{field:float(np.sqrt(np.mean([r["lengths"][str(f)][field] for r in records])))
                     for field in ("donor_mse","wake_mse","joint")} for mode,f in (("before",0),("after",chosen))}
               for name,records in rows.items()}
    for name, records in coated_rows.items():
        summary[name]["coated_contact"]={field:float(np.sqrt(np.mean([r["lengths"][str(chosen)][field] for r in records])))
                                        for field in ("donor_mse","wake_mse","joint")}
    experiment.save(OUT/"donor-fit.json",dict(kernel=engine.NATIVE_ID,selected=chosen,
        design_sha256=experiment.sha(Path(__file__).with_name("donor-design.json")),
        common_fit_sha256=experiment.sha(OUT/"fit.json"),leave_one_out={r["mark"]:choose([v for v in dev if v is not r]) for r in dev},
        rms=summary,rows=rows,coated_contact=coated_rows))
    print(chosen,summary,flush=True)


if __name__=="__main__":
    run()
