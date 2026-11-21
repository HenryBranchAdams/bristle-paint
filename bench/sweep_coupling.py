"""Run the loaded flick with pressure substeps separated from tip stamp spacing."""
import argparse
import ctypes as ct
import hashlib
import json
from pathlib import Path
import time

import numpy as np
from PIL import Image, ImageDraw

from filmed_paths import movie, observe, setup, starter_replay
from flick_groove_direction import region_interior
from flick_pair_motion import FOURTH, MODES, OUT as PAIRS, REGISTERED, SECTIONS, motion_kernel, replay
from pair_sweep import OUT
from pressed_flank import path
from wet_tile import Engine, NATIVE_ID, save

ORDERS=("shipping","pressure first","interleaved","midpoint","physical step")


def export_study(destination,step_um):
    mark=json.loads((REGISTERED/"comparison.json").read_text())["marks"][3]
    gesture=path(setup(mark["paper"]),mark,"late")[0]
    doc=starter_replay(mark["paper"],gesture)
    doc.update(bundle_contact={"drive":"previous_contact"},wet_tip_shape="exterior_fraction")
    doc["wet_rework"]["swept_pressure_um"]=step_um
    save(destination,doc)


def verify_study(study):
    doc=json.loads(study.read_text())
    results=json.loads((OUT/"coupling-0p5.json").read_text())["rows"]
    detail=json.loads((SECTIONS/"closeup.json").read_text())["detail_box"]
    archive=Image.open(PAIRS/"Loaded-flick.png")
    sheet=Image.new("RGB",(3*192,archive.height),"#faf8f4")
    # Reuse the registered, attributed film panel at its original display size.
    sheet.paste(archive.crop((0,0,192,archive.height)),(0,0))
    draw=ImageDraw.Draw(sheet)
    receipts=[]
    for column,(label,order) in enumerate((("Recommended flat","shipping"),("25-micron experiment","physical step")),1):
        settings=dict(doc,wet_rework=dict(doc["wet_rework"]))
        if order=="shipping":
            del settings["wet_rework"]["swept_pressure_um"]
        reference=next(r for r in results if r["order"]==order and r["bed"]=="bare"
                       and r["refinement"]==r["tip_track_steps"]==1)
        with Engine(settings) as brush:
            for a in doc["actions"][:2]:
                brush.apply(a)
            pixels=brush.pixels((0,0,182,200))[2]
            digest=hashlib.sha256(pixels).hexdigest()
            assert digest==reference["image_sha256"]
            prints=[]
            for a in doc["actions"][2:]:
                brush.apply(a)
                t=brush.stats()["tracer"]
                prints.append(t["last_deposited"]-t["last_picked_up"])
            assert prints==[p["tagged"] for p in reference["prints"]]
        receipts.append(dict(model=label,crop_rgb_sha256=digest,tagged_prints=prints))
        x=column*192+3
        im=Image.frombytes("RGB",(182,200),pixels)
        draw.text((x,3),label,fill="black")
        sheet.paste(im,(x,19))
        draw.text((x,224),"Native detail at 2x",fill="black")
        inset=im.crop(detail)
        sheet.paste(inset.resize((2*inset.width,2*inset.height),Image.Resampling.NEAREST),(x,243))
    sheet.save(OUT/"Loaded-flick.png")
    save(OUT/"public-replay.json",dict(kernel=NATIVE_ID,receipts=receipts))


def coupled_kernel():
    # The first three experimental arms keep the legacy per-hair stamp count.
    # The physical-step arm exercises the production spacing bound as well.
    swaps=[
        ("struct Hair {","static int trial_order=0;\nstruct Hair {"),
        ("if (swept_pressure)\n                hops=",
         "if (swept_pressure && trial_order>=4)\n                hops="),
        ("const int phases=std::max(1,int(std::ceil(span/swept_pressure_px)));",
         "const int phases=trial_order==5 ? 1 : std::max(1,int(std::ceil(span/swept_pressure_px)));"),
        ("project(double(j+1)/phases);", "project((j+(trial_order==3 ? .5 : 1.))/phases);\n            if (trial_order==1) continue;"),
        ("        previous_solids.swap(next_solids);","""        if (trial_order==3) project(1.);
        if (trial_order==1) for (const auto &s:sweeps)
            for(int i=1;i<=s.hops;++i) stamp(s,i);
        previous_solids.swap(next_solids);""")]
    return motion_kernel('extern "C" void trial_pressure(int order){trial_order=order;}',swaps)


