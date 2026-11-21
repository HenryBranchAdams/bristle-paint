"""Compare an inventory-weighted wet tip on thirteen photographed, loaded red crossings."""
import argparse
import hashlib
from pathlib import Path

import numpy as np

from flick_sections import MODES, OUT, rms
from ground_coupon import GROUND, on_ground
from matched_receiver import Pair, experiment, pair_docs, read, smudges, wider
from prepared_ground import prepare
from rework_oils import PLAN_DATA
from scan_flanks import optical_blue
from wet_tile import Engine, NATIVE_ID, baseline, save


def main(archive, bundles=False, *, arms=None, configure_receiver=None, destination=None, configure_prefix=None):
    smudges.ARCHIVE=archive
    fit=experiment.fitted()
    starter=baseline()
    with np.load(GROUND) as data:
        relief=prepare(data["plain_relief_um"].astype(float))
    if arms is None:
        arms=[("previous",4,None),("resolved",4,0.),("rest 0.25 s",4,.25)] if bundles else [
            (MODES[0],0,None),(MODES[4],4,None)]
    rows=[]
    with experiment.archive() as source:
        for mark in PLAN_DATA["regression_marks"]:
            p=Pair(source,mark,fit["source_widths"])
            prior=read(source,p.name+"_before.png","RGB",p.size)
            blue,red=p.colors(p.photo,prior,np.asarray(fit["palette_srgb"][1],float))
            real=smudges.sample(optical_blue(p.photo.astype(float),p.paper,red,blue),p.wake_xy)
            coords=p.wake_xy
            clean=smudges.sample(p.back.astype(float),coords)==0
            # Color in pixels independently annotated as receiving red.
            interior=smudges.sample(p.front.astype(float),coords)>.99
            _,previous=pair_docs(p,fit,2)
            doc=on_ground(wider(previous,1.1712328767123288),relief,"cotton")
            for name in ("format","brush_feed","wet_exchange","footprint","optical_depth_scale","wet_rework","pose_sampling"):
                doc[name]=starter[name]
            for a in doc["actions"]:
                if a["op"]=="load":
                    a["coat_fraction"]=.15
                    a["tip_fraction"]=1
            prefix=[]
            for arm,law,rest_seconds in arms:
                with Engine(doc) as b:
                    if configure_prefix is not None:
                        configure_prefix(b)
                    for a in doc["actions"][:3]: b.apply(a)
                    pre=hashlib.sha256(b.hair_states("receiver"))
                    for field in ("amount","tracer","mobile","bound"):
                        pre.update(b.surface(field))
                    prefix.append(pre.hexdigest())
                    b.lib.bp_inventory_tip_shape(b.handle, law==4)
                    if rest_seconds is not None:
                        b.lib.bp_bundle_contact(b.handle,rest_seconds)
                    if configure_receiver is not None:
                        configure_receiver(b,arm)
                    b.apply(doc["actions"][3])
                    final=experiment.registered_frame(b,p,2)
                    state=b.stats()
                    endpoints=[np.array([int(s[j:j+2],16) for j in (1,3,5)]) for s in
                        (doc["canvas"]["paper"],doc["actions"][2]["color"],doc["actions"][0]["color"])]
                    sim=smudges.sample(optical_blue(final.astype(float),*endpoints),coords)
                    scores={}
                    for label,lo,hi in (("near",.125,1.),("far",1.,2.)):
                        use=(p.distance[:,None]>=lo)&(p.distance[:,None]<hi)&(abs(smudges.ACROSS)<=.4)&clean&interior&np.isfinite(sim)&np.isfinite(real)
                        if use.any():
                            a=np.clip(sim[use],0,1);z=np.clip(real[use],0,1)
                            scores[label]=dict(n=int(use.sum()),real=float(z.mean()),model=float(a.mean()),rms=rms(a-z))
                    mask=p.front&~p.back
                    tracer=state["tracer"]
                    on_canvas=b.lib.bp_canvas_donor(b.handle)
                    tag_error=tracer["supplied"]-tracer["wiped"]-sum(tracer["on_brushes"].values())-on_canvas
                    rows.append(dict(mark=mark,law=arm,wake=scores,prefix=prefix[-1],tag_error=tag_error,
                        red_region_rgb_mae=float(abs(final.astype(float)-p.photo)[mask].mean()),
                        receiver_tag=state["tracer"]["on_brushes"]["receiver"],mass_error=state["balance_error"]))
                    assert max(abs(state["balance_error"]),abs(tag_error))<.003
            assert len(set(prefix))==1
    if destination is None:
        destination=OUT.parent/"suspended-coat" if bundles else OUT
    destination.mkdir(parents=True,exist_ok=True)
    save(destination/"loaded-crossings.json",dict(kernel=NATIVE_ID,analysis_pixels_per_source_pixel=.32,rows=rows))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive",type=Path)
    parser.add_argument("--suspended-coat",action="store_true",help="compare local bristle exchange on the receiving stroke")
    args=parser.parse_args()
    main(args.archive,args.suspended_coat)
