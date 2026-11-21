"""Measure visible ground at the end of each registered oil stroke and trace the example lift."""
import copy
import hashlib
import json
from pathlib import Path
import sys
import tempfile

import numpy as np

from crossings import ROOT, OUT, OLD, PROTOCOL, archive, engine, fitted, make_original
from loaded_reference import ACROSS, PAD, Pair, locations, rgb_samples, save, smudges
import paint


def rendered(doc,rect,scale):
    with engine.Engine(doc) as brush:
        for a in doc["actions"]:
            brush.apply(a)
        return smudges.raster(brush,rect,scale)


def tails():
    rows=[]
    fit=fitted()
    with archive() as z:
        for i in PROTOCOL["ids"]:
            p=Pair(z,i,fit["source_widths"])
            doc=make_original(p.size,p.paths,fit,2)
            before=rendered(doc,[PAD,PAD,*p.size],2)
            after=rendered(dict(doc,wet_exchange="film_split"),[PAD,PAD,*p.size],2)
            t,xy=locations(p.paths[1],ACROSS)
            progress=t*p.paths[1][2]/p.paths[1][1][-1]
            with np.load(OLD/f"photographs/{i:02d}.npz") as scans:
                valid=(scans["foundation"]<.01)&(scans["before"]<.04)
            # The same three color endpoints define a visible-film threshold for each medium.
            scan_receipt=json.loads((OLD/f"photographs/{i:02d}.json").read_text())
            axis={}
            for mode,rgb,receipt in (("scan",p.photo,scan_receipt),
                ("before",before,json.loads((OLD/f"after/2x/{i:02d}.json").read_text())),
                ("after",after,json.loads((OUT/f"contact/2x/{i:02d}.json").read_text()))):
                paper=np.array(receipt["paper"],float)
                strength=min(np.max(abs(np.array(receipt[k])-paper)) for k in ("receiver","donor"))
                samples=rgb_samples(rgb.astype(float),xy)
                axis[mode]=np.max(abs(samples-paper),axis=2)/strength
                valid &= np.isfinite(axis[mode])
            for low,high in ((.70,.85),(.85,.91),(.91,1.0)):
                mask=valid & ((progress>=low)&(progress<high))[:,None] & (abs(ACROSS)<.3)[None,:]
                if not mask.any():
                    continue
                for cut in (.06,.12,.24):
                    rows.append(dict(mark=i,from_fraction=low,to_fraction=high,threshold=cut,count=int(mask.sum()),
                                     ground_fraction={k:float((a[mask]<cut).mean()) for k,a in axis.items()}))
    averages=[]
    for lo,hi in ((.70,.85),(.85,.91),(.91,1.0)):
        for cut in (.06,.12,.24):
            pool=[r for r in rows if r["from_fraction"]==lo and r["threshold"]==cut]
            averages.append(dict(from_fraction=lo,to_fraction=hi,threshold=cut,marks=len(pool),
                   ground_fraction={k:float(np.mean([r["ground_fraction"][k] for r in pool])) for k in ("scan","before","after")}))
    return dict(evidence="Optical ground exposure in the central 60% of nominal receiver width at a fixed scanner grid. The real lift timing is unknown.",
                equal_mark_means=averages,individual=rows)


def transfers(doc):
    dtype=np.dtype([(k,"=f8") for k in engine.TRANSFER_FLOATS]+[(k,"=i4") for k in engine.TRANSFER_INTS])
    stage=np.zeros((2,len(engine.TRANSFER_KINDS),2))
    stroke=doc["actions"][-1]
    duration=stroke["points"][-1][0]
    def collect(block):
        events=np.frombuffer(block,dtype=dtype)
        for j,data in enumerate((events,events[events["ms"]>=.91*duration])):
            for n,key in enumerate(("volume","donor")):
                stage[j,:,n]+=np.bincount(data["kind"],weights=data[key],minlength=len(engine.TRANSFER_KINDS))
    with engine.Engine(doc) as e:
        for a in doc["actions"][:-1]:
            e.apply(a)
        e.apply(stroke,transfer_sink=collect)
        ledger=e.stats()
        image_hash=hashlib.sha256(engine.png(e.pixels())).hexdigest()
    np.testing.assert_allclose([stage[0,0,1],stage[0,1:,1].sum()],
        [ledger["tracer"]["last_picked_up"],ledger["tracer"]["last_deposited"]],rtol=3e-6)
    return dict(image_sha256=image_hash,donor_remaining_on_receiver=ledger["tracer"]["on_brushes"]["receiver"],
                channels={phase:{k:dict(volume=stage[j,m,0],donor=stage[j,m,1]) for m,k in enumerate(engine.TRANSFER_KINDS)}
                          for j,phase in enumerate(("whole_stroke","last_nine_percent"))})


def public_controls(doc):
    colors=ROOT.parent/"flat-oil-color-texture"
    results={}
    with tempfile.TemporaryDirectory() as tmp:
        temp=Path(tmp)
        for mark in ("loaded-pull","dry-tail","wet-crossing"):
            d=json.loads((colors/f"studies/{mark}.json").read_text())
            path=temp/"swatch.png"
            before=paint.render(d,path)
            assert path.read_bytes()==(colors/f"evidence/revised/{mark}.png").read_bytes()
            after=paint.render(dict(d,wet_exchange="film_split"),path)
            results[mark]=dict(approved_color_replay=before["image_sha256"],using_contact_film=after["image_sha256"])
        source=temp/"stroke.sqlite"
        paint.new_session(source,doc)
        ses=paint.Session(source)
        try:
            seen=ses.handle(dict(op="observe"))
            measured=ses.handle(dict(op="measure",layers=True))
            assert seen["revision_id"]==measured["revision_id"]
        finally:
            ses.close()
        portable=temp/"finished.png"
        bulk=paint.render(doc,portable)
        assert portable.read_bytes()==Path(seen["image"]).read_bytes()
        nt=copy.deepcopy(doc)
        for a in nt["actions"]:
            if a["op"]=="load":
                a["tracer"]=0
        assert paint.render(nt,temp/"untagged.png")["image_sha256"]==bulk["image_sha256"]
        return dict(swatches=results,artist_stroke_hash=bulk["image_sha256"],artist_revision_id=seen["revision_id"],
                    public_journal_and_bulk_exact=True,rgb_independent_of_donor_tag=True)


if __name__=="__main__":
    full=json.loads((OUT/"wet-crossing-14.json").read_text())
    baseline=copy.deepcopy(full)
    del baseline["wet_exchange"]
    public=public_controls(full)
    trace=dict(before=transfers(baseline),after=transfers(full))
    assert trace["after"]["image_sha256"]==public["artist_stroke_hash"]
    save(OUT/"example-transfers.json",trace)
    save(OUT/"public-checks.json",public)
    save(OUT/"stroke-ends.json",tails())
