"""Check CLI, older journals, forks and ordered undercoats independently of appearance fitting."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

import numpy as np

from layer_controls import ROOT,PRIOR,engine,fields,stack_audit
import finite_film as film
from finite_cards import optics


def command(cli,*args,input=None):
    return subprocess.run([sys.executable,str(cli),*map(str,args)],input=input,capture_output=True,text=True,check=True)


def serve(cli,path,study,requests):
    args=["serve",path]
    if study is not None:
        args+=["--study",study]
    result=command(cli,*args,input="".join(json.dumps(r)+"\n" for r in requests))
    hello,*out=[json.loads(line) for line in result.stdout.splitlines()]
    assert hello["ok"] and len(out)==len(requests)
    return hello,out


def layered_document():
    doc=dict(format="bristle-paint/1",canvas=dict(width=200,height=120,paper="#ede9dd",support="paper"),
             brushes={f"b{i}":50 for i in range(4)},open_seconds=20,seed=728,actions=[])
    for i,(code,fraction,load) in enumerate([("#244cb7",1,1.),("#c64232",0,.18),
                                              ("#244cb7",1,.8),("#c64232",0,.9)]):
        if i:
            doc["actions"].append(dict(op="wait",seconds=600))
        brush=f"b{i}"
        doc["actions"]+=[dict(op="load",brush=brush,tracer=fraction,color=code,amount=load),
                         dict(op="stroke",brush=brush,points=[[0,24,59,0.,90],[100,44,59,.8,90],
                            [350,149,59,.8,90],[440,176,59,0.,90]])]
    return doc


def main():
    cli=ROOT/"agent/paint.py";before=PRIOR/"agent/paint.py"
    doc=layered_document()
    crop=[23,27,156,68]
    report={}
    with tempfile.TemporaryDirectory() as tmp:
        folder=Path(tmp)
        approved={}
        for mark in ("loaded-pull","dry-tail","wet-crossing"):
            target=folder/(mark+".png")
            command(cli,"render",PRIOR/"studies"/(mark+".json"),target)
            golden=PRIOR/"evidence/revised"/(mark+".png")
            assert target.read_bytes()==golden.read_bytes()
            approved[mark]=hashlib.sha256(golden.read_bytes()).hexdigest()
        report["artist_color_reference_replays_sha256"]=approved
        study=folder/"layers.json"; study.write_text(json.dumps(doc))
        query=dict(op="measure",layers=True,crop=crop)
        old=folder/"old.db"
        old_head,_=serve(before,old,study,[])
        new_head,res=serve(cli,old,None,[query,query,dict(op="measure",crop=crop),dict(op="measure",layers=1)])
        assert new_head["revision_id"]==old_head["revision_id"]
        assert all(r["ok"] and r["revision_id"]==old_head["revision_id"] for r in res[:3])
        assert res[0]["measurement"]==res[1]["measurement"]!=res[2]["measurement"] and not res[3]["ok"]
        direct=folder/"direct.zip"
        command(cli,"measure",study,direct,"--layers","--crop",*crop)
        names=("layer_amount.npy","layer_donor.npy","layer_offsets.npy","layer_kind.npy","appearance.png","amount.npy")
        with zipfile.ZipFile(direct) as a,zipfile.ZipFile(res[0]["measurement"]) as b,zipfile.ZipFile(res[2]["measurement"]) as plain:
            assert all(a.read(k)==b.read(k) for k in names)
            assert "layer_offsets.npy" not in plain.namelist()
            assert b.read("appearance.png")==plain.read("appearance.png")
            assert json.loads(b.read("metadata.json"))["revision_id"]==old_head["revision_id"]
            values=fields(a)
        stats=stack_audit(values)
        off,a,d,kind=(values[k] for k in ("layer_offsets","layer_amount","layer_donor","layer_kind"))
        undercoats=[]
        for cell in np.flatnonzero(np.diff(off)>=4):
            sl=slice(off[cell],off[cell+1])
            f=d[sl]/a[sl]
            if (kind[sl]==0).sum()>=2 and f[0]>.99 and (f[1:-1]<.1).any() and (f[2:]>.9).any():
                undercoats.append(int(cell))
        assert undercoats
        i=undercoats[len(undercoats)//2];sl=slice(off[i],off[i+1])
        report["four_colocated_coats"]=dict(cells_with_tagged_bed_thin_intercoat_and_tagged_overcoat=len(undercoats),
            sample_xy=[int(i%crop[2]+crop[0]),int(i//crop[2]+crop[1])],layer_depth=a[sl].tolist(),
            tagged_fraction=(d[sl]/a[sl]).tolist(),kinds=kind[sl].tolist(),**stats)
        branch=folder/"branch.db"
        command(cli,"fork",old,len(doc["actions"]),branch)
        event=dict(op="wait",seconds=.5,id="next",if_revision_id=new_head["revision_id"])
        _,replies=serve(cli,branch,None,[query,event,event,query])
        assert all(r["ok"] for r in replies) and replies[2]["repeated"]
        with zipfile.ZipFile(replies[0]["measurement"]) as z:
            assert json.loads(z.read("metadata.json"))["revision_id"]==old_head["revision_id"]
        body=json.dumps(dict(op="wait",seconds=.5),separators=(",",":"),sort_keys=True)
        expected=hashlib.sha256((old_head["revision_id"]+"\n"+body).encode()).hexdigest()
        assert replies[1]["revision_id"]==expected==replies[2]["revision_id"]==replies[3]["revision_id"]
        again,_=serve(cli,branch,None,[])
        original,_=serve(before,old,None,[])
        assert again["revision_id"]==expected and original["revision_id"]==old_head["revision_id"]
        report["old_journal_fork_retry_reset"]=True
        empty=folder/"empty.zip"
        command(cli,"measure",study,empty,"--at",0,"--layers","--crop",*crop)
        w,h,offset,amount,tag=film.read_stack(empty)
        assert len(offset)==w*h+1 and not any(offset) and not amount and not tag
        with engine.Engine(doc) as e:
            e.record_layers(crop)
            for event in doc["actions"]: e.apply(event)
            for operation in (lambda:e.record_layers(crop),lambda:e.layers([0,0,1,1])):
                try: operation()
                except (ValueError,RuntimeError): pass
                else: raise AssertionError("late or out-of-crop observation was accepted")
        report["empty_subcrop_and_late_observer_controls"]=True
        desc=dict(format="bristle-finite-paint/1",backings={"white":[.8,.9,.4]},
            spectrum_to_linear_srgb=np.eye(3).tolist(),paints={"a":{"absorption":[0,.7,1.1],"scattering":[1.7,0,.3]},
                                                               "b":{"absorption":[.2,.4,.1],"scattering":[.05,.6,1.2]}})
        model=film.Material(desc,"a","b")
        for f in (0,.3,1):
            for depth in (0,1e-5,.5,8,1000):
                k,s=(np.array(desc["paints"]["a"][k])*f+np.array(desc["paints"]["b"][k])*(1-f)
                     for k in ("absorption","scattering"))
                target=optics.over(*optics.layer(k,s,depth),model.ground)
                np.testing.assert_allclose(model.coat(model.ground,f,depth),target,atol=4e-14)
                halves=model.coat(model.coat(model.ground,f,depth/2),f,depth/2)
                np.testing.assert_allclose(halves,target,atol=4e-14)
        ab=model.coat(model.coat(model.ground,0,1),1,1)
        ba=model.coat(model.coat(model.ground,1,1),0,1)
        assert np.max(abs(np.array(ab)-ba))>.05
        report["finite_layer_controls"]=dict(analytical=optics.controls(),crosschecked_depths=[0,1e-5,.5,8,1000])
    (ROOT/"evidence/public-controls.json").write_text(json.dumps(report,indent=2)+"\n")
    print("Four-coat history confirmed across",len(undercoats),"cells; public replay controls passed.")


if __name__=="__main__":
    main()
