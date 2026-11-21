"""Measure the survival of pre-existing, photographed stripe texture under a crossing."""
import argparse
import hashlib
import math
import zipfile

import numpy as np
from PIL import Image, ImageDraw
from physical_marks import EVIDENCE, document, engine, save, swipes


def interior(mask, r):
    """Pixels whose entire square filter support belongs to the region."""
    pad=np.pad(mask.astype(np.int32),r)
    table=np.pad(pad,((1,0),(1,0))).cumsum(0).cumsum(1)
    n=2*r+1
    return table[n:,n:]-table[:-n,n:]-table[n:,:-n]+table[:-n,:-n]==n*n


def blur(field,sigma):
    r=math.ceil(3*sigma)
    weights=np.exp(-.5*(np.arange(-r,r+1)/sigma)**2)
    weights/=weights.sum()
    for axis in (0,1):
        field=np.apply_along_axis(lambda v:np.convolve(np.pad(v,r,mode="edge"),weights,mode="valid"),axis,field)
    return field


def contrast_band(field,width):
    return blur(field,.01*width)-blur(field,.04*width)


def band(rgb,width):
    color=np.asarray(rgb,dtype=float)/255.
    linear=np.where(color<=.04045,color/12.92,((color+.055)/1.055)**2.4)
    luma=linear@np.array([.2126,.7152,.0722])
    return contrast_band(luma,width)


def metrics(a,b,mask):
    n=int(mask.sum())
    row=dict(pixels=n)
    if n<16: return row
    old=a[mask]-a[mask].mean(); new=b[mask]-b[mask].mean()
    pre=float(np.sqrt(np.mean(old*old)));post=float(np.sqrt(np.mean(new*new)))
    row.update(rms_before=pre,rms_after=post)
    if min(pre,post)>1e-12:
        cov=float(np.mean(old*new))
        row.update(correlation=cov/(pre*post),projection=cov/(pre*pre),contrast_ratio=post/pre)
    return row


def measure(index,mode,scale):
    sm=swipes.smudges
    archive=sm.ARCHIVE
    assert hashlib.sha256(archive.read_bytes()).hexdigest()==sm.EXPECTED_ARCHIVE
    with zipfile.ZipFile(archive) as f:
        s=swipes.Swipe(f,index)
        stem=sm.FOLDER+"smudge"+str(index)
        ribs=sm.read_ribs(f,stem)[1]*np.array(s.size)
        photo=[sm.read_image(f,stem+ext,"RGB").resize(s.size,Image.Resampling.LANCZOS) for ext in ("_before.png",".png")]
    centers=ribs[:,1,:]
    def polygon(factor):
        left=centers+factor*(ribs[:,0,:]-centers)
        right=centers+factor*(ribs[:,2,:]-centers)
        img=Image.new("L",s.size)
        pts=np.r_[left,right[::-1]]
        ImageDraw.Draw(img).polygon([tuple(v) for v in pts],fill=255)
        return np.asarray(img)>0
    r=math.ceil(3*.04*s.width)
    core=interior(s.mask,r)
    masks=dict(crossed=core & interior(polygon(.75),r),
               untouched=core & interior(~polygon(1.35),r))
    tag_fields=None
    if mode=="photo":
        before,after=photo
    else:
        doc=document(s.gesture(scale,.85,.85),s.width,mode)
        with engine.Engine(doc) as brush:
            for act in doc["actions"][:2]:
                brush.apply(act)
            before=sm.raster(brush,s.rect,scale)
            def native_donor():
                w,h=s.size
                values=brush.surface("tracer",(24*scale,24*scale,w*scale,h*scale))
                return np.asarray(values,dtype="<f4").reshape(h*scale,w*scale)
            pre=native_donor()
            brush.apply(doc["actions"][2])
            after=sm.raster(brush,s.rect,scale)
            tag_fields=(pre,native_donor())
    old=band(before,s.width);new=band(after,s.width)
    result={key:metrics(old,new,mask) for key,mask in masks.items()}
    if tag_fields is not None:
        w,h=s.size
        a,b=(z.astype(float).reshape(h,scale,w,scale).mean((1,3)) for z in tag_fields)
        old_depth=contrast_band(a,s.width);new_depth=contrast_band(b,s.width)
        for key,mask in masks.items():
            if a[mask].sum()>0:
                result[key]["change_in_native_donor_fraction"]=float((b[mask]-a[mask]).sum()/a[mask].sum())
                result[key]["donor_depth_texture"]=metrics(old_depth,new_depth,mask)
    out=EVIDENCE/"texture"
    out.mkdir(exist_ok=True,parents=True)
    name=f"swipe-{index:02d}-{mode}-{scale}x"
    save(out/(name+".json"),dict(mark=index,medium=mode,scale=scale,kernel=engine.NATIVE_ID,
         sigma_px=[.01*s.width,.04*s.width],exclusion_margin_px=r,regions=result))
    if index in (8,11):
        # Store the actual crossed and negative-control pixels for audit.
        depth={} if tag_fields is None else dict(donor_before=tag_fields[0],donor_after=tag_fields[1])
        np.savez_compressed(out/(name+".npz"),before=np.asarray(before,dtype=np.uint8),
                            after=np.asarray(after,dtype=np.uint8),**masks,**depth)


def verify():
    xx,yy=np.meshgrid(np.arange(90),np.arange(70))
    a=np.cos(2*np.pi*xx/9); b=np.cos(2*np.pi*yy/7)
    m=np.ones(a.shape,dtype=bool)
    assert abs(metrics(a,b,m)["correlation"])<1e-14
    assert abs(metrics(a,.4*a+5,m)["projection"]-.4)<1e-14
    m[35,45]=False
    assert (~interior(m,4))[4:-4,4:-4].sum()==81


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode",choices=["photo","cell","source_area","unmapped"])
    p.add_argument("marks",type=int,nargs="+")
    p.add_argument("--scale",type=int,choices=(1,2),default=1)
    a=p.parse_args()
    verify()
    for mark in a.marks:
        measure(mark,a.mode,a.scale)
