"""Check event attribution, passive observations, journal history, and the binary export."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import zipfile

import numpy as np

from swipes import ROOT, NATIVE_ID, SETTINGS, TRANSFER_KINDS, save_json
sys.path.insert(0, str(ROOT.parent / "paint-physics/bench"))
import verify


def unpack(path):
    with zipfile.ZipFile(path) as z:
        assert z.testzip() is None
        meta = json.loads(z.read("metadata.json"))
        dtype = np.dtype([tuple(v) for v in meta["transfer_dtype"]])
        ev = np.frombuffer(z.read("transfers.bin"), dtype=dtype)
        frames = np.load(io.BytesIO(z.read("hairs.npy")), allow_pickle=False)
        times = np.load(io.BytesIO(z.read("times.npy")), allow_pickle=False)
        assert meta["record_bytes"]==dtype.itemsize and meta["events"]==len(ev)
        assert frames.shape==(len(times),meta["bristles"],len(meta["hair_fields"]))
        assert np.all(ev["volume"]>0) and np.all(ev["donor"]<=ev["volume"]+2e-7) and np.all(ev["donor"]>=0)
        assert np.all(ev["first_hair"]>=0) and np.all(ev["second_hair"]<meta["bristles"])
        assert np.all((ev["second_hair"]-ev["first_hair"]==0)|(ev["second_hair"]-ev["first_hair"]==1))
        assert np.all(np.diff(times)>0) and np.all(np.diff(ev["ms"])>=0)
        return meta, ev, frames, times, z.read("appearance.png")


def main(out, tmp):
    agent = ROOT/"agent"
    baseline = ROOT.parent/"flat-oil-engine/agent"
    cli = lambda *a, **kw: verify.cli(agent,*a,**kw)
    path = tmp/"mixed.json"
    source = ROOT.parent/"bristle-paint-v4/studies/wet-crossing-canvas.json"
    doc = json.loads(source.read_text())
    doc["leveling"] = SETTINGS
    for action, tag in zip([a for a in doc["actions"] if a["op"]=="load"],(.85,.7,.20)):
        action["tracer"] = tag
    doc["actions"].append(dict(op="wait", seconds=.25))
    path.write_text(json.dumps(doc))
    stats = cli("render",path,tmp/"now.png","--at",6)[0]
    old = verify.cli(baseline,"render",path,tmp/"old.png","--at",6)[0]
    old_rgb_exact = (tmp/"now.png").read_bytes()==(tmp/"old.png").read_bytes()
    full = tmp/"full.zip"
    cli("trace",path,full,"--sample-ms",17)
    meta, ev, hairs, times, picture = unpack(full)
    assert meta["revision"]==6 and meta["kernel"]==NATIVE_ID and picture==(tmp/"now.png").read_bytes()
    assert meta["final_ledger"] == {k:v for k,v in stats.items() if k in meta["final_ledger"]}
    assert np.all(hairs[:,:,7::2]<=hairs[:,:,6::2]+1e-5)
    totals = np.array([[ev[k][ev["kind"]==i].sum() for k in ("volume","donor")] for i in range(6)])
    for key, values in (("last_stroke",totals[:,0]),("tracer",totals[:,1])):
        fields = ("picked_up","deposited") if key=="last_stroke" else ("last_picked_up","last_deposited")
        assert np.allclose([stats[key][f] for f in fields], [values[0], values[1:].sum()], rtol=3e-6, atol=2e-3)
    assert np.isclose(totals[4,0],stats["last_stroke"]["interhair_film_deposited"],rtol=1e-5,atol=1e-4)
    assert np.isclose(totals[5,0],stats["last_stroke"]["release_bead_deposited"],rtol=1e-5,atol=1e-4)
    assert np.isclose(totals[2,0],stats["last_stroke"]["pickup_film_deposited"],rtol=1e-5,atol=1e-4)
    assert np.isclose(totals[3:5,0].sum(),stats["last_stroke"]["lift_film_deposited"],rtol=1e-5,atol=1e-4)
    assert np.all(totals[:,0]>0), totals
    box = (382,68,42,57)
    cropped = out/"rolling-lift-trace.zip"
    cli("trace",path,cropped,"--crop",*box,"--at",6,"--sample-ms",17)
    small, subset, frames, moments, _ = unpack(cropped)
    x,y,w,h = box
    selected = (ev["x"]>=x)&(ev["x"]<x+w)&(ev["y"]>=y)&(ev["y"]<y+h)
    assert np.array_equal(subset,ev[selected]) and np.array_equal(frames,hairs) and np.array_equal(moments,times)
    raw = cropped.read_bytes()
    cli("trace",path,cropped,"--at",5,success=False)
    cli("trace",path,cropped,"--crop",500,0,999,50,success=False)
    assert raw==cropped.read_bytes()
    db = tmp/"session.sqlite"
    request=dict(op="trace",at=6,crop=list(box),sample_ms=17)
    msgs=cli("serve",db,"--study",path,messages=[request,dict(op="observe")])
    assert msgs[0]["revision"]==msgs[-1]["revision"]==7 and msgs[1]["revision"]==6
    assert Path(msgs[1]["trace"]).read_bytes()==raw
    branch=tmp/"fork.sqlite"
    cli("fork",db,6,branch)
    for journal in (db,branch):
        result=cli("serve",journal,messages=[request])
        assert Path(result[-1]["trace"]).read_bytes()==raw
    blank=dict(doc,actions=[dict(op="stroke",brush="flat",points=[[0,1,1,0,0],[50,11,1,0,0]])])
    path.write_text(json.dumps(blank))
    zero=tmp/"zero.zip"
    cli("trace",path,zero)
    _, none, states, _, _ = unpack(zero)
    assert len(none)==0 and np.all(states[:,:,4]==0)
    save_json(out/"trace-checks.json",dict(kernel=NATIVE_ID, events=len(ev), crop_events=len(subset),
        revision=meta["revision"], trace_equals_ordinary_render_and_ledger=True, earlier_ridge_render_exact=old_rgb_exact,
        prior_deposited=old["last_stroke"]["deposited"], current_deposited=stats["last_stroke"]["deposited"],
        crop_full_fork_restart_exact=True, empty_air_pass_exact=True, invalid_writes_preserved=True,
        totals_by_kind={kind:dict(volume=v[0], donor=v[1]) for kind,v in zip(TRANSFER_KINDS,totals)},
        saved_crop_sha256=hashlib.sha256(raw).hexdigest(), material_fractions_on_loads=[.85,.7,.2]))
    doc_path=out/"rolling-lift-study.json"
    doc_path.write_text(json.dumps(doc,indent=2)+"\n")


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    args=parser.parse_args()
    args.output.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        main(args.output,Path(tmp))
