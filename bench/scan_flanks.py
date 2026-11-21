"""Estimate alignment on untouched oil, then inspect the sides of a real crossing."""
import argparse
import json
from pathlib import Path
import sys

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
COLOR = ROOT / "outputs/flat-oil-color-texture"
sys.path.insert(0, str(COLOR / "bench"))
from loaded_reference import (Pair, archive, fitted, locations, optical_blue, read,
                              save, smudges, PIXEL_SCALE)

OUT = ROOT / "outputs/paint-physics/evidence/wet-rework"


def near(mask, radius):
    """Square dilation via an integral image, with a zero boundary."""
    r = int(np.ceil(radius))
    a = np.pad(mask, r)
    sat = np.pad(a.cumsum(0).cumsum(1), ((1, 0), (1, 0)))
    width = 2*r+1
    return sat[width:, width:] - sat[:-width, width:] - sat[width:, :-width] + sat[:-width, :-width] > 0


def translation(before, after, xy, radius):
    observed = smudges.sample(after, xy)
    def loss(shift):
        residual = abs(smudges.sample(before, xy + shift) - observed)
        return float(residual.mean())
    def search(center, offsets):
        return min(((center[0]+dx, center[1]+dy) for dx in offsets for dy in offsets),
                   key=lambda shift: (loss(shift), sum(v*v for v in shift)))
    integer = search((0, 0), range(-radius, radius+1))
    best = search(integer, np.arange(-.75, 1., .25))
    return dict(shift_xy=list(best), mae=loss(best), unregistered_mae=loss((0, 0)),
                search_limit_hit=bool(max(abs(v) for v in integer) == radius))


def register(pair, before):
    width = pair.paths[1][2]
    radius = max(3, int(np.ceil(.20*width)))
    image = pair.photo[..., 0].astype(float)/255
    source = before[..., 0].astype(float)/255
    gy, gx = np.gradient(image)
    has_texture = np.hypot(gx, gy) > .018
    control = near(pair.back, 2) & ~near(pair.front, .6*width + radius) & has_texture
    margin = radius + 2
    control[:margin] = control[-margin:] = False
    control[:, :margin] = control[:, -margin:] = False
    y, x = np.nonzero(control)
    xy = np.column_stack((x, y)) + .5
    if len(xy) < 128:
        return dict(untouched_pixels=len(xy), search_radius=radius, fits={},
                    status="insufficient untouched texture for the split registration")
    # Split by position along the donor, keeping physically distinct controls.
    tangent = pair.paths[0][0][-1] - pair.paths[0][0][0]
    ordered = xy[np.argsort(xy @ tangent, kind="stable")]
    halves = np.array_split(ordered, 2)
    fits = {}
    for name, points in zip(("first_half", "second_half", "pooled"), [*halves, ordered]):
        sampled = points[::max(1, int(np.ceil(len(points)/2200)))]
        fits[name] = translation(source, image, sampled, radius)
    for name, held in zip(("first_half", "second_half"), halves[::-1]):
        ref = smudges.sample(image, held)
        fits[name]["held_mae"] = float(abs(smudges.sample(source, held + fits[name]["shift_xy"]) - ref).mean())
        fits[name]["held_identity_mae"] = float(abs(smudges.sample(source, held) - ref).mean())
    return dict(untouched_pixels=len(xy), search_radius=radius, fits=fits,
                status="search boundary" if any(f["search_limit_hit"] for f in fits.values()) else "interior")


def strips(pair):
    # Identify each side from the archived foreground silhouette at each section.
    # Use a donor-overlapping row and omit the first/last quarter width of the path.
    across = np.arange(-2.5, 2.501, .025)
    t, grid = locations(pair.paths[1], across)
    front = smudges.sample(pair.front.astype(float), grid) >= .5
    donor = smudges.sample(pair.back.astype(float), grid) >= .5
    centre = len(across)//2
    rows = np.flatnonzero(front[:, centre] & (front & donor).any(axis=1) & (t > .25) & (t < t[-1]-.25))
    bands = {side: {"edge": [], "outer": []} for side in ("negative", "positive")}
    for row in rows:
        for name, sign in (("negative", -1), ("positive", 1)):
            lane = np.arange(centre, -1 if sign == -1 else len(across), sign)
            gaps = np.flatnonzero(~front[row, lane])
            if not gaps.size or gaps[0]==0:
                continue
            edge = sign*(across[lane[gaps[0]]] + across[lane[gaps[0]-1]])/2
            distance = sign*across-edge
            for key, start in (("edge", .075), ("outer", .45)):
                valid = (distance >= start) & (distance < start + .2) & ~front[row]
                bands[name][key].extend(grid[row, valid])
    return {s: {k: np.asarray(v).reshape(-1, 2) for k, v in b.items()} for s, b in bands.items()}


