"""Place the handle or nominal loaded corner on the same estimated flick path."""
import argparse
import ctypes as ct
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from edge_lift import (Engine, OUT, PINK, RECT, ROOT, build, color_text, filmed, geometry,
                       gesture, receiver_actions, run, save, score, shape_lift)
from engine import NATIVE_ID
from film_view import FilmView
from flick_surface import PATCHES, compare

WIDTH = 50
SHIFT = WIDTH / 2
CASES = (("Level", 0, 1, 0), ("Lean right", .75, 1, 0),
         ("Early release", .75, 2, 0), ("Follow corner", .75, 2, SHIFT))


def surface_pairs(starter, stroke):
    rows = []
    height_errors = {}
    plate = Image.new("RGB", (4*208, 2*231), "#f6f3ec")
    pen = ImageDraw.Draw(plate)
    for j, support in enumerate(("smooth", "prepared")):
        heights = {}
        current = {}
        for i, case in enumerate(("light", "loaded", "wet", "set")):
            row, im = compare(starter, support, case, stroke=stroke, receivers=True, height_bands=True)
            heights[case] = row.pop("initial_surface_um")
            current[case] = row
            rows.append(row)
            x, y = 4+208*i, 4+231*j
            pen.text((x,y), f"{support} / {case}", fill="black")
            plate.paste(im, (x,y+16))
            px,py,w,h = PATCHES["crossing" if case in ("wet","set") else "tail"]
            plate.paste(im.crop((px,py,px+w,py+h)).resize((w*2,h*2),Image.Resampling.NEAREST),(x,y+179))
        height_errors[support] = float(np.abs(heights["wet"]-heights["set"]).max())
        assert height_errors[support] < .001
        for wet,dry in zip(current["wet"]["clean_prints"],current["set"]["clean_prints"]):
            assert wet["donor"] > 0 and dry["donor"] == 0
    for a,b in zip(rows[:4],rows[4:]):
        assert a["case"] == b["case"] and a["load"] == b["load"]
    save(OUT/"surface-pairs.json",dict(kernel=NATIVE_ID,stroke=stroke,patches_xywh=PATCHES,
                                       max_initial_height_delta_um=height_errors,rows=rows))
    plate.save(OUT/"Working-surfaces.png")


def registration(starter, stroke):
    # Shift by one quarter and one half millimeter along each image axis.
    # These fixed offsets sample local placement on the very same specimen.
    offsets = ((0,0), (5,0), (0,5), (10,0), (0,10), (5,5), (10,10))
    rows = []
    for support in ("smooth", "prepared"):
        for offset in (offsets[:2] if support == "smooth" else offsets):
            for case in ("light", "loaded"):
                row, im = compare(starter, support, case, stroke=stroke, height_bands=True,
                                  map_offset=offset)
                rows.append(dict(support=support, case=case, offset_xy_samples=offset,
                                 remaining=row["remaining"], net_deposit=row["load"]-row["remaining"],
                                 crop_sha256=hashlib.sha256(im.tobytes()).hexdigest(),
                                 tail=row["patches"]["tail"]))
    for base, moved in zip(rows[:2], rows[2:4]):
        assert base["case"] == moved["case"] and base["tail"] == moved["tail"]
        assert base["crop_sha256"] == moved["crop_sha256"] and base["remaining"] == moved["remaining"]
    save(OUT/"registration.json", dict(kernel=NATIVE_ID, pitch_mm=.05, rows=rows))


def main(video):
    starter=json.loads((ROOT/"studies/contact-clock-flat.json").read_text())
    doc=geometry(starter,"prepared",True)
    doc["brushes"]["flat"]=WIDTH
    stroke,_=shape_lift(gesture(.75,False,SHIFT),doc,99,2)
    surface_pairs(starter,stroke)
    registration(starter,stroke)
    _,_,_,_,physical,paper,paint,observed=filmed(video)
    doc["canvas"]["paper"]=color_text(paper)
    charge=dict(doc["actions"][3],color=color_text(paint),amount=.86,tracer=1)
    doc["actions"][3]=charge
    with Engine(doc) as b:
        blank=np.array(Image.frombytes("RGB",RECT[2:],b.pixels(RECT)[2]))
    plate=Image.new("RGB",(5*205,266),"#f6f3ec")
    pen=ImageDraw.Draw(plate)
    def panel(im,i,title):
        x=3+205*i
        pen.text((x,4),title,fill="black")
        plate.paste(im,(x,21))
        # Identical native region through the end, enlarged by nearest neighbor.
        plate.paste(im.crop((64,106,126,133)).resize((186,81),Image.Resampling.NEAREST),(x,182))
    panel(Image.fromarray(physical),0,"Filmed oil")
    rows=[]
    with build() as lib:
        lib.set_edge_probe.argtypes=[ct.c_int,ct.c_int]
        lib.set_edge_probe.restype=None
        for i,(name,lean,power,shift) in enumerate(CASES,1):
            for step in (1,2):
                row,im=run(lib,doc,blank,observed,paint-paper,score(observed)["peak95"],
                           lean,False,0,step,power,shift,measure_overlap=True)
                row.pop("by_hair")
                for region in row["regions"]:
                    region.pop("first_hair_by_route")
                rows.append(dict(case=name,corner_shift_px=shift,**row))
                if step==1:
                    panel(im,i,name)
                    if shift:
                        expected=im.tobytes()
    assert len({r["pre_edit"] for r in rows})==1
    # Check the exact public pose list on the shipping kernel, with the same
    # fitted color transform, and keep the continuation in the saved study.
    with Engine(doc) as b:
        view=FilmView(b,PINK,[charge,stroke])
        b.apply(charge)
        b.apply(stroke)
        w,h,rgb=view.pixels()
        pixels=Image.frombytes("RGB",(w,h),bytes(rgb)).crop((0,0,*RECT[2:])).tobytes()
        assert pixels==expected
    actions=[charge,stroke,*receiver_actions(doc)]
    save(OUT/"corner-follow.json",dict(doc,actions=actions))
    save(OUT/"corner-path.json",dict(kernel=NATIVE_ID,public_crop_sha256=hashlib.sha256(pixels).hexdigest(),
                                      crop_xywh=RECT,rows=rows))
    plate.save(OUT/"Corner-path.png")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video",type=Path)
    main(parser.parse_args().video)
