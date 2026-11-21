"""Separate lateral relaxation of the hairs from their normal weighting and footprint position."""
import ctypes as ct
import hashlib
import json
from pathlib import Path

import numpy as np

from receding_contact import Engine,GESTURE,OUT,PTR,ROOT,amounts,geometry,save,trial_kernel

# Match the old minimum follower increment at the documented first 12.5 ms hold step.
TAU=.0125*1.55/.32


def clock_kernel():
    before="float spring = 1.f - std::exp(-std::max(.32f, delta) / 1.55f);"
    lateral="double advance=split_unit_um*std::hypot(px-a.x,py-a.y);"
    locate="leaving.push_back({&a,.5f*(a.x+px),.5f*(a.y+py),last_approach,0,"
    subs=[("struct Tables {","static int withdrawal_control=0;\nstruct Tables {"),
          ("    int ordinal = 0;","    int ordinal = 0; float pinned_x=0,pinned_y=0;"),
          (before,before+"""
        if (withdrawal_control&1) {
            double elapsed=std::max(0.,p.ms-history.previous_ms)*.001;
            spring=float(-std::expm1(-std::max(delta/1.55,elapsed/withdrawal_tau)));
        }""".replace("withdrawal_tau",repr(TAU))),
          (lateral,lateral+"\n                    if (withdrawal_control&2) advance=0;"),
          (locate,"""float x=withdrawal_control&4 ? a.pinned_x : .5f*(a.x+px);
                    float y=withdrawal_control&4 ? a.pinned_y : .5f*(a.y+py);
                    leaving.push_back({&a,x,y,last_approach,0,""")]
    return trial_kernel("""
extern "C" void choose_withdrawal(Engine *e,int option) {
    withdrawal_control=option;
    for (auto &b:e->brushes) for (auto &h:b.hairs) {h.pinned_x=h.x;h.pinned_y=h.y;}
}
"""+Path(__file__).with_name("receding_control.cpp").read_text(),subs)


def main():
    starter=json.loads((ROOT/"studies/artist-oil.json").read_text())
    points=[p.copy() for p in GESTURE["points"]]
    for p in points:
        if p[0]>395: p[1]=190
    rows=[]
    with clock_kernel() as lib:
        lib.lift_settings.argtypes=[ct.c_int,ct.c_float,ct.c_double]
        lib.split_amounts.argtypes=[ct.c_void_p,PTR]
        lib.released_area.argtypes=[ct.c_void_p]
        lib.released_area.restype=ct.c_double
        lib.choose_withdrawal.argtypes=[ct.c_void_p,ct.c_int]
        for support in ("smooth","prepared"):
            doc=geometry(starter,support,large=True)
            snapshots=set()
            for option in (0,1,2,6):
                for steps in (1,4,16,64):
                    with Engine(doc) as b:
                        lib.lift_settings(0,.78,.72)
                        lib.choose_withdrawal(b.handle,0)
                        b.apply(dict(doc["actions"][3],amount=.2,tracer=1))
                        def fork(ms):
                            if abs(ms-395)<1e-6:
                                h=hashlib.sha256(np.asarray(b.surface("amount")).tobytes())
                                h.update(np.asarray(b.hair_states("flat")).tobytes())
                                snapshots.add(h.hexdigest())
                                lib.choose_withdrawal(b.handle,option)
                                lib.lift_settings(4,.78/steps,.72/steps)
                        b.apply(dict(GESTURE,points=points),observer=fork,interval_ms=.1)
                        deposit,pickup=amounts(lib,b)
                        stats=b.stats()
                        assert abs(stats["balance_error"])<.001
                        rows.append(dict(support=support,option=option,steps=steps,
                                         area=lib.released_area(b.handle),deposited=deposit,
                                         pickup=pickup,net=deposit-pickup))
            assert len(snapshots)==1
    save(OUT/"clock.json",dict(tau_s=TAU,options=["0: receding face","1: time/distance relaxation",
         "2: normal weight set to one","6: normal weight one and footprint pinned at 395 ms"],rows=rows))


if __name__=="__main__":
    main()
