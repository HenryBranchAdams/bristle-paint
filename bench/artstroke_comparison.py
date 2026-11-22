"""Measure track continuity on the published ArtStroke oil swatch figure."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

import numpy as np
from PIL import Image

from oil_track_persistence import detail_and_smoothed


FIGURE_W, FIGURE_H = 3855, 1481
ROWS, COLUMNS = 5, 13
MARGIN = 12


def score_mark(im):
    # Approximate the major axis from a fixed contrast segmentation. Inspect
    # every cell with the same rule. Paths and paint thickness are unmeasured.
    h,w=im.shape[:2]
    border=np.concatenate((im[:4].reshape(-1,3),im[-4:].reshape(-1,3),
                           im[:, :4].reshape(-1,3),im[:,-4:].reshape(-1,3)))
    background=np.median(border,axis=0)
    contrast=np.linalg.norm(im-background,axis=2)
    threshold=max(18.,.18*np.quantile(contrast,.94))
    mask=contrast>=threshold
    y,x=np.where(mask)
    if x.size < 600:
        return None
    xy=np.column_stack((x,y))
    center=xy.mean(axis=0)
    _,direction=np.linalg.eigh(np.cov((xy-center).T))
    along,across=direction[:,1],direction[:,0]
    axis=(xy-center) @ along
    edge=(xy-center) @ across
    lo,hi=np.quantile(axis,[.025,.975])
    across_lo,across_hi=np.quantile(edge,[.025,.975])
    if hi-lo < 1.65*(across_hi-across_lo) or across_hi-across_lo<32 or hi-lo<60:
        return None
    mesh=[]
    for position in np.linspace(lo,hi,22):
        local=edge[np.abs(axis-position)<max(3.,(hi-lo)/30)]
        if len(local)<5:
            return None
        width=np.quantile(local,[.05,.5,.95])
        mesh.append(center[None,:]+position*along[None,:]+width[:,None]*across[None,:])
    scores=detail_and_smoothed(im,np.asarray(mesh),mask)
    chosen=next((r for r in scores["rows"] if r["separation"]=="width/3" and r["offset_widths"]==0),None)
    if not chosen or chosen["interior_pairs"]<8:
        return None
    return scores


def report(path, references, output):
    image=np.asarray(Image.open(path).convert("RGB"))
    assert image.shape[:2]==(FIGURE_H,FIGURE_W)
    kept=[]
    for row in range(ROWS):
        for column in range(COLUMNS):
            x0,x1=np.rint(np.array([column,column+1])*FIGURE_W/COLUMNS).astype(int)+[MARGIN,-MARGIN]
            y0,y1=np.rint(np.array([row,row+1])*FIGURE_H/ROWS).astype(int)+[MARGIN,-MARGIN]
            score=score_mark(image[y0:y1,x0:x1])
            if score:
                kept.append(dict(cell=[row+1,column+1],xywh=[int(x0),int(y0),int(x1-x0),int(y1-y0)],**score))
    simulations=[]
    for name in references:
        arr=np.asarray(Image.open(name).convert("RGB"))
        score=score_mark(arr)
        if score:
            simulations.append(dict(swatch=name.stem,**score))
    receipt=dict(source="https://arxiv.org/html/2603.01103v1/stroke_data.jpg",
                 sha256=sha256(path.read_bytes()).hexdigest(),figure_wh=[FIGURE_W,FIGURE_H],
                 total_figure_marks=ROWS*COLUMNS, measured_scans=kept,simulations=simulations)
    output.write_text(json.dumps(receipt,indent=2)+'\n')
    def center(scores,k):
        return next(r["interior_contrast"] for r in scores[k] if r["separation"]=="width/3" and r["offset_widths"]==0)
    for row in kept:
        print(row["cell"],round(row["width_px"],1),round(row["body_tangent_spread_deg"],1),
              round(center(row,"rows"),3))
    print("Reference count and median",len(kept),np.median([center(r,"rows") for r in kept]))
    for row in simulations:
        print(row["swatch"],round(row["width_px"],1),center(row,"rows"))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("figure",type=Path)
    parser.add_argument("output",type=Path)
    parser.add_argument("swatches",nargs="+",type=Path)
    args=parser.parse_args()
    report(args.figure,args.swatches,args.output)
