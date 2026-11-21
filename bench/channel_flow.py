"""Measure the effect of lateral hydraulic resistance in the live layered-flow solver."""
import ctypes
import hashlib
import json
from pathlib import Path

from moving_gap import no_failure
from live_squeeze import run as crossing
from pressure_layers import EVIDENCE, NATIVE_ID, kernel, save
from pressure_paths import channel_splits
from relief_displacement import fourth_pull

OUT=EVIDENCE/"channel-flow"
HERE=Path(__file__).resolve().parent


def test_kernel():
    header=(HERE/"channel_gap.hpp").read_text()
    changes=[('#include "contact_gap.hpp"','#include "contact_gap.hpp"\n'+header),
             ('ContactGap contact_gap;', 'ChannelGap contact_gap;'),
             ('demand+=std::max(0.,p-f.pressure[j]);','demand+=f.face(i,j)*std::max(0.,p-f.pressure[j]);'),
             ('double share=(p-f.pressure[j])/demand;', 'double share=f.face(i,j)*(p-f.pressure[j])/demand;')]
    source=(HERE/"layered_flow.cpp").read_text()+(HERE/"moving_ridge.cpp").read_text()+'''
extern "C" void trial_vary(int c,int e,int leak) {
    ChannelGap::vary_covered=c; ChannelGap::vary_exterior=e; ChannelGap::scale_release=leak;
}
extern "C" void trial_cutoff(double value) { ChannelGap::cutoff=value; }
'''
    return kernel(source,substitutions=changes)


def run():
    header=(HERE/"channel_gap.hpp").read_bytes()
    previous=json.loads((EVIDENCE/"layered-flow/results.json").read_text())
    results=[]
    controls=[]
    ridges=[]
    pinch=[]
    OUT.mkdir(exist_ok=True,parents=True)
    with test_kernel() as lib:
        lib.trial_cutoff.argtypes=[ctypes.c_double]
        lib.trial_cutoff.restype=None
        channels=channel_splits(lib)
        assert max(abs(r["right_share"]-r["no_slip_right_share"]) for r in channels)<.001
        for cutoff in (.2,.05):
            lib.trial_cutoff(cutoff)
            for scale,case in ((1,"deep"),(2,"deep"),(2,"wiped"),(2,"set"),(4,"deep")):
                r=crossing(scale,case,.25,margins=True,routing="layered-flow",print_gap=25)
                ref=next(x for x in previous["wet"] if x["case"]==case and x["scale"]==scale)
                assert r["source_sha256"]==ref["source_sha256"]
                no_failure(r["gross"])
                results.append(dict(cutoff=cutoff,scale=scale,**r))
            r,_=fourth_pull(lib,"quarter load","layered-flow",aligned=True,scale=4)
            split,_=fourth_pull(lib,"quarter load","layered-flow",aligned=True,scale=4,split=True)
            assert r==split
            no_failure(r["stroke"])
            results.append(dict(cutoff=cutoff,scale=4,case="depleted",**r))
            for depth in (0.,.02,.10,.40):
                out=(ctypes.c_double*4)()
                lib.trial_channel_split(12,depth,2.,out)
                assert abs(out[0]+out[1]-.0625)<5e-6 and max(map(abs,out[2:]))<1e-6
                pinch.append(dict(cutoff=cutoff,shallow=depth,deep=2.,shallow_share=out[0]/(out[0]+out[1])))
        lib.trial_cutoff(.2)
        lib.trial_vary.argtypes=[ctypes.c_int]*3
        lib.trial_vary.restype=None
        for covered,exterior,leak in ((1,0,0),(0,1,1),(1,1,0),(1,0,1)):
            lib.trial_vary(covered,exterior,leak)
            r=crossing(4,"deep",.25,margins=True,routing="layered-flow",print_gap=25)
            no_failure(r["gross"])
            assert r["source_sha256"]==next(x["source_sha256"] for x in results if x["scale"]==4 and x["case"]=="deep")
            controls.append(dict(vary_covered=covered,vary_exterior=exterior,scale_release=leak,**r))
        lib.trial_vary(1,1,1)
        lib.trial_moving_ridge.argtypes=[ctypes.c_int]*4+[ctypes.c_float]*2+[ctypes.POINTER(ctypes.c_double)]
        lib.trial_moving_ridge.restype=None
        for cutoff in (-1.,.2):
            lib.trial_cutoff(cutoff)
            for steps in (1,4,8,16,32):
                shifts=[]
                for mirror in (0,1):
                    out=(ctypes.c_double*7)()
                    lib.trial_moving_ridge(4,steps,4,mirror,.5,40.,out)
                    assert max(map(abs,out[3:]))<1e-5
                    shifts.append(out[0])
                    ridges.append(dict(cutoff=cutoff,steps_per_mm=5*steps,mirror=mirror,
                        centroid_shift_mm=out[0],across_ridge=out[1],beyond_ridge=out[2]))
                assert abs(shifts[0]-shifts[1])<.05  # one native cell in physical coordinates
    save(OUT/"results.json",dict(native_base=NATIVE_ID,header_sha256=hashlib.sha256(header).hexdigest(),
                                 channels=channels,rows=results,ablation=controls,pinch=pinch,overlap=ridges))


if __name__=="__main__":
    run()
