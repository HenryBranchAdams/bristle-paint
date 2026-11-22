"""Verify the same lateral release on a wet crossing and a narrow painted edge."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from counterweight import ROOT, document
from counterweight_whole_journal import HELD_OUT_CROP, HELD_OUT_STROKE
from film_release import CORE_ABI, configure, hooks, select
from coat_pulses import FINE
from group_release_replay import profile
from lift_gesture_replay import receiver_actions
from material_grid import regrid
from painted_surfaces import act
from pose_clock import set_pressure
from relief_displacement import kernel
from terminal_lift import donor_balance, routes, trace
from wet_tile import Engine, NATIVE_ID


def wet(output, candidate):
    doc = json.loads((ROOT / "studies/artist-flat.json").read_text())
    doc.pop("leveling")
    profile(doc)
    reports = {}
    for name, pitch, finer in (("default",4,False),("half-step",4,True),("fine-pitch",8,False)):
        d = regrid(doc, pitch) if pitch!=4 else doc
        common = None
        reports[name] = {}
        with kernel(CORE_ABI, hooks() + (FINE if finer else [])) as lib:
            configure(lib)
            for mode in ("current", candidate):
                with Engine(d) as brush:
                    for action in d["actions"][:4]:
                        brush.apply(action)
                    fingerprints = [sha256(field).hexdigest() for field in (
                        brush.pixels()[2], brush.surface("amount"), brush.surface("tracer"), brush.hair_states("flat"))]
                    common = common or fingerprints
                    assert common == fingerprints
                    select(lib,brush,mode)
                    steps = []
                    for index,action in enumerate((d["actions"][4],*receiver_actions(d))):
                        old = lib.bp_trial_group_yields(brush.handle)
                        if index:
                            before=np.asarray(brush.surface("amount")).reshape(brush.height,brush.width)
                            tape=trace(brush,action,None)
                            assert not before[tape["y"],tape["x"]].any()
                            record=dict(routes=routes(tape), stats=brush.stats())
                            tip=sum(record["routes"]["donor"].values())-record["routes"]["donor"]["pickup"]
                            assert abs(tip-record["stats"]["tracer"]["last_deposited"])<.002
                        else:
                            record=act(brush,action,None)[0]
                        record["yield_events"]=lib.bp_trial_group_yields(brush.handle)-old
                        s=brush.stats()
                        assert abs(s["balance_error"])<.003
                        assert abs(donor_balance(brush)) < .003
                        steps.append(record)
                    reports[name][mode] = dict(prefix=common,steps=steps)
                    pixels=brush.pixels()
                    Image.frombytes("RGB", pixels[:2], pixels[2]).save(output/f"{name}-{mode}.png")
                    print(name,mode,[step["yield_events"] for step in steps],flush=True)
    (output/"wet.json").write_text(json.dumps(dict(native=NATIVE_ID,trial=candidate,reports=reports),indent=2)+"\n")


def edge(archive, output, candidate):
    offset=(1736,1396,496,500)
    doc,journal,_,_=document(archive,offset)
    profile(doc)
    x,y,w,h=HELD_OUT_CROP
    crop=(x-offset[0],y-offset[1],w,h)
    source=journal[HELD_OUT_STROKE-1]
    brush_name=source["brush"]
    assert brush_name=="flat15"
    steps=[]
    for dx,dy,peak in ((15,10,.5),(29,18,.47),(57,32,.33)):
        moved,_=set_pressure(source,doc,peak)
        moved["points"]=[[ms, x+dx, y+dy, pressure, yaw, lean] for ms,x,y,pressure,yaw,lean in moved["points"]]
        ms,x,y,pressure,yaw,lean=moved["points"][-1]
        moved["points"].extend([[ms+40,x-2,y+6,pressure*.4,yaw,lean],[ms+90,x-4,y+13,0.,yaw,lean]])
        steps.append(moved)
    report={}
    with kernel(CORE_ABI,hooks()) as lib, Engine(doc) as brush:
        configure(lib)
        for i,action in enumerate(journal,1):
            brush.apply(action)
            if i%100==0:
                print("shared painting prefix",i,flush=True)
        before=brush.stats()["brushes"][brush_name]["load"]
        assert before>0
        pixels=brush.pixels(crop)
        Image.frombytes("RGB",pixels[:2],pixels[2]).save(output/"before.png")
        for mode in ("current", candidate):
            pid=os.fork()
            if pid==0:
                select(lib,brush,mode)
                reports=[]
                residual=brush.stats()["balance_error"]
                for action in steps:
                    old=lib.bp_trial_group_yields(brush.handle)
                    e=trace(brush,action,None)
                    s=brush.stats()
                    body=e[(e["kind"]==1)&(e["ms"]>action["points"][0][0])&
                           (e["ms"]<=action["points"][-3][0])]
                    assert abs(e["volume"][e["kind"]>0].sum()-s["last_stroke"]["deposited"])<.002
                    r=dict(stroke=s["last_stroke"],body_tip=float(body["volume"].sum()),
                           balance=s["balance_error"],stock=s["brushes"][brush_name]["load"],
                           yield_events=lib.bp_trial_group_yields(brush.handle)-old)
                    assert abs(r["balance"]-residual)<.003, (r["balance"], residual)
                    residual=r["balance"]
                    reports.append(r)
                pixels=brush.pixels(crop)
                Image.frombytes("RGB",pixels[:2],pixels[2]).save(output/f"{mode}.png")
                (output/f"{mode}.json").write_text(json.dumps(reports,indent=2)+"\n")
                os._exit(0)
            _,status=os.waitpid(pid,0)
            if status:
                raise RuntimeError(f"{mode} failed ({status})")
            report[mode]=json.loads((output/f"{mode}.json").read_text())
    plate=Image.new("RGB",(3*w, h+20),"#f8f2e7")
    label=ImageDraw.Draw(plate)
    for i,(name,description) in enumerate((("before","Accumulated paint"),("current","Current"),(candidate, "Trial"))):
        with Image.open(output/f"{name}.png") as im:
            plate.paste(im,(i*w,20))
            label.text((i*w+4,3),description,fill="#332929")
    plate.save(output/"comparison.png")
    (output/"edge.json").write_text(json.dumps(dict(native=NATIVE_ID, source=HELD_OUT_STROKE, material_region=offset,
        crop=crop, initial_brush=before, gestures=steps, results=report),indent=2)+"\n")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--archive", type=Path)
    p.add_argument("--mode", choices=("film-slide", "film-flow"), default="film-slide")
    args=p.parse_args()
    args.output.mkdir(parents=True,exist_ok=True)
    if args.archive:
        edge(args.archive, args.output, args.mode)
    else:
        wet(args.output, args.mode)
