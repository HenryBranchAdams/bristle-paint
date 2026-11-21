"""Compare the engine's small-slope pressure geometry with graph curvature on a measured coupon."""
import argparse
import json
from pathlib import Path

import numpy as np

from coupons import MM_PER_UNIT, ROOT, document, load, plane, pull
from engine import Engine, NATIVE_ID


def gradient(field, step, axis):
    return (np.roll(field, -1, axis=axis) - np.roll(field, 1, axis=axis)) / (2 * step)


def curvatures(height, pitch):
    # Outward face slopes on a cell-centered height field. The periodic halo is
    # exact for the analytic waves. The coupon analysis removes a margin.
    gx = np.diff(height, axis=1, append=height[:, :1]) / pitch
    gy = np.diff(height, axis=0, append=height[:1, :]) / pitch
    cross_x = gradient(height, pitch, 1)
    cross_y = gradient(height, pitch, 0)
    y_at_east = .5 * (cross_y + np.roll(cross_y, -1, axis=1))
    x_at_south = .5 * (cross_x + np.roll(cross_x, -1, axis=0))
    nx = gx / np.sqrt(1 + gx**2 + y_at_east**2)
    ny = gy / np.sqrt(1 + gy**2 + x_at_south**2)

    def negative_divergence(x, y):
        return (np.roll(x, 1, axis=1) - x + np.roll(y, 1, axis=0) - y) / pitch
    return negative_divergence(gx, gy), negative_divergence(nx, ny)


def check_waves():
    result = {}
    for slope in (.02, 1.5):
        errors = []
        for n in (64, 128, 256):
            pitch = 2 * np.pi / n
            y, x = np.indices((n, n)) * pitch
            phase = x + 2 * y
            amplitude = slope / np.sqrt(5)
            z = amplitude * np.cos(phase)
            exact = 5 * amplitude * np.cos(phase) / (1 + (slope * np.sin(phase))**2)**1.5
            _, curved = curvatures(z, pitch)
            errors.append(float(np.linalg.norm(curved - exact) / np.linalg.norm(exact)))
        assert all(a / b > 3.8 for a, b in zip(errors, errors[1:]))
        result[str(slope)] = errors
    y, x = np.indices((64, 64))
    plane_z = .7 * x - 2.7 * y + 16.
    for p in curvatures(plane_z, 1.):
        assert abs(p[3:-3, 3:-3]).max() < 1e-11
    return result


def compare_geometry(height, visible, pitch):
    linear, curved = curvatures(height, pitch)
    # Exclude any stencils crossing a dry cell or the edge of the measured patch.
    active = np.logical_and.reduce([np.roll(visible, (i, j), axis=(0, 1))
                                    for i in range(-2, 3) for j in range(-2, 3)])
    active[:3, :] = active[-3:, :] = False
    active[:, :3] = active[:, -3:] = False
    norm = np.linalg.norm
    slope = np.hypot(gradient(height, pitch, 0), gradient(height, pitch, 1))
    lin = np.stack([gradient(linear, pitch, axis)[active] for axis in (0, 1)])
    full = np.stack([gradient(curved, pitch, axis)[active] for axis in (0, 1)])
    return dict(cell_pitch_um=pitch, sampled_cells=int(active.sum()),
                slope_median_p95_p99=np.percentile(slope[active], (50, 95, 99)).tolist(),
                fraction_slope_above_one=float(np.mean(slope[active] > 1)),
                rms_curvature_small_over_graph=float(norm(linear[active]) / norm(curved[active])),
                relative_rms_curvature_gradient_difference=float(norm(lin - full) / norm(full)),
                fraction_opposed_curvature_gradients=float(np.mean(np.sum(lin * full, axis=0) < 0)))


def measured(bare, scale):
    study = document(bare, "plain", scale, [load(.75), pull(pressure=.58)])
    with Engine(study) as engine:
        pitch = 1000 * MM_PER_UNIT / scale
        ground = plane(engine, "ground_um")
        whole = np.ones(ground.shape, dtype=bool)
        before = compare_geometry(ground, whole, pitch)
        for action in study["actions"]:
            engine.apply(action)
        wet = plane(engine, "mobile") > 0
        released = compare_geometry(plane(engine, "free_surface_um"), wet, pitch)
    return dict(ground_geometry=before, wet_stroke_geometry=released)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    a = parser.parse_args()
    with np.load(ROOT / "evidence/cotton-grounds.npz") as source:
        bare = source["plain_relief_um"]
    out = dict(kernel=NATIVE_ID, sinusoid_relative_l2_at_64_128_256=check_waves(),
               physical_units="height and lateral distances in micrometres",
               scales={str(n):measured(bare, n) for n in (1, 2, 4)})
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(json.dumps(out, indent=2, allow_nan=False) + "\n")
