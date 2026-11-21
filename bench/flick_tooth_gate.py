"""Isolate three ways the current brush fills low sites as the charge increases."""
import argparse
import ctypes as ct
import json
from pathlib import Path

import numpy as np

from filmed_paths import movie, observe, setup
from flick_groove_direction import region_interior
from flick_registration import FOURTH, OUT as REGISTERED
from flick_sections import OUT
from flick_tip_fields import trace
from pressed_flank import path
from prepared_ground import geometry
from sliding_release import recovery_kernel
from wet_tile import NATIVE_ID, save


def main(video):
    mark = json.loads((REGISTERED/"comparison.json").read_text())["marks"][-1]
    record = json.loads((OUT/"sections.json").read_text())
    _,_,phys = observe(video,movie(video),4,FOURTH)
    x,y,w,h,_,_,mask = region_interior(np.array(record["windows_y_x0_x1"]),phys[5])
    crop = (x,y,w,h)
    fixtures = json.loads((OUT/"dose-sections.json").read_text())["rows"]
    modes = ("starter","omit belly from tooth threshold","hold dry tooth threshold","omit exterior grain blend")
    trials = []
    changes = [
        ("struct ContactHistory {","static int grain_trial=0;\nstruct ContactHistory {"),
        (".94f - .80f * fullness - .23f * contact",
         ".94f - .80f * (grain_trial==1 ? unit(.68f*tip_fill+.65f*skin_fill) : (grain_trial==2 ? 0.f : fullness)) - .23f * contact"),
        ("if (coated_contact)\n                    contact_grain",
         "if (coated_contact && grain_trial!=3)\n                    contact_grain"),
    ]
    with recovery_kernel('extern "C" void bp_grain_trial(int mode){grain_trial=mode;}',changes) as lib:
        lib.bp_grain_trial.argtypes = [ct.c_int]
        lib.bp_grain_trial.restype = None
        for support in ("smooth","prepared"):
            doc = geometry(dict(setup(mark["paper"]),wet_tip_shape="exterior_fraction"),support,True)
            stroke,_,_ = path(doc,mark,"late")
            for mode,name in enumerate(modes):
                for dose in (.20,.32,.50,.86):
                    lib.bp_grain_trial(mode)
                    _,result = trace(doc,stroke,dose,crop,mask,phys,lambda:lib.bp_grain_trial(0))
                    if mode==0:
                        ref = next(row for arm in fixtures if arm["support"]==support
                                   for row in arm["sweep"] if row["charge"]==dose)
                        assert all(result[k]==v for k,v in ref.items())
                    trials.append(dict(support=support,mode=name,**result))
    save(OUT/"tooth-gate.json",dict(kernel=NATIVE_ID,rows=trials))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video",type=Path)
    main(parser.parse_args().video)
