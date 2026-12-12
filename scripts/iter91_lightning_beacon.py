#!/usr/bin/env python3
"""Iteration 91 matched atmosphere study: The Beacon Between Three Strikes."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys
from time import perf_counter

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import distance_transform_edt, gaussian_filter, sobel

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))
sys.path.insert(0, str(ROOT / "scripts"))

from diagnostics import check_scanline_periodicity
from engine import Engine
from oil_optics import GGXPanelRelighter
from planner import (
    PlannerResolution,
    atmospheric_crossgrain_pass,
    connected_ribbon_fill_pass,
    curvature_tapered_foam_pass,
)
from iter89_breaker import lip, make_document, rgb_from_engine, save_crop, sea
from iter90_tapered_foam import FOAM_COLORS


def add_beacon_and_lightning(eng, scale: float) -> int:
    """Paint the same storm-battered beacon and three strikes in both arms."""
    strokes = 0

    def wash(points, color, width, depth, opacity=0.90, rib=0.08, seed=0):
        nonlocal strokes
        strokes += int(eng.broad_wash_stroke(
            np.asarray(points) * scale, color, width_px=max(1.0, width * scale),
            depth_um=depth, opacity=opacity, bristle_rib_strength=rib,
            seed=9110 + seed,
        ) > 0)

    # Wet basalt tower, lantern, and one warm beam fighting across the squall.
    wash([(444, 859), (432, 675), (428, 566)], "#07141d", 98, 82, 0.98, seed=1)
    wash([(420, 845), (420, 687), (426, 570)], "#18333d", 38, 64, 0.88, seed=2)
    wash([(466, 835), (449, 688), (438, 570)], "#020b13", 31, 74, 0.96, seed=3)
    wash([(391, 577), (430, 557), (469, 579)], "#13232b", 24, 90, 0.97, seed=4)
    wash([(404, 558), (431, 548), (457, 559)], "#f5bf58", 19, 112, 0.92, seed=5)
    wash([(432, 553), (350, 521), (252, 493)], "#f7d581", 19, 44, 0.18, 0.02, 6)
    wash([(432, 554), (349, 524), (255, 500)], "#fff1ae", 6, 78, 0.44, 0.00, 7)

    rng = np.random.default_rng(911)
    roots = ((118.0, 18.0, 193.0, 342.0), (302.0, -22.0, 281.0, 381.0),
             (492.0, 44.0, 408.0, 437.0))
    for strike, (x0, y0, x1, y1) in enumerate(roots):
        knots = [np.array([x0, y0])]
        for step in range(1, 9):
            t = step / 8.0
            point = np.array([x0 + (x1 - x0) * t, y0 + (y1 - y0) * t])
            point += [rng.normal(0.0, 13.0), rng.normal(0.0, 4.0)]
            knots.append(point)
        wash(knots, "#d5e5ff", 5.2, 108, 0.92, 0.00, 20 + strike)
        wash(knots, "#fff4c9", 1.7, 142, 0.99, 0.00, 30 + strike)
        for branch in range(5):
            start_i = int(rng.integers(2, 7))
            start = knots[start_i]
            side = -1.0 if branch % 2 else 1.0
            end = start + [side * rng.uniform(20.0, 66.0), rng.uniform(25.0, 72.0)]
            mid = 0.5 * (start + end) + [rng.normal(0.0, 8.0), rng.normal(0.0, 4.0)]
            wash([start, mid, end], "#bfd3f2", rng.uniform(0.8, 2.2), 92,
                 rng.uniform(0.58, 0.86), 0.00, 100 + strike * 10 + branch)
    return strokes


def sky_metrics(rgb: np.ndarray, scale: float) -> dict:
    y0, y1 = int(48 * scale), int(365 * scale)
    x0, x1 = int(28 * scale), int(512 * scale)
    crop = rgb[y0:y1, x0:x1].astype(np.float32).mean(axis=2)
    high = crop - gaussian_filter(crop, sigma=max(1.0, 3.0 * scale))
    gx = float(np.mean(np.abs(sobel(high, axis=1))))
    gy = float(np.mean(np.abs(sobel(high, axis=0))))
    total = max(1e-6, gx + gy)
    return {
        "sky_horizontal_rib_energy": gy,
        "sky_crossgrain_energy": gx,
        "sky_horizontal_share": gy / total,
        "sky_directional_bias": abs(gy - gx) / total,
        "sky_high_frequency_rms": float(np.sqrt(np.mean(high * high))),
        "sky_mean_luma": float(crop.mean()),
    }


def paint(width: int, mode: str, out: Path) -> tuple[dict, np.ndarray]:
    height = width * 16 // 9
    res = PlannerResolution(width, height)
    scale = res.scale
    path = np.column_stack(lip(np.linspace(0.0, 1.0, 500))) * scale
    line = Image.new("L", (width, height))
    ImageDraw.Draw(line).line(list(map(tuple, path)), fill=1, width=1)
    distance = distance_transform_edt(np.asarray(line) == 0) / scale
    crest_mask = distance < 19.0
    started = perf_counter()
    crossgrain_count = 0
    with Engine(make_document(width, height, res)) as eng:
        sea(eng, scale)
        if mode == "crossgrain":
            sky_ref = rgb_from_engine(eng, width, height)
            sky_mask = np.zeros((height, width), dtype=np.float32)
            margin = int(round(res.px(24.0)))
            sky_mask[margin:int(round(res.px(405.0))), margin:-margin] = 1.0
            crossgrain_count = atmospheric_crossgrain_pass(
                eng, sky_ref, sky_mask, n_strokes=72,
                base_width_px=res.px(34.0),
                length_range=(res.px(78.0), res.px(178.0)),
                cross_angle_deg=(9.0, 29.0), depth_um=24.0,
                opacity=0.14, mop_strength=0.25,
                rng_seed=911,
            )

        sky_state = rgb_from_engine(eng, width, height)

        underpaint = sky_state
        ref = underpaint.astype(np.float32)
        ref[crest_mask] = np.array([225.0, 234.0, 207.0]) - distance[crest_mask, None] * [5.0, 3.0, 2.0]
        connected_ribbon_fill_pass(
            eng, ref, "chisel_8", crest_mask,
            brush_width_px=res.px(8.0), step_px=res.px(2.0),
            min_len_px=res.px(28.0), min_elongation=1.15,
            edge_clearance=0.50, lane_spacing=0.35, trace_curve=True,
        )
        foam_count = curvature_tapered_foam_pass(
            eng, path, FOAM_COLORS, n_strokes=540,
            width_px=res.px(9.0), length_px=res.px(22.0),
            depth_um=115.0, opacity=0.81, tip_fraction=0.20,
            curvature_gain=0.62, normal_jitter_px=res.px(13.0), rng_seed=891,
        )
        beacon_count = add_beacon_and_lightning(eng, scale)
        rgb = rgb_from_engine(eng, width, height)
        depth = np.asarray(eng.surface("free_surface_um"), dtype=np.float32).reshape(height, width)
    paint_seconds = perf_counter() - started

    hero = GGXPanelRelighter(rgb, depth, 170.0).render(132.0, 31.0)
    out.mkdir(parents=True, exist_ok=True)
    Image.fromarray(hero).save(out / "painting.png")
    Image.fromarray(hero).resize((540, 960), Image.Resampling.LANCZOS).save(out / "preview.png")
    save_crop(hero, out / "sky.png", (0.05, 0.05, 0.95, 0.38))
    save_crop(hero, out / "beacon.png", (0.62, 0.48, 0.96, 0.92))
    save_crop(hero, out / "lightning.png", (0.12, 0.02, 0.80, 0.47))
    result = {
        "iteration": 91,
        "title": "The Beacon Between Three Strikes",
        "mode": mode,
        "resolution": [width, height],
        "crossgrain_strokes": crossgrain_count,
        "foam_strokes": foam_count,
        "beacon_strokes": beacon_count,
        "paint_seconds": paint_seconds,
        **sky_metrics(sky_state, scale),
        "scanline": check_scanline_periodicity(hero),
        "sha256": hashlib.sha256(hero.tobytes()).hexdigest(),
    }
    (out / "metrics.json").write_text(json.dumps(result, indent=2))
    print(json.dumps(result), flush=True)
    return result, hero


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--width", type=int, default=540)
    parser.add_argument("--mode", choices=("baseline", "crossgrain", "both"), default="both")
    parser.add_argument("--output", type=Path, default=ROOT / "work" / "iter91-atmosphere")
    args = parser.parse_args()
    modes = ("baseline", "crossgrain") if args.mode == "both" else (args.mode,)
    results = [paint(args.width, mode, args.output / str(args.width) / mode) for mode in modes]
    if len(results) == 2:
        baseline, candidate = results[0][0], results[1][0]
        comparison = {
            "directional_bias_pct": 100.0 * (
                candidate["sky_directional_bias"] / baseline["sky_directional_bias"] - 1.0
            ),
            "horizontal_rib_energy_pct": 100.0 * (
                candidate["sky_horizontal_rib_energy"] / baseline["sky_horizontal_rib_energy"] - 1.0
            ),
            "high_frequency_rms_pct": 100.0 * (
                candidate["sky_high_frequency_rms"] / baseline["sky_high_frequency_rms"] - 1.0
            ),
            "mean_luma_delta": candidate["sky_mean_luma"] - baseline["sky_mean_luma"],
            "runtime_pct": 100.0 * (candidate["paint_seconds"] / baseline["paint_seconds"] - 1.0),
        }
        (args.output / str(args.width) / "comparison.json").write_text(json.dumps(comparison, indent=2))
        print(json.dumps(comparison), flush=True)


if __name__ == "__main__":
    main()
