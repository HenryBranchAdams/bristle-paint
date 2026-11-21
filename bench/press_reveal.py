"""Measure newly uncovered paint in one filmed flick and in the corresponding simulated body."""
import argparse
import ctypes as ct
import hashlib
import json
from pathlib import Path
import subprocess

import numpy as np
from PIL import Image, ImageDraw

from advancing_contact import build
from filmed_lift import CROP, DIGEST, SOURCE, color_text, contrast, frame, score
from flick_loading import widths
from flick_tracks import read_tracks
from pose_clock import shape_lift
from press_impression import OUT, ROOT, Engine, action, geometry, save

STRIPS=(35,45,55,65,75,85)


def filmed(video):
    assert hashlib.sha256(video.read_bytes()).hexdigest()==DIGEST
    # Decode by frame index, including the repeated picture during withdrawal.
    x,y,w,h=CROP
    data=subprocess.check_output(["ffmpeg","-v","error","-i",str(video),"-an","-vf",
        f"select='between(n,135,148)',crop={w}:{h}:{x}:{y}","-fps_mode","passthrough","-pix_fmt","rgb24","-f","rawvideo","-"])
    frames=np.frombuffer(data,np.uint8).reshape(14,h,w,3)
    probe=json.loads(subprocess.check_output(["ffprobe","-v","error","-select_streams","v:0","-show_entries",
                     "frame=best_effort_timestamp_time","-of","json",str(video)]))
    timestamps=[float(f["best_effort_timestamp_time"]) for f in probe["frames"][135:149]]
    before,after=frame(video,3.5),frame(video,5.4)
    paper=np.median(before[16:100,:35],axis=(0,1))
    paint=np.median(after[40:61,114:138],axis=(0,1))
    axis=paint-paper
    observed=contrast(before,after,axis)
    all_signal=np.array([contrast(before,f,axis) for f in frames])
    all_chroma=frames[...,0].astype(float)-frames[...,2]
    rows=[]
    for y in STRIPS:
        # The orange tuft crosses each strip. Detect its exit independently
        # of the pale deposited paint's luminance. Require two clear frames.
        k=np.s_[y-2:y+3,116:137]
        chroma=np.quantile(all_chroma[:,k[0],k[1]],.95,axis=(1,2))
        signal=all_signal[:,k[0],k[1]].mean(axis=(1,2))
        armed=np.flatnonzero(chroma>70)
        assert len(armed)
        for threshold in (55,60,65):
            k0=next(i for i in range(armed[0]+1,len(chroma)-1) if max(chroma[i:i+2])<=threshold)
            rows.append(dict(y=y,threshold=threshold,frame=135+k0,t_s=timestamps[k0],
                          first_clear=float(signal[k0]),later=float(observed[k].mean())))
    return rows,frames,timestamps,before,after,paper,paint,observed


def main(video):
    real,frames,times,before,after,paper,paint,observed=filmed(video)
    axis=paint-paper
    target=score(observed)
    d=geometry(json.loads((ROOT/"studies/artist-oil.json").read_text()),"smooth",True)
    d["canvas"]["paper"]=color_text(paper)
    d["brushes"]["flat"]=50
    plate=Image.new("RGB",(4*204,3*180),"#f8f6f0")
    draw=ImageDraw.Draw(plate)
    def place(im,j,i,label):
        x,y=3+204*j,2+180*i
        draw.text((x,y),label,fill="black")
        plate.paste(Image.fromarray(im),(x,y+16))
    for j,i in enumerate((4,5,7,9)):
        place(frames[i],j,0,f"Oil footage / {times[i]:.3f} s")
    rows=[]
    with build() as lib:
        lib.arrival_settings.argtypes=[ct.c_int,ct.c_int]
        for i,charge in enumerate((.2,.86),1):
            place(after,0,i,"Oil footage / final")
            for mode in (0,2):
                for shape in (.5,1.,2.):
                    with Engine(d) as b:
                        b.apply(dict(d["actions"][3],amount=charge,color=color_text(paint)))
                        lib.arrival_settings(mode,1)
                        rect=(0,0,200,160)
                        blank=np.frombuffer(b.pixels(rect)[2],np.uint8).reshape(160,200,3)
                        phase={}
                        def snap(ms):
                            if ms in (100,430,463,496,529,562):
                                plane=np.asarray(b.surface("amount",rect)).reshape(160,200)
                                phase[str(int(ms))]=[float(plane[y-2:y+3,116:137].mean()) for y in STRIPS]
                        stroke=action("filmed","moving")
                        if shape!=1:
                            stroke,_=shape_lift(stroke,d,132,shape)
                        b.apply(stroke,observer=snap,interval_ms=.1)
                        assert set(phase)=={"100","430","463","496","529","562"}
                        image=np.frombuffer(b.pixels(rect)[2],np.uint8).reshape(160,200,3)
                        sig=contrast(blank,image,axis)
                        body=[float(sig[y-2:y+3,116:137].mean()) for y in STRIPS]
                        rows.append(dict(mode=mode,charge=charge,release_exponent=shape,body=body,phase_depth=phase,
                            width_error=widths(sig,observed,target["peak95"]),
                            tracks=read_tracks(sig[8:146,45:181],target["peak95"]),
                            pressure_points=stroke["points"],material_error=b.stats()["balance_error"]))
                        if mode==0 and shape==1:place(image,1,i,f"Original / {charge:.0%}")
                        if mode==2 and shape in (1,.5):
                            place(image,2 if shape==1 else 3,i,"Wet face / "+("original lift" if shape==1 else "later lift"))
    save(OUT/"film-reveal.json",dict(source=SOURCE,sha256=DIGEST,strip_rows=STRIPS,
         x_interval=[116,137],half_strip_height=2,observed=real,replays=rows))
    plate.save(OUT/"Visible-after-contact.png")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video",type=Path)
    main(parser.parse_args().video)
