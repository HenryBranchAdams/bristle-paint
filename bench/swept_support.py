"""Replay the loaded flat, light flat and overpainting on two registered supports."""
import argparse
import copy
import ctypes as ct
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from flick_section_crossings import main as photographed_crossings
from flick_surface import PATCHES, compare
from pair_sweep import OUT
from sweep_coupling import coupled_kernel
from wet_tile import ROOT, NATIVE_ID, save

STEP_UM = 25


def supports():
    starter = json.loads((ROOT/"studies/artist-flat.json").read_text())
    sheet = Image.new("RGB",(4*204,4*216),"#faf8f4")
    draw = ImageDraw.Draw(sheet)
    rows = []
    for model in ("starter","swept"):
        doc = copy.deepcopy(starter)
        if model=="swept":
            doc["wet_rework"]["swept_pressure_um"] = STEP_UM
        for support in ("smooth","prepared"):
            initial = {}
            for column,case in enumerate(("loaded","light","wet","set")):
                row,image = compare(doc,support,case,receivers=True,height_bands=True)
                initial[case] = row.pop("initial_surface_um")
                rows.append(dict(model=model,**row))
                left = column*204+2
                top = 216*(2*int(model=="swept")+int(support=="prepared"))
                draw.text((left,top),f"{model} / {support} / {case}",fill="black")
                sheet.paste(image,(left,top+15))
                x,y,w,h = PATCHES["tail" if case=="light" else "crossing" if case in ("wet","set") else "body"]
                sheet.paste(image.crop((x,y,x+w,y+h)).resize((2*w,2*h),Image.Resampling.NEAREST),(left,top+176))
            np.testing.assert_allclose(initial["wet"],initial["set"],atol=.001)
    for row in rows:
        if row["case"]=="set":
            assert row["donor_held"]==0 and all(p["donor"]==0 for p in row["clean_prints"])
        assert row["load"]==next(r["load"] for r in rows if r["case"]==row["case"])
    save(OUT/"support.json",dict(kernel=NATIVE_ID,step_um=STEP_UM,patches_xywh=PATCHES,rows=rows))
    sheet.save(OUT/"Supports.png")


def crossings(archive):
    def receiver(brush,arm):
        if arm=="swept":
            pitch=1000*brush.config["canvas"]["ground_map"]["mm_per_unit"]/brush.pixels_per_unit
            brush.lib.bp_swept_pressure(brush.handle,STEP_UM/pitch)
    photographed_crossings(archive,arms=[("starter",4,0.),("swept",4,0.)],
                           configure_receiver=receiver,destination=OUT)
    prior=json.loads((OUT.parent/"pair-motion/loaded-crossings.json").read_text())["rows"]
    current=json.loads((OUT/"loaded-crossings.json").read_text())["rows"]
    for row in current:
        if row["law"]=="starter":
            saved=next(r for r in prior if r["mark"]==row["mark"] and r["law"]=="starter")
            assert row==saved


def light_tail():
    starter=json.loads((ROOT/"studies/artist-flat.json").read_text())
    # Four combinations of the same two choices. A single endpoint projection
    # recovers the starter's ordering while retaining the finer stamp spacing.
    rows=[]
    with coupled_kernel() as lib:
        lib.trial_pressure.argtypes=[ct.c_int]
        lib.trial_pressure.restype=None
        for mode,order in (("starter",0),("fine pressure only",2),("fine stamps only",5),("both",4)):
            doc=copy.deepcopy(starter)
            if order:
                doc["wet_rework"]["swept_pressure_um"]=STEP_UM
            lib.trial_pressure(order)
            for support in ("smooth","prepared"):
                row,_=compare(doc,support,"light",height_bands=True,thickness_thresholds_um=(.001,.01,.1,1.))
                rows.append(dict(mode=mode,support=support,tail=row["patches"]["tail"],
                                 remaining=row["remaining"],balance_error=row["mass_error"]))
    prior=json.loads((OUT/"support.json").read_text())["rows"]
    for row in rows:
        if row["mode"] in ("starter","both"):
            model="swept" if row["mode"]=="both" else "starter"
            expected=next(r for r in prior if r["case"]=="light" and r["model"]==model and r["support"]==row["support"])
            assert all(row["tail"][k]==v for k,v in expected["patches"]["tail"].items())
    save(OUT/"tail-gaps.json",dict(kernel=NATIVE_ID,step_um=STEP_UM,rows=rows))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--crossings",type=Path,help="run the photographed crossing comparison with RealBrush.zip")
    parser.add_argument("--tail-gaps",action="store_true",help="isolate stamp and pressure spacing on the lightly loaded tail")
    args=parser.parse_args()
    OUT.mkdir(parents=True,exist_ok=True)
    if args.tail_gaps:
        light_tail()
    elif args.crossings:
        crossings(args.crossings)
    else:
        supports()
