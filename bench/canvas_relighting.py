"""Predict held-out lamps on two photographed canvas paintings with the public height-based light."""
import argparse
import base64
import hashlib
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from surface_light import OUT
from rework_trials import Engine, NATIVE_ID, save

# Source image order, fit and comparison region are fixed before reading scores.
SIZE = 160
RESERVE = 5
MARGIN = 8


def linear(code):
    value=code/255.
    return np.where(value<=.04045,value/12.92,((value+.055)/1.055)**2.4)


def encoded(value):
    value=np.clip(value,0,1)
    return np.rint(255*np.where(value<=.0031308,12.92*value,1.055*value**(1/2.4)-.055)).astype(np.uint8)


def integrate_slopes(sx, sy):
    # Reflect the height evenly across each boundary. Its normal derivative
    # changes sign on reflection. Integrate forward edge differences in a
    # least-squares Fourier solve, keeping the arbitrary mean height at zero.
    gx=np.concatenate((sx,-sx[:,::-1]),axis=1)
    gx=np.concatenate((gx,gx[::-1,:]),axis=0)
    gy=np.concatenate((sy,sy[:,::-1]),axis=1)
    gy=np.concatenate((gy,-gy[::-1,:]),axis=0)
    gx=(gx+np.roll(gx,-1,axis=1))/2
    gy=(gy+np.roll(gy,-1,axis=0))/2
    dx=np.exp(2j*np.pi*np.fft.fftfreq(gx.shape[1]))[None,:]-1
    dy=np.exp(2j*np.pi*np.fft.fftfreq(gy.shape[0]))[:,None]-1
    denominator=abs(dx)**2+abs(dy)**2
    denominator[0,0]=1
    z=np.fft.ifft2((dx.conj()*np.fft.fft2(gx)+dy.conj()*np.fft.fft2(gy))/denominator).real
    return z[:sx.shape[0],:sx.shape[1]]


def engine_for(height):
    h,w=height.shape
    ground=dict(sample_id="Training-image slope reconstruction, unit lateral pitch",
                width=w,height=h,pitch_mm=[.001,.001],mm_per_unit=.001,
                full_indent_um=500,paint_unit_um=40,datum_um=0,
                height_um_f32le=base64.b64encode(height.astype("<f4").tobytes()).decode())
    return Engine(dict(format="bristle-paint/2",canvas=dict(width=w,height=h,ground_map=ground)))


def gain(normals, directions):
    return np.maximum(0, np.einsum("hwc,lc->lhw",normals,directions))


def albedo(images, gains):
    fitted=(images*gains[:,:,:,None]).sum(axis=0)/np.maximum(1e-8,(gains**2).sum(axis=0))[:,:,None]
    return encoded(fitted)


