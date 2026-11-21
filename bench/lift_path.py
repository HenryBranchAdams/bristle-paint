"""Test physical stroke placement inferred from observations before the endpoint."""
import argparse
import copy
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from matplotlib import font_manager

from terminal_turn import registered_end
from ferrule_turn import source_image
from last_tips import dark_track_location
from track_ground import (Engine, GROUND, OLD, ROOT, experiment, fit, gesture, on_ground,
                          prepare_mark, rgb_samples, save, smudges)
from engine import NATIVE_ID

OUT=ROOT/"outputs/paint-physics/evidence/lift-path"


def annotations(archive,key):
    # Record order matches the stroke list. The integer labels in .ends may repeat.
    rows=[]
    for line in archive.read(key).decode().splitlines():
        fields=line.split()
        if not fields:
            continue
        if fields[0][0].isalpha():
            rows.append([])
        else:
            rows[-1].append(list(map(float,fields)))
    return [np.asarray(v) for v in rows]


def basis(axis):
    gradient=np.gradient(axis,axis=0)
    tangent=gradient/np.maximum(1e-12,np.linalg.norm(gradient,axis=1))[:,None]
    return tangent,np.column_stack([-tangent[:,1],tangent[:,0]])


def image_contrast(rgb,params):
    paper=np.array(params["paper"])
    return np.max(np.abs(rgb-paper),axis=-1)/max(abs(paper-params["pigment"]))


def observations(center,length,width,source,transform,params):
    stations=np.arange(np.ceil(max(0.,length[-1]-1.5*width)),np.floor(length[-1])+1)
    axis=np.column_stack([np.interp(stations,length,v) for v in center.T])
    _,normal=basis(axis)
    across=np.arange(-int(width*.6),int(width*.6)+1)
    xy=axis[:,None,:]+normal[:,None,:]*across[None,:,None]
    mapped=xy@transform[:2]+transform[-1]
    rgb=rgb_samples(np.asarray(source,dtype=float),mapped)
    valid=((mapped[...,0]>=0)&(mapped[...,0]<source.width-1)
           &(mapped[...,1]>=0)&(mapped[...,1]<source.height-1)&np.isfinite(rgb).all(axis=2))
    return xy,across,(length[-1]-stations)/width,image_contrast(rgb,params),valid


def centers(signal,across,valid):
    weights=np.where(valid,signal**2,0)
    den=weights.sum(axis=1)
    return np.divide(weights@across,den,out=np.full(len(den),np.nan),where=den>1e-7)


def body_estimate(src,sim,across,remaining,valid,width):
    delta=(centers(src,across,valid)-centers(sim,across,valid))/width
    body=(remaining>=.5)&(remaining<=1.5)&np.isfinite(delta)
    levels=delta[body]
    if not len(levels):
        raise ValueError("No registered body rows available to estimate lateral placement")
    return dict(across_widths=float(np.clip(np.median(levels),-.5,.5)),body_rows=len(levels),
                quartiles=np.quantile(levels,[.25,.5,.75]).tolist())


def moved(doc,displacement,raw=None):
    revised=copy.deepcopy(doc)
    poses=revised["actions"][-1]["points"]
    axis=np.asarray(poses)[:,1:3]
    width=revised["brushes"]["flat"]
    length=np.r_[0.,np.cumsum(np.linalg.norm(np.diff(axis,axis=0),axis=1))]
    _,normal=basis(axis)
    if raw is None:
        fraction=np.clip(2.5-(length[-1]-length)/width,0,1)
        target=axis+normal*(width*displacement*fraction[:,None])
    else:
        arclength=np.r_[0.,np.cumsum(np.linalg.norm(np.diff(raw,axis=0),axis=1))]
        target=np.column_stack([np.interp(length/length[-1],arclength/arclength[-1],v) for v in raw.T])
    for pose,coord in zip(poses,target):
        pose[1:3]=coord.tolist()
    return revised


def render(doc):
    with Engine(doc) as brush:
        for action in doc["actions"]:
            brush.apply(action)
        w,h,data=brush.pixels()
        material=np.array(brush.surface("amount")).reshape(h,w)
        stats=brush.stats()
        assert abs(stats["balance_error"]) < 4e-6*stats["supplied"]
    return Image.frombytes("RGB",(w,h),data),material,stats["balance_error"]


def score(signal,depth,src,valid,mask,across):
    selected=valid[mask]
    dark=(src[mask]>=.65)&selected
    pred=(signal[mask]>=.65)&selected
    mean=lambda arr:float(arr.mean()) if arr.size else None
    offset=(centers(signal,across,valid)-centers(src,across,valid))[mask]
    return dict(dark=int(dark.sum()),predicted=int(pred.sum()),coincident=int((dark&pred).sum()),
                valid=int(selected.sum()),contrast_mae=mean(abs(signal[mask]-src[mask])[selected]),
                centroid_mae_px=mean(abs(offset[np.isfinite(offset)])),
                depth_ranking=dark_track_location(depth[mask],dark,selected))


