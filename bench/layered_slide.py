"""Which layer moves during sliding and squeezing, and what lands on the next print?"""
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
OUT=EVIDENCE/"layered-slide"


def motion_controls(lib):
    slide=[]
    squeeze=[]
    lib.trial_layer_slide.argtypes=[ctypes.c_int]*5+[ctypes.POINTER(ctypes.c_double)]
    lib.trial_squeeze_stack.argtypes=[ctypes.c_int,ctypes.c_double,ctypes.POINTER(ctypes.c_double)]
    lib.trial_layer_slide.restype=lib.trial_squeeze_stack.restype=None
    for layered in (False,True):
        for upper in (False,True):
            for sign in (-1,1):
                for repeats in (1,24):
                    for swap in (0,1):
                        out=(ctypes.c_double*5)()
                        lib.trial_layer_slide(upper,sign,repeats,layered,swap,out)
                        expected=sign*repeats*(.21 if upper else .06)
                        assert abs(out[2])<1e-5 and abs(out[3])<1e-5
                        if layered:
                            assert abs(out[0]-expected)<2e-5 and out[1]==0
                        slide.append(dict(layered=layered,upper=upper,reversed_colors=bool(swap),
                            wall_travel=sign*.3*repeats,updates=repeats,expected=expected,observed=out[0],
                            wrong_band_fraction=out[1],variance_cells2=out[4],volume_error=out[2],donor_error=out[3]))
    for steps in (1,8,32):
        for closure in (.01,.002):
            out=(ctypes.c_double*5)()
            lib.trial_squeeze_stack(steps,closure,out)
            target=44*6*closure
            # The pressure solve samples float32 depth. Budget one ULP at
            # initial height five for each of the 264 pressed columns.
            assert abs(out[0]-target)<44*6*2**-21 and max(map(abs,out[2:]))<1e-5
            squeeze.append(dict(steps=steps,closure=closure,expected_volume=target,expelled_volume=out[0],
                lower_share=out[1]/out[0],initial_laminar_share=.352,volume_error=out[2],donor_error=out[3]))
    return slide,squeeze


def isolate():
    # Private controls change one numerical choice at a time. The archived
    # public paths remain available to compare either end of this sequence.
    cases=[
        ("fine-top","sliding-gap",("travel/(layered_sliding ? .25 : .4)","travel/.25")),
        ("ordered-top","layered-slide",("outgoing[i]*depth*(2*floor+depth)/wet",
                                        "std::clamp(outgoing[i]*wet-(wet-floor-depth),0.,depth)")),
    ]
    rows=[]
    for name,mode,change in cases:
        with kernel(substitutions=[change]) as lib:
            dry,_=fourth_pull(lib,"quarter load",mode,scale=4,aligned=True)
            wet=crossing(4,"deep",.25,margins=True,routing=mode,print_gap=25)
            no_failure(wet["gross"])
            no_failure(dry["stroke"])
            rows.append(dict(control=name,substitution=change,dry=dry,wet=wet))
    save(OUT/"stage-controls.json",dict(kernel=NATIVE_ID,rows=rows))


def persistent_controls(lib,mode,base):
    dry=[]
    wet=[]
    for scale in (1,2,4):
        for load in ("stock","quarter load"):
            row,_=fourth_pull(lib,load,mode,scale=scale,aligned=True)
            ref=next(r for r in base["dry"] if r["scale"]==scale and r["load"]==load)
            assert ref["incoming"]==row["incoming"]
            split,_=fourth_pull(lib,load,mode,scale=scale,aligned=True,split=True)
            assert row==split
            no_failure(row["stroke"])
            dry.append(dict(scale=scale,load=load,**row))
        for case in (("deep","shallow","wiped","set") if scale==2 else ("deep",)):
            row=crossing(scale,case,.25,margins=True,routing=mode,print_gap=25)
            ref=next(r for r in base["wet"] if r["scale"]==scale and r["case"]==case)
            assert ref["source_sha256"]==row["source_sha256"]
            no_failure(row["gross"])
            wet.append(dict(scale=scale,**row))
    return dry,wet


def render_starter(output,mode):
    study=json.loads((ROOT/"studies/oil-flat.json").read_text())
    study["wet_rework"]["squeeze_routing"]=mode
    save(output/"study.json",study)
    with Engine(study) as brush:
        states=[]
        for action in study["actions"]:
            brush.apply(action)
            if action["op"]=="stroke":
                stats=brush.stats()
                assert abs(stats["balance_error"])<4e-6*stats["supplied"]
                no_failure(stats["last_stroke"])
                states.append(stats)
        w,h,pixels=brush.pixels()
    Image.frombytes("RGB",(w,h),pixels).save(output/"Oil-flat.png")
    return dict(strokes=states,pixel_sha256=hashlib.sha256(pixels).hexdigest())


def main():
    OUT.mkdir(exist_ok=True,parents=True)
    base=json.loads((EVIDENCE/"sliding-gap/results.json").read_text())
    with kernel(Path(__file__).with_name("layered_flow.cpp").read_text()) as lib:
        slide,squeeze=motion_controls(lib)
        dry,wet=persistent_controls(lib,"layered-slide",base)
    save(OUT/"results.json",dict(engine=ENGINE_ID,kernel=NATIVE_ID,sliding=slide,squeeze=squeeze,dry=dry,
        wet=wet,starter=render_starter(OUT,"layered-slide")))


if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--isolate",action="store_true")
    if parser.parse_args().isolate:
        isolate()
    else:
        main()
