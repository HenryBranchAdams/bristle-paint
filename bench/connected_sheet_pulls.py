"""Compare moving-sheet transfer across three clean pulls from one charge."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from coat_pulses import FINE
from connected_sheet import ABI, HOOKS, configure
from group_release_replay import profile
from material_grid import regrid
from prepared_ground import geometry
from relief_displacement import kernel
from terminal_lift import digest, donor_balance, routes, trace
from wet_tile import Engine, NATIVE_ID, ROOT


# Time, x, center-relative y, pressure, in-plane rotation, lean.
POSES = (
    (0, 34, -9, 0., 82, -.18),
    (55, 59, -8, .61, 82, -.18),
    (335, 171, -2, .69, 84, -.16),
    (715, 335, -1, .69, 84, -.16),
    (865, 394, 2, .63, 81, -.12),
    (955, 425, 10, .30, 54, .16),
    (1065, 465, 26, 0., 42, .28),
)
CENTERS = (43, 137, 231)
LIFT_START_MS, LIFT_START_X = POSES[-3][:2]
MODES = {0: "Stock", 2: "Narrower footprint", 3: "Connected and narrower",
         8: "Current-pass film limit", 16: "Mobile film limit"}


def study(starter, support, charge):
    doc = geometry(starter, support, large=True)
    doc.pop("leveling", None)
    doc["brushes"]["flat"] = 48
    profile(doc)
    actions = [dict(op="load", brush="flat", amount=charge, color="#244e7a", tracer=1,
                    tip_fraction=1, coat_fraction=.15)]
    if charge == .18:
        actions.append(dict(op="wipe", brush="flat", range=[.48, 1.], feather=.06, fraction=.45))
    for center in CENTERS:
        points = [[ms, x, center + y, pressure, yaw, lean]
                  for ms, x, y, pressure, yaw, lean in POSES]
        actions.append(dict(op="stroke", brush="flat", points=points))
    doc["actions"] = actions
    return doc


def extent(depth, limit_um, pitch_mm):
    counts = (depth >= limit_um).sum(axis=0)
    columns = np.flatnonzero(counts >= round(.10 / pitch_mm))
    sites = int(counts.sum())
    return dict(area_px=sites, area_mm2=sites * pitch_mm**2,
                ending_mm=float(columns[-1] * pitch_mm) if len(columns) else None,
                max_width_mm=float(counts.max() * pitch_mm))


def measure(brush, action, crop, pitch_mm, tail_start):
    assert not np.asarray(brush.surface("amount", crop)).any()
    transfers = trace(brush, action, None)
    assert not np.any(transfers["kind"] == 0), "the next pull must be on clean ground"
    measured = brush.stats()
    stroke, tracer = measured["last_stroke"], measured["tracer"]
    exchanged = routes(transfers)
    assert abs(sum(exchanged["volume"].values()) - stroke["deposited"]) < .002
    assert abs(sum(exchanged["donor"].values()) - tracer["last_deposited"]) < .001
    residual = donor_balance(brush)
    assert max(abs(measured["balance_error"]), abs(residual)) < .002
    _, _, width, height = crop
    depth = np.asarray(brush.surface("amount", crop)).reshape(height, width)
    depth_um = depth * brush.config["canvas"]["ground_map"]["paint_unit_um"]
    tail = depth_um[:, tail_start:]
    body = depth_um[:, tail_start // 3:2 * tail_start // 3]
    rgb = brush.pixels(crop)[2]
    observed = dict(
        gross=stroke["deposited"], tagged=tracer["last_deposited"],
        remaining=measured["brushes"]["flat"]["load"], stores=brush.brush_inventory("flat")["stores"],
        film_routes_during_lift=routes(transfers[transfers["ms"] > LIFT_START_MS]),
        peeling_sheet_sources=stroke["peeling_sheet_sources"],
        displaced=stroke["displaced_volume"], paint_balance=measured["balance_error"], donor_balance=residual,
        terminal_fixed_1um=extent(tail, 1, pitch_mm), terminal_fixed_5um=extent(tail, 5, pitch_mm),
        whole_1um=extent(depth_um, 1, pitch_mm),
        body_5um_coverage=float((body >= 5).mean()), body_mean_height_um=float(body.mean()),
        decoded_rgb_sha256=digest(rgb),
    )
    color = Image.frombytes("RGB", (width, height), rgb)
    heightmap = Image.fromarray(np.uint8(255 * np.clip(depth_um / 12, 0, 1))).convert("RGB")
    return observed, (color, heightmap)


def pull_series(doc, mode, first_only):
    strokes = doc["actions"][-3:]
    scale = doc["canvas"]["pixels_per_unit"] // 4
    pitch_mm = doc["canvas"]["ground_map"]["mm_per_unit"] / doc["canvas"]["pixels_per_unit"]
    readouts, images = [], []
    with Engine(doc) as brush:
        for action in doc["actions"][:-3]:
            brush.apply(action)
        initial = dict(hair_sha256=digest(brush.hair_states("flat")), stores=brush.brush_inventory("flat")["stores"])
        for i, (stroke, center) in enumerate(zip(strokes, CENTERS, strict=True)):
            active = mode if not first_only or i == 0 else 0
            brush.lib.bp_trial_connected_sheet(brush.handle, active, 0.)
            crop = (0, (center - 42) * scale, 523 * scale, 93 * scale)
            observed, image_pair = measure(brush, stroke, crop, pitch_mm, LIFT_START_X * scale)
            readouts.append(observed)
            images.append(image_pair)
    return dict(initial=initial, pulls=readouts), images


def native_strip(output, mode, first_only, comparisons):
    tile_width, height = 150, 93
    stride = 2 * tile_width + 23
    row_height = height + 36
    board = Image.new("RGB", (len(CENTERS) * stride + 8, 2 * len(comparisons) * row_height + 8), "#f8f5ef")
    draw = ImageDraw.Draw(board)
    for group, (charge, stock_rows, trial_rows) in enumerate(comparisons):
        label = "18% charge then selective wipe" if charge == .18 else "Fresh 82% charge"
        for layer, channel in enumerate(("Color", "Height (0 to 12 microns)")):
            y = (2 * group + layer) * row_height + 4
            for i, (stock, trial) in enumerate(zip(stock_rows, trial_rows, strict=True)):
                left = i * stride + 5
                draw.text((left, y), f"Pull {i+1} / {label} / {channel}", fill="#302a26")
                title = "Stock receiver" if first_only and i else MODES[mode]
                for k, (pair, name) in enumerate(((stock, "Stock"), (trial, title))):
                    x = left + k * (tile_width + 5)
                    draw.text((x, y + 14), name, fill="#53483a")
                    board.paste(pair[layer].crop((350, 0, 500, height)), (x, y + 28))
    board.save(output / "native-strip.png")


def run(output, mode, full, first_only):
    starter = json.loads((ROOT / "studies/artist-flat.json").read_text())
    samplings = [(50, False, ("prepared", "smooth"))]
    if full:
        samplings.extend(((25, False, ("prepared",)), (50, True, ("prepared",))))
    rows, comparisons = [], []
    for pitch_um, half_step, supports in samplings:
        with kernel(ABI, [*HOOKS, *(FINE if half_step else [])]) as lib:
            configure(lib)
            for support in supports:
                for charge in (.18, .82):
                    doc = study(starter, support, charge)
                    if pitch_um == 25:
                        doc = regrid(doc, 8)
                    stock, stock_images = pull_series(doc, 0, False)
                    trial, trial_images = pull_series(doc, mode, first_only)
                    assert stock["initial"] == trial["initial"]
                    rows.append(dict(support=support, charge=charge, pitch_um=pitch_um, half_movement=half_step,
                                     stock=stock, trial=trial))
                    if support == "prepared" and pitch_um == 50 and not half_step:
                        comparisons.append((charge, stock_images, trial_images))
                    print(support, charge, pitch_um, "half step" if half_step else "normal step",
                          [round(r["gross"], 2) for r in stock["pulls"]],
                          [round(r["gross"], 2) for r in trial["pulls"]], flush=True)
    output.mkdir(parents=True, exist_ok=True)
    result = dict(native=NATIVE_ID, mode=mode, effect=MODES[mode], candidate_first_pull_only=first_only,
                  gesture=list(POSES), centers_at_50um=CENTERS, terminal_window_from_x_mm=19.7,
                  endpoint_minimum_transverse_film_mm=.10, rows=rows)
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    native_strip(output, mode, first_only, comparisons)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--mode", type=int, choices=[m for m in MODES if m], default=8)
    parser.add_argument("--full", action="store_true", help="also check finer movement and 25 micron sampling")
    parser.add_argument("--first-only", action="store_true", help="use unmodified transfer on the two receiver pulls")
    args = parser.parse_args()
    run(args.output, args.mode, args.full, args.first_only)
