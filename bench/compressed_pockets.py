"""Vary available inter-bristle storage only where the hair bears on the firm surface."""
import argparse
from contextlib import contextmanager
import ctypes as ct
import json
from pathlib import Path

import numpy as np
from PIL import Image

import contact_audit
from contact_delivery import gesture, start
from engine import Engine, NATIVE_ID
from flick_loading import stocks
from group_release_replay import profile
from material_grid import regrid
from relative_bridges import ABI as BRIDGE_ABI, HOOKS as BRIDGE_HOOKS, arm as set_spacing
from relative_bridges import measured as measure_stroke
from relief_displacement import kernel
from rework_trials import ROOT, save
from second_pull import study
from shoreline_contact import digest, receiver_actions, rock
from track_takeover import travel

STEPS = ((4,1.), (4,.5), (8,1.))
CAPACITY_REDUCTION = .72
POCKET_HOOKS = [
    ("struct Hair {", "struct Hair {\n    float previous_solid_force=0.f;"),
    ("    float prev_pressure=0.f;", "    float prev_pressure=0.f;\n    float compressed_pocket=0.f;"),
    ("void exchange_pocket(bool touching_neighbor, float advance) {",
     "void exchange_pocket(bool touching_neighbor, float advance, float shrink=0.f) {"),
    ("        float ratio = touching_neighbor ? .55f + 1.35f * skin_share : 0.f;",
     "        float ratio = touching_neighbor ? (.55f + 1.35f * skin_share)*(1.f-shrink) : 0.f;"),
    ("a.exchange_pocket(end > start, advance);", """a.exchange_pocket(end > start, advance,
                        a.mechanical_contact ? compressed_pocket*a.previous_solid_force : 0.f);"""),
    ("            float bridge_reach =", """            a.previous_solid_force=force;
            float bridge_reach ="""),
]
POCKET_ABI = """
extern "C" void bp_compressed_pocket(Engine *e, float fraction) { e->compressed_pocket=fraction; }
"""


@contextmanager
def experiment():
    with kernel(BRIDGE_ABI+POCKET_ABI+contact_audit.ABI,[*BRIDGE_HOOKS,*POCKET_HOOKS,*contact_audit.HOOKS]) as lib:
        contact_audit.bind(lib)
        lib.bp_relative_bridges.argtypes=[ct.c_void_p,ct.c_int]
        lib.bp_relative_bridges.restype=None
        lib.bp_relative_bridges_read.argtypes=[ct.c_void_p,np.ctypeslib.ndpointer(np.float64,flags="C_CONTIGUOUS")]
        lib.bp_relative_bridges_read.restype=None
        lib.bp_compressed_pocket.argtypes=[ct.c_void_p,ct.c_float]
        lib.bp_compressed_pocket.restype=None
        yield


def arm(brush, spacing, step, amount):
    set_spacing(brush,spacing,step)
    brush.lib.bp_compressed_pocket(brush.handle,amount)


def wet_job(doc, prefix, crop, step, outpath):
    results, images = {}, {}
    arms = (("Oil-fast",0,0.,0.),("Compressed storage",0,CAPACITY_REDUCTION,CAPACITY_REDUCTION),
            ("Compressed on receivers",0,0.,CAPACITY_REDUCTION))
    arms += (("Spacing crossing",2,0.,0.),("Spacing with compression",2,CAPACITY_REDUCTION,CAPACITY_REDUCTION),
             ("Spacing then compression",2,0.,CAPACITY_REDUCTION))
    seed = None
    scales = [None]*3
    for name, spacing, crossing_strength, following_strength in arms:
        with Engine(doc) as brush:
            for action in doc["actions"][:prefix]:
                brush.apply(action)
            before = digest(brush,"flat")
            if seed is None:
                seed = before
            assert before==seed
            results[name], images[name] = [], []
            for i,action in enumerate(doc["actions"][prefix:prefix+3]):
                arm(brush,spacing if i==0 else 0,step,crossing_strength if i==0 else following_strength)
                row, image = measure_stroke(brush,action,crop,None,step,scales[i])
                if name=="Oil-fast":
                    scales[i]=row["scale"]
                row["pigment_by_store"]={k:r["native_donor_volume"]
                                         for k,r in brush.brush_inventory("flat")["stores"].items()}
                results[name].append(row)
                images[name].append(image)
            print(name,step,[(round(s["laid"],2),round(s["donor"],3),s["resumptions"]) for s in results[name]],flush=True)
    # The full crops are small enough to keep at the native pitch.
    width,height=crop[2:]
    sheet=Image.new("RGB",(width*len(arms),height*3),"#faf8f4")
    for column,(name,*_) in enumerate(arms):
        for row,im in enumerate(images[name]):
            sheet.paste(Image.fromarray(im),(width*column,height*row))
    sheet.save(outpath)
    return results