def main(video,pitch):
    OUT.mkdir(parents=True,exist_ok=True)
    clock=movie(video)
    marks=json.loads((REGISTERED/"comparison.json").read_text())["marks"]
    phys=observe(video,clock,4,FOURTH)[2]
    previous=json.loads((PAIRS/"comparisons.json").read_text())["rows"]
    windows=json.loads((SECTIONS/"sections.json").read_text())["windows_y_x0_x1"]
    x,y,w,h,_,_,mask=region_interior(np.array(windows),phys[5])
    rows=[]
    with coupled_kernel() as lib:
        for fn,args in ((lib.trial_pressure,[ct.c_int]),(lib.recovery_settings,[ct.c_float,ct.c_int]),
                        (lib.motion_trial,[ct.c_void_p,ct.c_int,ct.c_bool]),(lib.motion_track_steps,[ct.c_int])):
            fn.argtypes=args
            fn.restype=None
        panel={}
        for order,label in enumerate(ORDERS):
            def select(brush,enabled):
                lib.trial_pressure(order if enabled else 0)
                lib.bp_swept_pressure(brush.handle,pitch if order and enabled else 0.)
            for pose,hops in ((1,1),(1,4),(2,4),(4,4)):
                start=time.monotonic()
                row,im,_,_=replay(phys,marks[3],MODES[0],pose,lib,track_steps=hops,
                                  stage_probe=(x,y,w,h,mask),contact_trial=select)
                rows.append(dict(order=label,wall_seconds=time.monotonic()-start,**row))
                if order==0 and (pose,hops)!=(2,4):
                    ref=next(r for r in previous if r.get("stages") and r["mode"]=="starter"
                             and r["refinement"]==pose and r["tip_track_steps"]==hops)
                    assert row["image_sha256"]==ref["image_sha256"] and row["prints"]==ref["prints"]
                if hops==4 and pose in (1,4):panel[label,pose]=Image.fromarray(im)
            for bed in ("wet","set"):
                row,_,_,_=replay(phys,marks[3],MODES[0],1,lib,bed=bed,track_steps=4,contact_trial=select)
                rows.append(dict(order=label,**row))
        assert all(len({r["initial"] for r in rows if r["bed"]==bed})==1 for bed in ("bare","wet","set"))
    key=str(pitch).replace(".","p")
    save(OUT/f"coupling-{key}.json",dict(kernel=NATIVE_ID,max_substep_px=pitch,rows=rows))
    plate=Image.new("RGB",(len(ORDERS)*190,2*224),"#faf8f4");draw=ImageDraw.Draw(plate)
    for j,label in enumerate(ORDERS):
        for i,pose in enumerate((1,4)):
            origin=(j*190+3,i*224)
            draw.text(origin,f"{label}, {pose}x handle",fill="black")
            plate.paste(panel[label,pose],(origin[0],origin[1]+18))
    plate.save(OUT/f"Coupling-{key}.png")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video",type=Path,nargs="?")
    parser.add_argument("--pitch",type=float,default=.5)
    parser.add_argument("--export-study",type=Path,help="save the 25 µm public study with its support and two prints")
    parser.add_argument("--verify-study",type=Path,help="compare the public replay and two tagged prints with the instrumented experiment")
    args=parser.parse_args()
    if not np.isfinite(args.pitch) or args.pitch<=0:
        parser.error("pitch must be finite and positive")
    if args.export_study:
        export_study(args.export_study,25)
    elif args.verify_study:
        verify_study(args.verify_study)
    elif args.video:
        main(args.video,args.pitch)
    else:
        parser.error("provide the film or --export-study")
