"""Run the existing A–F gestures on the current native kernel and save registered 2D rest fields."""
import argparse
import json
from pathlib import Path
import sys
from time import process_time

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
GROUND = ROOT.parent / "flat-oil-ground"
sys.path.insert(0, str(ROOT / "agent"))
import engine
sys.path.insert(1, str(GROUND / "bench"))
import coupons

assert coupons.Engine is engine.Engine
ORIGINAL = dict(coupons.SETTINGS)


def settings(geometry, clock, fraction=1.):
    configured = dict(ORIGINAL)
    if geometry == "graph":
        configured.update(curvature="graph", depth_to_length=coupons.PAINT_UM / (1000 * coupons.MM_PER_UNIT))
    if clock == "faces":
        configured["step_control"] = "face_mobility"
    if fraction != 1.:
        configured["timestep_fraction"] = fraction
    return configured


def save(path, content):
    engine.atomic_write(path, (json.dumps(content, indent=2, allow_nan=False) + "\n").encode())


def rest(folder, bare, scale):
    study = coupons.document(bare, "plain", scale, [coupons.load(.75), coupons.pull(pressure=.58)])
    snapshots = {}
    series = []
    started = process_time()
    with engine.Engine(study) as brush:
        for action in study["actions"]:
            brush.apply(action)
        bed = coupons.plane(brush, "ground_um")
        pitch_um = 1000 * coupons.MM_PER_UNIT / scale
        for t, delta in ((0, 0), (10, 10), (60, 50)):
            if delta:
                brush.apply(dict(op="wait", seconds=delta))
            amount = coupons.plane(brush, "amount")
            top = coupons.plane(brush, "free_surface_um")
            if t == 0:
                wet = amount > 0
            slope_x = np.diff(top, axis=1) / pitch_um
            slope_y = np.diff(top, axis=0) / pitch_um
            wet_links = np.r_[slope_x[wet[:, :-1] & wet[:, 1:]], slope_y[wet[:-1, :] & wet[1:, :]]]
            # At cell centers, integrate absolute surface area above projected area.
            sy, sx = np.gradient(top, pitch_um)
            extra_area = float(((np.sqrt(1 + sx*sx + sy*sy) - 1) * (pitch_um / 1000)**2).sum())
            stats = brush.stats()
            series.append(dict(elapsed_s=t, cpu_s=process_time()-started, steps=stats["leveling"]["steps"],
                               rms_wet_slope=float(np.sqrt(np.mean(wet_links**2))),
                               excess_surface_area_mm2=extra_area, section_max=float(amount[:, 37*scale].max()),
                               **coupons.audit(brush)))
            snapshots[f"amount_{t}"] = amount.astype("<f4")
            snapshots[f"pressure_{t}"] = coupons.plane(brush, "ridge_pressure").astype("<f4")
        np.savez_compressed(folder/f"rest-{scale}x.npz", ground_um=bed.astype("<f4"), **snapshots)
    return series


def run(folder, group, scale, geometry, clock):
    folder.mkdir(parents=True, exist_ok=True)
    coupons.SETTINGS = settings(geometry, clock)
    source = GROUND / "evidence/cotton-grounds.npz"
    with np.load(source) as bundle:
        bare = bundle["plain_relief_um"]
    result = dict(kernel=engine.NATIVE_ID, scale=scale, settings=coupons.SETTINGS)
    if group == "rest":
        result["rest"] = rest(folder, bare, scale)
    elif group == "landings":
        result["cases"] = {}
        for case in ("wet", "skim", "absent", "wipe", "set"):
            result["cases"][case] = coupons.two_landings(bare, scale, case)
            save(folder/f"{group}-{scale}x.partial.json", result)
    else:
        coupons.run(folder, scale, group, source)
        result.update(json.loads((folder/f"{group}-{scale}x.json").read_text()))
    save(folder/f"{group}-{scale}x.json", result)
    if group == "landings":
        (folder/f"{group}-{scale}x.partial.json").unlink(missing_ok=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("group", choices=("pulls", "depletion", "landings", "rest"))
    parser.add_argument("--scale", type=int, choices=(1, 2, 4), required=True)
    parser.add_argument("--geometry", choices=("graph", "small"), default="graph")
    parser.add_argument("--clock", choices=("faces", "peak"), default="faces")
    a = parser.parse_args()
    run(ROOT/"evidence"/(a.geometry+"-"+a.clock), a.group, a.scale, a.geometry, a.clock)
