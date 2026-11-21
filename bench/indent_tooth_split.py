"""Separate the working tooth scale from the assumed normal indentation."""
import argparse
from copy import deepcopy
import ctypes as ct
import json
from pathlib import Path

import numpy as np

from indent_sensitivity import trial
from relief_displacement import kernel
from rolling_withdrawal import setup, control
from contact_delivery import extend_body, gesture, start
from flick_loading import stocks
from lift_gesture_replay import receiver_actions
from oil_sheet_reference import interval, PHASES
from second_pull import study
from support_handoff import check_ledger
from track_takeover import travel
from wet_tile import Engine, NATIVE_ID, ROOT, save

OUT = ROOT / "outputs/paint-physics/evidence/indent-sensitivity"
HOOKS=[
    ("struct Engine {", "static float tooth_trial_um=0;\nstruct Engine {"),
    ("return full_indent_um > 0 ? unit(float(.5 + free_surface_um(c) / full_indent_um)) : c.tooth;",
     "return full_indent_um > 0 ? unit(float(.5 + free_surface_um(c) / (tooth_trial_um>0 ? tooth_trial_um : full_indent_um))) : c.tooth;"),
]
ABI='extern "C" void test_tooth_scale(float microns) {tooth_trial_um=microns;}'


def compare(output):
    context=setup("prepared",False)
    doc,load,follow,path,width,span,rect,_,scale=context
    action=control(path,width,"turn",0)
    left,right=interval(span,PHASES["late"])
    late=(left,0,right-left,100)
    cases=((500,500),(500,180),(180,500),(180,180))
    target=None
    records=[]
    with kernel(ABI,HOOKS) as lib:
        lib.test_tooth_scale.argtypes=[ct.c_float]
        lib.test_tooth_scale.restype=None
        for indent,tooth in cases:
            lib.test_tooth_scale(tooth)
            doc["canvas"]["ground_map"]["full_indent_um"]=indent
            def charge(p):
                with Engine(doc) as b:
                    b.apply(dict(load,amount=p))
                    return stocks(b).sum()
            def dosage(p):
                total=charge(p)
                with Engine(doc) as b:
                    start(b,load,"Wipe left",total)
                    b.apply(action)
                    return float(np.asarray(b.surface("amount",late)).mean() *
                                 b.config["canvas"]["ground_map"]["paint_unit_um"])
            p=.36 if (indent,tooth)!=(180,180) else .374
            amount=dosage(p)
            fit=[(p,amount)]
            if target is None:
                target=amount
            if abs(amount/target-1)>.004:
                lo,hi=.285,.40
                fit.extend((standing,dosage(standing)) for standing in (lo,hi))
                if fit[-2][1]<=target<=fit[-1][1]:
                    for _ in range(10):
                        midpoint=(lo+hi)*.5
                        q=dosage(midpoint)
                        fit.append((midpoint,q))
                        if abs(q/target-1)<.003:
                            break
                        if q<target:lo=midpoint
                        else:hi=midpoint
                p,amount=min(fit,key=lambda entry:abs(entry[1]-target))
            assert abs(amount / target - 1) <= .004, (indent, tooth, amount, target)
            row,_,_=trial(doc,action,follow,charge(p),scale,indent,p)
            region=row["regions"]["late"]
            records.append(dict(tooth_scale_um=tooth,fit=fit,**row))
            print(indent,tooth,"retained",p,"dose",amount,
                  "thick",region["translated_center"]["common_thresholds"]["5"]["runs"]["median"],
                  "strong",region["translated_chroma"]["strong_75"]["coverage"],
                  "direct",row["regions_meta"]["late"]["transfer_net"]["runs"]["median"],
                  "support",row["regions_meta"]["late"]["contacts"]["minimum_supported"],
                  [r["deposit"] for r in row["landings"]],flush=True)
    save(output/"tooth-split.json",dict(kernel=NATIVE_ID,late_target_um=target,rows=records))


def dry(lib, settings):
    rows=[]
    for wipe,pressure in (("Even",.20),("Loaded",.58)):
        doc,_=study(.86,"prepared")
        load=doc["actions"][0]
        later=[gesture(a,pressure) for a in deepcopy(doc["actions"][2:4])]
        extend_body(doc)
        stroke=travel(doc["actions"][1],pressure,"straight",1)
        for value in settings:
            with Engine(doc) as brush:
                brush.apply(dict(load,amount=.20))
                target=stocks(brush).sum()
            with Engine(doc) as brush:
                lib.test_tooth_scale(value)
                start(brush,load,wipe,target)
                deposits=[]
                for a in (stroke,*later):
                    brush.apply(a)
                    state=brush.stats()
                    check_ledger(brush)
                    deposits.append(state["last_stroke"])
                rows.append(dict(wipe=wipe,tooth_scale_um=value,strokes=deposits))
                print(wipe,value,[x["deposited"] for x in deposits],flush=True)
    return rows

def wet(lib,settings):
    doc=json.loads((ROOT/"studies/artist-flat.json").read_text())
    rows=[]
    prefix=None
    for value in settings:
        lib.test_tooth_scale(500)
        with Engine(doc) as brush:
            for action in doc["actions"][:4]:
                brush.apply(action)
            raster=brush.surface("amount")
            if prefix is None:
                prefix=raster
            assert raster==prefix
            lib.test_tooth_scale(value)
            out=[]
            for action in (doc["actions"][4],*receiver_actions(doc)):
                brush.apply(action)
                check_ledger(brush)
                state=brush.stats()
                out.append(dict(stroke=state["last_stroke"],tracer=state["tracer"],error=state["balance_error"]))
            rows.append(dict(tooth_scale_um=value,strokes=out))
            print("wet",value,[(x["stroke"]["deposited"],x["tracer"]["last_deposited"]) for x in out],flush=True)
    return rows

def controls(output):
    with kernel(ABI, HOOKS) as lib:
        lib.test_tooth_scale.argtypes = [ct.c_float]
        lib.test_tooth_scale.restype = None
        settings = (500, 180)
        result = dict(kernel=NATIVE_ID, full_indent_um=500, dry=dry(lib, settings), wet=wet(lib, settings))
    save(output / "tooth-controls.json", result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUT)
    parser.add_argument("--controls", action="store_true", help="run fixed-charge and wet receiver checks")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    (controls if args.controls else compare)(args.output)
