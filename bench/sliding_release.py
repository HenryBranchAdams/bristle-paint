"""Test how long a pressure release keeps printing after horizontal travel resumes."""
import argparse
import ctypes as ct
from contextlib import contextmanager
import json
from pathlib import Path

import numpy as np
from PIL import Image

from flick_body import RECT, color_text, contrast, filmed, geometry, run as flick_run, score
from flick_tracks import read_tracks
from linen_gesture import canvas, physical, run as straight_run
from relief_displacement import kernel
from support_handoff import Engine, NATIVE_ID, save
from wet_tile import OUT, baseline


def recovery_kernel(extra_source="", substitutions=()):
    cpp='extern "C" void recovery_settings(float widths,int n){recovery_widths=widths;recovery_refine=n;}'
    expr="std::exp(-dt / 1.10f)"
    trial="std::exp(-dt / 1.10f - (recovery_widths>0 ? slide/(width*recovery_widths) : 0.f))"
    swaps=[("struct ContactHistory {","static float recovery_widths=0;\nstatic int recovery_refine=1;\nstruct ContactHistory {"),
           (expr,trial),("ceil(sweep / .72)","ceil(sweep / (.72/recovery_refine))"),
           ("ceil(travel / .78f)","ceil(travel / (.78f/recovery_refine))")]
    return kernel(cpp+extra_source, [*swaps, *substitutions])


@contextmanager
def release_law():
    with recovery_kernel() as lib:
        set_law=lib.recovery_settings
        set_law.argtypes=[ct.c_float,ct.c_int]
        set_law.restype=None
        yield set_law


def main(fig,video):
    _,factor,dense=physical(fig)
    starter=baseline()
    straight=canvas(starter)
    _,_,_,_,_,paper,paint,observed=filmed(video)
    peak=score(observed)["peak95"]
    flick=geometry(starter,"prepared",True)
    flick["brushes"]["flat"]=50
    flick["canvas"]["paper"]=color_text(paper)
    with Engine(flick) as b:
        blank=np.array(Image.frombytes("RGB",RECT[2:],b.pixels(RECT)[2]))
    rows=[]
    short=[]
    with release_law() as set_law:
        for width,n in ((0,1),(.5,1),(1,1),(2,1),(0,2),(1,2)):
            set_law(width,n)
            for name in ("steady","pressure","pressure and lean"):
                # The solver is also used on the two subsequent clean prints.
                row,_=straight_run(straight,name,dense,factor)
                rows.append(dict(distance_widths=width,refinement=n,**row))
            for charge in (.2,.86):
                set_law(0,1)
                def select(mode, fine):
                    set_law(width if mode else 0,n if mode else 1)
                row,end=flick_run(flick,charge,paper,paint,observed,peak,mode=1,switch=select)
                sig=contrast(blank,end,paint-paper)
                short.append(dict(distance_widths=width,refinement=n,charge=charge,
                     peak=peak,tracks=read_tracks(sig[8:146,45:181],peak),
                     errors=row["visible_width_errors"],prints=row["prints"],
                     overlap=row["overlapping_neighbor_pair_ms"]/row["active_neighbor_pair_ms"],
                     balance=row["mass_error"],tag_error=row["tag_error"]))
    # The experiment must reproduce the shipping kernel when the extra
    # distance factor is zero. The fine-step cases use a different quadrature.
    stock=json.loads((OUT/"gesture.json").read_text())["rows"]
    for row in rows:
        if row["refinement"]==1 and row["distance_widths"]==0:
            base=next(r for r in stock if r["edit"]==row["edit"])
            assert row["rgb_sha256"]==base["rgb_sha256"] and row["prints"]==base["prints"]
    save(OUT/"release-distance.json",dict(kernel=NATIVE_ID,straight=rows,flick=short,
         filmed_tracks=read_tracks(observed[8:146,45:181],peak)))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("figure",type=Path)
    parser.add_argument("video",type=Path)
    args=parser.parse_args()
    main(args.figure,args.video)
