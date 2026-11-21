"""Compare the fixed displacement trials on native scans from two oil sets."""
import argparse
import json
from pathlib import Path
from zipfile import ZipFile

import numpy as np
from PIL import Image,ImageDraw

from relief_displacement import OUT, kernel
from ferrule_turn import source_image
from lift_path import observations, render, image_contrast
from terminal_turn import registered_end
from track_ground import GROUND, OLD, experiment, fit, gesture, on_ground, prepare_mark, rgb_samples, save, smudges


def main(archive,gap=False,sliding=False,layered=False,pressure_layers=False):
    layered=layered or pressure_layers
    sliding=sliding or layered
    gap=gap or sliding
    output=OUT.parent/("sliding-gap" if sliding else "moving-gap") if gap else OUT
    if layered:
        output=OUT.parent/("layered-flow" if pressure_layers else "layered-slide")
    with np.load(GROUND) as bed:
        relief=bed["plain_relief_um"]
    plate=Image.new("RGB",(900,540),"white")
    pen=ImageDraw.Draw(plate)
    rows=[]
    with ZipFile(archive) as z,kernel() as lib:
        for series,marks in (("oil0",(23,24,25)),("oil2",(10,14,17))):
            protocol=json.loads(OLD.read_text())
            group=protocol["group"]=f"Dataset/shape/{series}/{series}"
            sheet=np.asarray(smudges.read_image(z,group+".png","RGB"),dtype=float)
            params=fit(z,protocol,sheet)
            scale=protocol["native_units_per_source_pixel"]*protocol["scale"]
            for mark in marks:
                doc,center,length,_,_,low=prepare_mark(z,protocol,params,mark,sheet)
                doc=on_ground(gesture(doc,1,2),relief,"cotton")
                scan=source_image(z,group,mark)
                _,_,_,transform=registered_end(z,group,mark,sheet,scan,center,length,params)
                xy,_,remaining,ref,valid=observations(center,length,params["width_px"],scan,transform,params)
                sites=(xy-low)*scale
                entry=dict(series=series,mark=mark,cases={})
                frames=[("Real oil",scan)]
                modes=("gap","sliding-gap") if sliding else ((0,"gap") if gap else range(6))
                if layered:
                    modes=("layered-slide","layered-flow") if pressure_layers else ("sliding-gap","layered-slide")
                for mode in modes:
                    lib.trial_route(0 if gap else mode)
                    if mode in ("gap","sliding-gap","layered-slide","layered-flow"):
                        doc["wet_rework"]["squeeze_routing"]=mode
                    frame,_,error=render(doc)
                    signal=image_contrast(rgb_samples(np.asarray(frame,dtype=float),sites),params)
                    metrics={}
                    for label,region in (("last_width",remaining<=1.),("last_quarter",remaining<=.25)):
                        mask=valid & region[:,None]
                        dark=(ref>=.65)&mask
                        predicted=(signal>=.65)&mask
                        metrics[label]=dict(valid=int(mask.sum()),dark=int(dark.sum()),predicted=int(predicted.sum()),
                                            coincident=int((dark&predicted).sum()),contrast_mae=float(np.mean(abs(signal[mask]-ref[mask]))))
                    entry["cases"][mode]=dict(regions=metrics,balance=error)
                    if mode in (0,3,"gap","sliding-gap","layered-slide","layered-flow"):
                        inv=np.linalg.inv(np.vstack([transform.T,[0,0,1]]))[:2]
                        inv[:,2]-=low
                        label={0:"Current pressure",3:"Receiving film eases the rise","gap":"Moving bristle gap",
                               "sliding-gap":"Moving gap with sliding","layered-slide":"Sliding by paint depth","layered-flow":"Sliding and pressure by depth" }[mode]
                        frames.append((label,
                                       frame.transform(scan.size,Image.Transform.AFFINE,(inv*scale).ravel(),Image.Resampling.BILINEAR,
                                                       fillcolor=tuple(params["paper"]))))
                rows.append(entry)
                if mark==marks[0]:
                    top=0 if series=="oil0" else 270
                    point=center[-1]@transform[:2]+transform[-1]
                    x,y=np.floor(point-55).astype(int)
                    for i,(label,img) in enumerate(frames):
                        label_x=i*300+8
                        pen.text((label_x,top+5),f"{series} / {mark}   {label}",fill="black")
                        padded=Image.new("RGB",(110,110),tuple(params["paper"]))
                        padded.paste(img,(-x,-y))
                        whole=img.copy()
                        ImageDraw.Draw(whole).rectangle((x,y,x+109,y+109),outline="#43756b",width=2)
                        whole.thumbnail((275,112),Image.Resampling.LANCZOS)
                        plate.paste(whole,(label_x,top+24))
                        plate.paste(padded,(label_x,top+145))
    output.mkdir(exist_ok=True,parents=True)
    save(output/"registered-oils.json",dict(archive_sha256=experiment.sha(archive),rows=rows))
    plate.save(output/"Oil-endings.png")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("archive",type=Path)
    p.add_argument("--gap",action="store_true")
    p.add_argument("--sliding",action="store_true")
    p.add_argument("--layered",action="store_true")
    p.add_argument("--pressure-layers",action="store_true")
    args=p.parse_args()
    main(args.archive,args.gap,args.sliding,args.layered,args.pressure_layers)
