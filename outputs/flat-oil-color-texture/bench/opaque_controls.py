"""Rerun the six cotton gestures and check both material exports at the same revision."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import zipfile

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"agent"))
from measurement import write_measurement
import roadmap


def physical(obj):
    if isinstance(obj,dict):
        return {k:physical(v) for k,v in obj.items() if k!="cpu_s"}
    if isinstance(obj,list):
        return [physical(v) for v in obj]
    return obj


def main(scale):
    root = roadmap.ROOT
    baseline = root/"evidence/roadmap"/f"{scale}x"
    output = root.parent/"paint-physics/evidence/weighed-oil-mixtures"
    records = []
    roadmap.configure_document()
    with tempfile.TemporaryDirectory() as directory:
        folder = Path(directory)
        class InspectAtEnd(roadmap.engine.Engine):
            def __exit__(self, kind, error, trace):
                if kind is None:
                    h,w = self.height,self.width
                    # Include the complete width on the adjoining landing coupons and dry pull.
                    rect = [0,h//2-min(4*scale,h//2),w,min(8*scale,h)]
                    before = self.stats()
                    for name,pair in [("plain",None),("proof",("CB","CR"))]:
                        write_measurement(folder/(name+".zip"),self,0,"material-control",rect,opaque_pair=pair)
                    with zipfile.ZipFile(folder/"plain.zip") as plain, zipfile.ZipFile(folder/"proof.zip") as proof:
                        common = set(plain.namelist())-{"metadata.json"}
                        for field in common:
                            assert plain.read(field)==proof.read(field),field
                        meta = json.loads(proof.read("metadata.json"))
                        assert meta["opaque_pair"]["codes"]==["CB","CR"]
                        def digest(field):
                            return hashlib.sha256(proof.read(field)).hexdigest()
                        records.append(dict(group=group,crop=rect,fields_matched=len(common),
                                            amount=digest("amount.npy"),appearance=digest("appearance.png"),
                                            opaque=digest("opaque_mixture.png")))
                    assert self.stats()==before
                return super().__exit__(kind,error,trace)

        roadmap.coupons.Engine = roadmap.engine.Engine = InspectAtEnd
        for group in roadmap.GROUPS:
            print(f"{group} at {scale}x",flush=True)
            if group=="landings":
                roadmap.landings(folder,scale)
            else:
                roadmap.run(folder,group,scale,"graph","faces")
            name = f"{group}-{scale}x.json"
            old = json.loads((baseline/name).read_text())
            new = json.loads((folder/name).read_text())
            assert physical(old)==physical(new),name
        with np.load(baseline/f"rest-{scale}x.npz") as a,np.load(folder/f"rest-{scale}x.npz") as b:
            assert set(a.files)==set(b.files) and all(np.array_equal(a[k],b[k]) for k in a)
    output.mkdir(parents=True,exist_ok=True)
    roadmap.save(output/f"replay-controls-{scale}x.json",dict(scale=scale,kernel=roadmap.engine.NATIVE_ID,
                 physical_records_match_previous_release_run=True,rest_fields_match=True,reads=records))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scale",type=int,choices=[1,2,4])
    main(parser.parse_args().scale)
