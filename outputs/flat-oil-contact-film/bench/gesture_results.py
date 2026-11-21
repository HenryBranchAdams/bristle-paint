"""Summarize the A–F controls and check paint inventories for each completed render scale."""
import json
from pathlib import Path
import sys

import numpy as np

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"agent"))
from engine import NATIVE_ID


def read(root,name,scale):
    return json.loads((root/f"{scale}x"/f"{name}-{scale}x.json").read_text())


def run():
    result=[]
    base=ROOT.parent/"flat-oil-color-texture/evidence/roadmap"
    new=ROOT/"evidence/roadmap"
    for scale in (1,2,4):
        group={k:read(new,k,scale) for k in ("pulls","depletion","rest","landings")}
        assert all(d["kernel"]==NATIVE_ID and d["scale"]==scale for d in group.values())
        old={k:read(base,k,scale) for k in group}
        def fields(data):
            for k in data["pulls"]["pulls"].values():
                yield k
            yield data["depletion"]["no_reload"]
            yield from data["rest"]["rest"]
            for stages in data["landings"]["cases"].values():
                yield from stages
        list_of_fields=list(fields(group))
        worst=max(abs(r[k])/max(1,abs(r["remaining_brush"])+abs(r["paint_on_canvas"]))
            for k in ("paint_error","donor_error") for r in list_of_fields)
        assert worst<5e-6
        cases=group["landings"]["cases"]
        for k in ("absent","wipe","set"):
            assert max(abs(cases[k][-1][field]) for field in ("first_landing","second_landing"))<1e-7
        transfer={k:{label:[data["landings"]["cases"][k][-1][f] for f in ("first_landing","second_landing")]
                     for label,data in (("before",old),("after",group))} for k in ("wet","skim")}
        for case in transfer.values():
            assert min(case["after"])>0
        with np.load(new/f"{scale}x"/f"rest-{scale}x.npz") as a,np.load(base/f"{scale}x"/f"rest-{scale}x.npz") as b:
            assert set(a.files)==set(b.files)
            rests_equal=all(np.array_equal(a[n],b[n]) for n in a.files)
        same_straight = group["pulls"]["pulls"] == old["pulls"]["pulls"]
        same_depletion = group["depletion"]["no_reload"] == old["depletion"]["no_reload"]
        same_contact = {
            name: case["samples"] == old["pulls"]["contacts"][name]["samples"]
            for name, case in group["pulls"]["contacts"].items()
        }
        assert same_straight and same_depletion and rests_equal, f"Single-color or resting paint changed at {scale}×"
        assert same_contact["pressure_and_lift"], f"Pressure and lift contact changed at {scale}×"
        result.append(dict(scale=scale,peak_relative_paint_or_donor_balance_error=worst,
            same_fresh_straight_deposits=same_straight, identical_contact_samples=same_contact,
            same_depletion_series=same_depletion,
            rest_arrays_at_all_sample_times_identical=rests_equal,both_donor_landings=transfer,
            no_donor_controls=["absent","wipe","set"]))
    (ROOT/"evidence/gesture-checks.json").write_text(json.dumps(dict(kernel=NATIVE_ID,records=result),indent=2)+"\n")


if __name__=="__main__":
    run()
