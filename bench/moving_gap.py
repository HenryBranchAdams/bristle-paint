"""Exercise the gap-constrained native solver with a press and recorded brush paths."""
import ctypes
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from live_squeeze import run as crossing
from rework_trials import Engine, ROOT, save
from relief_displacement import fourth_pull, kernel
from engine import ENGINE_ID, NATIVE_ID

OUT=ROOT/"outputs/paint-physics/evidence/moving-gap"


def puddles(lib):
    lib.trial_puddle_gap.argtypes=lib.trial_puddle.argtypes
    lib.trial_puddle_gap.restype=None
    reference=json.loads((OUT.parent/"relief-displacement/gap-projection.json").read_text())
    rows=[]
    for target in reference:
        out=(ctypes.c_double*8)()
        lib.trial_puddle_gap(target["scale"],target["steps"],out,None)
        assert abs(out[2]-target["radius_99"])<1e-5 and out[4]==0
        assert max(abs(v) for v in out[6:])<1e-5
        rows.append(dict(scale=target["scale"],steps=target["steps"],radius_99=out[2],
                         expected_radius_99=target["expected_radius_99"],outside_plate_fraction=out[4],
                         volume_error=out[6],pigment_error=out[7]))
    return rows


def no_failure(stats):
    counts=stats["gap_steps"]
    assert counts["sealed"]==counts["unconverged"]==0, counts


def dry_trials(lib):
    rows=[]
    selected={}
    for load in ("stock","quarter load"):
        for scale in (1,2,4):
            for mode in ("stock","still","gap"):
                row,images=fourth_pull(lib,load,mode,scale=scale,aligned=True)
                if mode=="gap":
                    no_failure(row["stroke"])
                    repeat,_=fourth_pull(lib,load,mode,split=True,scale=scale,aligned=True)
                    assert row==repeat
                if load=="quarter load" and scale==4:
                    selected[mode]=images
                rows.append(dict(load=load,scale=scale,mode=mode,**row))
            assert rows[-1]["incoming"]==rows[-2]["incoming"]==rows[-3]["incoming"]
    sheet=Image.new("RGB",(850,415),"white")
    draw=ImageDraw.Draw(sheet)
    draw.text((12,8),"Fourth pull from one quarter load   |   identical incoming tuft   |   8 x 1.8 mm native crop",fill="black")
    for i,(mode,label) in enumerate((("still","Direct deposits"),("stock","Current pressure"),("gap","Moving bristle gap"))):
        rgb,bare=selected[mode]
        y=36+i*124
        draw.text((12,y),label,fill="black")
        draw.text((430,y),f"Exposed ground: {bare.sum()} of {bare.size} cells",fill="black")
        mask=np.where(bare[:,:,None],np.array([38,53,69]),np.array([243,241,232])).astype(np.uint8)
        for x,field in ((12,rgb),(430,mask)):
            sheet.paste(Image.fromarray(field).resize((320,72),Image.Resampling.NEAREST),(x,y+20))
    sheet.save(OUT/"Dry-tracks.png")
    return rows


def normal_study():
    study=json.loads((ROOT/"studies/oil-flat.json").read_text())
    result={}
    for mode in ("pressure","gap"):
        study["wet_rework"]["squeeze_routing"]=mode
        with Engine(study) as b:
            rows=[]
            for action in study["actions"]:
                b.apply(action)
                if action["op"]=="stroke":
                    stats=b.stats()
                    if mode=="gap": no_failure(stats["last_stroke"])
                    assert abs(stats["balance_error"])<4e-6*stats["supplied"]
                    rows.append(stats)
            w,h,pixels=b.pixels()
            Image.frombytes("RGB",(w,h),pixels).save(OUT/f"Oil-flat-{mode}.png")
            result[mode]=dict(strokes=rows,pixel_sha256=hashlib.sha256(pixels).hexdigest())
    save(OUT/"gap-study.json",study)
    return result


def ridge_sweeps(lib):
    lib.trial_moving_ridge.argtypes=[ctypes.c_int]*4+[ctypes.c_float]*2+[ctypes.POINTER(ctypes.c_double)]
    lib.trial_moving_ridge.restype=None
    trials=[]
    for scale in (1,2,4):
        for mode in (0,1):
            for intervals in (2,4,8):
                for film,crest in ((.1,20.),(1.,20.),(1.,0.)):
                    for mirror in (False,True):
                        out=(ctypes.c_double*7)()
                        lib.trial_moving_ridge(scale,intervals,mode,mirror,film,crest,out)
                        assert max(abs(v) for v in out[3:])<1e-5
                        trials.append(dict(scale=scale,mode=("gap" if mode else "pressure"),
                                           steps_per_mm=intervals*5,wet_um=film*40,crest_um=crest,mirror=mirror,
                                           centroid_shift_mm=out[0],across_crest_fraction=out[1],
                                           beyond_foot_fraction=out[2],volume_error=out[3],donor_error=out[4]))
    return trials


def open_film_trials(lib):
    rows=[]
    for setting in (0,1,2):
        lib.trial_gap_open(setting)
        dry,_=fourth_pull(lib,"quarter load","gap",aligned=True)
        wet=crossing(4,"deep",.25,margins=True,routing="gap",print_gap=25)
        no_failure(wet["gross"])
        rows.append(dict(open_film=("local outlet","finite film","any positive film")[setting],
                         dry=dry,wet=wet))
    lib.trial_gap_open(1)
    return rows


def main():
    OUT.mkdir(exist_ok=True,parents=True)
    with kernel((Path(__file__).with_name("moving_ridge.cpp")).read_text()) as lib:
        results=dict(engine=ENGINE_ID,kernel=NATIVE_ID,puddle=puddles(lib),dry=dry_trials(lib),open_film=open_film_trials(lib),
                     moving_ridge=ridge_sweeps(lib))
    results["starter"]=normal_study()
    wet=[]
    for scale in (1,2,4):
        for case in (("deep","shallow","set","wiped") if scale==2 else ("deep",)):
            for mode in ("pressure","gap"):
                row=crossing(scale,case,.25,margins=True,routing=mode,print_gap=25)
                if mode=="gap": no_failure(row["gross"])
                wet.append(dict(scale=scale,mode=mode,**row))
            assert wet[-2]["source_sha256"]==wet[-1]["source_sha256"]
    results["wet"]=wet
    save(OUT/"trials.json",results)


if __name__=="__main__":
    main()
