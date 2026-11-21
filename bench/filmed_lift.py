"""Reconstruct the first visible flick in Nic Thurman's filmed natural-bristle demonstration."""
import argparse
import ctypes as ct
import hashlib
import json
from pathlib import Path
import subprocess

import numpy as np
from PIL import Image,ImageDraw

from lift_width import OUT, ROOT, MODES, geometry, trial_kernel, save
from rework_trials import Engine

SOURCE="https://video.wixstatic.com/video/11ea1a_aeecef7542dc4d3187c85dac3ccd08a8/720p/mp4/file.mp4"
DIGEST="d452fd565342585e0651f254d9b3341cac33a89c46f1189b17c1f86f5282e7de"
# Top-left origin in the source movie. Render one canvas pixel per source pixel.
CROP=(255,830,200,160)
# Estimated visible tuft trajectory. Ferrule angle and pressure were not measured.
POINTS=[[0,129,24,0,0],[100,129,25,.76,0],[430,129,28,.76,0],
        [463,128,42,.70,0],[496,124,73,.55,0],[529,101,99,.23,0],[562,80,129,0,0]]


def frame(video,t,crop=CROP):
    x,y,w,h=crop
    data=subprocess.check_output(["ffmpeg","-loglevel","error","-ss",str(t),"-i",str(video),
                  "-frames:v","1","-vf",f"crop={w}:{h}:{x}:{y}","-f","rawvideo","-pix_fmt","rgb24","-"])
    return np.frombuffer(data,np.uint8).reshape(h,w,3)


def color_text(color):
    return "#%02x%02x%02x"%tuple(np.rint(color).astype(int))


def contrast(before,after,axis):
    diff=after.astype(float)-before.astype(float)
    diff-=np.median(diff[:,0:35],axis=(0,1))
    return diff@axis/(axis@axis)


def score(response):
    # In this common scoring window a brush silhouette never enters the before
    # or after frame. Three samples in a row suppress isolated codec speckle.
    signal=response[8:146,45:181]
    peak=float(np.quantile(signal,.95))
    if peak<=0: raise ValueError("no loaded body in scoring window")
    result={}
    for threshold in (.10,.20,.60):
        for minimum in (3,5):
            counts=(signal>=threshold*peak).sum(axis=1)
            active=np.flatnonzero(counts>=minimum)
            result[f"{threshold:.2f}/{minimum}"]=int(active[-1]+8) if len(active) else None
    return dict(peak95=peak,end_row=result,tail_pixels=result["0.10/3"]-result["0.60/3"])


def main(video, *, factory=trial_kernel, variants=((0,MODES[0]),(3,MODES[3])), out=OUT):
    assert hashlib.sha256(video.read_bytes()).hexdigest()==DIGEST
    before=frame(video,3.50)
    after=frame(video,5.40)
    paper=np.median(before[16:100,:35],axis=(0,1))
    loaded=np.median(after[40:61,114:138],axis=(0,1))
    axis=loaded-paper
    rows=[]
    for t in (5.,5.2,5.4):
        rows.append(dict(case="film",time_s=t,**score(contrast(before,frame(video,t),axis))))
    noise=contrast(before,frame(video,3.467),axis)[8:146,45:181]
    plate=Image.new("RGB",(3*208,2*188),"white")
    draw=ImageDraw.Draw(plate)
    def paste(im,col,row,label):
        x,y=col*208+4,row*188+4
        draw.text((x,y),label,fill="black")
        plate.paste(Image.fromarray(im),(x,y+18))
    paste(after,0,0,"Thurman / 5.40 s")
    paste(frame(video,4.70),0,1,"Thurman / moving bristles")
    starter=json.loads((ROOT/"studies/artist-oil.json").read_text())
    smooth=geometry(starter,"smooth",large=True)
    smooth["canvas"]["paper"]=color_text(paper)
    smooth["brushes"]["flat"]=50
    with factory() as lib:
        lib.lift_settings.argtypes=[ct.c_int,ct.c_float,ct.c_double]
        for j,amount in enumerate((.2,.86)):
            for col,(mode,label) in enumerate(variants,1):
                lib.lift_settings(mode,.78,.72)
                with Engine(smooth) as b:
                    w,h,blank=b.pixels((0,0,200,160))
                    b.apply(dict(starter["actions"][3],color=color_text(loaded),amount=amount))
                    b.apply(dict(op="stroke",brush="flat",points=POINTS))
                    _,_,data=b.pixels((0,0,w,h))
                    image=np.frombuffer(data,np.uint8).reshape(h,w,3)
                    sc=score(contrast(np.frombuffer(blank,np.uint8).reshape(h,w,3),image,axis))
                    rows.append(dict(case=label,charge=amount,**sc))
                    assert abs(b.stats()["balance_error"])<.001
                    paste(image,col,j,f"{label} / {amount:.0%}")
    out.mkdir(parents=True,exist_ok=True)
    plate.save(out/"Filmed-lift.png")
    save(out/"filmed.json",dict(video=SOURCE,sha256=DIGEST,crop_xywh=CROP,
          before_s=3.5,thresholds_relative_to="95th percentile optical signal within each scoring window",
          blank_abs_p99=float(np.quantile(abs(noise),.99)),color_axis=axis.tolist(),points=POINTS,
          nominal_width_px=50,support="smooth",paper=color_text(paper),load_color=color_text(loaded),rows=rows))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video",type=Path)
    parser.add_argument("--receding",action="store_true",help="compare the receding-contact trial with the starter")
    args=parser.parse_args()
    if args.receding:
        from normal_split import trial_kernel as receding_kernel
        main(args.video,factory=receding_kernel,variants=((0,"starter"),(4,"receding area")),
             out=ROOT/"outputs/paint-physics/evidence/receding-contact")
    else:
        main(args.video)
