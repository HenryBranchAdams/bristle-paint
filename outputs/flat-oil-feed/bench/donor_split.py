"""Hold the wet stripe exactly fixed while changing which of the two flats has finite feed."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

from experiment import (COLOR, DESIGN, OUT, PAD, PREVIOUS, Pair, archive, arrays, clean_window, engine,
                        fitted, loaded_replay, locations, optical_blue, registered_frame, save, selected, smudges, study)


EVENT = np.dtype([(k,"=f8") for k in engine.TRANSFER_FLOATS] + [(k,"=i4") for k in engine.TRANSFER_INTS])


def crossed(pair, fit, donor_feed, receiver_feed, colors, *, document=None):
    if document is None:
        params = {k:selected() for k, active in (("donor",donor_feed),("receiver",receiver_feed)) if active}
        doc = study(pair,fit,2,dict(by_brush=params) if params else None)
    else:
        doc = document
    strip = [PAD,PAD,*pair.size]
    active = doc["actions"][3]
    pts = np.array(active["points"])
    path = np.r_[0,np.cumsum(np.linalg.norm(np.diff(pts[:,1:3],axis=0),axis=1))]/2
    width = pair.paths[1][2]
    exit_distance = -float(pair.distance[0])*width
    stops = np.interp(exit_distance + np.array([0.,1.,2.])*width,path,pts[:,0])
    totals = np.zeros((4,len(engine.TRANSFER_KINDS),2))
    def transfers(block):
        rows = np.frombuffer(block,dtype=EVENT)
        slots = len(engine.TRANSFER_KINDS)*np.searchsorted(stops, rows["ms"]) + rows["kind"]
        for c, field in enumerate(("volume","donor")):
            totals[:,:,c] += np.bincount(slots,weights=rows[field],minlength=totals.shape[0]*totals.shape[1]).reshape(totals.shape[:2])
    with engine.Engine(doc) as b:
        charge = {}
        for a in doc["actions"][:3]:
            b.apply(a)
            if document is not None and a["op"] == "load":
                charge[a["brush"]] = b.brush_inventory(a["brush"])["stores"]
        material = hashlib.sha256()
        for field in ("amount","tracer","bound","bound_tracer","mobile"):
            material.update(np.asarray(b.surface(field),dtype="<f4").tobytes())
        prior = smudges.sample(loaded_replay.plane(b,"amount",strip,2),pair.wake_xy)
        state = hashlib.sha256(np.asarray(b.hair_states("receiver"),dtype="<f4").tobytes()).hexdigest()
        b.apply(active,transfer_sink=transfers)
        final = registered_frame(b,pair,2)
        receipt = b.stats()
        tracer = smudges.sample(loaded_replay.plane(b,"tracer",strip,2),pair.wake_xy)
        amount = smudges.sample(loaded_replay.plane(b,"amount",strip,2),pair.wake_xy)
    with engine.Engine(doc) as b:
        for a in doc["actions"][1:]:
            b.apply(a)
        control = registered_frame(b,pair,2)
        assert np.sum(b.surface("tracer")) == 0
    def signal(rgb):
        return smudges.sample(optical_blue(rgb.astype(float),*colors),pair.wake_xy)
    held = np.cumsum(totals[:,0,1]-totals[:,1:,1].sum(axis=1))
    np.testing.assert_allclose(held[-1],receipt["tracer"]["on_brushes"]["receiver"],atol=.002,rtol=4e-6)
    detail = {}
    if document is not None:
        detail = dict(initial_stores=charge, interval_transfers=[dict(zip(engine.TRANSFER_KINDS, window[:,1].tolist()))
                      for window in totals])
    return dict(**detail, donor_bed_sha256=material.hexdigest(), charged_receiver_sha256=state,
                donor_on_receiver_at_exit_1w_2w_finish=held.tolist(), sample_times_ms=stops.tolist(),
                picked=float(totals[:,0,1].sum()), reprinted=float(totals[:,1:,1].sum()),
                reprinted_by_channel=dict(zip(engine.TRANSFER_KINDS[1:],totals[:,1:,1].sum(axis=0).tolist()))), dict(
                prior=prior,tracer=tracer,amount=amount,wake=signal(final),no_donor=signal(control))


def run(raw):
    if raw:
        smudges.ARCHIVE=raw
    records=[]
    fit=fitted()
    with archive() as z:
        for i in DESIGN["scale_examples"]:
            pair=Pair(z,i,fit["source_widths"])
            ref=arrays(COLOR/f"evidence/loaded-crossings/photographs/{i:02d}.npz")
            chips=json.loads((PREVIOUS/f"evidence/contact/2x/{i:02d}.json").read_text())
            colors = [np.array(chips[k],float) for k in ("paper","receiver","donor")]
            result,images={},{}
            for d in (False,True):
                for r in (False,True):
                    name=("new" if d else "old")+"-"+("new" if r else "old")
                    result[name],images[name]=crossed(pair,fit,d,r,colors)
            assert len({r["charged_receiver_sha256"] for r in result.values()})==1
            for d in ("old","new"):
                assert result[d+"-old"]["donor_bed_sha256"]==result[d+"-new"]["donor_bed_sha256"]
            for label,lo,hi in (("near",.125,1.),("far",1.,2.)):
                mask,_=clean_window(ref,images,lo,hi,.04)
                for key,img in images.items():
                    result[key][label]=dict(visible_blue=float(np.clip(img["wake"][mask],0,1).mean()),
                        donor_fraction=float(img["tracer"][mask].sum()/img["amount"][mask].sum()))
            records.append(dict(mark=i, modes=result))
    save(OUT/"donor-split.json",dict(kernel=engine.NATIVE_ID,settings=selected(),mode_order=["donor","receiver"],
         held_times="Last geometric crossing of the photographed stripe, then one and two brush widths past it, then release.",
         rows=records))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--archive",type=Path)
    run(p.parse_args().archive)
