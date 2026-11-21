"""Resolve the core-fed sheet on overlapping bristles at three pitches in both directions."""
import ctypes as ct
import numpy as np

from lift_supply import OUT, NATIVE_ID, MODES, save, trial_kernel


def main():
    rows=[]
    with trial_kernel() as lib:
        lib.lift_line.argtypes=[ct.c_int,ct.c_int,ct.c_float,ct.c_int,ct.POINTER(ct.c_double)]
        lib.lift_settings.argtypes=[ct.c_int,ct.c_float,ct.c_double]
        for mode in (0,3):
            for pitch in (2,4,8):
                for step in (.78,.195,.04875):
                    controls=[]
                    for hairs in (1,2):
                        for reverse in (False,True):
                            lib.lift_settings(mode,step,.72)
                            raw=(ct.c_double*4)()
                            lib.lift_line(hairs,pitch,step,reverse,raw)
                            laid,held,blue,cap=raw
                            np.testing.assert_allclose(laid+held,hairs*1.2,atol=1e-5)
                            np.testing.assert_allclose(laid,blue,atol=1e-6)
                            if mode==3: assert laid<=cap+1e-5
                            if mode==0: assert laid>cap
                            controls.append(laid/hairs)
                            rows.append(dict(mode=MODES[mode],pixels_per_unit=pitch,max_step=step,hairs=hairs,
                                             reverse=reverse,deposited=laid,remaining=held,swept_cap=cap))
                    np.testing.assert_allclose(controls,controls[0],rtol=2e-4,atol=2e-5)
    save(OUT/"sampling.json",dict(kernel=NATIVE_ID,rows=rows))


if __name__=="__main__":
    main()
