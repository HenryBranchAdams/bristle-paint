"""Compare two pressure-front rules on native Counterweight action 388 and two later pulls."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import time
import traceback

import numpy as np
from PIL import Image, ImageDraw

from counterweight import GESTURE_SHA, document
from counterweight_tooth import difference
from curved_passage import PASSAGE, CROP, boxes, check, landings, material
from footprint_front import ABI, HOOKS, ARMS_TO_RUN, activate, bind
from group_release_replay import profile
from relief_displacement import kernel
from second_pull import image_at
from wet_tile import Engine, NATIVE_ID, save

ARMS = ("Stock", "Pressure-only 4um, stock dry interior")
STEPS = ("Archived turn", "First later pull", "Second later pull")
FIELDS = ("amount","mobile","tracer","free_surface_um")


def snapshot(brush, rect, start, previous, before_rgb, output, row, name):
    rgb = image_at(brush, rect).copy()
    Image.fromarray(rgb).save(output / f"{name}-{row}.png")
    fields = material(brush, rect)
    full_delta = difference(before_rgb,rgb)
    area = 1 / brush.pixels_per_unit**2
    unit = brush.config["canvas"]["ground_map"]["paint_unit_um"]
    added = (previous["amount"] == 0) & (fields["amount"] > 0)
    return fields,rgb,dict(paint_added_to_bare_sites=int(added.sum()),
        paint_added_to_bare_volume=float(fields["amount"][added].sum()*area),
        total={k:float(fields[k].sum()*area) for k in FIELDS[:3]},
        amount_difference_from_prefix_um=float(np.abs(fields["amount"]-start["amount"]).mean()*unit),
        rgb_difference_from_prefix=full_delta,
        sha256={k:sha256(v).hexdigest() for k,v in (fields | {"rgb":rgb}).items()})


def branch(brush, lib, arm, actions, rects, starts, originals, prior, marked, output):
    activate(brush,lib,arm)
    rows=[]
    name = "stock" if arm=="Stock" else "candidate"
    for i,(action,rect) in enumerate(zip(actions,rects,strict=True)):
        previous = material(brush,rect)
        values=check(brush, action, rect, prior, marked)
        stats=brush.stats()
        full_stroke=stats["last_stroke"]
        values["displaced_origin"] = full_stroke["displaced_donor"]
        values["other_material_displaced"] = full_stroke["displaced_volume"]-full_stroke["displaced_donor"]
        values["picked_origin_fraction"] = values["origin"]["picked_up"]/full_stroke["picked_up"]
        values["previous_origin_in_crop"] = float(previous["tracer"].sum()/brush.pixels_per_unit**2)
        values["raw_stroke"] = full_stroke
        fields,rgb,readout=snapshot(brush,rect,starts[i],previous,originals[i],output,i,name)
        values["surface"]=readout
        rows.append(values)
        np.savez_compressed(output/f"{name}-{i}.npz",**fields)
        print(name,i,values["deposit"],values["pulled_from_canvas"],values["pushed"],
              values["displaced_origin"],values["origin"]["in_receiver"],flush=True)
    save(output/f"{name}.json",rows)


def plate(output, starts, originals, unit):
    names = ("stock", "candidate")
    width = max(im.shape[1] for im in originals)
    increment = width + 16
    height = sum(im.shape[0] + 35 for im in originals) + 38
    panel = Image.new("RGB",(increment*3+10,height),"#f8f3e7")
    labels = ImageDraw.Draw(panel)
    labels.text((10,7),"Counterweight / action 388 and two unreloaded pulls / native 50 um per pixel",fill="#292520")
    for j,label in enumerate(("Accumulated paint","Stock pressure","Pressure-only film 4 um")):
        labels.text((10+j*increment,25),label,fill="#292520")
    y=44
    result=[]
    for i,old in enumerate(originals):
        rgbs=[np.asarray(Image.open(output/f"{name}-{i}.png")).copy() for name in names]
        fields=[dict(np.load(output/f"{name}-{i}.npz")) for name in names]
        wet=starts[i]["mobile"]>0
        measure={"rgb":difference(*rgbs),"pixels":int(old.shape[0]*old.shape[1])}
        measure.update({k:dict(mean_absolute=float(d.mean()), max_absolute=float(d.max()),
             mean_at_prefix_mobile=float(d[wet].mean()) if np.any(wet) else None)
             for k in FIELDS if (d:=np.abs(fields[1][k]-fields[0][k])*(1. if k=="free_surface_um" else unit)).size})
        result.append(measure)
        labels.text((10,y+2),STEPS[i],fill="#292520")
        for j,rgb in enumerate((old,*rgbs)):
            panel.paste(Image.fromarray(rgb),(10+j*increment,y+18))
        y+=old.shape[0]+35
    panel.save(output/"Counterweight-pressure-front.png")
    return result


def run(archive,output):
    output.mkdir(parents=True,exist_ok=True)
    config, commands, *_ = document(archive,CROP)
    profile(config)
    assert config["wet_rework"].get("min_conducting_film_um",0)==0
    first=commands[PASSAGE-1]
    brush_width=config["brushes"][first["brush"]]
    actions=[first,*landings(first,config)]
    rects=[boxes(a,brush_width) for a in actions]
    for i,(x,y,w,h) in enumerate(rects):
        assert i==0 or y>=rects[i-1][1]+rects[i-1][3]
        assert 0<=x<x+w<=CROP[2] and 0<=y<y+h<=CROP[3]
    prefix_start=time.perf_counter()
    with kernel(ABI,HOOKS) as lib:
        bind(lib)
        with Engine(config) as brush:
            for ix,action in enumerate(commands[:PASSAGE-1],1):
                brush.apply(action)
                if ix%50==0:
                    print("Common prefix",ix,"of",PASSAGE-1,round(time.perf_counter()-prefix_start,2),flush=True)
            originals=[image_at(brush,rect).copy() for rect in rects]
            prior=brush.stats()["balance_error"]
            initial=brush.brush_inventory(first["brush"])
            assert brush.lib.bp_begin_origin(brush.handle,*rects[0],False)
            np.testing.assert_array_equal(originals[0],image_at(brush,rects[0]))
            from carry import balances
            tagged=balances(brush,None,False)[0]["marked"]
            starts=[material(brush,rect) for rect in rects]
            for arm in ARMS:
                pid=os.fork()
                if pid==0:
                    try:
                        branch(brush,lib,arm,actions,rects,starts,originals,prior,tagged,output)
                    except BaseException:
                        traceback.print_exc()
                        os._exit(1)
                    os._exit(0)
                _,status=os.waitpid(pid,0)
                if status:
                    raise RuntimeError(f"Failed pressure branch {arm} with status {status}")
    comparisons=plate(output,starts,originals,config["canvas"]["ground_map"]["paint_unit_um"])
    results={arm:json.loads((output/f"{name}.json").read_text()) for arm,name in zip(ARMS,("stock","candidate"),strict=True)}
    save(output/"measurements.json",dict(kernel=NATIVE_ID, revision=PASSAGE, crop=CROP, marks=rects,
         original_gestures_sha256=GESTURE_SHA, replay=actions,
         initial=initial, marked=tagged, initial_mobile=float(starts[0]["mobile"].sum()/config["canvas"]["pixels_per_unit"]**2),
         pressure_settings={name:ARMS_TO_RUN[name] for name in ARMS}, results=results, comparisons=comparisons))

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive",type=Path)
    parser.add_argument("--output",type=Path,required=True)
    opts=parser.parse_args()
    run(opts.archive,opts.output)
