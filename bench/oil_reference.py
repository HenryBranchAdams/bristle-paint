"""Show whole oil strokes and registered native-source details, and score painted interiors."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from matplotlib import font_manager

from live_squeeze import OUT
from matched_receiver import Engine, NATIVE_ID, OUT as PRIOR, Pair, experiment, pair_docs, save, smudges, wider


def rendered(pair, fit, width, squeeze, pressure=False, configure=None):
    _, original=pair_docs(pair,fit,4)
    doc=wider(original,width)
    if squeeze:
        doc["wet_rework"]=dict(doc["wet_rework"],squeeze_depth={"by_brush":{"receiver":.25}})
    if pressure:
        doc["wet_rework"]["squeeze_routing"]="pressure"
    if configure is not None:
        doc=configure(doc)
    with Engine(doc) as brush:
        for action in doc["actions"]:
            brush.apply(action)
        pad=4*experiment.PAD
        w,h,rgb=brush.pixels([pad,pad,4*pair.size[0],4*pair.size[1]])
    return doc,Image.frombytes("RGB",(w,h),rgb)


def contrast(im,mask,lag):
    rgb=np.asarray(im,dtype=np.int16)
    differences=[]
    for axis in (0,1):
        a=np.moveaxis(rgb,axis,0)
        m=np.moveaxis(mask,axis,0)
        both=m[lag:] & m[:-lag]
        differences.append(np.abs(a[lag:]-a[:-lag])[both].mean(axis=-1))
    values=np.concatenate(differences)
    return dict(pairs=len(values),mean=float(values.mean()),p90=float(np.quantile(values,.9)))


def plate(scan,engine,*,previous=None,destination=OUT,labels=None):
    # Lower two rows paste exact pixels from the native archive and from the
    # registered rendering. Only the whole-stroke overview is reduced.
    width=360
    margin=22
    gap=18
    panels=[(scan,"Real oil · Princeton RealBrush")]
    if previous is not None:
        panels.append((previous,"Earlier displacement"))
    panels.append((engine,"Pressure-driven displacement" if previous is not None else "Bristle Paint · experimental squeeze"))
    if labels is not None:
        assert len(labels)==len(panels)
        panels=[(im,label) for (im,_),label in zip(panels,labels)]
    n=len(panels)
    out=Image.new("RGB",(n*width+2*margin+(n-1)*gap,975),"#f8f7f3")
    draw=ImageDraw.Draw(out)
    font=lambda n:ImageFont.truetype(font_manager.findfont("DejaVu Sans"),n)
    bold=lambda n:ImageFont.truetype(font_manager.findfont(font_manager.FontProperties(family="DejaVu Sans",weight="bold")),n)
    draw.text((margin,10),"One wet crossing, from end to end",font=bold(26),fill="#18282b")
    boxes=[(245,295,605,445),(76,751,436,901)]
    marks=["#006a65","#9a4b11"]
    for i,(im,label) in enumerate(panels):
        x=margin+i*(width+gap)
        draw.text((x,55),label,font=bold(16),fill="#243a41")
        full=im.resize((width,round(width*im.height/im.width)),Image.Resampling.LANCZOS)
        out.paste(full,(x,83))
        for box,ink in zip(boxes,marks):
            px=[round(v*width/im.width) for v in box]
            draw.rectangle((x+px[0],83+px[1],x+px[2],83+px[3]),outline=ink,width=2)
        for (y,title),box,ink in zip(((612,"Where the brush crosses wet blue"),(799,"Where the red stroke lifts")),boxes,marks):
            if i==0: draw.text((x,y-27),title,font=bold(16),fill=ink)
            out.paste(im.crop(box),(x,y))
        # Confirm PNG plate contains the exact original samples in both crops.
        for y,box in zip((612,799),boxes):
            assert out.crop((x,y,x+width,y+150)).tobytes()==im.crop(box).tobytes()
    out.save(destination/"Real-oil-crossing.png")
    return boxes


def run(raw,pressure=False):
    destination=OUT.parent/"pressure-rim" if pressure else OUT
    modes=("squeeze","pressure") if pressure else ("off","squeeze")
    smudges.ARCHIVE=raw
    protocol=json.loads((PRIOR/"matched-receiver.json").read_text())
    fit=experiment.fitted()
    rows=[]
    with experiment.archive() as archive:
        for mark in protocol["test_marks"]:
            pair=Pair(archive,mark,fit["source_widths"])
            scan=smudges.read_image(archive,pair.name+".png","RGB")
            front=np.asarray(smudges.read_image(archive,pair.name+"_frontmask.png","L"))<128
            back=np.asarray(smudges.read_image(archive,pair.name+"_backmask.png","L"))<128
            def interior(mask):
                return np.asarray(Image.fromarray(mask.astype("uint8")*255).filter(ImageFilter.MinFilter(11)))>0
            regions={"red_only":interior(front & ~back),"bare":interior(~(front | back))}
            views={"scan":scan}
            row=dict(mark=mark,source_member=pair.name+".png",size=scan.size,working_size=pair.size)
            for mode in modes:
                doc,high=rendered(pair,fit,protocol["width_multiplier"],mode!="off",mode=="pressure")
                row["engine_native_size"]=high.size
                views[mode]=high.resize(scan.size,Image.Resampling.BOX)
                if mark==14 and mode==modes[-1]:
                    row["plate_native_boxes"]=plate(scan,views[mode],previous=views["squeeze"] if pressure else None,destination=destination)
                    row["native_scan_rgb_sha256"]=hashlib.sha256(scan.tobytes()).hexdigest()
                    save(destination/"native-crossing-14.json",doc)
            row["contrast_rgb_codes"]={name:{region:{str(lag):contrast(im,mask,lag) for lag in (1,4)}
                                        for region,mask in regions.items()} for name,im in views.items()}
            rows.append(row)
    save(destination/"native-oil-detail.json",dict(kernel=NATIVE_ID,source_sha256=experiment.sha(raw),rows=rows))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("archive",type=Path)
    p.add_argument("--pressure",action="store_true")
    args=p.parse_args()
    run(args.archive,args.pressure)
