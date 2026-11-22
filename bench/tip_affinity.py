"""Compare a saved tip affinity on persistent loads, wet carry and a painted passage."""
import argparse
import base64
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import os
import traceback

import numpy as np
from PIL import Image, ImageDraw

from contact_delivery import gesture, start
from engine import Engine, NATIVE_ID
from flick_loading import stocks
from group_release_replay import profile
from material_grid import regrid
from relative_bridges import instrument, measured as measure_stroke
from rework_trials import ROOT, save
from second_pull import study
from shoreline_contact import CASES, FIXTURES, digest, read_study, receiver_actions, rock
from track_takeover import travel

STEPS = ((4,1.), (4,.5), (8,1.))
AFFINITY = 2.
STOCK = "Oil-fast"
PREFERRED_TIP = "Tip preference at light fill"
AFTER_FIRST = "Light-fill preference on later pulls"
ARM_NAMES = (STOCK, PREFERRED_TIP, AFTER_FIRST)

def arm(brush,step,affinity):
    brush.lib.bp_audit_contact_step(brush.handle,step)
    brush.lib.bp_set_tip_affinity(brush.handle,brush.brushes["flat"],affinity)


def sheet(path, panels):
    width,height=panels[0][1][0].shape[1::-1]
    rows = max(len(frames) for _,frames in panels)
    page=Image.new("RGB",(8+len(panels)*(width+8),8+rows*(height+22)),"#f8f5ee")
    label=ImageDraw.Draw(page)
    for j,(name,frames) in enumerate(panels):
        for i,frame in enumerate(frames):
            x,y=8+j*(width+8),8+i*(height+22)
            label.text((x,y),f"{name} / {i+1}",fill="#242421")
            page.paste(Image.fromarray(frame),(x,y+16))
    page.save(path)


def clean(output):
    cases=(("Even",.20,"straight",.20),("Wipe left",.58,"alternating angle",.36),
           ("Wipe left",.44,"short lift",.30),("Loaded",.58,"straight",.86))
    readings={}
    for support in ("prepared","smooth"):
        doc,tint=study(.86,support)
        doc.pop("leveling")
        profile(doc)
        for grid,step in STEPS:
            sample=regrid(doc,grid)
            ratio=grid//4
            all_cases={}
            for wipe,peak,path,charge in cases:
                with Engine(sample) as brush:
                    brush.apply(dict(sample["actions"][0],amount=charge))
                    target=stocks(brush).sum()
                values={}
                panels=[]
                scales=[None]*3
                for name,first,later in zip(ARM_NAMES,(1.,AFFINITY,1.),(1.,AFFINITY,AFFINITY)):
                    rows,frames=[],[]
                    with Engine(sample) as brush:
                        start(brush,sample["actions"][0],wipe,target)
                        for i,motion in enumerate(sample["actions"][1:4]):
                            action=(rock(gesture(motion,peak),sample["brushes"]["flat"],.9,False,short=True)
                                    if path=="short lift" else travel(motion,peak,path,1))
                            arm(brush,step,first if i==0 else later)
                            crop=(0,100*i*ratio,300*ratio,100*ratio)
                            area=np.s_[40*ratio:61*ratio,76*ratio:208*ratio]
                            result,rgb=measure_stroke(brush,action,crop,area,step,scales[i],tint)
                            if name==STOCK:
                                scales[i]=result["scale"]
                            rows.append(result)
                            frames.append(rgb)
                    print(support,grid,step,wipe,path,name,
                          [(round(r["laid"],2),round(r["strong"],3),r["resumptions"]) for r in rows],flush=True)
                    values[name]=rows
                    panels.append((name,frames))
                all_cases[f"{wipe}/{path}"]=values
                if grid==4 and step==1:
                    sheet(output/f"{support}-{wipe}-{path}.png",panels)
            readings[f"{support}/{grid}/{step:g}"]=all_cases
            save(output/"clean.json",dict(kernel=NATIVE_ID,affinity=AFFINITY,trials=readings))


