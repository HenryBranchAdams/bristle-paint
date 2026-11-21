"""Read post-retraction brush offsets from the published chart and probe the engine's directional memory."""
import argparse
import csv
import hashlib
import math
from pathlib import Path
import re
import subprocess
import tempfile
import xml.etree.ElementTree as ET

import numpy as np
from interchange import ROOT, engine, save

PDF_SHA256 = "e5ecd0fd61ed6d2c742a6408b98d1feb911d1bc21e4668ae6216102c3ddbdf7b"
MM = .2
# Da Vinci College sizes from Gülzow, Paetzold and Deussen, Table A1.
BRUSHES = [(2,1.5,10,7.5),(4,3,14,10.5),(8,5,22.5,16.9),(12,5.5,26,19.5)]


def chart(pdf, out):
    assert hashlib.sha256(pdf.read_bytes()).hexdigest() == PDF_SHA256
    with tempfile.TemporaryDirectory() as folder:
        svg=Path(folder)/"chart.svg"
        subprocess.run(["pdftocairo","-f","20","-l","20","-svg",str(pdf),str(svg)],check=True)
        paths=[]
        for p in ET.parse(svg).iter("{http://www.w3.org/2000/svg}path"):
            if p.get("fill")=="none" and p.get("transform","").startswith("matrix(0.344"):
                xy=np.array([float(n) for n in re.findall(r"-?\d+(?:\.\d+)?",p.get("d",""))]).reshape(-1,2)
                paths.append(xy)
    ticks=sorted({a[0,1] for a in paths if len(a)==2 and abs(a[0,0]-60.5)<.03 and a[1,0]>a[0,0]})
    assert len(ticks)==7
    def height(y):
        # Half-mm tick marks on the published plot. Round only for display.
        return float(np.interp(y,ticks,np.arange(3,-.1,-.5)))
    rows=[]
    for (size,width,length,approach),center in zip(BRUSHES,(153.5,277.5,401.5,525.5)):
        boxes=[a for a in paths if len(a)>4 and abs(.5*(a[:,0].min()+a[:,0].max())-center)<1]
        lines=[a for a in paths if len(a)==2 and abs(.5*(a[0,0]+a[1,0])-center)<1 and a[0,1]==a[1,1]]
        median=[a[0,1] for a in lines if abs(a[0,0]-a[1,0])>50]
        whiskers=sorted(height(a[0,1]) for a in lines if 11<abs(a[0,0]-a[1,0])<13)
        assert len(boxes)==1 and len(median)==1 and len(whiskers)==2
        box=boxes[0]
        rows.append(dict(size=size,width_mm=width,length_mm=length,application_mm=approach,
                         whisker_low_mm=whiskers[0],q1_mm=height(box[:,1].max()),median_mm=height(median[0]),
                         q3_mm=height(box[:,1].min()),whisker_high_mm=whiskers[1]))
    with out.open("w",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=rows[0]); writer.writeheader(); writer.writerows(rows)
    return rows


def poses(width,application,peak,sign,scale):
    horizontal=application/math.sqrt(2)/MM
    center=88
    points=[[0,center,32,0,90],[1000,center+sign*horizontal,32,peak,90],
            [11000,center+sign*horizontal,32,peak,90],[12000,center,32,0,90]]
    for p in points:
        p[1]*=scale
        p[2]*=scale
    action=dict(op="stroke",brush="flat",points=points)
    doc=dict(format=engine.FORMAT,seed=2026,canvas=dict(width=176*scale,height=64*scale,pixels_per_unit=scale),
             brushes={"flat":width/MM*scale},footprint="cell_integral",actions=[action])
    with engine.Engine(doc) as e:
        snapshots={}
        def observe(t):
            ms=round(t)
            if ms in (0,1000,11000,12000):
                h=np.asarray(e.hair_states("flat")).reshape(-1,len(engine.HAIR_FIELDS))
                snapshots[ms]=h[:,2].astype(float)*MM/scale
        e.apply(action,observer=observe,interval_ms=1)
        assert sorted(snapshots)==[0,1000,11000,12000] and e.canvas_amount()==0
    return {t:v-center*MM-(sign*horizontal*MM if t in (1000,11000) else 0) for t,v in snapshots.items()}


def probe():
    results=[]
    for size,width,length,application in BRUSHES:
        for peak in (.25,.5,.75,1.):
            for scale in (1,4):
                positive=poses(width,application,peak,1,scale)
                negative=poses(width,application,peak,-1,scale)
                row=dict(size=size,assumed_peak_pressure=peak,scale=scale)
                for t,label in ((1000,"arrival"),(11000,"end_of_hold"),(12000,"released")):
                    # Half the difference cancels built-in ferrule asymmetry and non-directional wander.
                    diff=.5*((positive[t]-positive[0])-(negative[t]-negative[0]))
                    row[label+"_centroid_mm"]=float(diff.mean())
                    row[label+"_max_abs_hair_mm"]=float(abs(diff).max())
                results.append(row)
    save(ROOT/"evidence/deflection-model.json",dict(kernel=engine.NATIVE_ID,
        model="uncharged flat; horizontal projection of approach and reverse; normalized pressure sweep",
        measured_medium="water-wetted nylon; shapes and loading differ from the oil flat",results=results))


def held_out_sizes():
    with (ROOT/"evidence/guelzow-deflection.csv").open() as f:
        records=list(csv.DictReader(f))
    length=np.array([float(r["length_mm"]) for r in records])
    offsets=np.array([float(r["median_mm"]) for r in records])
    rows=[]
    for i,r in enumerate(records):
        other=np.arange(len(records))!=i
        average=offsets[other].mean()
        ratio=length[other]@offsets[other]/(length[other]@length[other])
        rows.append(dict(held_out_size=int(r["size"]),measured_median_mm=offsets[i],
            other_three_mean_mm=average,other_three_fitted_fraction=ratio,
            fraction_prediction_mm=length[i]*ratio))
    save(ROOT/"evidence/deflection-size-check.json",dict(
        target="published median per brush size, water-wetted nylon after one prescribed contact",
        fitted_data="other three brush sizes at the same relative travel, five specimens per size",
        rows=rows))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pdf",type=Path)
    args=parser.parse_args()
    if args.pdf:
        chart(args.pdf,ROOT/"evidence/guelzow-deflection.csv")
    probe()
    held_out_sizes()