def change(before, after, points, shifts, red):
    observed = smudges.sample(after, points)
    predictions = {k: smudges.sample(before, points + v) for k, v in shifts.items()}
    valid = np.isfinite(observed) & np.logical_and.reduce([np.isfinite(p) for p in predictions.values()])
    if not valid.any():
        return dict(samples=0)
    delta = {k: (observed-v)[valid] for k, v in predictions.items()}
    alignment = "pooled" if "pooled" in predictions else "identity"
    baseline = predictions[alignment]
    red_change = (smudges.sample(red[1], points) - smudges.sample(red[0], points + shifts[alignment]))[valid]
    classified = {}
    for threshold in (.05, .10, .20):
        red_gain = red_change > threshold
        quiet = abs(red_change) <= threshold
        classified[str(threshold)] = dict(red_gain_fraction=float(red_gain.mean()), quiet_count=int(quiet.sum()),
            blue_change_with_red_gain=float(delta[alignment][red_gain].mean()) if red_gain.any() else None,
            blue_change_quiet_red=float(delta[alignment][quiet].mean()) if quiet.any() else None)
    return dict(samples=int(valid.sum()), before_blue=float(baseline[valid].mean()),
                signed_mean={k: float(d.mean()) for k, d in delta.items()},
                mean_absolute={k: float(abs(d).mean()) for k, d in delta.items()},
                red_change=float(red_change.mean()), red_controls=classified)


def signals(images, endpoints):
    paper, receiver, donor = endpoints
    return tuple(tuple(optical_blue(image.astype(float), paper, first, second) for image in images)
                 for first, second in ((receiver, donor), (donor, receiver)))


def synthetic():
    yy, xx = np.mgrid[:65, :70]
    before = np.exp(-((xx-34)**2 + (yy-25)**2)/120) + .2*np.cos(.36*xx+.24*yy)
    true = [2.25, -1.5]
    grid = np.stack((xx+.5, yy+.5), axis=-1)
    after = smudges.sample(before, grid + true)
    patch = grid[8:-8:2, 8:-8:2].reshape(-1, 2)
    found = translation(before, after, patch, 4)
    assert found["shift_xy"] == true and found["mae"] < 1e-12
    identity = translation(before, before, patch, 4)
    assert identity["shift_xy"] == [0, 0] and identity["mae"] == 0
    return dict(imposed=true, recovered=found, identity=identity)


def run(raw):
    smudges.ARCHIVE = raw
    fit = fitted()
    rows = []
    with archive() as z:
        for mark in fit["reserved_ids"]:
            pair = Pair(z, mark, fit["source_widths"])
            before = read(z, pair.name+"_before.png", "RGB", pair.size)
            registration = register(pair, before)
            fits = registration["fits"]
            shifts = {k: v["shift_xy"] for k, v in fits.items()}
            shifts["identity"] = [0, 0]
            ref = json.loads((COLOR/f"evidence/loaded-crossings/photographs/{mark:02}.json").read_text())
            endpoints = [np.array(ref[k]) for k in ("paper", "receiver", "donor")]
            (source, target), red = signals((before, pair.photo), endpoints)
            bands = strips(pair)
            measured = {side: {key: change(source, target, p, shifts, red) for key, p in points.items()}
                        for side, points in bands.items()}
            control = {}
            if mark in (14, 23, 27):
                folder = OUT/"rework/2x"
                chips = json.loads((folder/f"{mark:02}.json").read_text())
                colors = [np.asarray(chips[k], float) for k in ("paper", "receiver", "donor")]
                def simulated(tag):
                    with Image.open(folder/f"{mark:02}-{tag}.png") as image:
                        assert image.size == pair.size
                        return np.asarray(image.convert("RGB"))
                (donor, crossed), red = signals((simulated("donor"), simulated("crossing")), colors)
                control = {s: {k: change(donor, crossed, p, {"pooled": [0, 0]}, red) for k,p in points.items()}
                           for s, points in bands.items()}
            rows.append(dict(mark=mark, registration=registration, scan=measured, engine=control))
    save(OUT/"scan-flanks.json", dict(archive_sha256=fit["archive_sha256"], analysis_pixels_per_source_pixel=PIXEL_SCALE,
         nominal_width_source_px=fit["source_widths"][1], synthetic_translation=synthetic(), rows=rows))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    run(parser.parse_args().archive)
