"""Compare a minimum conducting film through one shared wet-stripe prefix and two prints."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from counterweight_tooth import difference
from group_release_replay import profile
from lift_gesture_replay import receiver_actions
from material_grid import regrid
from pressure_tolerance_replay import ledger
from terminal_lift import trace, routes
from wet_tile import Engine, NATIVE_ID, ROOT, save


THRESHOLDS = (0., .1, 1.)
PRINTS = ((282, 119, 156, 77),(438, 204, 156, 77))
CROSS = (10, 58, 280, 108)
FIELDS = ("amount", "tracer", "mobile", "free_surface_um")


def scaled(crop, scale):
    return tuple(v*scale for v in crop)


def collect(brush):
    w,h,raw = brush.pixels()
    return {name:np.asarray(brush.surface(name)).reshape(h,w) for name in FIELDS} | {
        "rgb":np.frombuffer(raw,np.uint8).reshape(h,w,3),
    }


def prefix(brush):
    state=collect(brush)
    state["brush"]=np.asarray(brush.hair_states("flat"))
    return {k:sha256(v).hexdigest() for k,v in state.items()}


def arm(brush,threshold,actions,scale,before):
    assert prefix(brush)==before
    brush.lib.bp_min_conducting_film(brush.handle,threshold)
    assert prefix(brush)==before
    crops=[scaled(c,scale) for c in PRINTS]
    records=[]
    for i,geometry in enumerate(actions,1):
        if i>1:
            base=collect(brush)["amount"]
        tape=trace(brush,geometry,None)
        if i>1:
            assert not base[tape["y"],tape["x"]].any()
        stats=brush.stats()
        inventory=brush.brush_inventory("flat")["stores"]
        materials=ledger(brush,stats)
        route=routes(tape)
        custody=[float(np.asarray(brush.surface("tracer",c)).sum(dtype=float)/brush.pixels_per_unit**2) for c in crops]
        assert abs(materials["balance_error"])<.004 and abs(materials["tagged"]["balance_error"])<.004
        for kind, values in (("volume", stats["last_stroke"]),("donor",stats["tracer"])):
            volume=route[kind]
            detect=[volume["pickup"],sum(q for route,q in volume.items() if route!="pickup")]
            keys=("picked_up","deposited") if kind=="volume" else ("last_picked_up","last_deposited")
            np.testing.assert_allclose(detect,[values[k] for k in keys],rtol=0,atol=.002)
        keys=("picked_up","deposited","displaced_volume","displaced_donor","lift_film_deposited")
        records.append(dict(stroke={k:stats["last_stroke"][k] for k in keys},tracer=dict(
            picked_up=stats["tracer"]["last_picked_up"], deposited=stats["tracer"]["last_deposited"]),
            route=route, ledger=materials, stores=inventory, donor_in_print_lanes=custody))
    assert records[0]["donor_in_print_lanes"]==[0.,0.]
    assert records[1]["donor_in_print_lanes"][1]==0.
    final=collect(brush)
    return dict(final_hashes={k:sha256(v).hexdigest() for k,v in final.items()},steps=records),final


def fork(brush,threshold,actions,scale,expected,output):
    tag=str(threshold)
    receipt=output/f"arm-{tag}.json"
    data=output/f"arm-{tag}.npz"
    pid=os.fork()
    if pid==0:
        try:
            row,final=arm(brush,threshold,actions,scale,expected)
            save(receipt,row)
            np.savez(data,**final)
        except BaseException:
            import traceback
            traceback.print_exc()
            os._exit(1)
        os._exit(0)
    parent,status=os.waitpid(pid,0)
    if status:
        raise RuntimeError(f"threshold {threshold:g} failed ({status})")
    out=dict(np.load(data))
    row=json.loads(receipt.read_text())
    data.unlink()
    receipt.unlink()
    return row,out


def compare(scale,output):
    doc=json.loads((ROOT/"studies/artist-flat.json").read_text())
    doc["actions"]=[*doc["actions"][:5],*receiver_actions(doc)]
    doc.pop("leveling")
    doc["wet_rework"].pop("swept_pressure_um",None)
    doc["wet_rework"].pop("min_conducting_film_um",None)
    profile(doc)
    if scale!=1:
        doc=regrid(doc,8)
    result,images={},{}
    with Engine(doc) as brush:
        for action in doc["actions"][:4]:
            brush.apply(action)
        tokens=prefix(brush)
        for threshold in THRESHOLDS:
            first,images[str(threshold)]=fork(brush,threshold,doc["actions"][4:],scale,tokens,output)
            second,_=fork(brush,threshold,doc["actions"][4:],scale,tokens,output)
            assert first==second
            result[str(threshold)]=first
    before=images["0.0"]
    material={}
    for threshold in THRESHOLDS[1:]:
        test=images[str(threshold)]
        material[str(threshold)]={"rgb":difference(before["rgb"],test["rgb"])}
        for name in FIELDS:
            delta=np.abs(before[name].astype(float)-test[name])
            unit=1 if name=="free_surface_um" else doc["canvas"]["ground_map"]["paint_unit_um"]
            material[str(threshold)][name]=dict(maximum_delta_um=float(delta.max()*unit),
                                              mean_delta_um=float(delta.mean()*unit))
    labels = ("Wet crossing", "First clean print", "Second clean print")
    crops=[scaled(c,scale) for c in (CROSS,*PRINTS)]
    advance=max(c[2] for c in crops)+12
    page=Image.new("RGB",(3*advance+10,sum(c[3]+28 for c in crops)+10),"#f6f3eb")
    draw=ImageDraw.Draw(page)
    height=0
    for label,(x0,y0,w,h) in zip(labels,crops):
        for i,floor in enumerate(THRESHOLDS):
            x=8+i*advance
            draw.text((x,height+4),f"{label} / {floor:g} µm",fill="#252643")
            image=Image.fromarray(images[str(floor)]["rgb"][y0:y0+h,x0:x0+w])
            page.paste(image,(x,height+22))
        height+=h+28
    page.save(output/f"carry-{50//scale}um.png")
    return dict(pitch_um=50/scale,common_prefix_digests=tokens,variants=result,changes=material)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("output",type=Path)
    a=p.parse_args()
    a.output.mkdir(parents=True,exist_ok=True)
    save(a.output/"carry.json",dict(native=NATIVE_ID,pressure_solver="fast",
        tip_transfer="local_relief",geometry="endpoint pressure, same live branch after action 4",
        results=[compare(scale,a.output) for scale in (1,2)]))