def specimen(folder):
    lines=(folder/"dirs.lp").read_text().strip().splitlines()
    directions,photos,names=[],[],[]
    for line in lines[1:]:
        name,lx,ly,lz=line.split()
        with Image.open(folder/name) as source:
            w,h=source.size
            x,y=(w-SIZE)//2,(h-SIZE)//2
            photos.append(np.asarray(source.convert("RGB").crop((x,y,x+SIZE,y+SIZE))))
        names.append(name)
        directions.append([float(lx),-float(ly),float(lz)])  # RTI y up, image rows down
    assert len(photos)==int(lines[0])
    L=np.array(directions)
    L/=np.linalg.norm(L,axis=1)[:,None]
    test=np.arange(len(photos))%RESERVE==0
    train=L[~test]
    codes=np.stack(photos)
    image=linear(codes[~test])
    luma=image @ [.2126,.7152,.0722]
    g=(np.linalg.pinv(train)@luma.reshape(len(train),-1)).reshape(3,SIZE,SIZE)
    sx,sy=np.clip(-g[:2]/np.maximum(.005,g[2]),-4,4)
    height=integrate_slopes(sx,sy)
    dy,dx=np.gradient(height)
    normals=np.stack((-dx,-dy,np.ones_like(dx)),axis=-1)
    normals/=np.linalg.norm(normals,axis=-1,keepdims=True)
    flat=np.zeros_like(normals)
    flat[:,:,2]=1
    fixed=encoded(image.mean(axis=0))
    flat_rgb=albedo(image,gain(flat,train))
    fitted=albedo(image,gain(normals,train))
    results=[]
    # Show one reserved direction at the lowest elevation, chosen by geometry.
    ordered=sorted(np.flatnonzero(test),key=lambda i:L[i,2])
    selected=(ordered[0],ordered[len(ordered)//2])
    examples={}
    with engine_for(height) as raised, engine_for(np.zeros_like(height)) as plane:
        for i in np.flatnonzero(test):
            lx,ly,lz=L[i]
            lamp=dict(azimuth_deg=float(np.degrees(np.arctan2(ly,lx))),
                      elevation_deg=float(np.degrees(np.arcsin(lz))),ambient=0)
            predictions={}
            for label,e,color in (("level",plane,flat_rgb),("inferred_relief",raised,fitted)):
                out=e.illuminate(color.tobytes(),lamp)
                predictions[label]=np.frombuffer(out,np.uint8).reshape(SIZE,SIZE,3)
            predictions["constant_image"]=fixed
            roi=np.s_[MARGIN:-MARGIN,MARGIN:-MARGIN]
            border=np.ones((SIZE,SIZE),bool)
            border[roi]=False
            gray_observed=linear(codes[i][border]) @ [.2126,.7152,.0722]
            metrics={}
            for key,v in predictions.items():
                err=np.abs(v[roi].astype(float)-codes[i][roi])
                # Separately use the held-out border as an exposure target.
                # This single scalar never sees a scored interior pixel.
                gray_predicted=linear(v[border]) @ [.2126,.7152,.0722]
                exposure=(gray_predicted@gray_observed)/(gray_predicted@gray_predicted)
                adjusted=encoded(exposure*linear(v[roi]))
                metrics[key]=dict(mae_rgb8=float(err.mean()),p90_abs_rgb8=float(np.percentile(err,90)),
                                  border_exposure=float(exposure),
                                  border_adjusted_mae=float(np.abs(adjusted.astype(float)-codes[i][roi]).mean()))
            results.append(dict(image=names[i],lamp=lamp,errors=metrics))
            if i in selected:
                examples[i]=[Image.fromarray(v) for v in (codes[i],predictions["level"],predictions["inferred_relief"])]
    return dict(specimen=folder.name,source_size=[w,h],roi_source=[x,y,SIZE,SIZE],evaluation_border=MARGIN,
                train_images=[v for i,v in enumerate(names) if not test[i]],held_out=results,
                shown_images=[names[i] for i in selected],
                height_sha256=hashlib.sha256(height.astype("<f4").tobytes()).hexdigest()),[examples[i] for i in selected]


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive",type=Path)
    args=parser.parse_args()
    # A tilted plane is integrable through the reflected boundaries.
    y,x=np.indices((36,40))
    ramp=.25*x-.125*y
    z=integrate_slopes(np.full_like(ramp,.25),np.full_like(ramp,-.125))
    np.testing.assert_allclose(z-z.mean(),ramp-ramp.mean(),atol=1e-10)
    sheet=Image.new("RGB",(3*(SIZE+8),4*(SIZE+28)),"white")
    draw=ImageDraw.Draw(sheet)
    rows=[]
    for row,case in enumerate(("item5","item6")):
        entry,examples=specimen(args.archive/case)
        rows.append(entry)
        for j,tiles in enumerate(examples):
            name=entry["shown_images"][j]
            angle=next(r["lamp"]["elevation_deg"] for r in entry["held_out"] if r["image"]==name)
            for col,(tile,label) in enumerate(zip(tiles,("Photograph","Flat","Inferred relief"))):
                x=col*(SIZE+8)+4
                y=(row*2+j)*(SIZE+28)
                draw.text((x,y+4),f"{case} / {angle:.0f}° / {label}",fill="black")
                sheet.paste(tile,(x,y+21))
    OUT.mkdir(parents=True,exist_ok=True)
    sheet.save(OUT/"Photographed-lamps.png")
    save(OUT/"photographed-lamps.json",dict(kernel=NATIVE_ID,
        source="https://github.com/Univr-RTI/RealRTI/tree/6f0eb851691ff660316b6fe4ed762ad816e6fd04",
        specimens=rows))


if __name__=="__main__":
    main()
