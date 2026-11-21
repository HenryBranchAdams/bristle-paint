"""Compare a depth-integrated pickup rule with repeated subdivision of a wet crossing."""
import ctypes
import json
from pathlib import Path

import numpy as np

from relief_displacement import kernel
from rework_trials import ROOT, save
from swept_transfer import OUT, operating_check


def main():
    libsource=Path(__file__).with_name("swept_transfer.cpp").read_text()
    libsource+='''
extern "C" double trial_exact_rate(double h,double a,double b){return integrated_pickup(h,a,b);}
'''
    starter=json.loads((ROOT/"studies/artist-oil.json").read_text())
    rows, sequences = [], {}
    with kernel(libsource) as lib:
        lib.trial_exact_rate.argtypes=[ctypes.c_double]*3
        lib.trial_exact_rate.restype=ctypes.c_double
        lib.trial_wet_line_rate.argtypes=[ctypes.c_int,ctypes.c_int,ctypes.c_double,ctypes.c_int,ctypes.c_int,ctypes.c_int,
                                     ctypes.POINTER(ctypes.c_double)]
        lib.trial_wet_line_rate.restype=None
        worst=0.
        for h in (.1,.99,1.,1.01,3.,8.):
            for a in (0.,.02,.6,1.3,6.):
                for b in (0.,.01,.3,1.2,7.):
                    take=lib.trial_exact_rate(h,a,b)
                    assert 0<=take<=h
                    left=h
                    for _ in range(32):
                        left-=lib.trial_exact_rate(left,a/32,b/32)
                    worst=max(worst,abs((h-take)-left))
                    # Independent midpoint integration of dh/dt over unit time.
                    model=lambda v:max(a*(.25+.75*min(v,1.)), b*v)
                    ref=h
                    for _ in range(512):
                        mid=max(0.,ref-.5*model(ref)/512)
                        ref=max(0.,ref-model(mid)/512)
                    np.testing.assert_allclose(h-take,ref,atol=2.5e-5,rtol=2e-5)
        assert worst<1e-12
        for rule in (0,1):
            for mode in (1,2):
                for step in (.78,.39,.195,.0975,.04875,.024375):
                    for hairs in (1,2):
                        v=(ctypes.c_double*6)()
                        lib.trial_wet_line_rate(4,hairs,step,mode,0,rule,v)
                        pickup, deposited, held, tag_error, mass_error, count=v
                        assert abs(tag_error)<2e-5 and abs(mass_error)<2e-4
                        rows.append(dict(rate=rule,footprint=mode,step=step,hairs=hairs,pickup=pickup,
                                         downstream=deposited,held=held,tag_error=tag_error,mass_error=mass_error))
            sequences[str(rule)] = operating_check("artist",dict(starter,footprint="swept_cell_integral",
                wet_exchange="integrated_coated_contact" if rule else "coated_contact"))
    for hairs in (1, 2):
        series = {r["step"]:r for r in rows if r["rate"] == 1 and r["footprint"] == 2 and r["hairs"] == hairs}
        coarse, fine = series[.78], series[.024375]
        for field, tolerance in (("pickup", .02), ("downstream", .03)):
            assert abs(coarse[field]/fine[field]-1) < tolerance
    save(OUT/"pickup-rule.json",dict(cases=150,subdivision_max_absolute_error=worst,wet=rows,artist=sequences))


if __name__=="__main__":
    main()