def tagged(output):
    doc=json.loads((ROOT/"studies/artist-flat.json").read_text())
    doc.pop("leveling")
    profile(doc)
    doc["actions"]=doc["actions"][:5]+receiver_actions(doc)
    results={}
    for grid,step in STEPS:
        key=f"{grid}:{step:g}"
        crop=tuple(v*grid//4 for v in (10,21,584,260))
        results[key]=wet_job(regrid(doc,grid),4,crop,step,output/f"crossing-{grid}-{step:g}.png")
        save(output/"tagged.json",dict(native=NATIVE_ID,capacity_reduction=CAPACITY_REDUCTION,results=results))


def clean(output):
    results={}
    cases=(("Loaded",.58,"straight",.86),("Wipe left",.58,"alternating angle",.36),
           ("Even",.20,"straight",.20),("Wipe left",.44,"short lift",.30))
    for support in ("prepared","smooth"):
        starter,tint=study(.86,support)
        starter.pop("leveling")
        profile(starter)
        for grid,step in STEPS:
            doc=regrid(starter,grid)
            scale=grid//4
            info={}
            for wipe,peak,path,charge in cases:
                with Engine(doc) as brush:
                    brush.apply(dict(doc["actions"][0],amount=charge))
                    target=stocks(brush).sum()
                scales=[None]*3
                commands=[]
                for i,original in enumerate(doc["actions"][1:4]):
                    if path=="short lift":
                        command=rock(gesture(original,peak),doc["brushes"]["flat"],.9,False,short=True)
                    else:
                        command=travel(original,peak,path,1)
                    commands.append(command)
                rows={}
                for name, first, later in (("Oil-fast",0.,0.),("Compressed storage",CAPACITY_REDUCTION,CAPACITY_REDUCTION),
                                           ("Compressed after first",0.,CAPACITY_REDUCTION)):
                    with Engine(doc) as brush:
                        start(brush,doc["actions"][0],wipe,target)
                        readings=[]
                        for i,command in enumerate(commands):
                            arm(brush,0,step,first if i==0 else later)
                            box=(0,100*i*scale,300*scale,100*scale)
                            roi=np.s_[40*scale:61*scale,76*scale:208*scale]
                            read,rgb=measure_stroke(brush,command,box,roi,step,scales[i],tint)
                            if name=="Oil-fast":
                                scales[i]=read["scale"]
                            readings.append(read)
                            if grid==4 and step==1:
                                Image.fromarray(rgb).save(output/f"{support}-{wipe}-{path}-{name}-{i+1}.png")
                        rows[name]=readings
                    print(support,grid,step,wipe,path,name,
                          [(round(v["laid"],2),round(v["strong"],4),v["resumptions"]) for v in rows[name]],flush=True)
                info[f"{wipe}/{path}"]=rows
            results[f"{support}/{grid}/{step:g}"]=info
            save(output/"clean.json",dict(native=NATIVE_ID,capacity_reduction=CAPACITY_REDUCTION,results=results))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    parser.add_argument("--part",choices=("clean","tagged"),required=True)
    opt=parser.parse_args()
    opt.output.mkdir(parents=True,exist_ok=True)
    with experiment():
        (clean if opt.part=="clean" else tagged)(opt.output)
