"""Keep the prepared blue mark fixed, then compare the red crossing and its next landings."""
import ctypes
import hashlib
import json

import numpy as np
from PIL import Image,ImageDraw

from channel_flow import OUT,test_kernel
from prepared_ground import geometry
from moving_gap import no_failure
from rework_trials import ROOT,Engine,save


def strokes(lib,doc,cutoff):
    doc["wet_rework"]["squeeze_routing"]="layered-flow"
    rows=[]
    with Engine(doc) as b:
        lib.trial_cutoff(-1.)
        for ordinal,action in enumerate(doc["actions"]):
            if ordinal==4:
                state=hashlib.sha256(b.surface("amount"))
                state.update(b.surface("tracer"))
                state.update(b.hair_states("flat"))
                source=state.hexdigest()
                lib.trial_cutoff(cutoff)
            b.apply(action)
            if action["op"]!="stroke" or ordinal<4: continue
            s=b.stats()
            no_failure(s["last_stroke"])
            assert abs(s["balance_error"])<4e-6*s["supplied"]
            w,h,p=b.pixels()
            tag=np.asarray(b.surface("tracer")).reshape(h,w)
            rows.append(dict(stroke=s["last_stroke"],donor_in_brush=s["tracer"]["on_brushes"]["flat"],
                print_donor_native=[float(tag[126:193,x:x+78].sum()/16) for x in (326,474)],
                image_sha256=hashlib.sha256(p).hexdigest()))
            if ordinal==4: mark=Image.frombytes("RGB",(w,h),p)
    return source,rows,mark


def main():
    original=json.loads((ROOT/"studies/oil-flat.json").read_text())
    sheet=Image.new("RGB",(832,472),"white")
    draw=ImageDraw.Draw(sheet)
    draw.text((10,8),"Same red charge across a fixed blue mark | whole crossing and native detail",fill="black")
    counts=[]
    with test_kernel() as lib:
        lib.trial_cutoff.argtypes=[ctypes.c_double]
        lib.trial_cutoff.restype=None
        for j,ground in enumerate(("smooth","prepared")):
            doc=geometry(original,ground,large=True)
            reference=None
            for i,cutoff in enumerate((-1.,.2)):
                source,rows,mark=strokes(lib,doc,cutoff)
                if reference is None: reference=source
                assert reference==source
                x=8+410*i;y=30+218*j
                draw.text((x,y),ground+(" / equal conductance" if cutoff<0 else " / gap-dependent conductance"),fill="black")
                whole=mark.crop((0,0,400,172))
                whole.thumbnail((380,125))
                sheet.paste(whole,(x,y+20))
                sheet.paste(mark.crop((100,81,350,143)),(x,y+148))
                counts.append(dict(ground=ground,cutoff=cutoff,source=source,strokes=rows))
    sheet.save(OUT/"Surfaces.png")
    save(OUT/"surfaces.json",counts)


def loaded_entry(doc,scan,views,front,back):
    from backings import observe,response
    from oil_reference import experiment
    from PIL import ImageFilter

    w,h=scan.size
    yy,xx=np.mgrid[:h,:w]
    points=doc["actions"][-1]["points"]
    direction=np.asarray(points[-1][1:3])-points[0][1:3]
    # The saved gesture is in native material pixels. Use the actual scan
    # registration along each axis when projecting its masks onto that path.
    pad=4*experiment.PAD
    nw,nh=(doc["canvas"][key]-2*pad for key in ("width","height"))
    along=(xx*nw/w*direction[0]+yy*nh/h*direction[1])/np.linalg.norm(direction)
    overlap=front & back
    interior=np.asarray(Image.fromarray((front & ~back).astype("uint8")*255).filter(ImageFilter.MinFilter(11)))>0
    entry=interior & (along<along[overlap].min())
    native=np.asarray(Image.fromarray(entry).resize((nw,nh),Image.Resampling.NEAREST))
    ys,xs=np.nonzero(native)
    x,y=xs.min(),ys.min()
    width,height=xs.max()-x+1,ys.max()-y+1
    mask=native[y:y+height,x:x+width]
    crop=list(map(int,(pad+x,pad+y,width,height)))
    pair=observe(doc,crop=crop)
    depth=np.asarray(pair["amount"]).reshape(mask.shape)[mask]
    remaining=np.asarray(response(pair)[1]).reshape(mask.shape)[mask]
    def codes(im):
        return np.median(np.asarray(im)[entry],axis=0).tolist()
    assert depth.size>100 and entry.sum()>100
    return dict(scan_size=list(scan.size),native_size=[nw,nh],scan_pixels=int(entry.sum()),native_pixels=int(depth.size),
        crop=crop,median_srgb=dict(scan=codes(scan),equal=codes(views[0]),weighted=codes(views[1])),
        equal_conductance=dict(mean_film_um=float(depth.mean()*doc["canvas"]["ground_map"]["paint_unit_um"]),
            bare_fraction=float((depth<=1e-8).mean()),mean_backing_contrast_remaining=float(remaining.mean()),
            obscuring_fraction=float(((depth>1e-8)&(remaining<=.05)).mean()),material_hash=pair["state"]))


def real_oil(archive):
    from ground_coupon import GROUND,on_ground
    from oil_reference import PRIOR,Pair,experiment,plate,rendered,smudges

    smudges.ARCHIVE=archive
    protocol=json.loads((PRIOR/"matched-receiver.json").read_text())
    fit=experiment.fitted()
    with np.load(GROUND) as f: relief=f["plain_relief_um"]
    def configure(doc):
        doc["wet_rework"]["squeeze_routing"]="layered-flow"
        return on_ground(doc,relief,"cotton")
    with test_kernel() as lib,experiment.archive() as source:
        lib.trial_cutoff.argtypes=[ctypes.c_double]
        lib.trial_cutoff.restype=None
        pair=Pair(source,14,fit["source_widths"])
        scan=smudges.read_image(source,pair.name+".png","RGB")
        views=[]
        for cutoff in (-1.,.2):
            lib.trial_cutoff(cutoff)
            doc,high=rendered(pair,fit,protocol["width_multiplier"],True,configure=configure)
            views.append(high.resize(scan.size,Image.Resampling.BOX))
        lib.trial_cutoff(-1.)
        masks=[np.asarray(smudges.read_image(source,pair.name+suffix,"L"))<128 for suffix in ("_frontmask.png","_backmask.png")]
        save(OUT/"loaded-entry.json",loaded_entry(doc,scan,views,*masks))
        plate(scan,views[1],previous=views[0],destination=OUT,
              labels=["Real oil · Princeton RealBrush","Equal conductance","Gap-dependent conductance"])


if __name__=="__main__":
    import argparse
    from pathlib import Path
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--oil-archive",type=Path)
    args=parser.parse_args()
    if args.oil_archive: real_oil(args.oil_archive)
    else: main()
