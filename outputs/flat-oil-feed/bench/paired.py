"""Fit one donor working length on four red crossings and score the other four without refitting."""
import argparse
import json
from pathlib import Path

import numpy as np

from experiment import (ACROSS, OUT, Pair, archive, donor_profile, engine, fitted, optical_blue,
                        registered_frame, save, selected, sha, smudges, study)

PLAN = Path(__file__).with_name("paired-design.json")


def pair_feed(length):
    receiver=selected()
    return dict(by_brush=dict(donor=dict(receiver,wet_length_widths=length),receiver=receiver))


def images(doc, pair, isolated=False):
    with engine.Engine(doc) as b:
        for a in doc["actions"][:2]:
            b.apply(a)
        donor = registered_frame(b,pair,2)
        for a in doc["actions"][2:]:
            b.apply(a)
        final = registered_frame(b,pair,2)
    if not isolated:
        return donor, final
    with engine.Engine(doc) as b:
        bare=registered_frame(b,pair,2)
        for a in doc["actions"][1:]:
            b.apply(a)
        red=registered_frame(b,pair,2)
    return donor, final, bare, red


def trial(source,i,fit,lengths, *, candidate=None):
    p=Pair(source,i,fit["source_widths"])
    old_donor,old_final,bare,red=images(study(p,fit,2),p,True)
    fallback=np.asarray(fit["palette_srgb"][1], dtype=float)
    development_blue,development_red=p.colors(red,old_donor,fallback)
    scan_blue,scan_red=p.colors(p.photo,p.photo,fallback)
    native_chips=(np.median(bare.reshape(-1,3),axis=0),development_red,development_blue)
    scan_chips=(p.paper,scan_red,scan_blue)
    prof, donor_target=donor_profile(p,p.photo)
    def blue_samples(image,chips):
        return np.clip(smudges.sample(optical_blue(image.astype(float),*chips),p.wake_xy),0,1)
    target=blue_samples(p.photo,scan_chips)
    # Development overlaps have no separately photographed donor before the crossing.
    # Exclude the whole measured donor mask and the bilinear boundary around it.
    clean=(smudges.sample(p.back.astype(float),p.wake_xy)==0) & np.isfinite(target)
    regions=[]
    for lo,hi in ((.125,.5),(.5,1.),(1.,1.5),(1.5,2.)):
        for left,right in ((-.3,-.1),(-.1,.1),(.1,.3)):
            region=clean & ((p.distance>=lo)&(p.distance<hi))[:,None] & (ACROSS>=left) & (ACROSS<right)
            if region.sum()>=8:
                regions.append(region)
    if not regions:
        raise ValueError(f"no clean downstream samples on development mark {i}")
    def score(donor,full):
        y=blue_samples(full,native_chips)
        left=float(((prof(donor)-donor_target)**2).mean())
        right=float(np.mean([(y[m].mean()-target[m].mean())**2 for m in regions]))
        return dict(donor_mse=left,wake_mse=right,joint=(left+right)/2)
    outputs={}
    for length in lengths:
        document = study(p,fit,2,pair_feed(length)) if candidate is None else candidate(p,fit,length)
        donor,full=images(document,p)
        outputs[str(length)]=score(donor,full)
    return dict(mark=i,downstream_bins=len(regions),before=score(old_donor,old_final),lengths=outputs)


def run(raw):
    if raw:
        smudges.ARCHIVE=raw
    plan=json.loads(PLAN.read_text());fit=fitted()
    choices=plan["donor_wet_length_widths"]
    with archive() as source:
        train=[trial(source,i,fit,choices) for i in plan["fit_red_ids"]]
        def choose(rows):
            return min(choices,key=lambda l:np.mean([r["lengths"][str(l)]["joint"] for r in rows]))
        best=choose(train)
        omissions={str(r["mark"]):choose([s for s in train if s!=r]) for r in train}
        check=[trial(source,i,fit,[best]) for i in plan["reserve_red_ids"]]
    sets={}
    for name,rows in (("fit",train),("reserved_red",check)):
        modes={"before":[r["before"] for r in rows], "paired":[r["lengths"][str(best)] for r in rows]}
        sets[name]={mode:{f:float(np.sqrt(np.mean([v[f] for v in results])))
                          for f in ("donor_mse","wake_mse","joint")} for mode,results in modes.items()}
    save(OUT/"paired-fit.json",dict(kernel=engine.NATIVE_ID, design_sha256=sha(PLAN), selected=pair_feed(best),
         leave_one_out=omissions,rms=sets,training=train,reserved_red=check))
    print(best,sets,flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--archive",type=Path)
    run(p.parse_args().archive)
