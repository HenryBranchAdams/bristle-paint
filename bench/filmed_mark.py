"""Shared gestures and groove measurements for the registered oil flicks."""
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "engine") not in sys.path:
    sys.path.insert(0, str(ROOT / "engine"))
from pose_clock import move_stroke, shape_lift


def registered_path(doc, mark, pressure, moving=True):
    width = doc["brushes"]["flat"]
    offset = [value / width for value in mark["trials"][1]["offset_px"]]
    stroke, _ = move_stroke(mark["stroke"], doc, offset)
    points = stroke["points"]
    begin = max(row[0] for row in points if row[3] == .76)
    end, x, y, _, angle = points[-1]
    if pressure == "held":
        points = [[t, x, y, p if t <= begin else .76, a] for t, x, y, p, a in points]
    if pressure == "late":
        edited, _ = shape_lift(stroke, doc, end - begin, hold_fraction=.5)
        points = edited["points"]
    if not moving:
        x, y = next(row[1:3] for row in points if row[0] == begin)
        points = [[t, old_x if t <= begin else x, old_y if t <= begin else y, p, a]
                  for t, old_x, old_y, p, a in points]
    return dict(stroke, points=[*points, [end + 33.362, x, y, 0, angle]]), begin, end


def receiver_actions(doc):
    first, second = doc["actions"][5:7]
    # Keep the second print clear of the first, even with a heavily loaded brush.
    second = dict(second, points=[[t, x, y + 85, p, r] for t, x, y, p, r in second["points"]])
    return [first, second]


def gaussian(profile, sigma):
    radius = int(4 * sigma + .5)
    offsets = np.arange(-radius, radius + 1)
    weights = np.exp(-.5 * (offsets / sigma)**2)
    return np.convolve(np.pad(profile, radius, mode="symmetric"), weights / weights.sum(), mode="valid")


def band(profile):
    return profile - gaussian(profile.astype(float), 3.)


def registered_profile(signal, sections, slide):
    first, _, last = sections
    lo = max(first["x0"], int(np.ceil(last["x0"] - slide + 2)))
    hi = min(first["x1"], int(np.floor(last["x1"] - 1 - slide - 2)) + 1)
    x = np.arange(lo, hi)
    u = band(signal[first["y"], first["x0"]:first["x1"]])[x - first["x0"]]
    v = band(signal[last["y"], last["x0"]:last["x1"]])
    shifted = np.interp(x + slide, np.arange(last["x0"], last["x1"]), v)
    return float(np.corrcoef(u, shifted)[0, 1])
