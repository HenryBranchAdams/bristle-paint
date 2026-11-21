"""Fork a light loaded straight pull and bring color back without reloading."""
import argparse
import hashlib
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from wet_tile import baseline
from engine import TRANSFER_KINDS
from linen_tracks import OUT, canvas, physical, pull, read_band
from live_squeeze import EVENT
from support_handoff import Engine, NATIVE_ID, save, surface

EDITS=("steady","pressure","slow travel","slower travel","stationary hold","lean","pressure and slow","pressure and lean")


def edit(name):
    source=pull(.25,1)["points"]
    p,q=source[1:3]
    knots=[]
    t=p[0]
    previous=p[1]
    for x,weight in ((p[1],0),(410,0),(444,1),(665,1),(700,0),(q[1],0)):
        delta=(x-previous)*(q[0]-p[0])/(q[1]-p[1])
        if 444<x<=665:
            if name in ("slow travel","pressure and slow"): delta*=4
            if name=="slower travel": delta*=8
        t+=delta
        y=p[2]+(q[2]-p[2])*(x-p[1])/(q[1]-p[1])
        pressure=.25+(.30*weight if name in ("pressure","pressure and slow","pressure and lean") else 0)
        lean=.65*weight if name in ("lean","pressure and lean") else 0
        knots.append([t,x,y,pressure,91 if x==410 else 90,lean])
        if name=="stationary hold" and x==444:
            # Match the duration of the fourfold slowdown with one stop.
            t+=3*(665-444)*(q[0]-p[0])/(q[1]-p[1])
            knots.append([t,x,y,pressure,91 if x==410 else 90,lean])
        previous=x
    shift=t-q[0]
    return dict(op="stroke",brush="flat",points=[[*source[0],0],*knots,
                *[[ms+shift,x,y,p,a,0] for ms,x,y,p,a in source[3:]]])


def prints_on_same_ground(doc):
    # Two distinct clean portions of the same ground, clear of the long pull.
    return [dict(act, points=[[t,x+200*i,y+165,p,a] for t,x,y,p,a in act["points"]])
            for i,act in enumerate(doc["actions"][5:7])]


def run(doc, name, dense, factor):
    color="#%02x%02x%02x"%tuple(np.rint(dense).astype(int))
    stroke=edit(name)
    # Explicit break at x=410 starts the edit. A steady uniform motion may
    # have its extra collinear keys simplified by the public renderer.
    flux=np.zeros((3,len(TRANSFER_KINDS)))
    def collect(data):
        e=np.frombuffer(data,dtype=EVENT)
        for i,(left,right) in enumerate(((229,413),(505,689),(781,873))):
            mask=(e["x"]>=left)&(e["x"]<right)
            np.add.at(flux[i],e["kind"][mask],e["volume"][mask])
    with Engine(doc) as b:
        charge=dict(doc["actions"][3],color=color,amount=.2)
        b.apply(charge)
        initial=b.stats()["brushes"]["flat"]["load"]
        fork=[]
        split=next(row[0] for row in stroke["points"] if row[1]==410)
        def observe(ms):
            if abs(ms-split)<1e-6:
                h=hashlib.sha256(b.surface("amount"))
                h.update(b.hair_states("flat"))
                fork.append(h.hexdigest())
        b.apply(stroke,transfer_sink=collect,observer=observe,interval_ms=.1)
        assert len(fork)==1
        held=b.stats()["brushes"]["flat"]["load"]
        depth=surface(b,"amount")
        img=np.array(Image.frombytes("RGB",(b.width,b.height),b.pixels()[2]))
        contrast=img[:,:,0].astype(float)-img[:,:,2]
        profile=read_band(contrast,lambda x:50,lambda x:225,45,965,factor,depth)
        assert abs(initial-held-b.canvas_amount())<.002
        prints=[]
        for act in prints_on_same_ground(doc):
            bed=surface(b,"amount")
            def clean(data):
                e=np.frombuffer(data,dtype=EVENT)
                assert not bed[e["y"],e["x"]].any()
            before=b.canvas_amount()
            b.apply(act,transfer_sink=clean)
            prints.append(b.canvas_amount()-before)
        assert abs(held-sum(prints)-b.stats()["brushes"]["flat"]["load"])<.002
        return dict(edit=name,pose=stroke,charge=charge,profile=profile,initial=initial,
                    remaining=held,prints=prints,flux=flux.tolist(),prefix=fork[0],rgb_sha256=hashlib.sha256(img.tobytes()).hexdigest()),img


def plot(rows, physical_profiles, images):
    # Physical curves and simulated curves share the same coordinate and
    # orange contrast normalization. Only engine images are reproduced.
    sheet=Image.new("RGB",(940,480),"#f8f6ef")
    draw=ImageDraw.Draw(sheet)
    draw.text((20,7),"Orange contrast along the middle of the painted band",fill="black")
    x0,y0,w,h=45,32,520,180
    for y in (0,.25,.5,.75,1):
        yp=y0+h*(1-y)
        draw.line((x0,yp,x0+w,yp),fill="#d2d0ca")
        draw.text((3,yp-6),f"{y:.2f}",fill="black")
    curves=[("Linen, upper",physical_profiles["upper"],"#805600"),
            ("Linen, lower",physical_profiles["lower"],"#e48100")]
    for name,color in (("steady","#738188"),("pressure","#176b64"),("slow travel","#1849a2"),("pressure and slow","#96254c")):
        curves.append((name,next(r for r in rows if r["edit"]==name)["profile"],color))
    for i,(name,profile,color) in enumerate(curves):
        pairs=[(x0+(j+.5)*w/10,y0+h*(1-r["core_mean"])) for j,r in enumerate(profile)]
        draw.line(pairs,fill=color,width=3)
        draw.line((607,36+i*24,641,36+i*24),fill=color,width=3)
        draw.text((648,28+i*24),name,fill="black")
    for j in (0,2,4,6,8):
        draw.text((x0+j*w/10,217),f"{j*10}%",fill="black")
    draw.text((523,217),"Distance along stroke",fill="black")
    for i,name in enumerate(("steady","pressure","slow travel","pressure and slow")):
        x,y=5+465*(i%2),244+113*(i//2)
        draw.text((x,y),name,fill="black")
        im=Image.fromarray(images[name])
        sheet.paste(im.crop((21,77,1001,201)).resize((450,57),Image.Resampling.LANCZOS),(x,y+16))
        sheet.paste(im.crop((550,124,640,158)),(x,y+74))
    sheet.save(OUT/"Linen-and-gesture.png")


def main(fig):
    ref,factor,dense=physical(fig)
    doc=canvas(baseline())
    rows=[]
    images={}
    for name in EDITS:
        row,images[name]=run(doc,name,dense,factor)
        rows.append(row)
    assert len({row["prefix"] for row in rows})==1
    save(OUT/"gesture.json",dict(kernel=NATIVE_ID,routes=TRANSFER_KINDS,rows=rows))
    plot(rows,ref,images)
    # Save an artist-replayable branch, including settings and resolved ground.
    exemplar=next(r for r in rows if r["edit"]=="pressure and slow")
    save(OUT/"change-midstroke.json",dict(doc,actions=[exemplar["charge"],exemplar["pose"],*prints_on_same_ground(doc)]))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("figure",type=Path)
    main(parser.parse_args().figure)
