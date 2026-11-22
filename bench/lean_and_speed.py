"""Test staggered tip delivery with matched pressure, path, distance and stroke duration."""
import argparse
from contextlib import nullcontext
from copy import deepcopy
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from coat_pulses import FINE
from contact_delivery import start
from edge_load_release import setup
from material_grid import regrid
from medium_wipe_turn import phases, pull
from relief_displacement import kernel
from thick_track_sources import observe
from track_takeover import travel
from wet_tile import Engine, NATIVE_ID, ROOT, save


OUT = ROOT / "outputs/paint-physics/evidence/lean-and-speed"
MODES = {
    "steady": (0., 0.),
    "lean alone": (.70, 0.),
    "speed alone": (0., .55),
    "lean and slower first": (.70, .55),
    "lean and faster first": (.70, -.55),
}


def timing_gesture(action, width, lean, speed):
    base = np.asarray(travel(action, .58, "straight", 1)["points"])
    entry, release = base[[1, -2], 1]
    body = release-entry
    if body < 8*width:
        raise ValueError("the benchmark needs a long steady body")
    pulse_width = .82*width
    centers = entry + body*np.array([.33, .46, .59, .72, .85])
    lefts = centers-pulse_width*.5
    checkpoints = [np.linspace(left, left+pulse_width, 17) for left in lefts]
    x = np.unique(np.r_[base[:, 1], *checkpoints])
    ms, y, pressure, angle, roll = [np.interp(x, base[:, 1], base[:, i]) for i in (0, 2, 3, 4, 5)]
    for i, left in enumerate(lefts):
        phase = np.clip((x-left)/pulse_width, 0., 1.)
        shape = np.sin(np.pi*phase)**2
        duration = np.interp(left+pulse_width, base[:, 1], base[:, 0])-np.interp(left, base[:, 1], base[:, 0])
        ms += speed*duration*shape/np.pi
        roll += (1. if i%2==0 else -1.)*lean*shape
    points = np.stack((ms, x, y, pressure, angle, roll), axis=1)
    assert np.all(np.diff(ms)>0)
    assert points[-1, 0]==base[-1, 0]
    return dict(action, points=points.tolist())


def board(images, path):
    width = next(iter(images.values())).shape[1]
    result = Image.new("RGB", (width, len(images)*115), "#f9f6f0")
    draw = ImageDraw.Draw(result)
    for i, (label, rgb) in enumerate(images.items()):
        y = i*115
        draw.text((5, y+2), label, fill="#27231f")
        result.paste(Image.fromarray(rgb), (0, y+15))
    result.save(path)


def replay(context, mode, wipe, sampling, exchange_only):
    doc, load, later, original, width, span, rect, target, scale = deepcopy(context)
    doc["canvas"]["ground_map"]["tip_transfer"] = "local_relief"
    doc["wet_rework"]["pressure_solver"] = "fast"
    if exchange_only:
        doc["wet_rework"]["squeeze_depth"] = 0.
    gesture = timing_gesture(original, width, *MODES[mode])
    if sampling>1:
        doc = regrid(dict(doc, actions=[gesture,*later]), doc["canvas"]["pixels_per_unit"]*sampling)
        gesture, *later = doc["actions"]
    sample_rect = tuple(v*sampling for v in rect)
    with Engine(doc) as brush:
        start(brush, load, wipe, target)
        first, rgb = observe(brush, gesture, sample_rect, width*sampling)
        depth = np.asarray(brush.surface("amount", sample_rect)).reshape(sample_rect[3], sample_rect[2])
        depth *= doc["canvas"]["ground_map"]["paint_unit_um"]
        if sampling>1:
            depth = depth.reshape(rect[3], sampling, rect[2], sampling).mean(axis=(1,3))
            rgb = np.asarray(Image.fromarray(rgb).resize(rect[2:], Image.Resampling.BOX))
        read = phases(rgb, depth, span, width, scale)
        prints = [pull(brush, command, (0,i*100*sampling,300*sampling,100*sampling))[0]
                  for i,command in enumerate(later, 1)]
    return dict(name=mode, wipe=wipe, first=first, phase=read, followup=prints), rgb


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, default=OUT)
    p.add_argument("--support", choices=("prepared","smooth"), default="prepared")
    resolution = p.add_mutually_exclusive_group()
    resolution.add_argument("--grid", action="store_true")
    resolution.add_argument("--fine", action="store_true")
    p.add_argument("--exchange-only", action="store_true", help="keep transfer while disabling pressure displacement")
    args = p.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    rows, images = [], {}
    with kernel("", FINE) if args.fine else nullcontext():
        context = setup(args.support, True)
        for wipe in ("Wipe left","Loaded"):
            for mode in MODES:
                row, image = replay(context, mode, wipe, 2 if args.grid else 1, args.exchange_only)
                rows.append(row)
                images[f"{wipe} / {mode}"] = image
                print(args.support, wipe, mode, row["first"]["gross"], row["first"]["final"]["runs"]["median"],
                      flush=True)
    label = f"{args.support}-grid" if args.grid else f"{args.support}-fine" if args.fine else args.support
    if args.exchange_only:
        label += "-exchange-only"
    save(args.output / f"{label}.json", dict(kernel=NATIVE_ID, support=args.support, pitch_um=25 if args.grid else 50,
                                           half_step=args.fine, exchange_only=args.exchange_only, rows=rows))
    if not (args.fine or args.grid):
        board(images, args.output / f"{label}.png")


if __name__ == "__main__":
    main()
