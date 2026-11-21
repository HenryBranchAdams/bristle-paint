"""Vary gesture sampling independently of native resolution on one continuous wet crossing."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

import numpy as np

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"agent"))
from engine import Engine,NATIVE_ID,png
from pose_clock import prepare_study
sys.path.insert(0,str(ROOT.parent/"pickup-film/bench"))
import smudges

WIDTH,HEIGHT=275,155
DURATION=1.2
RATES=(15,30,60,120,240,480)


def smooth(x):
    v=np.clip(x,0,1)
    return v*v*(3-2*v)


def curve(u):
    swing=np.sin(2*np.pi*u)*np.sin(np.pi*u)
    return np.column_stack((u*1000*DURATION,49+172*u,78+12*swing,
        .84*smooth(u/.14)*smooth((1-u)/.25),90-50*smooth((u-.47)/.38),.18*swing))


def make_study(poses,scale):
    settings=json.loads((ROOT/"agent/studies/ridge-crossing.json").read_text())["leveling"]
    doc=dict(format="bristle-paint/1",seed=845,open_seconds=18,leveling=settings,
        canvas=dict(width=WIDTH,height=HEIGHT,support="primed_canvas",paper="#eee9da"),
        brushes=dict(donor=40,receiving=32),
        actions=[dict(op="load",brush="donor",amount=.8,color="#2638af",tracer=1),
                 dict(op="stroke",brush="donor",points=[[0,81,18,0,0],[50,81,30,.85,0],
                                                        [340,81,126,.85,0],[390,81,139,0,0]]),
                 dict(op="wipe",brush="receiving"),dict(op="stroke",brush="receiving",points=poses.tolist())])
    return smudges.scale_doc(doc,scale,True)


def render(poses,scale,clock):
    doc=make_study(poses,scale)
    prep=None
    if clock is not None:
        doc,receipt=prepare_study(doc,clock)
        prep=receipt["strokes"][-1]
    with Engine(doc) as e:
        for action in doc["actions"][:-1]:
            e.apply(action)
        base=smudges.raster(e,[0,0,WIDTH,HEIGHT],scale)
        e.apply(doc["actions"][-1])
        image=smudges.raster(e,[0,0,WIDTH,HEIGHT],scale)
        tag=np.asarray(e.surface("tracer"),dtype=float).reshape(HEIGHT,scale,WIDTH,scale).mean(axis=(1,3))
        amt=np.asarray(e.surface("amount"),dtype=float).reshape(HEIGHT,scale,WIDTH,scale).mean(axis=(1,3))
        stats=e.stats()
        raster_hash=hashlib.sha256(png(e.pixels())).hexdigest()
    return dict(image=image,base=base,tag=tag,amount=amt,stats=stats,sha=raster_hash,preparation=prep)


def differences(result,ref):
    tag,base=result["tag"],result["base"]
    rect=np.s_[42:115,110:230]
    now=tag[rect]
    original=ref["tag"][rect]
    signal=abs(result["image"]-base).max(axis=2)[rect]
    reference=abs(ref["image"]-ref["base"]).max(axis=2)[rect]
    pick=result["stats"]["tracer"]["last_picked_up"]
    pick_ref=ref["stats"]["tracer"]["last_picked_up"]
    return dict(receiver_pickup=pick,relative_pickup_difference=(pick-pick_ref)/pick_ref,
        downstream_tag=float(now.sum()),relative_downstream_material_l1=float(abs(now-original).sum()/original.sum()),
        four_count_edge_disagreement=float(np.count_nonzero((signal>=4)^(reference>=4)) /
                                          np.count_nonzero((signal>=4)|(reference>=4))),
        mean_absolute_rgb_counts=float(abs(result["image"][rect]-ref["image"][rect]).mean()),
        rgb_sha256=result["sha"],material_balance_error=result["stats"]["balance_error"])


def run(out,scale,extended,clock):
    out.mkdir(parents=True,exist_ok=True)
    rates=RATES+(960,1920,3840) if extended else RATES
    highest=rates[-1]
    fine=curve(np.linspace(0,1,round(DURATION*highest)+1))
    ref=render(fine,scale,clock)
    np.savez_compressed(out/f"reference-{scale}x.npz",amount=ref["amount"],tag=ref["tag"],
                        image=ref["image"].astype("u1"),before=ref["base"].astype("u1"))
    checks=[]
    dense=curve(np.linspace(0,1,8193))
    previous=None
    for rate in rates:
        poses=curve(np.linspace(0,1,round(DURATION*rate)+1))
        result=ref if rate==highest else render(poses,scale,clock)
        interp=np.column_stack([np.interp(dense[:,0],poses[:,0],poses[:,i]) for i in range(1,6)])
        geo=np.abs(interp-dense[:,1:])
        check=differences(result,ref)
        if clock is not None:
            check["preparation"]=result["preparation"]
        if previous is not None:
            adjacent=differences(previous,result)
            check["previous_rate_vs_this_downstream_l1"]=adjacent["relative_downstream_material_l1"]
            check["previous_rate_vs_this_edge_disagreement"]=adjacent["four_count_edge_disagreement"]
        previous=result
        check.update(rate_hz=rate,pose_count=len(poses),max_path_error_material_units=float(np.hypot(geo[:,0],geo[:,1]).max()),
                     max_pressure_error=float(geo[:,2].max()),max_angle_error_deg=float(geo[:,3].max()))
        checks.append(check)
        if rate==30:
            # Exact same piecewise-linear command, with an extra point halfway
            # through each segment. Only the encoding changes.
            subdivided=np.empty((2*len(poses)-1,6))
            subdivided[::2]=poses
            subdivided[1::2]=.5*(poses[1:]+poses[:-1])
            repeat=render(subdivided,scale,clock)
            exact=(repeat["sha"]==result["sha"] and repeat["stats"]==result["stats"] and
                   np.array_equal(repeat["amount"],result["amount"]) and np.array_equal(repeat["tag"],result["tag"]))
            assert exact, "subdividing a piecewise linear pose path changed the replay"
            if scale==1:
                (out/"crossing-30hz.json").write_text(json.dumps(make_study(poses,1),indent=2)+"\n")
    (out/f"sampling-{scale}x.json").write_text(json.dumps(dict(kernel=NATIVE_ID,native_scale=scale,
        reference_hz=highest,prepared_clock_hz=clock,reference_is_continuum_limit=False,exact_linear_subdivision=exact,
        material_region_xywh=[110,42,120,73],trials=checks),indent=2,allow_nan=False)+"\n")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    parser.add_argument("--scale",type=int,choices=(1,2,4),required=True)
    parser.add_argument("--extended",action="store_true",help="also probe 960, 1920 and 3840 Hz")
    parser.add_argument("--clock",type=float,help="prepare all gestures with the public common-clock transform")
    a=parser.parse_args()
    run(a.output,a.scale,a.extended,a.clock)
