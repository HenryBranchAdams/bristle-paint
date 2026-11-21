"""Measure the end of a broad paint band separately from resolved bristle streaks."""
import argparse
import hashlib
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw,ImageFilter

from filmed_lift import DIGEST, ROOT, SOURCE, frame, score, contrast
from rework_trials import save

OUT=ROOT/"outputs/paint-physics/evidence/flick-loading"


def runs(mask):
    edges=np.diff(np.r_[False,mask,False].astype(int))
    return np.flatnonzero(edges==-1)-np.flatnonzero(edges==1)


def read_tracks(signal,peak,broad=13,lo=.10):
    # All comparison crops cover the mark from its body to empty ground. Keep
    # high-contrast isolated tips out of the broad-body endpoint measurement.
    solid=[runs(row>=.60*peak) for row in signal]
    body=np.flatnonzero([len(r)>0 and r.max()>=broad for r in solid])
    faint=signal>=lo*peak
    tip=np.flatnonzero(faint.sum(axis=1)>=3)
    if not len(body) or not len(tip):
        return dict(body_row=int(body[-1]) if len(body) else None,
                    tip_row=int(tip[-1]) if len(tip) else None,tail=None)
    end,last=int(body[-1]),int(tip[-1])
    widths=[];counts=[];fills=[]
    for row in faint[end+1:last+1]:
        active=np.flatnonzero(row)
        rr=runs(row)
        rr=rr[rr>=2]
        if len(active)>=3:
            counts.append(len(rr))
            widths.extend(rr.tolist())
            fills.append(len(active)/(1+int(active[-1]-active[0])))
    return dict(body_row=end,tip_row=last,tail=last-end,rows_with_signal=len(counts),
                mean_tracks=float(np.mean(counts)) if counts else None,
                median_track_width=float(np.median(widths)) if widths else None,
                mean_fill=float(np.mean(fills)) if fills else None)


def main(video):
    assert hashlib.sha256(video.read_bytes()).hexdigest()==DIGEST
    first_before=frame(video,3.5)
    first_after=frame(video,5.4)
    paper=np.median(first_before[16:100,:35],axis=(0,1))
    axis=np.median(first_after[40:61,114:138],axis=(0,1))-paper
    original=contrast(first_before,first_after,axis)
    reference_peak=score(original)["peak95"]
    rows=[]
    sheet=Image.new("RGB",(3*224,218),"#f8f6f0")
    draw=ImageDraw.Draw(sheet)
    def record(i,im,sig,peak,origin,seconds,blank):
        row=dict(mark=i,after_s=seconds,peak=peak,source_origin=origin,
                 blank_max_row_sites=int((blank>=.10*peak).sum(axis=1).max()),
                 **read_tracks(sig,peak))
        row["sensitivity"]=[dict(broad=b,lo=l,**read_tracks(sig,peak,b,l))
                            for b,l in ((10,.10),(16,.10),(13,.15))]
        rows.append(row)
        if seconds not in (5.4,10.6,11.9):return
        x=(i-1)*224+4
        draw.text((x,5),f"Natural bristle / {seconds:.2f} s",fill="black")
        sheet.paste(im,(x,31))
        for key,color in (("body_row","#b73125"),("tip_row","#23568d")):
            if row[key] is not None:
                y=31+row[key]
                draw.line((x+im.width+2,y,x+im.width+12,y),fill=color,width=2)
    before2=contrast(first_before,frame(video,3.467),axis)[8:146,45:181]
    for t in (5.2,5.4):
        f=frame(video,t)
        sig=contrast(first_before,f,axis)[8:146,45:181]
        record(1,Image.fromarray(f[8:146,45:181]),sig,reference_peak,[299,838],t,before2)
    # Same artist and session; the other two neighboring flicks vary in body
    # and travel. Exclude previously painted pixels and a two-pixel fringe.
    for i,crop,pre,check,afters,bx in (
          (2,(270,664,150,168),9.,8.8,(10.50,10.60),95),
          (3,(326,664,182,186),10.60,10.50,(11.80,11.90),134)):
        before=frame(video,pre,crop).astype(float)
        ground=np.median(before[:16],axis=(0,1))
        color=np.median(frame(video,afters[-1],crop)[43:60,bx-7:bx+7],axis=(0,1))
        ax=color-ground
        mask=np.linalg.norm(before-ground,axis=2)>.15*np.linalg.norm(ax)
        mask=np.asarray(Image.fromarray(mask.astype(np.uint8)*255).filter(ImageFilter.MaxFilter(5)))>0
        def difference(t):
            im=frame(video,t,crop);delta=im.astype(float)-before
            delta-=np.median(delta[:16],axis=(0,1))
            sig=delta@ax/(ax@ax);sig[mask]=0
            return im,sig
        blank=difference(check)[1]
        # Use local body color as unit signal for the new captures.
        for t in afters:
            im,sig=difference(t)
            record(i,Image.fromarray(im),sig,1.,list(crop[:2]),t,blank)
    save(OUT/"film-marks.json",dict(video=SOURCE,sha256=DIGEST,
         broad_minimum_contiguous_px=13,faint_minimum_total_px=3,rows=rows))
    sheet.save(OUT/"Film-marks.png")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("video",type=Path)
    main(p.parse_args().video)
