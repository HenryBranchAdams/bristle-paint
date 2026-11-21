"""A dimensionless, one-dimensional resting-ridge benchmark on a prewetted, horizontal plane."""
import argparse
import json
from pathlib import Path

import numpy as np


def face_state(h, dx):
    right, left = np.roll(h, -1), np.roll(h, 1)
    pressure = -(right - 2 * h + left) / dx**2
    drive = (pressure - np.roll(pressure, -1)) / dx
    face_height = .5 * (h + right)
    return face_height, drive


def run(cells, yield_fraction):
    x = (np.arange(cells) + .5) * 2 * np.pi / cells
    dx = 2 * np.pi / cells
    mode = np.cos(x)
    h = 1 + .003 * mode
    original = h.copy()
    hf, drive = face_state(h, dx)
    threshold = yield_fraction * np.max(hf * np.abs(drive))
    initial_mode = (h - 1) @ mode
    t = 0.
    start_volume = h.sum() * dx
    for target in (.25, .5, 1.):
        while t < target:
            hf, drive = face_state(h, dx)
            wall_stress = hf * np.abs(drive)
            ratio = np.ones_like(hf)
            np.divide(threshold, wall_stress, out=ratio, where=wall_stress > 0)
            ratio = np.minimum(1., ratio)
            # Integral of a Bingham shear profile over the yielded layer plus plug.
            # The factor of 3 in the Newtonian mobility is absorbed into the time scale.
            flux = hf**3 * drive * (1 - ratio)**2 * (1 + .5 * ratio)
            if not np.any(flux):
                t = target
                continue
            dt = min(target - t, .075 * dx**4 / h.max()**3)
            h -= dt / dx * (flux - np.roll(flux, 1))
            t += dt
        assert h.min() > 0
    amplitude = float((h - 1) @ mode / initial_mode)
    mass_error = abs(h.sum() * dx - start_volume) / start_volume
    assert mass_error < 1e-11
    return dict(cells=cells, initial_fraction_of_peak_wall_stress=yield_fraction, dimensionless_time=t,
                remaining_amplitude=amplitude, relative_volume_error=float(mass_error),
                exact_static=bool(np.array_equal(h, original)))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("output", type=Path)
    out = p.parse_args().output
    runs = [run(n, y) for n, y in ((24, 0.), (48, 0.), (48, .5), (48, 1.1))]
    target = float(np.exp(-1.))
    assert abs(runs[1]["remaining_amplitude"] - target) < .002
    assert abs(runs[1]["remaining_amplitude"] - target) < abs(runs[0]["remaining_amplitude"] - target)
    assert runs[1]["remaining_amplitude"] < runs[2]["remaining_amplitude"] < 1 and runs[3]["exact_static"]
    out.write_text(json.dumps(dict(newtonian_small_amplitude_limit=target, runs=runs), indent=2) + "\n")
