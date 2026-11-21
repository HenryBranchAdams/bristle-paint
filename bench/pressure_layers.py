"""Track which wet layer and which part of a squeezed strip supplies its outlets."""
import ctypes
import json
from pathlib import Path

from layered_slide import EVIDENCE, ENGINE_ID, NATIVE_ID, kernel, persistent_controls, render_starter, save

OUT=EVIDENCE/"layered-flow"


def reference(closure):
    # d(lower depth)/d(total depth) equals its instantaneous flux share.
    def share(h,b):
        r=b/h
        return r*r*(3-2*r)
    height,blue=5.,2.
    dh=-closure/256
    for _ in range(256):
        a=share(height,blue)
        b=share(height+.5*dh,blue+.5*dh*a)
        c=share(height+.5*dh,blue+.5*dh*b)
        d=share(height+dh,blue+dh*c)
        blue+=dh*(a+2*b+2*c+d)/6
        height+=dh
    return (2-blue)/closure


def controlled_strip(lib):
    lib.trial_pressure_stack.argtypes=[ctypes.c_int]*3+[ctypes.c_double,ctypes.POINTER(ctypes.c_double)]
    lib.trial_pressure_stack.restype=None
    rows=[]
    for route in (2,3):
        for steps in (1,8,32):
            for closure in (.002,.01,.25,2.):
                for pattern,label in enumerate(("lower","lower at edges","lower inside","upper")):
                    out=(ctypes.c_double*5)()
                    lib.trial_pressure_stack(route,pattern,steps,closure,out)
                    assert abs(out[0]-264*closure)<264*2**-21 and max(map(abs,out[2:]))<2e-5
                    rows.append(dict(route=route,closure=closure,steps=steps,tag=label,
                        volume=out[0],tagged=out[1],fraction=out[1]/out[0],
                        expected_lower=reference(closure),volume_error=out[2],pigment_error=out[3]))
                lower,edge,inside,upper=rows[-4:]
                assert abs(lower["fraction"]-edge["fraction"]-inside["fraction"])<1e-5
                assert abs(lower["fraction"]+upper["fraction"]-1)<1e-5
                if route==3 and closure==.002:
                    assert abs(lower["fraction"]-reference(closure))<1e-4
    return rows


def main():
    OUT.mkdir(exist_ok=True,parents=True)
    base=json.loads((EVIDENCE/"layered-slide/results.json").read_text())
    with kernel(Path(__file__).with_name("layered_flow.cpp").read_text()) as lib:
        strip=controlled_strip(lib)
        dry,wet=persistent_controls(lib,"layered-flow",base)
    save(OUT/"results.json",dict(engine=ENGINE_ID,kernel=NATIVE_ID,strip=strip,dry=dry,wet=wet,
                                 starter=render_starter(OUT,"layered-flow")))


if __name__=="__main__":
    main()