def compare(doc,prefix,crop,step,output):
    actions=doc["actions"]
    scales=[None]*3
    rows, views={},[]
    with TemporaryDirectory(dir=output.parent) as tmp, Engine(doc) as brush:
        for action in actions[:prefix]:
            brush.apply(action)
        initial=digest(brush,"flat")
        for name,first,later in zip(ARM_NAMES,(1.,AFFINITY,1.),(1.,AFFINITY,AFFINITY)):
            p=Path(tmp)/name
            pid=os.fork()
            if pid==0:
                try:
                    assert digest(brush,"flat")==initial
                    reports,frames=[],[]
                    for i,action in enumerate(actions[prefix:prefix+3]):
                        arm(brush,step,first if i==0 else later)
                        result,rgb=measure_stroke(brush,action,crop,None,step,scales[i])
                        reports.append(result)
                        frames.append(rgb)
                    save(p.with_suffix(".json"),reports)
                    np.save(p.with_suffix(".npy"),frames)
                except BaseException:
                    traceback.print_exc()
                    os._exit(1)
                os._exit(0)
            if os.waitpid(pid,0)[1]:
                raise RuntimeError(f"{name} replay failed")
            report=json.loads(p.with_suffix(".json").read_bytes())
            if name==STOCK:
                scales=[x["scale"] for x in report]
            rows[name]=report
            views.append((name,np.load(p.with_suffix(".npy"),allow_pickle=False)))
            print(step,name,
                  [(round(r["laid"],2),round(r["donor"],3),round(r["picked"],3),r["resumptions"]) for r in report],
                  flush=True)
    sheet(output,views)
    return rows


def wet(output):
    doc=json.loads((ROOT/"studies/artist-flat.json").read_text())
    doc.pop("leveling")
    profile(doc)
    doc["actions"]=doc["actions"][:5]+receiver_actions(doc)
    results={}
    for grid,step in STEPS:
        crop=tuple(x*grid//4 for x in (10,21,584,260))
        results[f"{grid}:{step:g}"]=compare(regrid(doc,grid),4,crop,step,output/f"wet-{grid}-{step:g}.png")
        save(output/"wet.json",dict(kernel=NATIVE_ID,affinity=AFFINITY,trials=results))


def painting(output):
    fixture,prefix,crop=CASES["thaw-ii"]
    study_path=FIXTURES/fixture
    doc=read_study(study_path)
    results={}
    for step in (1.,.5):
        results[f"{step:g}"]=compare(doc,prefix,crop,step,output/f"painting-{step:g}.png")
    save(output/"painting.json",dict(kernel=NATIVE_ID,affinity=AFFINITY,
                                    fixture_sha256=sha256(study_path.read_bytes()).hexdigest(),trials=results))


def long_sequence(output):
    sample,tint=study(.86,"prepared")
    sample.pop("leveling")
    profile(sample)
    canvas=sample["canvas"]
    ground=canvas["ground_map"]
    lanes=8
    raw=base64.b64decode(ground["height_um_f32le"])
    ground["height_um_f32le"]=base64.b64encode(raw*(lanes//4)).decode("ascii")
    canvas["height"]*=lanes//4
    ground["height"]*=lanes//4
    rows={}
    for wipe,charge in (("Loaded",.86),("Wipe left",.36)):
        rows[wipe]={}
        with Engine(sample) as brush:
            brush.apply(dict(sample["actions"][0],amount=charge))
            target=stocks(brush).sum()
        frozen=[None]*lanes
        for name,affinity in ((STOCK,1.),(PREFERRED_TIP,AFFINITY)):
            captures=[]
            with Engine(sample) as brush:
                arm(brush,1.,affinity)
                start(brush,sample["actions"][0],wipe,target)
                for i in range(lanes):
                    active=sample["actions"][1+i%4]
                    motion="straight" if wipe=="Loaded" else "alternating angle"
                    action=travel(active,.58,motion,1)
                    dy=400*(i//4)
                    action["points"]=[[t,x,y+dy,*pose] for t,x,y,*pose in action["points"]]
                    roi=(0,100*i,300,100)
                    record,_=measure_stroke(brush,action,roi,np.s_[40:61,76:208],1.,frozen[i],tint)
                    if name==STOCK:
                        frozen[i]=record["scale"]
                    captures.append(record)
            rows[wipe][name]=captures
            print(wipe,name,[(round(v["laid"],2),round(v["strong"],3)) for v in captures],flush=True)
    save(output/"long.json",dict(kernel=NATIVE_ID,affinity=AFFINITY,trials=rows))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    parser.add_argument("--part",choices=("clean","wet","painting","long"),required=True)
    args=parser.parse_args()
    args.output.mkdir(parents=True,exist_ok=True)
    with instrument():
        dict(clean=clean, wet=wet, painting=painting, long=long_sequence)[args.part](args.output)
