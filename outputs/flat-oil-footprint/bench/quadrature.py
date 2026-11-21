"""Compare both native footprint rules with analytic totals and an independent dense spatial sample."""
import ctypes as ct
import math
from pathlib import Path
import subprocess
import sys
import tempfile

import numpy as np
from interchange import ROOT, engine, save


def verify():
    with tempfile.TemporaryDirectory() as tmp:
        libfile = Path(tmp)/"quadrature.so"
        subprocess.run(["c++","-std=c++17","-O3","-ffp-contract=off","-fPIC",
                        "-dynamiclib" if sys.platform == "darwin" else "-shared",
                        str(ROOT/"bench/quadrature.cpp"),"-o",str(libfile)],check=True)
        lib=ct.CDLL(str(libfile))
        pointer=np.ctypeslib.ndpointer(dtype=np.float64,ndim=2,flags="C_CONTIGUOUS")
        lib.stencil.argtypes=[ct.c_double]*6+[ct.c_int]*3+[pointer]
        lib.stencil.restype=None
        lib.tent.argtypes=[ct.c_double]*2
        lib.tent.restype=ct.c_double
        cases=[]
        for label,l,w,degrees,power in [("narrow tip",.36,.36,0,1),("full tip",.9,.9,0,1),
                ("flattened flank",1.7,.54,33,2),("peeling sheet",3.1,2.2,74,2)]:
            angle=np.deg2rad(degrees)
            exact=math.pi*l*w/(power+1)
            for pitch in (1.,.5,.25):
                count=int(10/pitch)
                fields=np.empty((2,count,count),dtype=float)
                errors=[[],[]]
                for dx in np.arange(9)/9:
                    for dy in np.arange(9)/9:
                        x,y=5+dx*pitch,5+dy*pitch
                        for m,weight in enumerate(fields):
                            lib.stencil(l,w,angle,x,y,pitch,count,power,m,weight)
                            assert np.all((weight>=0)&(weight<=1))
                            errors[m].append(weight.sum()*pitch*pitch/exact-1)
                # A direct 2D midpoint sum in each cell is independent of the production
                # column integral and quadrature nodes. Accumulate one subrow at a time.
                ref=np.empty((count,count),dtype=float)
                subdivisions=192
                xx=((np.arange(count*subdivisions)+.5)*pitch/subdivisions-x)[None,:]
                for row in range(count):
                    yy=(row+(np.arange(subdivisions)+.5)/subdivisions)[:,None]*pitch-y
                    along=(xx*math.cos(angle)+yy*math.sin(angle))/l
                    across=(yy*math.cos(angle)-xx*math.sin(angle))/w
                    weight=np.maximum(0,1-along**2-across**2)**power
                    ref[row]=weight.reshape(subdivisions,count,subdivisions).mean((0,2))
                partial=np.abs(fields-ref).sum(axis=(1,2))*pitch*pitch/exact
                row=dict(shape=label,semi_axes=[l,w],angle_degrees=degrees,power=power,pitch=pitch,
                         exact_integral=exact,phases=81,relative_error_vs_dense_per_cell=partial.tolist())
                for m,name in enumerate(("center","cell_integral")):
                    row[name]=dict(min_error=float(min(errors[m])),max_error=float(max(errors[m])),
                                   rms_error=float(np.sqrt(np.mean(np.square(errors[m])))))
                cases.append(row)
                assert max(abs(i) for i in errors[1]) < .001
                assert partial[1] < .001
        # A straight sealed edge passes through the center of a rotated contact;
        # exactly half the mathematical stencil is on-canvas. A remote stencil has zero overlap.
        a=np.empty((20,20),dtype=float)
        half=[]
        for power in (1,2):
            for angle in (0,.31,1.3):
                for x in (0.,-5.):
                    lib.stencil(1.6,.45,angle,x,5.,.5,20,power,1,a)
                    fraction=a.sum()*.25/(math.pi*1.6*.45/(power+1))
                    target=.5 if x==0 else 0.
                    half.append(float(abs(fraction-target)))
        assert max(half)<.001
        tents=[]
        for pitch in (1.,.5,.25):
            for phase in np.arange(17)/17:
                weights=np.array([lib.tent((i-phase)*pitch,pitch) for i in range(-6,7)])
                tents.append(abs(weights.sum()*pitch-1))
        assert max(tents)<2e-7
    save(ROOT/"evidence/quadrature.json",dict(kernel=engine.NATIVE_ID,cases=cases,
        max_half_or_missed_contact_area_error=max(half),max_tent_integral_error=max(tents)))


if __name__=="__main__":
    verify()
