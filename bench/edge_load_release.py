"""Isolate late edge loading from a broad pressure release on the wiped flat."""

import argparse
from contextlib import nullcontext
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from coat_pulses import FINE
from contact_delivery import start
from material_grid import regrid
from medium_wipe_turn import phases, pull
from oil_sheet_reference import PHASES, interval
from relief_displacement import kernel
from rolling_withdrawal import setup
from thick_track_sources import observe
from track_takeover import travel
from wet_tile import Engine, NATIVE_ID, ROOT, save


OUT = ROOT / "outputs/paint-physics/evidence/edge-load-release"
AMPLITUDES = (0., .45, .70, .98)
STATIONS = (.21, .52, .79)
HALF_WIDTH = .27


def gesture(stroke, width, pressure_offset, lean_magnitude):
    base = np.asarray(travel(stroke, .58, "alternating angle", 1)["points"])
    left, right = interval(base[[0, -1], 1], PHASES["late"])
    centers = [left + fraction * (right - left) for fraction in STATIONS]
    half = HALF_WIDTH * width
    pulses = [(center - half, center, center + half) for center in centers]
    x = np.unique(np.r_[base[:, 1], left - 16, left, right, right + 12, *pulses])
    time, y, pressure, angle, lean = [np.interp(x, base[:, 1], base[:, i]) for i in (0, 2, 3, 4, 5)]
    ramp = np.minimum(np.clip((x - left + 16) / 16, 0, 1),
                      np.clip((right + 12 - x) / 12, 0, 1))
    pressure += pressure_offset * ramp
    for pulse, side in zip(pulses, (1, -1, 1), strict=True):
        lean += np.interp(x, pulse, (0., side * lean_magnitude, 0.), left=0., right=0.)
    points = np.stack((time, x, y, pressure, angle, lean), axis=1)
    return dict(stroke, points=points.tolist())


def compare(context, pressure_offset, lean_magnitude, sampling=1):
    doc, load, receivers, stroke, width, span, rect, charge, scale = context
    action = gesture(stroke, width, pressure_offset, lean_magnitude)
    if sampling > 1:
        doc = regrid(dict(doc, actions=[action, *receivers]), doc["canvas"]["pixels_per_unit"] * sampling)
        action, *receivers = doc["actions"]
    sample_rect = tuple(value * sampling for value in rect)
    with Engine(doc) as brush:
        start(brush, load, "Wipe left", charge)
        trace, rgb = observe(brush, action, sample_rect, width * sampling)
        depth = np.asarray(brush.surface("amount", sample_rect)).reshape(sample_rect[3], sample_rect[2])
        depth *= brush.config["canvas"]["ground_map"]["paint_unit_um"]
        if sampling > 1:
            depth = depth.reshape(rect[3], sampling, rect[2], sampling).mean(axis=(1, 3))
            rgb = np.asarray(Image.fromarray(rgb).resize(rect[2:], Image.Resampling.BOX))
        bounds = phases(rgb, depth, span, width, scale)
        prints = [pull(brush, followup, (0, i * 100 * sampling, 300 * sampling, 100 * sampling))[0]
                  for i, followup in enumerate(receivers, 1)]
        balance = brush.stats()["balance_error"]
    late = bounds["late"]
    return dict(pressure_offset=pressure_offset, lean=lean_magnitude, input_stock=charge,
                gross=trace["gross"], support=trace["supported_count_range"], balance=balance,
                pressure_moved=trace["pressure_moved"], rgb_sha256=trace["rgb_sha256"],
                late_footprint=late["center_range"], late_mean_um=late["whole"]["mean"],
                strong_color=late["translated_chroma"]["strong_75"], final=trace["final"],
                as_laid=trace["direct"], late_transfer=trace["late_transfer_volume"],
                prints=prints), rgb


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, default=OUT)
    resolution = p.add_mutually_exclusive_group()
    resolution.add_argument("--fine", action="store_true")
    resolution.add_argument("--grid", action="store_true")
    args = p.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    rows = []
    refinement = args.fine or args.grid
    support_names = ("prepared",) if refinement else ("prepared", "smooth")
    sampling = 2 if args.grid else 1
    with kernel("", FINE) if args.fine else nullcontext():
        for support in support_names:
            context = setup(support, True)
            cases = [(0., amplitude) for amplitude in AMPLITUDES]
            if support == "prepared" and not refinement:
                cases += [(-.25, 0.), (-.25, .98)]
            width_px = context[6][2]
            plate = Image.new("RGB", (width_px, 95 * len(cases)), "#fffdfa")
            labels = ImageDraw.Draw(plate)
            for i, (pressure, lean) in enumerate(cases):
                row, rgb = compare(context, pressure, lean, sampling)
                rows.append(dict(ground=support, **row))
                y = i * 95
                labels.text((8, y + 3), f"Pressure offset {pressure:+.2f}, alternating lean {lean:.2f}", fill="black")
                plate.paste(Image.fromarray(rgb[13:88]), (0, y + 18))
            if not refinement:
                plate.save(args.output / f"{support}.png")
    name = "fine.json" if args.fine else "grid.json" if args.grid else "comparison.json"
    save(args.output / name, dict(kernel=NATIVE_ID, pitch_um=50 / sampling, finer_movement=args.fine, rows=rows))


if __name__ == "__main__":
    main()
