"""Trace donor paint through a skim and two landings; revisit registered scans and filmed lifts."""
import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import zipfile

import numpy as np
from PIL import Image

from native_strokes import Engine, ROOT, SETTINGS, ledger, plane, png
sys.path.insert(0,str(ROOT.parent/"pickup-film/bench"))
import smudges
sys.path.insert(0,str(ROOT.parent/"bristle-paint-v4/analysis"))
from measure_edge import edge_reading
from measure_lift import checked_sources


def landings():
    path=ROOT.parent/"pickup-film/studies/two-clean-landings.json"
    source=json.loads(path.read_text())
    readings={}
    for name,skim,delay,between in (("no_skim",0,0,0),("thin",.15,0,0),("original",1,0,0),
                                    ("set_donor",1,240,0),("set_top",1,0,240),("absent",1,0,0),
                                    ("wipe_again",1,0,0)):
        d=deepcopy(source)
        d["leveling"]=SETTINGS
        actions=d["actions"]
        actions[0]["tracer"]=1
        if name=="absent":
            actions[0]["amount"]=0
        actions[2]["seconds"]=delay
        actions[3]["amount"] *= skim
        records={}
        with Engine(d) as e:
            for i,a in enumerate(actions):
                if i==4 and skim==0:
                    continue  # An empty skimming brush would pick up donor.
                if i==5 and between:
                    e.apply(dict(op="wait",seconds=between))
                if i==7 and name=="wipe_again":
                    e.apply(dict(op="wipe",brush="flat"))
                e.apply(a)
                if i in (1,4,6,7,8):
                    info=ledger(e)
                    tag=plane(e,"tracer")
                    records[str(i+1)]=dict(canvas_donor=info["donor_units"],
                            held_by_receiver=info["tracer"]["on_brushes"]["flat"],
                            picked_during_pass=info["tracer"]["last_picked_up"],
                            deposited_during_pass=info["tracer"]["last_deposited"],
                            first_landing_donor=float(tag[33:84,204:407].sum(dtype=float)),
                            second_landing_donor=float(tag[131:182,204:407].sum(dtype=float)),
                            tracer_balance_error=info["tracer_balance_error"])
        readings[name]=records
    for name in ("absent","set_donor","set_top","wipe_again"):
        end=readings[name]["9"]
        assert end["first_landing_donor"]==end["second_landing_donor"]==0, (name,end)
    for name in ("no_skim","thin","original"):
        end=readings[name]["9"]
        assert end["first_landing_donor"]>0 and end["second_landing_donor"]>0
    return readings


class FlowEngine(Engine):
    def __init__(self, doc):
        super().__init__(dict(doc,leveling=SETTINGS))


def scanned(out):
    assert hashlib.sha256(smudges.ARCHIVE.read_bytes()).hexdigest()==smudges.EXPECTED_ARCHIVE
    report={}
    with tempfile.TemporaryDirectory() as tmp, zipfile.ZipFile(smudges.ARCHIVE) as archive:
        # RealBrush names are zero based. All twelve have previously been seen.
        for label,engine in (("legacy",Engine),("flow",FlowEngine)):
            args=SimpleNamespace(geometry=1.,scale=1,calibrated=True,color="#2638af",release_widths=0,
                                 out=Path(tmp)/label)
            for idx in range(12):
                data=smudges.case(idx,archive,args,engine)
                row=report.setdefault(str(idx),{})
                row[label]=dict(near_film_error=data["film_errors"]["near"],
                                width_at_12pct=data["simulation"]["near"]["occupied_width"]["0.12"],
                                mean_signal=data["simulation"]["near"]["mean_signal"])
                row["reference"]=dict(width_at_12pct=data["reference"]["near"]["occupied_width"]["0.12"],
                                      mean_signal=data["reference"]["near"]["mean_signal"])
                if idx in (4,8):
                    folder=args.out/("smudge"+str(idx))
                    for pic,target in (("scan",f"scan-{idx}"),("after",f"{label}-smudge-{idx}")):
                        if pic=="scan" and label=="flow":
                            continue
                        image=Image.open(folder/(pic+".png"))
                        image.save(out/(target+".png"))
                    if idx==8 and label=="flow":
                        row["timed_donor"]=weak_edge(folder,archive,args)
    return report


