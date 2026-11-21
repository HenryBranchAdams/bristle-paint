"""Register the later close-up to neighboring oil marks before reading the fourth flick."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from filmed_lift import frame
from filmed_paths import movie, observe
from flick_registration import FOURTH, OUT as REGISTERED
from flick_sections import OUT, band, gaussian, rms
from pressed_flank import path, setup
from wet_tile import Engine, save

FULL=(0,0,720,1280)
# Full-frame pixel indices. The fit uses a completed neighboring flick and the lower left
# marks. The lower right and second flick are reserved to check registration locally.
FIT=((300,694,397,828),(344,846,469,977))
CHECK=((473,855,532,989),(405,695,476,744))
ORIGIN=np.array([400.,800.])


def pixels(boxes,step=1):
    chunks=[]
    for x0,y0,x1,y1 in boxes:
        yy,xx=np.mgrid[y0:y1:step,x0:x1:step]
        chunks.append(np.column_stack((xx.ravel(),yy.ravel())))
    return np.concatenate(chunks)


def sample(image,xy):
    x,y=xy.T
    i,j=np.floor(x).astype(int),np.floor(y).astype(int)
    assert min(i.min(),j.min())>=0 and i.max()+1<image.shape[1] and j.max()+1<image.shape[0]
    fx,fy=x-i,y-j
    if image.ndim==3: fx,fy=fx[:,None],fy[:,None]
    return ((1-fx)*image[j,i]+fx*image[j,i+1])*(1-fy)+((1-fx)*image[j+1,i]+fx*image[j+1,i+1])*fy


def design(xy):
    return np.column_stack(((xy-ORIGIN)/100,np.ones(len(xy))))


def chroma(rgb):
    return rgb[...,0]-rgb[...,2]


def register(wide,zoom,xy,initial):
    # Fit one affine camera transform plus a linear color gain and offset.
    # Clamp each geometric step and downweight isolated compression errors.
    basis=design(xy)
    image=chroma(zoom)
    target=chroma(wide)[xy[:,1],xy[:,0]]
    gy,gx=np.gradient(image)
    p=initial.copy()
    for _ in range(50):
        pts=basis@p
        values=sample(image,pts)
        a,b=np.linalg.lstsq(np.column_stack((values,np.ones(len(values)))),target,rcond=None)[0]
        residual=target-(a*values+b)
        jac=a*np.column_stack((sample(gx,pts)[:,None]*basis,sample(gy,pts)[:,None]*basis))
        weight=np.sqrt(np.minimum(1,5/np.maximum(1e-6,abs(residual))))
        step=np.linalg.lstsq(jac*weight[:,None],residual*weight,rcond=None)[0].reshape(2,3).T
        move=np.max(np.linalg.norm(basis@step,axis=1))
        p+=step/max(1,move/2)
        if move<.002: break
    return p


def persistence(data, zoom_rows):
    # Follow the measured median tip translation; do not optimize a separate
    # lateral offset against each image. All models and views use the same sites.
    models={r["law"]:r["sections"] for r in data["rows"]
            if r["support"]=="prepared" and r["refinement"]==1}
    first=models["starter"]
    centers=[np.median(row["tip_crossings_x"]) for row in first]
    views={"earlier":[row["samples"]["signal"] for row in first],
           "exterior fraction":[row["samples"]["signal"] for row in models["exterior share"]],
           "wide film":[row["samples"]["filmed"] for row in first],
           "registered close-up":[row["zoom_area_profile"] for row in zoom_rows]}
    pairs=[]
    for left,right in ((0,1),(1,2),(0,2)):
        a,b=first[left],first[right]
        slide=centers[right]-centers[left]
        # Leave two pixels for the entire alignment sensitivity sweep.
        x=np.arange(max(a["x0"],int(np.ceil(b["x0"]-slide+2))),
                    min(a["x1"],int(np.floor(b["x1"]-1-slide-2))+1))
        assert len(x)>=10
        correlations={}
        for name,profiles in views.items():
            u=band(np.asarray(profiles[left]))[x-a["x0"]]
            v=band(np.asarray(profiles[right]))
            c=[float(np.corrcoef(u,np.interp(x+slide+shift,np.arange(b["x0"],b["x1"]),v))[0,1])
               for shift in (-2,-1,0,1,2)]
            correlations[name]=dict(registered=c[2],shift_minus_2_to_plus_2=c)
        pairs.append(dict(rows=[a["y"],b["y"]],sites=len(x),translation_px=slide,correlations=correlations))
    return pairs


def main(video):
    _,_,phys=observe(video,movie(video),4,FOURTH)
    wide=frame(video,FOURTH[2],FULL).astype(float)
    zoom=frame(video,20.5,FULL).astype(float)
    # Approximate landmark for initialization only: (365,708) -> (225,605).
    initial=np.array([[224.,0],[0,224.],np.array([225,605])+(ORIGIN-[365,708])*2.24])
    xy=pixels(FIT)
    p=register(wide,zoom,xy,initial)
    def average(centers):
        # Integrate over the wide pixel's projected square with a four-by-four rule.
        return np.mean([sample(zoom,design(centers+[dx,dy])@p)
                        for dx in (-.375,-.125,.125,.375) for dy in (-.375,-.125,.125,.375)],axis=0)
    raw=average(xy)
    wide_fit=wide[xy[:,1],xy[:,0]]
    coeff=np.array([np.linalg.lstsq(np.column_stack((raw[:,i],np.ones(len(raw)))),
                     wide_fit[:,i],rcond=None)[0] for i in range(3)])
    def mapped(points):
        return average(points)*coeff[:,0]+coeff[:,1]
    checks=[]
    for box in CHECK:
        q=pixels([box])
        here=register(wide,zoom,q,p)
        delta=np.linalg.norm(design(q)@(here-p),axis=1)
        error=abs(mapped(q)-wide[q[:,1],q[:,0]]).mean()
        checks.append(dict(box=box,mean_abs_rgb=float(error),
            local_refit_shift_median_zoom_px=float(np.median(delta)),p95_zoom_px=float(np.quantile(delta,.95))))
    x0,y0,w,h=FOURTH[0]
    data=json.loads((OUT/"sections.json").read_text())
    rows=[]
    for y,lo,hi in data["windows_y_x0_x1"]:
        x=np.arange(lo,hi)
        points=np.column_stack((x+x0,np.full(len(x),y+y0)))
        rgb=mapped(points)
        before=phys[0][y,x].astype(float)
        coarse=(rgb-before)@phys[3]/(phys[3]@phys[3])
        observed=phys[4][y,x]
        mx=(np.arange(2*len(x))+.5)/2-.5+lo
        sub=np.column_stack((mx+x0,np.full(len(mx),y+y0)))
        raw_native=sample(zoom,design(sub)@p)*coeff[:,0]+coeff[:,1]
        before_native=np.column_stack([np.interp(mx,x,before[:,i]) for i in range(3)])
        sig=(raw_native-before_native)@phys[3]/(phys[3]@phys[3])
        # sigma is expressed in original image pixels for both views.
        residual_limit=max(c["p95_zoom_px"] for c in checks)
        radius=int(np.ceil(residual_limit/np.linalg.svd(p[:2]/100,compute_uv=False).min()))
        sensitivity=[]
        for dx in range(-radius,radius+1):
            for dy in range(-radius,radius+1):
                if dx*dx+dy*dy>radius*radius: continue
                alt=(mapped(points+[dx,dy])-before)@phys[3]/(phys[3]@phys[3])
                sensitivity.append(rms(band(alt)))
        rows.append(dict(y=y,wide_fine=rms(band(observed)),zoom_area_fine=rms(band(coarse)),
                         zoom_half_pixel_fine=rms(sig-gaussian(sig,6.)),wide_mean=float(observed.mean()),
                         zoom_mean=float(coarse.mean()),wide_zoom_rms=rms(coarse-observed),
                         shift_radius_wide_px=radius,shifted_zoom_range=[min(sensitivity),max(sensitivity)],
                         zoom_area_profile=coarse.tolist(),zoom_half_pixel_profile=sig.tolist()))
    # Preserve the original camera samples in both crops; rectangles show the compared extents.
    crop_box=(x0,y0,x0+w,y0+h)
    corners=np.array([[x0,y0],[x0+w-1,y0],[x0,y0+h-1],[x0+w-1,y0+h-1]])
    pts=design(corners)@p
    low=np.floor(pts.min(axis=0)).astype(int)
    high=np.ceil(pts.max(axis=0)).astype(int)+1
    native=Image.fromarray(zoom.astype(np.uint8)).crop((*low,*high))
    small=Image.fromarray(wide.astype(np.uint8)).crop(crop_box)
    plate=Image.new("RGB",(small.width+native.width+24,native.height+30),"#faf8f4")
    draw=ImageDraw.Draw(plate)
    for im,x,label in ((small,4,"Moving-shot frame"),(native,small.width+16,"Later close-up  ·  native pixels")):
        draw.text((x,4),label,fill="black");plate.paste(im,(x,23))
    for y,lo,hi in data["windows_y_x0_x1"]:
        for start,end in ((lo-4,lo-1),(hi,hi+3)):
            draw.line([(4+start,23+y),(4+end,23+y)],fill="white")
            q=design(np.array([[x0+start,y0+y],[x0+end,y0+y]]))@p-low+[small.width+16,23]
            draw.line([tuple(v) for v in q],fill="white",width=2)
    plate.save(OUT/"Filmed-closeup.png")
    # Show the public engine starting from load, at the same scale and location.
    # The close-up inset uses the later frame, sampled on a twice-finer wide grid.
    mark=json.loads((REGISTERED/"comparison.json").read_text())["marks"][3]
    doc=setup(mark["paper"])
    stroke,_,_=path(doc,mark,"late")
    records=[]
    panels=[small]
    for law in ("earlier","exterior fraction"):
        study=doc if law=="earlier" else dict(doc,wet_tip_shape="exterior_fraction")
        with Engine(study) as brush:
            bare=np.frombuffer(brush.pixels((0,0,w,h))[2],np.uint8).reshape(h,w,3).astype(float)
            brush.apply(dict(study["actions"][3],amount=.86,tracer=1,color="#dfc2b3"))
            brush.apply(stroke)
            raw_pixels=brush.pixels((0,0,w,h))[2]
            im=Image.frombytes("RGB",(w,h),raw_pixels)
            panels.append(im)
            contrast=(np.asarray(im).astype(float)-bare)@phys[3]/(phys[3]@phys[3])
            records.append(dict(law=law,whole_rms=rms(contrast[phys[5]]-phys[4][phys[5]])))
    stats=json.loads((OUT/"followthrough.json").read_text())["filmed"]
    expected=[r["rms"] for r in stats if r["mark"]==4 and r["law"] in ("starter","exterior share")]
    np.testing.assert_allclose([r["whole_rms"] for r in records],expected,rtol=0,atol=1e-12)
    # Whole panels are at the moving shot's native sampling. Integer enlargement
    # preserves the paint-grid cells in the simulated detail.
    box=(73,65,151,127)
    dx,dy=box[2]-box[0],box[3]-box[1]
    yy,xx=np.mgrid[:2*dy,:2*dx]
    fine=np.column_stack((x0+box[0]+(xx.ravel()+.5)*.5-.5,y0+box[1]+(yy.ravel()+.5)*.5-.5))
    detail=Image.fromarray(np.uint8(np.clip(sample(zoom,design(fine)@p).reshape(2*dy,2*dx,3),0,255)))
    compare=Image.new("RGB",(3*(w+14)+6,2*dy+h+60),"#faf8f4")
    pen=ImageDraw.Draw(compare)
    for i,(label,im) in enumerate(zip(("Filmed oil","Earlier flat","Recommended flat"),panels)):
        x=6+i*(w+14)
        pen.text((x,4),label,fill="black");compare.paste(im,(x,21))
        pen.text((x,h+26),"Later camera close-up" if i==0 else "Same region, 2x",fill="black")
        inset=detail if i==0 else im.crop(box).resize(detail.size,Image.Resampling.NEAREST)
        compare.paste(inset,(x,h+43))
    compare.save(OUT/"Oil-and-flat.png")
    save(OUT/"closeup.json",dict(public_replay=records,detail_box=box,persistence=persistence(data,rows),time_seconds=20.5,wide_time_seconds=FOURTH[2],fit_boxes=FIT,checks=checks,
         transform=p.tolist(),transform_input="[(x-400)/100,(y-800)/100,1] at native wide pixel centers",
         rgb_gain_offset=coeff.tolist(),linear_scales=np.linalg.svd(p[:2]/100,compute_uv=False).tolist(),sections=rows))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video",type=Path)
    main(parser.parse_args().video)
