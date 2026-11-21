"""Replay A–F and read each native layer stack against the accepted canvas and brush ledgers."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import zipfile

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
PRIOR = ROOT.parent/"flat-oil-color-texture"
sys.path.insert(0,str(ROOT/"agent"))
import engine
from measurement import write_measurement
sys.path.insert(0,str(PRIOR/"bench"))
import roadmap


def stack_audit(planes):
    offsets,amount,donor,kind = (planes[n] for n in ("layer_offsets","layer_amount","layer_donor","layer_kind"))
    counts = np.diff(offsets.astype(np.int64))
    total = planes["amount"]
    assert len(counts)==total.size and np.all(counts>=0) and offsets[0]==0 and offsets[-1]==len(amount)
    assert len(amount)==len(donor)==len(kind) and np.isfinite(amount).all() and np.isfinite(donor).all()
    assert np.all(amount>0) and np.all(donor>=0) and np.all(donor<=amount*(1+2e-7)) and np.all(kind<=2)
    pixels=np.repeat(np.arange(len(counts)),counts)
    assert np.all((np.diff(pixels)!=0)|(np.diff(kind.astype(int))>=0))
    np.testing.assert_array_equal(counts>0,planes["occupied"].ravel())
    errors={}
    for field,values,bound in (("amount",amount,False),("tracer",donor,False),
                               ("bound",amount,True),("bound_tracer",donor,True)):
        reconstructed = np.bincount(pixels,weights=np.where(kind==0,values,0) if bound else values,
                                    minlength=len(counts))
        expected = planes[field].ravel()
        np.testing.assert_allclose(reconstructed,expected,rtol=1e-5,atol=5e-7)
        errors[field]=float(np.max(abs(reconstructed-expected),initial=0))
    return dict(entries=len(amount),occupied_cells=int((counts>0).sum()),max_entries_in_a_cell=int(counts.max(initial=0)),
                cells_with_multiple_layers=int((counts>1).sum()),maximum_absolute_depth_errors=errors)


def fields(archive):
    names=("amount","tracer","bound","bound_tracer","occupied","layer_offsets","layer_amount","layer_donor","layer_kind")
    return {n:np.load(io.BytesIO(archive.read(n+".npy")),allow_pickle=False) for n in names}


def physical(obj):
    if isinstance(obj,dict):
        return {k:physical(v) for k,v in obj.items() if k not in ("cpu_s","kernel")}
    if isinstance(obj,list):
        return [physical(v) for v in obj]
    return obj


def main(scale):
    assert engine.ROOT==ROOT/"agent" and roadmap.coupons.Engine is engine.Engine
    previous=json.loads((ROOT.parent/f"paint-physics/evidence/weighed-oil-mixtures/replay-controls-{scale}x.json").read_text())
    original=PRIOR/f"evidence/roadmap/{scale}x"
    cases=[]
    roadmap.configure_document()
    with tempfile.TemporaryDirectory() as tmp:
        folder=Path(tmp)
        class InspectedEngine(engine.Engine):
            def __init__(self,doc):
                super().__init__(doc)
                self.strip=[0,self.height//2-min(4*scale,self.height//2),self.width,min(8*scale,self.height)]
                self.record_layers(self.strip)

            def __exit__(self,exc,error,trace):
                try:
                    if exc is None:
                        archive=folder/"stack.zip"
                        prior=previous["reads"][len(cases)]
                        assert prior["crop"]==self.strip and prior["group"]==group
                        before=self.stats()
                        write_measurement(archive,self,0,"stack-control",self.strip,layers=True)
                        with zipfile.ZipFile(archive) as z:
                            for label,member in (("amount","amount.npy"),("appearance","appearance.png")):
                                assert hashlib.sha256(z.read(member)).hexdigest()==prior[label]
                            cases.append(dict(group=group,**stack_audit(fields(z))))
                        assert self.stats()==before
                finally:
                    super().__exit__(exc,error,trace)

        roadmap.coupons.Engine=roadmap.engine.Engine=InspectedEngine
        for group in roadmap.GROUPS:
            print(f"{scale}x {group}",flush=True)
            if group=="landings":
                roadmap.landings(folder,scale)
            else:
                roadmap.run(folder,group,scale,"graph","faces")
            name=f"{group}-{scale}x.json"
            assert physical(json.loads((folder/name).read_text()))==physical(json.loads((original/name).read_text()))
        with np.load(folder/f"rest-{scale}x.npz") as a,np.load(original/f"rest-{scale}x.npz") as b:
            assert set(a.files)==set(b.files) and all(np.array_equal(a[n],b[n]) for n in a)
    assert len(cases)==len(previous["reads"])==17
    roadmap.save(ROOT/f"evidence/controls-{scale}x.json",
                 dict(scale=scale,kernel=engine.NATIVE_ID,reference=previous["kernel"],
                      stroke_records_and_rest_fields_exact=True,each_measured_rgb_and_depth_strip_exact=True,cases=cases))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scale",type=int,choices=(1,2,4))
    main(parser.parse_args().scale)
