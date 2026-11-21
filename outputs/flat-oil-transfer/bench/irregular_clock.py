"""Test the prepared clock on a second crossing recorded at irregular, nonaligned times."""
import argparse
import json
from pathlib import Path

import numpy as np

from gesture_sampling import DURATION,NATIVE_ID,differences,render,smooth


def earlier_edge(t):
    return np.column_stack((DURATION*1000*t,47+176*(t+.055*np.sin(2*np.pi*t)),
        74+18*np.sin(np.pi*t)**2-9*np.sin(2*np.pi*t),
        .79*smooth(t/.11)*smooth((1-t)/.30),84-62*smooth((t-.34)/.33),
        -.20*np.sin(2*np.pi*t)*np.sin(np.pi*t)))


def controls(rate):
    intervals=round(DURATION*rate)
    index=np.arange(1,intervals)
    # A deterministic sub-frame jitter and a dropped interior observation
    # every eleventh sample. The physical gesture and duration are identical.
    shifted=(index+.31*np.sin(1.79*index+.4))/intervals
    return earlier_edge(np.r_[0.,shifted[index%11!=0],1.])


def run(out,scale):
    out.mkdir(parents=True,exist_ok=True)
    fine=earlier_edge(np.linspace(0.,1.,round(DURATION*3840)+1))
    output={}
    for name,clock in (("ordinary",None),("prepared_120hz",120)):
        ref=render(fine,scale,clock)
        rows=[]
        for rate in (73,137,257,413):
            poses=controls(rate)
            trial=render(poses,scale,clock)
            row=differences(trial,ref)
            row.update(nominal_input_hz=rate,received_poses=len(poses))
            if clock:
                row["preparation"]=trial["preparation"]
            rows.append(row)
        output[name]=rows
    (out/f"irregular-{scale}x.json").write_text(json.dumps(dict(kernel=NATIVE_ID,native_scale=scale,
        duration_seconds=DURATION,comparison="same second trajectory sampled at 3840 Hz for each replay mode",
        results=output),indent=2,allow_nan=False)+"\n")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    parser.add_argument("--scale",type=int,choices=(1,2,4),required=True)
    a=parser.parse_args()
    run(a.output,a.scale)