def study(series,archive):
    folder=OUT/series
    folder.mkdir(parents=True,exist_ok=True)
    p=json.loads(OLD.read_text())
    group=p["group"]=f"Dataset/shape/{series}/{series}"
    smudges.ARCHIVE=archive
    with np.load(GROUND) as z:
        relief=z["plain_relief_um"]
    marks=(4,9,14,6,12,16) if series=="oil2" else (7,21,36,8,22,37)
    all_rows=[]
    plate=Image.new("RGB",(710,61+128*len(marks)),"white")
    draw=ImageDraw.Draw(plate)
    font=lambda n: ImageFont.truetype(font_manager.findfont("DejaVu Sans"),n)
    draw.text((10,5),"Where does the finishing streak land?",fill="#193237",font=font(22))
    labels=("Real oil","Spine replay","Traced path","Body offset","Lean to side")
    for i,label in enumerate(labels):
        draw.text((41+134*i,40),label,fill="#193237",font=font(15))
    with experiment.archive() as z:
        sheet=np.asarray(smudges.read_image(z,group+".png","RGB"),dtype=float)
        dims=[sheet.shape[1],sheet.shape[0]]
        params=fit(z,p,sheet)
        width=params["width_px"]
        scale=p["scale"]*p["native_units_per_source_pixel"]
        paths=annotations(z,group+".path")
        ends=annotations(z,group+".ends")
        for j,mark in enumerate(marks):
            base,center,length,_,_,low=prepare_mark(z,p,params,mark,sheet)
            doc=on_ground(gesture(base,1,2),relief,"cotton")
            source=source_image(z,group,mark)
            _,_,_,transform=registered_end(z,group,mark,sheet,source,center,length,params)
            xy,across,remaining,ref,valid=observations(center,length,width,source,transform,params)
            sites=(xy-low)*scale
            frame,depth,err=render(doc)
            sim=image_contrast(rgb_samples(np.asarray(frame,dtype=float),sites),params)
            estimate=body_estimate(ref,sim,across,remaining,valid,width)
            clicks=ends[mark]*dims
            path=paths[mark]*dims
            if np.linalg.norm(path[0]-clicks[0])+np.linalg.norm(path[-1]-clicks[1])>np.linalg.norm(path[-1]-clicks[0])+np.linalg.norm(path[0]-clicks[1]):
                path=path[::-1]
            raw=(np.vstack((clicks[0],path,clicks[1]))-low)*scale
            left,top=np.floor(center[-1]@transform[:2]+transform[-1]-60).astype(int)
            inv=np.linalg.inv(np.vstack([transform.T,[0,0,1]]))
            matrix=scale*np.column_stack([inv[:2,:2],inv[:2,:2]@[left,top]+inv[:2,2]-low])
            y=61+128*j
            tile=Image.new("RGB",(120,120),tuple(params["paper"]))
            tile.paste(source,(-left,-top))
            plate.paste(tile,(41,y))
            draw.text((7,y+48),f"{mark:02}",font=font(14),fill="#193237")
            cases={"spine":doc,"traced":moved(doc,0,raw),"offset":moved(doc,estimate["across_widths"])}
            # In-plane ferrule is broadside. Give the side suggested by the
            # earlier color centroid increasing normal load as pressure falls.
            lean=copy.deepcopy(doc)
            poses=lean["actions"][-1]["points"]
            axis=np.asarray(poses)[:,1:3]
            distance=np.r_[0.,np.cumsum(np.linalg.norm(np.diff(axis,axis=0),axis=1))]
            signed_lean=float(np.clip(2*estimate["across_widths"],-1,1))
            for pose,station in zip(poses,distance):
                on_exit=distance[-1]-station <= 2*lean["brushes"]["flat"]
                pose.append(signed_lean*max(0,1-pose[3]/.85) if on_exit else 0.)
            cases["lean"]=lean
            record=dict(mark=mark,estimate=estimate,endpoint_click_minus_spine_px=(clicks[-1]-center[-1]).tolist(),
                        trace_end_minus_click_px=(path[-1]-clicks[-1]).tolist(),cases={})
            for i,(name,active) in enumerate(cases.items(),1):
                if name!="spine":
                    frame,depth,err=render(active)
                    sim=image_contrast(rgb_samples(np.asarray(frame,dtype=float),sites),params)
                material=smudges.sample(depth,sites)
                masks=dict(body=remaining>=.5,end=remaining<=.25)
                record["cases"][name]={key:score(sim,material,ref,valid,mask,across) for key,mask in masks.items()}
                record["cases"][name]["balance_error"]=err
                plate.paste(frame.transform((120,120),Image.Transform.AFFINE,matrix.ravel(),Image.Resampling.BILINEAR,
                            fillcolor=tuple(params["paper"])),(41+134*i,y))
                if series=="oil2" and mark==9 and name=="offset":
                    save(folder/"offset-09.json",active)
            all_rows.append(record)
            print(series,mark,flush=True)
    plate.save(folder/"Lift-path.png")
    save(folder/"positions.json",dict(kernel=NATIVE_ID,archive_sha256=experiment.sha(archive),
                                      params=params,group=group,rows=all_rows))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive",type=Path)
    parser.add_argument("series",choices=("oil0","oil2"))
    args=parser.parse_args()
    study(args.series,args.archive)
