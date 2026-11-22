"""Compare two ferrule angles on the same loaded curve in Counterweight."""
import argparse
import json
import os
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from counterweight import document
from carry import balances
from group_release_replay import profile
from orientation import orient_stroke
from pose_clock import set_pressure
from second_pull import image_at
from terminal_lift import trace, routes
from wet_tile import Engine, NATIVE_ID


PASSAGE = 388
CROP = (1520, 440, 410, 520)
ARMS = ("Archived turn", "Fixed ferrule angle")


def boxes(action, width):
    points = np.asarray(action["points"])
    lo = np.floor(points[:,1:3].min(axis=0) - width*.62).astype(int)
    hi = np.ceil(points[:,1:3].max(axis=0) + width*.62).astype(int)
    return tuple(map(int, (*lo, *(hi-lo))))


def landings(action, config):
    """Move the same pressure-timed curve to two disjoint areas and lift."""
    for y, amount in ((122, .62), (242, .46)):
        moved, _ = set_pressure(action, config, amount)
        points = [[ms, x, py+y, pressure, yaw, lean] for ms,x,py,pressure,yaw,lean in moved["points"]]
        ms,x,py,p,yaw,lean = points[-1]
        points.extend([[ms+36,x+3,py+6,p*.45,yaw,lean], [ms+80,x+6,py+13,0,yaw,lean]])
        yield dict(moved, points=points)


def material(brush, rect):
    return {k:np.asarray(brush.surface(k,rect)).reshape(rect[3],rect[2]).astype(float)
            for k in ("amount","mobile","tracer","free_surface_um")}


def check(brush, action, rect, prior, marked):
    events = trace(brush, action, None)
    stats = brush.stats()
    stroke = stats["last_stroke"]
    np.testing.assert_allclose(events["volume"][events["kind"]>0].sum(), stroke["deposited"], rtol=0, atol=.003)
    values, held, stores = balances(brush, rect, True)
    assert abs(values["balance_error"]) < .003
    assert abs(stats["balance_error"] - prior) < .003
    assert values["marked"] == marked
    stocks = {key:value["native_volume"] for key,value in brush.brush_inventory(action["brush"])["stores"].items()}
    return dict(deposit=stroke["deposited"], pulled_from_canvas=stroke["picked_up"], pushed=stroke["displaced_volume"],
                balance=stats["balance_error"], origin=values, origin_in_brush=held[action["brush"]],
                origin_stores=stores[action["brush"]], stores=stocks, routes=routes(events))


def run(archive, output):
    output.mkdir(parents=True, exist_ok=True)
    cfg, commands, _, _ = document(archive,CROP)
    profile(cfg)
    first = commands[PASSAGE-1]
    width = cfg["brushes"][first["brush"]]
    fixed, _ = orient_stroke(first, cfg, 0.)
    assert all(a[:4]+a[5:] == b[:4]+b[5:] for a,b in zip(first["points"], fixed["points"], strict=True))
    base = [first,*landings(first,cfg)]
    rects = [boxes(a,width) for a in base]
    for i, (x,y,w,h) in enumerate(rects):
        assert i == 0 or y >= rects[i-1][1] + rects[i-1][3]
        assert x>=0 and y>=0 and x+w<=cfg["canvas"]["width"] and y+h<=cfg["canvas"]["height"]
    with Engine(cfg) as brush:
        for index, action in enumerate(commands[:PASSAGE-1],1):
            brush.apply(action)
            if index % 100 == 0:
                print("Shared prefix",index,flush=True)
        originals = [image_at(brush, rect).copy() for rect in rects]
        prior = brush.stats()["balance_error"]
        initial = brush.brush_inventory(first["brush"])
        marked = brush.lib.bp_begin_origin(brush.handle,*rects[0],False)
        assert marked
        reference = [image_at(brush, rect).copy() for rect in rects]
        for source, active in zip(originals,reference,strict=True):
            np.testing.assert_array_equal(source,active)
        mark = balances(brush, None, False)[0]["marked"]
        start = material(brush,rects[0])
        for key, action in zip(ARMS,(first,fixed),strict=True):
            pid = os.fork()
            if pid == 0:
                rows = []
                for i, step in enumerate([action, *base[1:]]):
                    rect = rects[i]
                    rows.append(check(brush, step, rect, prior, mark))
                    Image.fromarray(image_at(brush, rect)).save(output / f"{key}-{i}.png")
                (output / f"{key}.json").write_text(json.dumps(rows, indent=2) + "\n")
                os._exit(0)
            _, status = os.waitpid(pid,0)
            if status:
                raise RuntimeError(f"{key} failed ({status})")
    rows={name:json.loads((output / f"{name}.json").read_text()) for name in ARMS}
    per_column=max(im.shape[1] for im in originals) + 10
    per_row = sum(im.shape[0]+29 for im in originals)
    panel=Image.new("RGB",(per_column*3,per_row+19),"#f8f3e7")
    labels=ImageDraw.Draw(panel)
    for i,name in enumerate(("Accumulated paint",*ARMS)):
        labels.text((i*per_column+4,5),name,fill="#252424")
    delta=[]
    y=22
    for i,under in enumerate(originals):
        images = [Image.open(output/f"{arm}-{i}.png") for arm in ARMS]
        compare = np.abs(np.asarray(images[0],dtype=np.int16)-np.asarray(images[1],dtype=np.int16))
        delta.append(dict(mean=float(compare.mean()), sites=int((compare.max(axis=-1)>=5).sum()),max=int(compare.max())))
        labels.text((4,y+2),("Original curve", "Next pull", "Third pull")[i],fill="#252424")
        for j, im in enumerate((Image.fromarray(under),*images)):
            panel.paste(im,(j*per_column,y+16))
            im.close()
        y+=under.shape[0]+29
    panel.save(output/"Native-turn.png")
    receipt=dict(kernel=NATIVE_ID, source_revision=PASSAGE, regional_crop=CROP, marks=rects, initial=initial, marked=mark,
                 starting_mobile_native_volume=float(start["mobile"].sum()/cfg["canvas"].get("pixels_per_unit",1)**2),
                 replay={name:[a,*base[1:]] for name,a in zip(ARMS,(first,fixed),strict=True)}, results=rows, rgb_difference=delta)
    (output/"measurements.json").write_text(json.dumps(receipt,indent=2)+"\n")


if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("archive",type=Path)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    run(a.archive,a.output)
