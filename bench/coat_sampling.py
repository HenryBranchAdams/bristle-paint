"""Check a clipped parabolic coat's integral and two native prints at different material pitches."""
import ctypes as ct
import json
import numpy as np

from coat_release import OUT, MODES, benchmark_kernel, print_coat
from support_handoff import ROOT, Engine, NATIVE_ID, blue_source, check_ledger, geometry, motion, bind_handoff, save
from material_grid import regrid


def main():
    doc=json.loads((ROOT/"studies/artist-oil.json").read_text())
    doc.pop("leveling")
    doc["open_seconds"]=86400
    rows, integrals, overlaps=[], [], []
    with benchmark_kernel() as lib:
        bind_handoff(lib)
        lib.trial_coat_area.argtypes=[ct.c_double]*4
        lib.trial_coat_area.restype=ct.c_double
        lib.trial_coat_sampling.argtypes=[ct.c_float,ct.c_double]
        lib.trial_coat_sampling.restype=None
        lib.set_release_trial.argtypes=[ct.c_int]
        lib.set_release_trial.restype=None
        for k in (0.,.25,.75,.95,1.):
            expected=(1-k)**2*(1+2*k)
            for pitch in (1.,.25,.125):
                for shift in (0.,.37):
                    for motion_length in (0.,.78):
                        total=lib.trial_coat_area(k,pitch,shift,motion_length)
                        np.testing.assert_allclose(total,expected,atol=.0007,rtol=.001)
                        integrals.append(dict(k=k,pitch=pitch,offset=shift,travel=motion_length,
                                              retained_fraction=total,expected=expected))
        lib.trial_coat_overlap.argtypes = [ct.c_int,ct.c_int,ct.c_double,ct.POINTER(ct.c_double)]
        lib.trial_coat_overlap.restype = None
        for mode in (0,6):
            lib.set_release_trial(mode)
            for hairs in (1,2):
                for step in (.78,.195):
                    for mirror in (0,1):
                        result = (ct.c_double*3)()
                        lib.trial_coat_overlap(hairs,mirror,step,result)
                        deposited, held, donor_error = result
                        assert 0 < deposited < hairs*1.2
                        np.testing.assert_allclose(deposited+held, hairs*1.2, atol=2e-5)
                        assert abs(donor_error)<2e-5
                        overlaps.append(dict(mode=MODES[mode],hairs=hairs,step=step,mirror=mirror,
                                             deposited=deposited, held=held, donor_error=donor_error))
        smooth=geometry(doc,"smooth",large=True)
        for label,amount in (("light",.20),("loaded",.95)):
            lib.set_release_trial(0)
            lib.trial_coat_sampling(.78,.72)
            film,_=blue_source(doc,amount)
            with Engine(doc) as source:
                assert lib.trial_seed_wet_blue(source.handle,film.ctypes.data_as(ct.POINTER(ct.c_float)),
                                               film.size,0x22499b)
                source.tracer_in_use=True
                source.apply(motion(60,150))
                initial,_=check_ledger(source)
                for mode in (0,6):
                    lib.set_release_trial(mode)
                    for grid in (2,4,8):
                        dest=regrid(smooth,grid)
                        for tip,pose in ((.78,.72),(.195,.18)):
                            lib.trial_coat_sampling(tip,pose)
                            with Engine(dest) as clean:
                                assert lib.trial_import_receiver(clean.handle,source.handle,clean.brushes["flat"])
                                clean.tracer_in_use=True
                                assert clean.brush_inventory("flat") == source.brush_inventory("flat")
                                pair=[print_coat(clean,a) for a in dest["actions"][5:7]]
                                rows.append(dict(donor=label,mode=MODES[mode],grid=grid,tip_step=tip,
                                                 pose_step=pose,initial=initial,prints=[p["net"] for p in pair],
                                                 retained=pair[-1]["retained"]))
    save(OUT/"sampling.json",dict(kernel=NATIVE_ID,integrals=integrals,overlaps=overlaps,prints=rows))


if __name__=="__main__":
    main()
