"""Measure the visible grooves just after the filmed tuft clears the registered patch."""
import argparse
import json
from pathlib import Path
import subprocess

import numpy as np
from PIL import Image, ImageFilter

from flick_groove_direction import directions, region_interior
from flick_sections import FOURTH, OUT as SECTIONS
from filmed_paths import movie, observe
from wet_tile import ROOT, save


def main(video):
    clock = movie(video)
    _, _, physical = observe(video,clock,4,FOURTH)
    before, final, _, axis, _, valid, _, _ = physical
    (left,top,width,height),_,post,(first,_,_,_) = FOURTH
    last = int(np.searchsorted(clock,post*1000))
    raw = subprocess.check_output(["ffmpeg","-v","error","-i",str(video),"-an","-vf",
        f"select='between(n,{first},{last})',crop={width}:{height}:{left}:{top}",
        "-fps_mode","passthrough","-pix_fmt","rgb24","-f","rawvideo","-"])
    frames=np.frombuffer(raw,np.uint8).reshape(-1,height,width,3).astype(float)
    assert len(frames)==last-first+1 and np.array_equal(frames[-1],final)
    windows=json.loads((SECTIONS/"sections.json").read_text())["windows_y_x0_x1"]
    x,y,w,h,_,_,mask=region_interior(np.array(windows),valid)
    # Include a collar so an orange tip outside the scored pixels does not
    # contribute to the fine spatial filter just as it leaves the window.
    collar=np.asarray(Image.fromarray(mask.astype(np.uint8)).filter(ImageFilter.MaxFilter(15)))>0
    subset=frames[:,y:y+h,x:x+w]
    change=np.max(np.abs(subset-subset[-1]),axis=-1)
    chroma=subset[...,0]-subset[...,2]
    rows=[]
    for threshold in (55,65,75):
        overlaps=((chroma>threshold)&(change>23)&collar).any(axis=(1,2))
        hit=np.flatnonzero(overlaps)
        assert len(hit)>0 and hit[-1]+2<len(frames)
        rows.append(dict(chroma_threshold=threshold,last_visible_frame=first+int(hit[-1]),
                         first_clear_frame=first+int(hit[-1])+1))
    clear=max(r["first_clear_frame"] for r in rows)
    fixed=np.zeros_like(valid)
    # A nearby control has the original ground color before and after the flick.
    # Exclude all pixels traversed by the visible tuft. Thresholding only the
    # before/after pair for the ground color leaves intermediate drift observable.
    # Upper edge lies above the withdrawal path. The lower ground receives a moving shadow.
    fixed[5:25,5:-5] = True
    paper_final=np.median(final[:16],axis=(0,1))
    fixed &= valid & (np.linalg.norm(final.astype(float)-paper_final,axis=-1)<=.15*np.linalg.norm(axis))
    orange=((frames[...,0]-frames[...,2])>55)&(np.max(abs(frames-final),axis=-1)>23)
    fixed &= ~orange.any(axis=0)
    assert fixed.sum()>=100
    report=[]
    def signal(im):
        return ((im-before)@axis)/(axis@axis)
    end=signal(frames[-1])
    for i in range(clear-first,len(frames)):
        current=signal(frames[i])
        delta=current-end
        report.append(dict(frame=first+i,ms_after_clear=clock[first+i]-clock[clear],
            mean_signal=float(current[y:y+h,x:x+w][mask].mean()),
            patch_rms_to_final=float(np.mean(delta[y:y+h,x:x+w][mask]**2)**.5),
            untouched_rms_to_final=float(np.mean(delta[fixed]**2)**.5),
            texture=directions(current[y:y+h,x:x+w],mask,.75)))
    destination=ROOT/"outputs/paint-physics/evidence/pair-motion"
    destination.mkdir(parents=True,exist_ok=True)
    save(destination/"uncovered-film.json",dict(registered_box=[int(v) for v in (x,y,w,h)],sites=int(mask.sum()),
         last_frame=last,untouched_ground_sites=int(fixed.sum()),threshold_checks=rows,frames=report))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("film",type=Path)
    main(parser.parse_args().film)
