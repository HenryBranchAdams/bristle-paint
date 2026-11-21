"""Measure tangential transport coupled to the native wet brush and gap solve."""
import ctypes
import hashlib
import json
from pathlib import Path

from PIL import Image

from live_squeeze import run as crossing
from moving_gap import no_failure
from relief_displacement import Engine, fourth_pull, kernel
from rework_trials import ROOT, save
from engine import ENGINE_ID, NATIVE_ID

EVIDENCE=ROOT/"outputs/paint-physics/evidence"


def ridge_sample(lib,scale,steps,mode,mirror,film,crest):
    out=(ctypes.c_double*7)()
    lib.trial_moving_ridge(scale,steps,mode,mirror,film,crest,out)
    assert max(map(abs,out[3:]))<1e-5
    return dict(scale=scale,steps_per_mm=steps*5,wet_um=40*film,crest_um=crest,
                mirror=bool(mirror),centroid_shift_mm=out[0],across_crest_fraction=out[1],
                beyond_foot_fraction=out[2],volume_error=out[3],donor_error=out[4])


def spacing():
    output=EVIDENCE/"sliding-gap"
    output.mkdir(exist_ok=True)
    with kernel(Path(__file__).with_name("moving_ridge.cpp").read_text()) as lib:
        lib.trial_moving_ridge.argtypes=[ctypes.c_int]*4+[ctypes.c_float]*2+[ctypes.POINTER(ctypes.c_double)]
        lib.trial_moving_ridge.restype=None
        rows=[dict(mechanism=name,**ridge_sample(lib,4,steps,mode,False,1.,20.))
              for mode,name in ((2,"coupled"),(3,"sliding alone"))
              for steps in (2,4,8,16,32,64)]
    save(output/"pose-spacing.json",dict(kernel=NATIVE_ID,rows=rows))


def run(flooded=False):
    output=EVIDENCE/"sliding-gap"
    if flooded:
        output=output/"flooded"
    output.mkdir(parents=True,exist_ok=True)
    base=json.loads((EVIDENCE/"moving-gap/trials.json").read_text())
    wet=[]
    dry=[]
    ridge=[]
    stack={}
    sources=[Path(__file__).with_name(name) for name in ("moving_ridge.cpp","sliding_stack.cpp")]
    with kernel("\n".join(src.read_text() for src in sources)) as lib:
        lib.trial_flooded_disk(int(flooded))
        lib.trial_sliding_stack.argtypes=[ctypes.c_int,ctypes.POINTER(ctypes.c_double)]
        lib.trial_sliding_stack.restype=None
        for upper in (False,True):
            out=(ctypes.c_double*3)()
            lib.trial_sliding_stack(upper,out)
            assert max(map(abs,out[1:]))<1e-5
            stack["upper" if upper else "lower"]=dict(wall_travel_cells=.3,measured_shift_cells=out[0],
                expected_shift_cells=.21 if upper else .06,volume_error=out[1],donor_error=out[2])
        lib.trial_moving_ridge.argtypes=[ctypes.c_int]*4+[ctypes.c_float]*2+[ctypes.POINTER(ctypes.c_double)]
        lib.trial_moving_ridge.restype=None
        for scale in (1,2,4):
            for load in ("stock","quarter load"):
                row,_=fourth_pull(lib,load,"sliding-gap",scale=scale,aligned=True)
                ref=next(r for r in base["dry"] if r["mode"]=="gap" and r["scale"]==scale and r["load"]==load)
                assert ref["incoming"]==row["incoming"]
                repeat,_=fourth_pull(lib,load,"sliding-gap",scale=scale,aligned=True,split=True)
                assert repeat==row
                no_failure(row["stroke"])
                dry.append(dict(scale=scale,load=load,**row))
            for steps in (2,4,8):
                for film,crest in ((.1,20.),(1.,20.),(1.,0.)):
                    for mirror in (0,1):
                        ridge.append(ridge_sample(lib,scale,steps,2,mirror,film,crest))
            for case in (("deep","shallow","set","wiped") if scale==2 else ("deep",)):
                row=crossing(scale,case,.25,margins=True,routing="sliding-gap",print_gap=25)
                ref=next(r for r in base["wet"] if r["mode"]=="gap" and r["scale"]==scale and r["case"]==case)
                assert row["source_sha256"]==ref["source_sha256"]
                no_failure(row["gross"])
                wet.append(dict(scale=scale,**row))
    if flooded:
        save(output/"results.json",dict(engine=ENGINE_ID,kernel=NATIVE_ID,assumption="whole immersed disk drives film",wet=wet,dry=dry,moving_ridge=ridge,layer_shear=stack))
        return
    study=json.loads((ROOT/"studies/oil-flat.json").read_text())
    study["wet_rework"]["squeeze_routing"]="sliding-gap"
    save(output/"study.json",study)
    with Engine(study) as brush:
        rows=[]
        for action in study["actions"]:
            brush.apply(action)
            if action["op"]=="stroke":
                stats=brush.stats()
                no_failure(stats["last_stroke"])
                assert abs(stats["balance_error"])<4e-6*stats["supplied"]
                rows.append(stats)
        w,h,p=brush.pixels()
        Image.frombytes("RGB",(w,h),p).save(output/"Oil-flat.png")
    save(output/"results.json",dict(engine=ENGINE_ID,kernel=NATIVE_ID,wet=wet,dry=dry,moving_ridge=ridge,layer_shear=stack,
                                 starter=dict(strokes=rows,pixel_sha256=hashlib.sha256(p).hexdigest())))


if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--flooded",action="store_true")
    parser.add_argument("--spacing",action="store_true")
    args=parser.parse_args()
    if args.spacing:
        spacing()
    else:
        run(args.flooded)