def weak_edge(folder,archive,args):
    doc=json.loads((folder/"gesture.json").read_text())
    doc["actions"][0]["tracer"]=1
    name=smudges.FOLDER+"smudge8"
    size=(doc["canvas"]["width"]-48,doc["canvas"]["height"]-48)
    mask=np.asarray(smudges.read_image(archive,name+"_backmask.png","L").resize(size,Image.Resampling.NEAREST))<128
    geom=smudges.path_geometry(smudges.read_ribs(archive,name)[-1],size)
    distance,xy,donor,_=smudges.grid(geom,mask)
    near=(distance>=.125)&(distance<=1.)
    with np.load(folder/"profiles.npz") as saved:
        real=saved["reference"]
    outside=(real<.12)&np.isfinite(real)&(~donor)&near[:,None]
    all_near=np.isfinite(real)&(~donor)&near[:,None]
    readings={}
    with FlowEngine(doc) as e:
        rect=[24,24,*size]
        ground=smudges.raster(e,rect,1)
        for a in doc["actions"][:2]:
            e.apply(a)
        before=smudges.raster(e,rect,1)
        strength=np.percentile(abs(before-ground).max(axis=2)[mask],90)
        e.apply(doc["actions"][2])
        for seconds in (0,60):
            e.apply(dict(op="wait",seconds=seconds))
            tag=np.asarray(e.surface("tracer",rect)).reshape(size[1],size[0])
            local=smudges.sample(tag,xy)
            image=smudges.raster(e,rect,1)
            visible=smudges.sample(smudges.signal(image,before,strength),xy)
            visible[donor]=np.nan
            widths=smudges.measurements(visible,distance)["near"]["occupied_width"]
            readings[str(seconds)]=dict(width_at_12pct=widths["0.12"],
                sampled_donor_fraction_outside_scan_12pct=float(local[outside].sum()/local[all_near].sum()),
                summed_donor_depth_near=float(local[all_near].sum()),note="Equal sampling in registered stroke coordinates")
    return readings


def filmed(out):
    fixtures=ROOT.parent/"bristle-paint-v4"
    evidence=fixtures/"evidence"
    checked_sources(evidence)
    readings={}
    for speed,study in (("slow","wet-crossing-canvas"),("quick","quick-crossing-canvas")):
        doc=json.loads((fixtures/"studies"/(study+".json")).read_text())
        for label,engine in (("legacy",Engine),("flow",FlowEngine)):
            with engine(doc) as e:
                for a in doc["actions"]:
                    e.apply(a)
                (out/f"{speed}-{label}.png").write_bytes(png(e.pixels()))
        group={}
        for label,case,override in (("physical","filmed_oil",None),("Bizarro","bizarro",None),
                                    ("legacy","after",out/f"{speed}-legacy.png"),("flow","after",out/f"{speed}-flow.png")):
            reading=edge_reading(evidence,case,override,quick=speed=="quick",cutoff=.15)
            group[label]=dict(sampled=len(reading["profiles"]),
                              dark_rim_rows=sum(r["difference_pp"]>=10 for r in reading["profiles"]),
                              median_rim_contrast_pp=reading["median_difference_pp"])
        readings[speed]=group
    return readings


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("output",type=Path)
    out=p.parse_args().output
    out.mkdir(parents=True,exist_ok=True)
    for name,measure in (("two-landings",landings),("filmed-lifts",lambda:filmed(out)),
                         ("scanned-smudges",lambda:scanned(out))):
        result=measure()
        (out/(name+".json")).write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
