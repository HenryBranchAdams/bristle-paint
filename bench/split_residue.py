"""Measure how an equal split compares with residues in the matched rod experiments."""
import argparse
import csv
import hashlib
import io
import json
from pathlib import Path
from zipfile import ZipFile

import numpy as np

from rework_trials import ROOT, save

OUT=ROOT/"outputs/paint-physics/evidence/normal-split"


def main(archive):
    speed_data=ROOT/"outputs/paint-physics/evidence/lift-width/rod-split.json"
    speed=json.loads(speed_data.read_text())
    raw=archive.read_bytes()
    assert hashlib.sha256(raw).hexdigest()==speed["sha256"]
    member="data_figures/fig1/fig1b.csv"
    with ZipFile(io.BytesIO(raw)) as z:
        volume=list(csv.DictReader(z.read(member).decode().splitlines()))

    # Report the smaller residue because the labeled side changes across the two tables.
    u=np.array([r["speed_mm_s"] for r in speed["rows"]])
    f=np.array([min(r["receiver_fraction"],1-r["receiver_fraction"]) for r in speed["rows"]])
    fit=np.array([int(r["experiment"])%3!=0 for r in speed["rows"]])
    def mae(y,yp): return float(np.mean(abs(y-yp)))
    def speed_fit(scale):
        time_factor=-np.expm1(-scale/u)
        bias=np.clip(time_factor[fit]@(.5-f[fit])/(time_factor[fit]@time_factor[fit]),0,.5)
        pred=.5-bias*time_factor
        return float(np.mean((pred[fit]-f[fit])**2)),float(scale),float(bias)
    _,scale,bias=min(speed_fit(s) for s in np.geomspace(.05,300,1001))
    pred=.5+bias*np.expm1(-scale/u)
    report=dict(n_fit=int(fit.sum()),n_scored=int((~fit).sum()),speed_scale_mm_s=scale,bias=bias,
                equal_mae=mae(f[~fit],.5),constant_mae=mae(f[~fit],f[fit].mean()),
                speed_law_mae=mae(f[~fit],pred[~fit]))
    rows=[]
    for r in volume:
        total=float(r["Vtot"])
        smaller=min(float(r["Vdonor"]),float(r["Vrcvr"]))
        rows.append(dict(experiment=int(r[""]),group=int(r["viscosity"]),total_ul=total,
                         receiver_ul=float(r["Vrcvr"]),smaller_fraction=smaller/total))
    v=np.array([r["total_ul"] for r in rows])
    y=np.array([r["smaller_fraction"] for r in rows])
    g=np.array([r["group"] for r in rows])
    train=np.array([r["group"]==1 and r["experiment"]%2==1 for r in rows])
    # A finite residue cap gives equal fractions at small volume and a declining fraction above it.
    candidates=np.linspace(.001,max(v),3000)
    cap=min(candidates,key=lambda k:np.mean((np.minimum(.5,k/v[train])-y[train])**2))
    groups=[]
    for group in sorted(set(g.tolist())):
        scored=(g==group)&~train
        groups.append(dict(group=group,n=int(scored.sum()),equal_mae=mae(y[scored],.5),
                           constant_mae=mae(y[scored],y[train].mean()),
                           capped_mae=mae(y[scored],np.minimum(.5,cap/v[scored]))))
    save(OUT/"rod-residue.json",dict(source=speed["source"],archive_sha256=speed["sha256"],
        speed_source=speed["member"],speed=report,volume_source=member,volume_rows=rows,
        volume_fit_n=int(train.sum()),volume_cap_ul=float(cap),volume_scores=groups))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive",type=Path)
    main(parser.parse_args().archive)
