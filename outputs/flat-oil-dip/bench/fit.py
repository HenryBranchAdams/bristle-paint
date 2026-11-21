"""Fit on four marks and evaluate the choice on four separately reserved marks."""
import numpy as np

from preparation import FEED_FIT, OUT, PLAN, PLAN_DATA, engine, experiment, study
from paired import trial


def run():
    options = PLAN_DATA["coating_fractions"]
    fixed = experiment.fitted()
    def candidate(pair, fit, fraction):
        return study(pair, fit, 2, fraction, fraction)
    def choose(rows):
        return min(options, key=lambda f: np.mean([r["lengths"][str(f)]["joint"] for r in rows]))
    with experiment.archive() as archive:
        train = [trial(archive,i,fixed,options,candidate=candidate) for i in PLAN_DATA["fit_marks"]]
        best = choose(train)
        omissions = {str(r["mark"]): choose([s for s in train if s is not r]) for r in train}
        reserve = [trial(archive,i,fixed,sorted({0,best}),candidate=candidate) for i in PLAN_DATA["reserved_red_marks"]]
    groups = {}
    for name, rows in (("development",train),("reserved_red",reserve)):
        groups[name] = {key: {field: float(np.sqrt(np.mean([r["lengths"][str(f)][field] for r in rows])))
                              for field in ("donor_mse","wake_mse","joint")} for key,f in (("before",0),("after",best))}
    experiment.save(OUT/"fit.json",dict(kernel=engine.NATIVE_ID, protocol_sha256=experiment.sha(PLAN),
        feed_sha256=experiment.sha(FEED_FIT), selected=best, leave_one_out=omissions, rms=groups,
        development=train, reserved_red=reserve))
    print(best, groups, flush=True)


if __name__ == "__main__":
    run()
