"""Read the speed sweep for liquid splitting between two rod faces."""
import argparse
import csv
import hashlib
import io
import math
from pathlib import Path
from statistics import median
from zipfile import ZipFile

from rework_trials import ROOT, save


def cap(row,name,pitch):
    # Authors use a measured height when available, otherwise reconstruct
    # the larger spherical cap from the contact width and drop diameter.
    width=float(row[name+"_w"])*pitch
    if row[name+"_h"]:
        h=float(row[name+"_h"])*pitch
    else:
        diameter=float(row[name+"_d"])*pitch
        h=.5*(diameter+math.sqrt(diameter**2-width**2))
    return math.pi*h*(3*(.5*width)**2+h*h)/6


def main(path):
    raw=path.read_bytes()
    if hashlib.md5(raw).hexdigest()!="a58959a21966418b0ee0197c77825176":
        raise ValueError("expected the v1 figure archive published by He and colleagues")
    with ZipFile(io.BytesIO(raw)) as z:
        lines=z.read("data_figures/fig1/fig1a.csv").decode().splitlines()
    rows=[]
    measurements=list(csv.DictReader(line for line in lines if not line.startswith("#")))
    # Reproduce the publication plotting script's common first-row calibration.
    pitch=2.5/float(measurements[0]["pix5sq"])
    for r in measurements:
        speed=pitch*float(r["displacement"])*float(r["fps"])/float(r["frames"])
        donor,receiver=(cap(r,k,pitch) for k in ("donor","rcvr"))
        rows.append(dict(experiment=r["experiment"],speed_mm_s=speed,donor_ul=donor,
                         receiver_ul=receiver,receiver_fraction=receiver/(donor+receiver)))
    bins=[]
    for lo,hi in ((0,5),(5,25),(25,200)):
        group=[r for r in rows if lo<=r["speed_mm_s"]<hi]
        bins.append(dict(speed_range_mm_s=[lo,hi],n=len(group),
                         median_smaller_fraction=median(min(r["receiver_fraction"],1-r["receiver_fraction"]) for r in group)))
    assert sum(b["n"] for b in bins)==len(rows)
    save(ROOT/"outputs/paint-physics/evidence/lift-width/rod-split.json",
         dict(source="https://zenodo.org/records/17540934",sha256=hashlib.sha256(raw).hexdigest(),
              member="data_figures/fig1/fig1a.csv",bins=bins,rows=rows))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive",type=Path)
    main(parser.parse_args().archive)
