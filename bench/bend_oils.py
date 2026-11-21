"""Carry a fixed residual bend from the nylon experiment into oil-mark and wet-print trials."""
import argparse
import copy
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from matplotlib import font_manager

from bend_memory import OUT
from engine import HAIR_FIELDS
from ferrule_prints import document
from ferrule_turn import source_image
from lift_path import observations, render, image_contrast, score
from measurement import region_mass
from terminal_turn import registered_end
from track_ground import (Engine, GROUND, OLD, NATIVE_ID, experiment, fit, gesture, on_ground,
                          prepare_mark, rgb_samples, save, smudges)


def tip_path(doc):
    stroke=doc["actions"][-1]
    times=[p[0] for p in stroke["points"]]
    samples=[]
    with Engine(doc) as brush:
        for action in doc["actions"][:-1]:
            brush.apply(action)
        def observe(ms):
            hairs=np.array(brush.hair_states("flat")).reshape(-1,len(HAIR_FIELDS))
            samples.append((ms,*hairs[:,2:4].mean(axis=0,dtype=np.float64)))
        brush.apply(stroke,observer=observe,interval_ms=.1)
    t,x,y=np.asarray(samples).T
    return np.column_stack([np.interp(times,t,axis) for axis in (x,y)])


def follow_tips(original, bent):
    # The original gesture already uses the scanned spine. Estimate this extra
    # correction at fixed iteration count using only the simulated tip geometry.
    reference=tip_path(original)
    adjusted=copy.deepcopy(bent)
    rms=[]
    for step in range(3):
        difference=reference-tip_path(adjusted)
        rms.append(float(np.sqrt(np.mean(np.sum(difference**2,axis=1)))))
        if step<2:
            for pose,delta in zip(adjusted["actions"][-1]["points"],difference):
                pose[1]+=float(delta[0])
                pose[2]+=float(delta[1])
    return adjusted,rms


def compare_oils(archive, limit):
    specimen_ids = {"oil2":(9,13,12), "oil0":(21,33,22)}
    smudges.ARCHIVE = archive
    with np.load(GROUND) as z:
        relief = z["plain_relief_um"]
    plate = Image.new("RGB",(1238,65+136*6),"white")
    draw = ImageDraw.Draw(plate)
    def label(x,y,line,size):
        font = ImageFont.truetype(font_manager.findfont("DejaVu Sans"),size)
        draw.text((x,y),line,font=font,fill="#20363b")
    label(10,6,"The same oil stroke with a retained bristle bend",22)
    for j,title in enumerate(("Scanned oil","Original brush","Same handle path","Matched tip path")):
        label(53+296*j,40,title+"    ·    tip detail",15)
    rows = []
    with experiment.archive() as z:
        for series,marks in specimen_ids.items():
            protocol = json.loads(OLD.read_text())
            group = protocol["group"] = f"Dataset/shape/{series}/{series}"
            sheet = np.asarray(smudges.read_image(z,group+".png","RGB"),dtype=float)
            params = fit(z,protocol,sheet)
            scale = protocol["native_units_per_source_pixel"]*protocol["scale"]
            for mark in marks:
                base,center,length,_,_,low = prepare_mark(z,protocol,params,mark,sheet)
                doc = on_ground(gesture(base,1,2),relief,"cotton")
                scan = source_image(z,group,mark)
                _,_,_,transform = registered_end(z,group,mark,sheet,scan,center,length,params)
                xy,across,remaining,ref,valid = observations(center,length,params["width_px"],scan,transform,params)
                sites = (xy-low)*scale
                endpoint = center[-1]@transform[:2]+transform[-1]
                left,top = np.floor(endpoint-60).astype(int)
                crop = (left,top,left+120,top+120)
                inverse = np.linalg.inv(np.vstack([transform.T,[0,0,1]]))
                matrix = inverse[:2].copy()
                matrix[:,2] -= low
                y = 65+136*len(rows)
                label(5,y+45,series,13)
                label(8,y+63,f"{mark:02d}",15)
                row = dict(series=series,mark=mark,cases={})
                frames = [scan]
                bent = dict(doc,retained_bend_mm={"flat":limit})
                corrected,rms = follow_tips(doc,bent)
                row["tip_center_rms_px_before_and_after_each_edit"] = rms
                if series=="oil2" and mark==9:
                    save(OUT/"corrected-09.json",corrected)
                for name,study in (("original",doc),("bend",bent),("matched_tips",corrected)):
                    frame,amount,error = render(study)
                    signal = image_contrast(rgb_samples(np.asarray(frame,dtype=float),sites),params)
                    depth = smudges.sample(amount,sites)
                    row["cases"][name] = score(signal,depth,ref,valid,remaining<=.25,across)
                    row["cases"][name]["balance_error"] = error
                    frames.append(frame.transform(scan.size,Image.Transform.AFFINE,(matrix*scale).ravel(),
                                  Image.Resampling.BILINEAR,fillcolor=tuple(params["paper"])))
                for i,img in enumerate(frames):
                    # Extend the native detail beyond the crop with its paper color.
                    zoom = Image.new("RGB",(120,120),tuple(params["paper"]))
                    zoom.paste(img,(-crop[0],-crop[1]))
                    whole = img.copy()
                    box = ImageDraw.Draw(whole)
                    box.rectangle(crop,outline="#588481",width=2)
                    whole.thumbnail((159,119),Image.Resampling.LANCZOS)
                    x=51+i*296
                    plate.paste(whole,(x+(159-whole.width)//2,y+(120-whole.height)//2))
                    plate.paste(zoom,(x+164,y))
                rows.append(row)
    plate.save(OUT/"Oil-lifts.png")
    save(OUT/"oil-lifts.json",dict(kernel=NATIVE_ID,archive_sha256=experiment.sha(archive),limit_mm=limit,rows=rows))


def two_prints(limit):
    results = []
    for scale in (1,2,4):
        for case in ("wet","set","wiped"):
            for mode in ("original","bend"):
                doc,revision = document(scale,case)
                doc["wet_rework"]["pickup_layers"] = "workable"
                if mode=="bend":
                    doc["retained_bend_mm"]={"receiver":limit}
                with Engine(doc) as brush:
                    def donor():
                        return [region_mass(brush,[x*scale,0,75*scale,75*scale])["donor_mg"] for x in (100,200)]
                    for i,action in enumerate(doc["actions"],1):
                        brush.apply(action)
                        if i==revision:
                            assert donor()==[0,0]
                    masses=donor()
                    ledger=brush.weigh()
                    assert max(map(abs,ledger["balance_error"].values()))<1e-5
                    assert min(masses)>0 if case=="wet" else max(masses)<1e-8
                results.append(dict(scale=scale,case=case,mode=mode,donor_mg=masses,ledger=ledger))
    save(OUT/"two-prints.json",dict(kernel=NATIVE_ID,limit_mm=limit,rows=results))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive",type=Path)
    parser.add_argument("--prints",action="store_true")
    args=parser.parse_args()
    limit=json.loads((OUT/"release.json").read_text())["constant_mm"]
    if args.archive:
        compare_oils(args.archive,limit)
    if args.prints:
        two_prints(limit)
