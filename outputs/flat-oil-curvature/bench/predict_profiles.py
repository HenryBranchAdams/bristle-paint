"""Export registered above-ground paint depth at specified times after the brush leaves."""
import argparse
import json
from pathlib import Path
import os
import sys
import tempfile

import numpy as np

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"agent"))
from engine import Engine, NATIVE_ID


def export(study, output, sample_id, revision, times):
    if not isinstance(sample_id,str) or not sample_id.strip():
        raise ValueError("identify the specimen used for this registered comparison")
    times=np.asarray(times,dtype=float)
    if times.ndim!=1 or len(times)<2 or not np.isfinite(times).all() or times[0]<0 or (np.diff(times)<=0).any():
        raise ValueError("supply at least two increasing sample times in seconds after the selected stroke")
    actions=study.get("actions",[])
    revision=len(actions) if revision is None else revision
    if not 1<=revision<=len(actions) or actions[revision-1].get("op")!="stroke":
        raise ValueError("the release revision must identify a completed stroke")
    with Engine(study) as brush:
        ground=brush.config["canvas"].get("ground_map")
        if ground is None:
            raise ValueError("pack a registered ground with specified length and paint-depth units")
        for action in actions[:revision]:
            brush.apply(action)
        pitch=ground["mm_per_unit"]/brush.pixels_per_unit
        fields=np.empty((len(times),brush.height,brush.width),dtype="<f4")
        for i,target in enumerate(times):
            delta=float(target-(times[i-1] if i else 0.))
            if delta: brush.apply(dict(op="wait",seconds=delta))
            fields[i]=np.asarray(brush.surface("amount")).reshape(brush.height,brush.width)*ground["paint_unit_um"]
    output.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as directory:
        tmp=Path(directory)/"prediction.npz"
        np.savez_compressed(tmp,sample_id=sample_id,ground_id=ground["sample_id"],model_time_s=times,
            paint_height_um=fields,pitch_xy_mm=[pitch,pitch],release_revision=revision,
            time_origin="end_of_stroke",paint_unit_um=ground["paint_unit_um"],kernel=NATIVE_ID)
        os.replace(tmp,output)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("study",type=Path)
    p.add_argument("output",type=Path)
    p.add_argument("--sample-id",required=True)
    p.add_argument("--release-revision",type=int)
    p.add_argument("--times-s",type=float,nargs="+",required=True)
    a=p.parse_args()
    export(json.loads(a.study.read_text()),a.output,a.sample_id,a.release_revision,a.times_s)
