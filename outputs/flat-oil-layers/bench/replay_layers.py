"""Rebuild the registered crossing and the two saved lift gestures with layer observation."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import zipfile

import numpy as np

ROOT=Path(__file__).resolve().parents[1]
PRIOR=ROOT.parent/"flat-oil-color-texture"
sys.path.insert(0,str(PRIOR/"bench"))
from loaded_reference import OUT, PAD, Pair, archive, fitted, smudges
from layer_controls import fields, stack_audit


def digest(data):
    return hashlib.sha256(data).hexdigest()


def main():
    working=ROOT.parents[1]/"work/paint-physics/layer-studies"
    working.mkdir(exist_ok=True)
    evidence=ROOT/"evidence"
    results={}
    with archive() as z:
        pair=Pair(z,14,fitted()["source_widths"])
    with zipfile.ZipFile(ROOT.parent/"paint-physics/evidence/weighed-oil-mixtures/14-2x.material.zip") as z:
        ref={key:digest(z.read(key)) for key in ("amount.npy","tracer.npy","bound.npy","appearance.png")}
    lifted=ROOT.parent/"flat-oil-microrelief/evidence/artist-lift-01"
    pose=json.loads((lifted/"trial.json").read_text())
    studies=[]
    for scale in (1,2,4):
        doc=smudges.scale_doc(json.loads((OUT/"studies/14.json").read_text()),scale,True)
        data=(json.dumps(doc,separators=(",",":"),sort_keys=True)+"\n").encode()
        assert digest(data)==json.loads((OUT/f"after/{scale}x/14.json").read_text())["study_sha256"]
        path=working/f"14-{scale}x.study.json"
        path.write_bytes(data)
        w,h=pair.size
        studies.append((f"14-{scale}x",path,[scale*PAD,scale*PAD,scale*w,scale*h]))
    for branch in ("original","softer"):
        studies.append((branch+"-lift",lifted/f"{branch}-lift.json",pose["media"]["crop_xywh"]))
    for name,study,crop in studies:
        dest=(evidence if name=="14-2x" else working)/f"{name}.layers.zip"
        cmd=[sys.executable,str(ROOT/"agent/paint.py"),"measure",str(study),str(dest),"--layers","--crop",*map(str,crop)]
        receipt=json.loads(subprocess.run(cmd,check=True,capture_output=True,text=True).stdout)
        with zipfile.ZipFile(dest) as z:
            meta=json.loads(z.read("metadata.json"))
            assert meta["revision_id"]==receipt["revision_id"]
            if name=="14-2x":
                assert all(digest(z.read(k))==v for k,v in ref.items())
            values=fields(z)
            stats=stack_audit(values)
            offsets=values["layer_offsets"].astype("i8"); amounts=values["layer_amount"]; donors=values["layer_donor"]
            multi=offsets[1:]-offsets[:-1]>1
            fraction=np.divide(donors,amounts)
            ids=np.flatnonzero(multi)
            spread=np.array([np.ptp(fraction[offsets[i]:offsets[i+1]]) for i in ids])
            stats["cells_distinct_composition_over_5pct"]=int(np.sum(spread>.05))
            stats["max_fraction_difference_in_one_cell"]=float(spread.max(initial=0))
            stats["ink_fraction_range"]=[float(fraction.min()),float(fraction.max())]
            stats["study_sha256"]=digest(study.read_bytes())
            stats["measure_zip_sha256"]=digest(dest.read_bytes())
            stats["crop"]=crop
            stats["revision_id"]=receipt["revision_id"]
        results[name]=stats
        print(name,stats["occupied_cells"],stats["cells_distinct_composition_over_5pct"],flush=True)
    (evidence/"registered-replays.json").write_text(json.dumps(results,indent=2)+"\n")


if __name__=="__main__":
    main()
