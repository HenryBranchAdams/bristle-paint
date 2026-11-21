"""Check the native transfer kernel against uniform supply per unit travel."""
import ctypes
import math
from pathlib import Path

import numpy as np

from relief_displacement import kernel
from rework_trials import ROOT, save


def main():
    result = []
    # Integral of the native parabolic footprint at full contact and fixed fill.
    area = .5*math.pi*(.52*1.13)**2
    line_density = .52*1.11*.89*area/(area+.15)
    with kernel(Path(__file__).with_suffix(".cpp").read_text()) as lib:
        lib.trial_line.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_double, ctypes.c_double,
                                   ctypes.POINTER(ctypes.c_double)]
        lib.trial_line.restype = None
        for scale in (1, 2, 4, 8):
            for step in (.78, .39, .195, .0975):
                for phase in (0., .37/scale):
                    single = None
                    for hairs in (1, 2):
                        values = (ctypes.c_double*6)()
                        lib.trial_line(scale, hairs, step, phase, values)
                        mean, cv, span, supply, deposit, donor = values
                        np.testing.assert_allclose([supply, donor], deposit, rtol=2e-5)
                        if step <= .195:
                            np.testing.assert_allclose(mean, hairs*line_density, rtol=3e-4)
                            assert cv < .003
                        if single is None:
                            single = mean
                        else:
                            np.testing.assert_allclose(mean, 2*single, rtol=3e-6)
                        result.append(dict(scale=scale, step=step, phase=phase, hairs=hairs,
                                           mean=mean, cv=cv, relative_range=span, supply=supply, deposit=deposit, donor=donor))
    save(ROOT/"outputs/paint-physics/evidence/contact-sampling/line.json", result)


if __name__ == "__main__":
    main()
