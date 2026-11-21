"""Measure both ends of the original oil marks in Qin et al.'s manuscript figure."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image

from edge_lift import OUT, PINK, ROOT, RECT, build, color_text, filmed, geometry, gesture, save
from film_view import FilmView
from rework_trials import Engine
from pose_clock import shape_lift

DIGEST="3b3d82df6a62f5c59c706414406500f9adf5384d698f6dcdec80e7aba779e6d0"
SOURCE="https://arxiv.org/src/2603.01103"
GRID=(13,5)


def signal(rgb):
    a=np.asarray(rgb,dtype=float)
    ring=np.ones(a.shape[:2],bool)
    ring[7:-7,7:-7]=False
    paper=np.median(a[ring],axis=0)
    diff=a-paper
    distance=np.linalg.norm(diff,axis=2)
    axis=np.median(diff[distance>=np.percentile(distance,95)],axis=0)
    size=np.linalg.norm(axis)
    if size < 1: raise ValueError("no color axis")
    return (diff@axis)/(size*size),size


def profile(raw,threshold):
    # Find the mark's long axis on its strong pigment, then read transverse
    # profiles in its own coordinate frame. Both tips receive the same test.
    sig,amplitude=signal(raw)
    border=np.r_[sig[0],sig[-1],sig[:,0],sig[:,-1]]
    if np.median(abs(border-np.median(border)))*1.4826 > threshold/3:
        return dict(exclude="low signal over textured ground")
    strong=sig>=.60
    y,x=np.nonzero(strong)
    if len(y)<40: return dict(exclude="few strong pixels")
    xy=np.column_stack((x,y))
    center=xy.mean(axis=0)
    eigen,axes=np.linalg.eigh(np.cov(xy.T))
    ratio=float(np.sqrt(eigen[-1]/max(eigen[0],1e-8)))
    if ratio<1.5: return dict(exclude="compact or strongly curved",aspect=ratio)
    if np.count_nonzero(border>=.6)>2: return dict(exclude="strong boundary clipped",aspect=ratio)
    # PIL maps output pixel centers to source pixel centers.
    major=axes[:,-1]
    minor=np.array([-major[1],major[0]])
    size=int(np.ceil(np.hypot(*sig.shape)))
    origin=center+.5-(size/2)*(major+minor)
    matrix=(major[0],minor[0],origin[0],major[1],minor[1],origin[1])
    along=np.asarray(Image.fromarray(sig.astype('f')).transform((size,size),Image.Transform.AFFINE,matrix,
                     resample=Image.Resampling.BILINEAR)).T
    lengths=np.sum(along>=.60,axis=1)
    body_width=float(np.percentile(lengths[lengths>0],75))
    # A continuous run avoids counting separate tracks as one broad stripe.
    def longest(row):
        edges=np.diff(np.r_[False,row,False].astype(int))
        spans=np.flatnonzero(edges<0)-np.flatnonzero(edges>0)
        return max(spans,default=0)
    broad=np.flatnonzero([longest(r)>=max(3,.35*body_width) for r in along>=.60])
    faint=along>=threshold
    # Require a short longitudinal sequence to reject isolated weave flecks.
    enough=faint.sum(axis=1)>=max(2,.06*body_width)
    edges=np.diff(np.r_[False,enough,False].astype(int))
    intervals=[(i,j) for i,j in zip(np.flatnonzero(edges>0),np.flatnonzero(edges<0)) if j-i>=3]
    if not len(broad) or not intervals: return dict(exclude="no broad or faint interval")
    # Follow the contiguous terminal response attached to the broad body.
    connected=[(i,j) for i,j in intervals if np.any((broad>=i)&(broad<j))]
    if not connected:return dict(exclude="no connected body")
    low,high=connected[0][0],connected[-1][1]-1
    lo=broad[broad>=low][0]; hi=broad[broad<=high][-1]
    tails=np.array([lo-low, high-hi])/body_width
    return dict(aspect=ratio,body_width=body_width,axis_code_amplitude=amplitude,
                short_end=float(tails.min()),long_end=float(tails.max()),
                span_in_widths=float((high-low+1)/body_width))


def main(sheet,video):
    assert hashlib.sha256(sheet.read_bytes()).hexdigest()==DIGEST
    image=Image.open(sheet).convert("RGB")
    assert image.size==(3855,1481)
    physical=[]
    for j in range(GRID[1]):
        for i in range(GRID[0]):
            box=(round(i*image.width/13)+9,round(j*image.height/5)+9,
                 round((i+1)*image.width/13)-9,round((j+1)*image.height/5)-9)
            sample=image.crop(box)
            physical.append(dict(row=j,col=i,crop=box,**{str(t):profile(sample,t) for t in (.15,.25)}))
    _,_,_,_,real,paper,paint,_=filmed(video)
    physical_flick={str(t):profile(real,t) for t in (.15,.25)}
    starter=json.loads((ROOT/"studies/contact-clock-flat.json").read_text())
    doc=geometry(starter,"prepared",True)
    doc["brushes"]["flat"]=50
    doc["canvas"]["paper"]=color_text(paper)
    rows=[]
    with build() as lib:
        for le,edge,exp in [(0,0,1),(-.75,0,1),(.75,0,1),(.75,1,1),(0,0,2),(.75,0,2),(.75,0,4)]:
            stroke,_=shape_lift(gesture(le,False),doc,99,exp)
            load=dict(doc["actions"][3],amount=.86,color=color_text(paint),tracer=1)
            with Engine(doc) as b:
                view=FilmView(b,PINK,[load,stroke])
                b.apply(load)
                lib.set_edge_probe(edge,1)
                b.apply(stroke)
                lib.set_edge_probe(0,1)
                w,h,c=view.pixels()
                im=Image.frombytes("RGB",(w,h),bytes(c)).crop((0,0,*RECT[2:]))
                rows.append(dict(lean=le,origin="edge" if edge else "center",exponent=exp,
                                 **{str(t):profile(im,t) for t in (.15,.25)}))
    summaries={}
    for t in ("0.15","0.25"):
        keep=[p[t] for p in physical if "exclude" not in p[t]]
        summaries[t]=dict(included=len(keep),total=len(physical),**{k:np.quantile([r[k] for r in keep],
                          [.25,.5,.75]).tolist() for k in ("short_end","long_end","span_in_widths")})
    save(OUT/"artstroke.json",dict(source=SOURCE,member="stroke_data.jpg",sha256=DIGEST,
         physical=physical,summary=summaries,filmed_flick=physical_flick,simulations=rows))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("sheet",type=Path)
    p.add_argument("video",type=Path)
    args=p.parse_args()
    main(args.sheet,args.video)
