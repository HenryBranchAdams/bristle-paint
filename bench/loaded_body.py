"""Vary the red brush preparation and film attenuation independently on registered oils."""
import argparse
import copy
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from ground_coupon import GROUND,on_ground
from rework_trials import ROOT,Engine,save

OUT=ROOT/"outputs/paint-physics/evidence/loaded-body"

def material(b):
    h=hashlib.sha256()
    for field in ("amount","tracer","bound","mobile","bound_tracer"):
        h.update(b.surface(field))
    for brush in sorted(b.brushes): h.update(b.hair_states(brush))
    return h.hexdigest()


def regions(doc,scan,front,back):
    w,h=scan.size
    yy,xx=np.mgrid[:h,:w]
    pts=doc["actions"][-1]["points"]
    direction=np.subtract(pts[-1][1:3],pts[0][1:3])
    pitch=doc["canvas"]["pixels_per_unit"]
    # Registration used by the source replays: one source pixel spans .32 base units.
    nw,nh=round(.32*w)*pitch,round(.32*h)*pitch
    ox,oy=(doc["canvas"]["width"]-nw)//2,(doc["canvas"]["height"]-nh)//2
    along=(xx*nw/w*direction[0]+yy*nh/h*direction[1])/np.linalg.norm(direction)
    overlap=front & back
    def interior(mask):
        return np.array(Image.fromarray(np.uint8(mask)*255).filter(ImageFilter.MinFilter(11)))>0
    red=interior(front & ~back)
    return [ox,oy,nw,nh],dict(entry=red & (along<along[overlap].min()),crossing=interior(overlap),
        downstream=red & (along>along[overlap].max()),blue=interior(back & ~front))


def frame(doc,scan,masks,crop):
    with Engine(doc) as b:
        for a in doc["actions"]:
            b.apply(a)
            if a["op"]=="load": charge=b.stats()["brushes"][a["brush"]]["load"]
        s=b.stats()
        assert abs(s["balance_error"])<4e-6*s["supplied"]
        w,h,p=b.pixels(crop)
        im=Image.frombytes("RGB",(w,h),p).resize(scan.size,Image.Resampling.BOX)
        dep=np.array(b.surface("amount",crop)).reshape(h,w)
        measurements={}
        for name,mask in masks.items():
            native=np.array(Image.fromarray(mask).resize((w,h),Image.Resampling.NEAREST))
            if not mask.any(): continue
            pred=np.asarray(im)[mask].astype(float)
            real=np.asarray(scan)[mask].astype(float)
            measurements[name]=dict(sites=int(mask.sum()),rgb=np.median(pred,axis=0).tolist(),
                observed=np.median(real,axis=0).tolist(),mae=float(np.abs(pred-real).mean()),
                film_um=float(dep[native].mean()*doc["canvas"]["ground_map"]["paint_unit_um"]),
                bare=float((dep[native]<=1e-8).mean()))
        return dict(fields=material(b),charge=charge,stroke=s["last_stroke"],balance=s["balance_error"],
                    donor_on_brush=s["tracer"]["on_brushes"]["receiver"],regions=measurements),im


def prepare(doc,dose):
    red=doc["actions"][-2]
    if dose=="full": red["amount"]=1.
    if dose=="half": red["amount"]*=.5
    if dose=="exterior": red["coat_fraction"]=.15


def scans(archive,marks):
    from matched_receiver import OUT as PRIOR,Pair,experiment,pair_docs,wider,smudges
    smudges.ARCHIVE=archive
    protocol=json.loads((PRIOR/"matched-receiver.json").read_text())
    fit=experiment.fitted()
    rows=[]
    with np.load(GROUND) as g: relief=g["plain_relief_um"]
    with ZipFile(archive) as z:
        for mark in marks:
            scale=4 if mark==14 else 2
            pair=Pair(z,mark,fit["source_widths"])
            _,base=pair_docs(pair,fit,scale)
            base=on_ground(wider(base,protocol["width_multiplier"]),relief,"cotton")
            base["wet_rework"].update(squeeze_routing="layered-flow",squeeze_depth={"by_brush":{"receiver":.25}})
            scan=smudges.read_image(z,pair.name+".png","RGB")
            masks=[np.array(smudges.read_image(z,pair.name+suffix,"L"))<128 for suffix in ("_frontmask.png","_backmask.png")]
            crop,regions_=regions(base,scan,*masks)
            views=[("Photographed oil",scan)]
            for dose in (("half","original","full","exterior") if mark==14 else ("original","full")):
                doc=copy.deepcopy(base)
                prepare(doc,dose)
                ref=None
                for gain in (1.,2.):
                    doc["optical_depth_scale"]=gain
                    r,im=frame(doc,scan,regions_,crop)
                    if ref is None:ref=r["fields"]
                    assert ref==r["fields"]
                    rows.append(dict(mark=mark,scale=scale,dose=dose,gain=gain,**r))
                    if mark==14 and (dose=="original" or (dose=="full" and gain==1)):
                        views.append((f"{dose} load / {gain:g}x optics",im))
            if mark==14: plot(views)
            save(OUT/"scans.json",rows)


def plot(views):
    w=232
    sheet=Image.new("RGB",(4*w,640),"#f7f6f1");d=ImageDraw.Draw(sheet)
    for j,(label,im) in enumerate(views):
        x=w*j+5
        d.text((x,6),label,fill="black")
        thumb=im.copy();thumb.thumbnail((218,300))
        sheet.paste(thumb,(x,27))
        for y,box,title in ((342,(425,170,645,292),"Loaded red"),(494,(317,310,537,432),"Wet crossing")):
            d.text((x,y),title,fill="black")
            sheet.paste(im.crop(box),(x,y+18))
    sheet.save(OUT/"Oil-entry.png")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive",type=Path)
    args=parser.parse_args()
    OUT.mkdir(exist_ok=True,parents=True)
    scans(args.archive,(14,16,18,20,24))
