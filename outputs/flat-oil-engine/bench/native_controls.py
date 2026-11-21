"""Compare the actual native wait path with an independent solver, a Fourier mode and material ledgers."""
import argparse
import ctypes as ct
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent / "paint-physics/bench"))
from leveling_2d import evolve, face_fluxes


def build(scratch):
    library = scratch / ("fixture.dylib" if sys.platform == "darwin" else "fixture.so")
    linker = "-dynamiclib" if sys.platform == "darwin" else "-shared"
    subprocess.run([os.environ.get("CXX", "c++"), "-std=c++17", "-O3", "-fPIC", "-fno-fast-math",
                    "-ffp-contract=off", linker, str(ROOT/"bench/ridge_fixture.cpp"), "-o", str(library)], check=True)
    lib = ct.CDLL(str(library))
    pointer = np.ctypeslib.ndpointer(np.float64, flags="C_CONTIGUOUS")
    lib.ridge_fixture.argtypes = [ct.c_int, ct.c_int, ct.c_double, ct.c_double, ct.c_double, ct.c_double,
                                  pointer, pointer, ct.c_int, pointer]
    lib.ridge_fixture.restype = ct.c_int
    def run(film, waits, dx=1., rate=1., threshold=0., lifetime=86400.):
        fields = np.ascontiguousarray(film, dtype=np.float64)
        waits = np.ascontiguousarray(waits, dtype=np.float64)
        out = np.empty_like(fields)
        assert lib.ridge_fixture(fields.shape[2], fields.shape[1], dx, rate, threshold, lifetime,
                                 fields, waits, len(waits), out)
        return out
    return run


def analytic(run):
    results = []
    for n in (40, 80):
        y, x = np.indices((n,n), dtype=float) + .5
        dx = 2 * np.pi/n
        for kx, ky in ((5,0),(0,5),(3,4)):
            mode = np.cos(dx*kx*x) * np.cos(dx*ky*y)
            # This standing wave is a sum of oblique modes that satisfy the closed walls.
            film = np.zeros((9,n,n))
            film[1] = 1 + .012*mode
            duration = 1 / (kx*kx+ky*ky)**2
            initial = run(film, [], dx)[0]
            final = run(film, [duration], dx)[0]
            ref, _, _ = evolve(initial, duration, dx=dx)
            amplitude = lambda a: float(np.sum((a-1)*mode)/np.sum((initial-1)*mode))
            results.append(dict(cells=n, wave=[kx,ky], analytic=math.exp(-1),
                                native=amplitude(final), independent=amplitude(ref),
                                max_depth_difference=float(abs(final-ref).max()),
                                relative_volume_error=float(abs(final.sum()/initial.sum()-1))))
    for a,b in zip(results[:3], results[3:]):
        assert abs(b["native"]-b["analytic"]) < abs(a["native"]-a["analytic"])
        assert abs(b["native"]-b["analytic"]) < .015
    assert all(abs(r["native"]-r["independent"]) < .002 for r in results)
    return results


def materials(run):
    y,x = np.indices((27,35),dtype=float)
    state = np.zeros((9,27,35))
    state[0] = .18 + .32*np.exp(-((x-9)**2+(y-18)**2)/18)
    state[1] = .58 + .24*np.cos(x*.65)*np.cos(y*.3)
    state[:2,:,28:] = 0
    state[2] = .11 + .06*np.cos(x*.5+y*.1)
    state[3] = (x.astype(int)%6 < 2)
    state[4] = np.where(y<15, .9, .03)
    state[5] = state[2]*.12
    state[6] = 1.7
    state[7] = np.where(x<12, .4,.9)
    state[8] = np.where(x<16,1,2)
    params = dict(rate=.6, threshold=.003, lifetime=8)
    initial = run(state, [], **params)
    final = run(state, [.8], **params)
    halves = run(state, [.4,.4], **params)
    cut = dict(params, threshold=1e6)
    arrest = run(state, [.8], **cut)
    flat = state.copy()
    flat[0]=0; flat[1]=1; flat[2]=0
    no_flow=run(flat, [.8], **params)
    starting_flat=run(flat, [], **params)
    m = dict(volume_relative_error=float(abs(final[0].sum()/initial[0].sum()-1)),
             tracer_relative_error=float(abs(final[2].sum()/initial[2].sum()-1)),
             thin_film_relative_error=float(abs(final[5].sum()/initial[5].sum()-1)),
             density_component_relative_errors=[float(abs(final[j].sum()/initial[j].sum()-1)) for j in (6,7,8)],
             mobile_relative_to_exponential=float(final[1].sum()/(initial[1].sum()*np.exp(-.8/8))-1),
             bound_paint_and_tracer_fixed=bool(np.array_equal(initial[3:5],final[3:5])),
             dry_edge_exact=bool(np.array_equal(initial[0,:,28:],final[0,:,28:])),
             flat_exact=bool(np.array_equal(no_flow[[0,2,3,4,5,6,7,8]],starting_flat[[0,2,3,4,5,6,7,8]])),
             arrested_exact=bool(np.array_equal(arrest[[0,2,3,4,5,6,7,8]],initial[[0,2,3,4,5,6,7,8]])),
             minimum_amount_and_tracer=[float(final[j].min()) for j in (0,1,2)],
             max_split_wait_depth=float(abs(final[0]-halves[0]).max()),
             max_split_wait_tracer=float(abs(final[2]-halves[2]).max()),
             peak_depth_change=float(abs(final[0]-initial[0]).max()))
    assert max(m["volume_relative_error"],m["tracer_relative_error"],m["thin_film_relative_error"],
               *m["density_component_relative_errors"],abs(m["mobile_relative_to_exponential"])) < 2e-6, m
    assert m["bound_paint_and_tracer_fixed"] and m["dry_edge_exact"] and m["flat_exact"] and m["arrested_exact"], m
    assert m["peak_depth_change"]>0 and min(m["minimum_amount_and_tracer"])>=0
    assert max(m["max_split_wait_depth"],m["max_split_wait_tracer"]) < .0001, m
    # An independent, single-layer comparison exercises partial yielding and local tracer transport.
    state[2]=0; state[5]=0; state[6:8]=0; state[0]=0; state[8]=1
    first = run(state, [])
    peak = face_fluxes(first[0], 0, 1, 0, False)[2]
    threshold = .29*peak
    last = run(state, [.8], threshold=threshold)
    ref, ink, _ = evolve(first[0], .8, threshold=threshold, tracer=first[2])
    m["partial_yield_reference_max_depth"] = float(abs(last[0]-ref).max())
    m["partial_yield_reference_max_tracer"] = float(abs(last[2]-ink).max())
    assert max(m["partial_yield_reference_max_depth"],m["partial_yield_reference_max_tracer"]) < 1e-5
    return m


if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("output",type=Path)
    dest=p.parse_args().output
    with tempfile.TemporaryDirectory() as tmp:
        run=build(Path(tmp))
        evidence=dict(directions=analytic(run),cohorts=materials(run))
    dest.parent.mkdir(parents=True,exist_ok=True)
    dest.write_text(json.dumps(evidence,indent=2,allow_nan=False)+"\n")
