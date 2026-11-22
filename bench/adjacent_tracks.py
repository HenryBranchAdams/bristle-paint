"""Measure where a strong color track ends while a neighbor keeps printing."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

from oil_sheet_reference import (COMMON_SAMPLES_PER_WIDTH, PHOTO_STROKES, SHEET_SHA256,
                                 color_chroma, file_sha256, photo_width, sample_phase, strip)
from track_runs import common
from wet_tile import ROOT, save


OUT = ROOT / "outputs/paint-physics/evidence/lean-and-speed/adjacent-tracks.json"


def endpoints(sample, threshold):
    occupied = sample >= threshold
    rows, cols = occupied.shape
    width = COMMON_SAMPLES_PER_WIDTH
    before, after = round(.15*width), round(.10*width)
    near, far = round(.075*width), round(.25*width)
    positions = []
    retained = []
    for lane in range(rows):
        falling = np.flatnonzero(occupied[lane,:-1] & ~occupied[lane,1:])+1
        neighbors = [row for row in range(max(0,lane-far), min(rows,lane+far+1)) if abs(row-lane)>=near]
        for x in falling:
            if not before <= x <= cols-after:
                continue
            if not occupied[lane,x-before:x].all() or occupied[lane,x:x+after].any():
                continue
            positions.append(x)
            retained.append(bool(occupied[neighbors,x-before:x+after].all(axis=1).any()))
    if not positions:
        return dict(ends=0, neighboring_track_continues=None, median_nearby_end_count=None)
    x = np.asarray(positions)
    coincident = (np.abs(x[:,None]-x[None,:])<=1).sum(axis=1)-1
    return dict(ends=len(x), neighboring_track_continues=sum(retained),
                median_nearby_end_count=float(np.median(coincident)),
                p90_nearby_end_count=float(np.percentile(coincident,90)))


def evaluate(name, band, span, width, scale):
    late, _ = sample_phase(band, span, "late")
    sample = common(late/scale, width)
    stats = {str(level): dict(covered=float((sample>=level).mean()), **endpoints(sample,level))
             for level in (.5,.75)}
    return dict(name=name, width_px=width, normalization=float(scale), late=stats)


def photos(image):
    rgb = np.asarray(Image.open(image).convert("RGB"))
    chroma = color_chroma(rgb,0)
    rows=[]
    for i, (span, centers) in enumerate(PHOTO_STROKES,1):
        width=photo_width(chroma,span,centers)
        band,_=strip(chroma,span,centers,width)
        loaded,_=sample_phase(band,span,"body")
        rows.append(evaluate(f"Harman oil mark {i}",band,span,width,np.quantile(loaded,.95)))
    return rows


def simulations(plate, receipt):
    rgb = np.asarray(Image.open(plate).convert("RGB"))
    cases=json.loads(receipt.read_text())["rows"]
    width, span = 60, (28,748)
    strips=[]
    for i in range(len(cases)):
        y=115*i+15
        row=rgb[y:y+100]
        band,_=strip(color_chroma(row,2),span,(50,50),width)
        strips.append(band)
    loaded=next(i for i,case in enumerate(cases) if case["wipe"]=="Loaded" and case["name"]=="steady")
    body,_=sample_phase(strips[loaded],span,"body")
    scale=np.quantile(body,.95)
    return [evaluate(f"{case['wipe']} / {case['name']}",band,span,width,scale) for case,band in zip(cases,strips,strict=True)]


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("photo",type=Path)
    p.add_argument("plate",type=Path)
    p.add_argument("receipt",type=Path)
    p.add_argument("--output",type=Path,default=OUT)
    args=p.parse_args()
    if file_sha256(args.photo)!=SHEET_SHA256:
        p.error("use the original 1800 × 1200 photograph of the Harman flat-shader sheet")
    save(args.output,dict(photo_sha256=SHEET_SHA256,samples_per_width=COMMON_SAMPLES_PER_WIDTH,
                         photograph=photos(args.photo), replay=simulations(args.plate,args.receipt)))


if __name__=="__main__":
    main()
