"""Act on one stroke instruction on measured cotton, then read contact, deposited width and color."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import tempfile
import zipfile
import numpy as np
from PIL import Image
from series import ROOT, GROUND, coupons, engine, save, settings
from verify_replay import cli


def pose(start):
    action=[]
    for t in np.linspace(0,1,41):
        angle=90*(1-np.clip((t-start)/.2,0,1))
        pressure=.4*min(1,t/.075,(1-t)/.1)
        action.append([round(800*t,4),round(10+199*t,6),37.5,round(pressure,6),round(angle,6)])
    return coupons.stroke(action)


def half_width(width, scale):
    # Consecutive physically defined window, so a single deep cotton groove
    # cannot trigger the reported narrowing location.
    broad=float(np.median(width[35*scale:62*scale]))
    for x in range(66*scale,200*scale):
        if np.max(width[x:x+4*scale]) < broad*.5:
            return dict(broad_mm=broad,narrowing_mm=(x+.5)*.2/scale)
    return dict(broad_mm=broad,narrowing_mm=None)


def test(scale,tmp):
    coupons.SETTINGS=settings("graph","faces")
    with np.load(GROUND/"evidence/cotton-grounds.npz") as f:
        ground=coupons.atlas(f["plain_relief_um"],3)
    charge=coupons.load(.7)
    blank=coupons.document(ground,"three adjoining cotton coupons",scale,[],width=225)
    seed=tmp/"shared.json";seed.write_text(json.dumps(blank))
    db=tmp/"shared.sqlite"
    parent=cli("serve",db,"--study",seed,messages=[dict(charge,id="charge")])
    parent_id=parent[-1]["revision_id"]
    background=np.asarray(Image.open(parent[0]["image"]),dtype=int)
    result=dict(kernel=engine.NATIVE_ID,scale=scale,shared_parent=parent_id,
        brush_after_load=parent[-1]["brushes"]["flat"]["load"],instruction="Turn onto the edge earlier.",
        physical_handle_advance_mm=.20*199*(.55-.35),artist_preference=None)
    raw={}
    profiles={}
    for name,start in (("original",.55),("earlier",.35)):
        gesture=pose(start)
        action=coupons.document(ground,"three adjoining cotton coupons",scale,[gesture],width=225)["actions"][0]
        fork=tmp/(name+".sqlite")
        cli("fork",db,1,fork)
        reply=cli("serve",fork,messages=[dict(action,id="edge",if_revision_id=parent_id),dict(op="measure")])
        assert all(row["ok"] for row in reply)
        bundle=Path(reply[-1]["measurement"]).read_bytes()
        restarted=cli("serve",fork,messages=[dict(op="measure")])
        assert Path(restarted[-1]["measurement"]).read_bytes()==bundle
        with zipfile.ZipFile(io.BytesIO(bundle)) as z:
            amount=np.load(io.BytesIO(z.read("amount.npy")),allow_pickle=False)
            rgb=np.asarray(Image.open(io.BytesIO(z.read("appearance.png"))),dtype=int)
        widths={f"above_{um:g}_um":(amount*40 >= um).sum(0)*.2/scale for um in (.5,1.,2.)}
        widths["visible_rgb"]=(abs(rgb-background).max(2)>12).sum(0)*.2/scale
        # Contact width belongs to the brush, sampled separately during identical replay.
        contact=[]
        with engine.Engine(blank) as brush:
            brush.apply(charge)
            def observe(ms):
                c=brush.contact("flat")
                if c[0]: contact.append((ms,(c[7]-c[5])*.2/scale))
            brush.apply(action,observer=observe,interval_ms=10)
            assert np.array_equal(coupons.plane(brush,"amount"),amount)
            audit=coupons.audit(brush)
        t,foot=np.asarray(contact).T
        broad=float(np.median(foot[(t>=100)&(t<=200)]))
        eligible=np.flatnonzero((t>210)&(foot<.5*broad))
        assert len(eligible)>0
        raw[name]=np.asarray(gesture["points"])
        result[name]=dict(visible_and_depth={k:half_width(w,scale) for k,w in widths.items()},
            contact_broad_mm=broad,contact_half_handle_mm=.2*(10+199*t[eligible[0]]/800),
            ledger=audit,measurement_sha256=hashlib.sha256(bundle).hexdigest(),restart_exact=True)
        profiles.update({name+"_"+k:v for k,v in widths.items()})
        profiles[name+"_contact_ms_mm"]=np.asarray(contact)
    assert np.array_equal(raw["earlier"][:,:4],raw["original"][:,:4])
    shifts={k:result["original"]["visible_and_depth"][k]["narrowing_mm"]-
            result["earlier"]["visible_and_depth"][k]["narrowing_mm"] for k in widths}
    assert all(v>0 for v in shifts.values())
    result["narrowing_advance_mm"]=shifts
    if scale==1:
        save(ROOT/"evidence/edge-gestures.json",dict(original=pose(.55),earlier=pose(.35)))
    np.savez_compressed(ROOT/f"evidence/edge-sections-{scale}x.npz",**profiles)
    return result


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scale",type=int,choices=(1,2,4),required=True)
    scale=parser.parse_args().scale
    with tempfile.TemporaryDirectory() as directory:
        save(ROOT/f"evidence/edge-feedback-{scale}x.json",test(scale,Path(directory)))
