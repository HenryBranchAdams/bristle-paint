#!/usr/bin/env python3
"""Iteration 91 matched atmosphere study: The Beacon Between Three Strikes."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from time import perf_counter

import numpy as np
from scipy.ndimage import gaussian_filter, sobel

from study import ROOT, albedo_rgb, panel, save_crop
from seascape import add_beacon_and_lightning, crest, crest_path, crest_reference, sea, save_painting, sky, tapered_foam
from planner import PlannerResolution
from diagnostics import check_scanline_periodicity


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
    path, distance = crest_path(res)
    started = perf_counter()
    crossgrain_count = 0
    with panel(res) as eng:
        sea(eng, scale)
        if mode == "crossgrain":
            crossgrain_count = sky(eng, res)
        sky_state = albedo_rgb(eng)
        crest(eng, res, *crest_reference(sky_state, distance))
        foam_count = tapered_foam(eng, res, path)
        beacon_count = add_beacon_and_lightning(eng, scale)
        rgb = albedo_rgb(eng)
        depth = np.asarray(eng.surface("free_surface_um"), dtype=np.float32).reshape(height, width)
    paint_seconds = perf_counter() - started

    hero = save_painting(rgb, depth, out)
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
