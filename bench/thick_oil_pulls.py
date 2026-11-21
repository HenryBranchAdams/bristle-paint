"""Predict the ending of three isolated thick-oil marks using four other marks for width and pigment."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from matplotlib import font_manager
from matched_receiver import Engine, NATIVE_ID, experiment, save, smudges
from pressure_rim import OUT
from loaded_reference import geometry, rgb_samples

PROTOCOL=Path(__file__).with_name("fixtures")/"thick-oil-pulls.json"


def ribs(z,group,mark):
    return np.loadtxt(z.open(f"{group}_stroke{mark:02}.txt"),skiprows=1).reshape(-1,6,2)


def fit(z,p,sheet):
    dims=np.array([sheet.shape[1],sheet.shape[0]])
    widths,colors,grounds=[],[],[]
    for mark in p["development"]:
        pts=ribs(z,p["group"],mark)[:,:3]*dims
        core=pts[len(pts)//4:3*len(pts)//4]
        widths.append(np.median(np.linalg.norm(core[:,0]-core[:,2],axis=-1)))
        colors.append(np.median(rgb_samples(sheet,core[:,1]),axis=0))
        im=np.asarray(smudges.read_image(z,f'{p["group"]}_stroke{mark:02}.png',"RGB"))
        grounds.append(np.median([im[0,0],im[-1,0],im[0,-1],im[-1,-1]],axis=0))
    return dict(width_px=float(np.median(widths)),pigment=np.rint(np.median(colors,axis=0)).astype(int).tolist(),
                paper=np.rint(np.median(grounds,axis=0)).astype(int).tolist())


def prepare_mark(z,p,parameters,mark,sheet):
    width=parameters["width_px"]
    points=ribs(z,p["group"],mark)[:,1]*[sheet.shape[1],sheet.shape[0]]
    center,length,_=geometry(points,width)
    q=np.linspace(0,1,101)
    xy=np.column_stack([np.interp(q,length/length[-1],ax) for ax in center.T])
    vx,vy=np.gradient(xy,axis=0).T
    normals=np.column_stack([-vy,vx])/np.hypot(vx,vy)[:,None]
    samples=xy[:,None,:]+normals[:,None,:]*np.linspace(-.4*width,.4*width,49)[None,:,None]
    paper=np.array(parameters["paper"])
    pigment=np.array(parameters["pigment"])
    unit=p["native_units_per_source_pixel"]
    scale=p["scale"]
    low=np.floor(center.min(axis=0)-1.5*width)
    size=np.ceil((center.max(axis=0)+1.5*width-low)*unit).astype(int).tolist()
    shape=geometry((center-low)*unit,width*unit)
    hexcolor=lambda rgb:"#"+ "".join(f"{v:02x}" for v in rgb)
    doc=dict(format="bristle-paint/1",canvas=dict(width=size[0],height=size[1],support="primed_canvas",paper=hexcolor(paper)),
             brushes={"flat":width*unit},seed=p["seed"],open_seconds=18,footprint="cell_integral",
             wet_exchange="coated_contact",brush_feed={"wet_length_widths":1.,"recharge_seconds":.16},
             wet_rework={"full_contact_depth":.75},actions=[
                 dict(op="load",brush="flat",amount=1.,color=hexcolor(pigment),tip_fraction=1.,coat_fraction=.15,tracer=1),
                 smudges.stroke("flat",shape,0)])
    doc=smudges.scale_doc(doc,scale,True)
    return doc,center,length,q,samples,low


def score(rgb,q,paper,denominator):
    contrast=np.max(abs(rgb-paper),axis=-1)/denominator
    assert np.isfinite(contrast).all()
    return {name:dict(mean=float(contrast[mask].mean()),pale=float((contrast[mask]<.12).mean()))
            for name,mask in (("body",(q>=.25)&(q<=.75)),("ending",q>=.91))}


def read_mark(z,p,parameters,mark,sheet,plate,row_index):
    doc,center,length,q,samples,low=prepare_mark(z,p,parameters,mark,sheet)
    width=parameters["width_px"]
    unit=p["native_units_per_source_pixel"]
    scale=p["scale"]
    paper=np.array(parameters["paper"])
    denominator=np.max(abs(np.array(parameters["pigment"])-paper))
    scores={"scan":score(rgb_samples(sheet,samples),q,paper,denominator)}
    # Keep the physical patch at original sampling. Both digital patches
    # occupy the same source-coordinate box, with the measured stroke axis intact.
    cx,cy=np.rint(center[-1]).astype(int)
    side=104
    box=(cx-side//2,cy-side//2,cx+side//2,cy+side//2)
    original=Image.fromarray(sheet.astype("uint8"))
    y=87+row_index*157
    overview=original.crop((*low.astype(int),*np.ceil(center.max(axis=0)+1.5*width).astype(int)))
    draw=ImageDraw.Draw(overview)
    draw.rectangle(tuple((np.array(box)-np.tile(low,2)).astype(int)),outline="#007467",width=2)
    overview.thumbnail((270,143))
    plate.paste(overview,(20+(270-overview.width)//2,y+(143-overview.height)//2))
    plate.paste(original.crop(box),(326,y+15))
    label=ImageDraw.Draw(plate)
    label.text((20,y),f"{mark:02d}",fill="#23383a",font=ImageFont.truetype(font_manager.findfont("DejaVu Sans"),14))
    for mode in p["comparison_modes"]:
        if mode!="no displacement":
            doc["wet_rework"]["squeeze_depth"]=.25
        if mode=="pressure":
            doc["wet_rework"]["squeeze_routing"]="pressure"
        with Engine(doc) as brush:
            for a in doc["actions"]: brush.apply(a)
            w,h,raw=brush.pixels()
            frame=np.array(Image.frombytes("RGB",(w,h),raw),dtype=float)
            if mode in ("no displacement","pressure"):
                px=unit*scale
                tile=Image.frombytes("RGB",(w,h),raw).transform((side,side),Image.Transform.AFFINE,
                    (px,0,(box[0]-low[0])*px,0,px,(box[1]-low[1])*px),Image.Resampling.BILINEAR)
                plate.paste(tile,(483 if mode=="no displacement" else 642,y+15))
            scores[mode]=score(rgb_samples(frame,(samples-low)*unit*scale),q,paper,denominator)
    return dict(mark=mark,length_source_px=float(length[-1]),scores=scores)


def main(path):
    p=json.loads(PROTOCOL.read_text())
    smudges.ARCHIVE=path
    plate=Image.new("RGB",(788,570),"#f8f7f3")
    draw=ImageDraw.Draw(plate)
    font=lambda n:ImageFont.truetype(font_manager.findfont("DejaVu Sans"),n)
    draw.text((20,12),"What happens in the last brush width?",font=font(25),fill="#142c31")
    for x,label in ((20,"Thick oil · full stroke"),(326,"Oil · detail"),(474,"Squeeze off"),(633,"Pressure on")):
        draw.text((x,58),label,font=font(17),fill="#243a41")
    with experiment.archive() as z:
        sheet=np.asarray(smudges.read_image(z,p["group"]+".png","RGB"),dtype=float)
        parameters=fit(z,p,sheet)
        rows=[read_mark(z,p,parameters,mark,sheet,plate,i) for i,mark in enumerate(p["comparison"])]
    plate.save(OUT/"Thick-oil-lifts.png")
    mae={m:{region:{k:float(np.mean([abs(r["scores"][m][region][k]-r["scores"]["scan"][region][k]) for r in rows]))
                    for k in ("mean","pale")} for region in ("body","ending")} for m in p["comparison_modes"]}
    save(OUT/"thick-oil-pulls.json",dict(kernel=NATIVE_ID,protocol_sha256=hashlib.sha256(PROTOCOL.read_bytes()).hexdigest(),
         archive_sha256=experiment.sha(path),width_color_fit=parameters,rows=rows,mae=mae))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("archive",type=Path)
    main(p.parse_args().archive)
