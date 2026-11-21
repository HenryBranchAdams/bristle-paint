"""Compare both contact rules against the same scan, path, load, contrast cutoff and registration."""
import argparse
import hashlib
import sys
import zipfile

import numpy as np
from interchange import ROOT, engine, save
sys.path.insert(1,str(ROOT.parent/"flat-oil-transfer/bench"))
import swipes


def profiles(swipe, scale, mode):
    gesture=swipe.gesture(scale,.85,.85)
    gesture["footprint"]=mode
    with engine.Engine(gesture) as brush:
        bare=swipes.smudges.raster(brush,swipe.rect,scale)
        charge,donor,receive=gesture["actions"]
        brush.apply(charge)
        brush.apply(donor)
        ribbon=swipes.smudges.raster(brush,swipe.rect,scale)
        strength=np.percentile(abs(ribbon-bare).max(axis=2)[swipe.mask],90)
        brush.apply(receive)
        end=swipes.smudges.raster(brush,swipe.rect,scale)
    diff=swipes.smudges.signal(end,ribbon,strength)
    sampled=swipes.smudges.sample(diff,swipe.xy)
    sampled[swipe.donor]=np.nan
    return sampled


def run(scale):
    folder=ROOT/"evidence/current/smudges"
    folder.mkdir(exist_ok=True,parents=True)
    archive=swipes.smudges.ARCHIVE
    assert hashlib.sha256(archive.read_bytes()).hexdigest()==swipes.smudges.EXPECTED_ARCHIVE
    records=[]
    with zipfile.ZipFile(archive) as f:
        for mark in range(12):
            s=swipes.Swipe(f,mark)
            records.append(swipes.run(s,scale,.85,.85,folder))
            if mark in (4,8,11):
                measured=s.observed
                np.savez_compressed(folder/f"registered-{mark:02d}-{scale}x.npz",
                    scan=measured.astype("<f4"),distance=s.distance,across=swipes.smudges.ACROSS,
                    center=profiles(s,scale,"center").astype("<f4"),
                    cell_integral=profiles(s,scale,"cell_integral").astype("<f4"))
    save(folder/f"center-{scale}x.json",records)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scale",type=int,choices=(1,2,4),default=1)
    run(parser.parse_args().scale)
