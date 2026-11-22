"""Separate source storage from its delivery at the following two contacts."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

import numpy as np

from carry import balances
from engine import Engine, HAIR_FIELDS, NATIVE_ID
from material_grid import regrid
from relative_bridges import arm, instrument, profile, receiver_actions, ROOT
from rework_trials import save


STORES = ("tip", "belly", "skin", "pocket")
STEPS = ((4,1.), (4,.5), (8,1.))
MODES = ("Oil-fast crossing", "Spacing during crossing")


def brush_state(brush):
    hair = np.asarray(brush.hair_states("flat"), dtype=np.float64).reshape(-1,len(HAIR_FIELDS))
    return dict(geometry=hair[:,:6].tolist(), amount=hair[:,6::2].tolist(), donor=hair[:,7::2].tolist())


def replay(study, prefix, mode, source, step):
    series = []
    with Engine(study) as brush:
        for action in study["actions"][:prefix]:
            brush.apply(action)
        arm(brush,mode,step)
        brush.apply(study["actions"][prefix])
        leaving = brush_state(brush)
        if source is not None:
            assert brush.lib.bp_begin_store_origin(brush.handle,brush.brushes["flat"],STORES.index(source),1)
        arm(brush,0,step)
        read = balances(brush,None,False)
        for action in study["actions"][prefix+1:prefix+3]:
            brush.apply(action)
            flow,held,stores = balances(brush,None,True)
            assert abs(flow["balance_error"])<.02
            series.append(dict(**flow,held=held["flat"],remaining_in=stores["flat"],
                               depth=sha256(brush.surface("amount")).hexdigest(),
                               rgb=sha256(brush.pixels()[2]).hexdigest()))
    return dict(leaving=leaving,tracked=read[1]["flat"],next=series)


def measure(doc,prefix,step):
    result = {}
    for mode,title in zip((0,2),MODES):
        whole = replay(doc,prefix,mode,None,step)
        stores = {store:replay(doc,prefix,mode,store,step) for store in STORES}
        per_store = {}
        pigment = np.array(whole["leaving"]["donor"]).sum(axis=0)
        volume = np.array(whole["leaving"]["amount"]).sum(axis=0)
        accounted = np.zeros((2,2))
        for idx,(key,value) in enumerate(stores.items()):
            incoming = value["tracked"]
            np.testing.assert_allclose(incoming,pigment[idx],rtol=0,atol=4e-6)
            per_store[key] = dict(concentration=incoming/volume[idx] if volume[idx] else None,
                                  paint=volume[idx], incoming=incoming, prints=[])
            for i,(stage,actual) in enumerate(zip(value["next"],whole["next"])):
                assert stage["rgb"]==actual["rgb"] and stage["depth"]==actual["depth"]
                data = {k:stage[k] for k in ("deposited","picked_up","held","remaining_in","balance_error")}
                accounted[i] += [data["deposited"],data["held"]]
                per_store[key]["prints"].append(data)
        truth = [[stage["deposited"],stage["held"]] for stage in whole["next"]]
        np.testing.assert_allclose(accounted,truth,rtol=0,atol=.00015)
        result[title] = dict(actual=whole, source=per_store)
        print(step,title,"stores (incoming, first, second)",
              {k:tuple(round(n,4) for n in (v["incoming"],*(s["deposited"] for s in v["prints"])))
               for k,v in per_store.items()},flush=True)
    return result


def main(output):
    doc = json.loads((ROOT/"studies/artist-flat.json").read_text())
    doc.pop("leveling")
    profile(doc)
    doc["actions"] = doc["actions"][:5]+receiver_actions(doc)
    result = dict(native=NATIVE_ID, mode="matched crossing and ordinary prints", trials={})
    with instrument():
        for grid,step in STEPS:
            result["trials"][f"{grid}:{step:g}"] = measure(regrid(doc,grid),4,step)
            save(output,result)

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    main(parser.parse_args().output)
