#!/usr/bin/env python3
"""Iteration 90 matched foam study: The Flare Beneath the Breaker."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from time import perf_counter

import numpy as np
from scipy.ndimage import sobel

from study import ROOT, albedo_rgb, panel, save_crop
from seascape import constant_foam, crest, crest_path, crest_reference, sea, save_painting, tapered_foam
from planner import PlannerResolution
from diagnostics import check_scanline_periodicity


def add_flare_and_rock(eng, scale: float) -> int:
    """Place the same basalt shoulder and red emergency flare in both arms."""
    strokes = 0
    for path, color, width, depth, opacity in (
        ([(370, 820), (438, 631), (475, 791)], "#07131b", 116, 78, 0.98),
        ([(386, 802), (431, 654), (455, 785)], "#1b2c32", 57, 64, 0.93),
        ([(285, 748), (284, 675)], "#be2a18", 18, 92, 0.96),
        ([(285, 728), (284, 674)], "#ff5a20", 9, 112, 0.98),
        ([(284, 691), (284, 674)], "#ffd16d", 4, 135, 0.99),
    ):
        strokes += int(eng.broad_wash_stroke(
            np.asarray(path) * scale, color, width_px=width * scale,
            depth_um=depth, opacity=opacity, bristle_rib_strength=0.08,
            seed=9000 + strokes,
        ) > 0)
    rng = np.random.default_rng(902)
    for i in range(34):
        angle = rng.uniform(-2.80, -0.34)
        length = rng.uniform(16.0, 94.0)
        start = np.array([284.0, 677.0]) + rng.normal(0.0, 5.0, 2)
        end = start + [np.cos(angle) * length, np.sin(angle) * length]
        strokes += int(eng.broad_wash_stroke(
            np.vstack((start, end)) * scale,
            rng.choice(("#ff6d1f", "#ffc14f", "#f7dc8a")),
            width_px=rng.uniform(1.0, 3.0) * scale, depth_um=82.0,
            opacity=0.91, bristle_rib_strength=0.0, seed=9030 + i,
        ) > 0)
    return strokes


def foam_metrics(rgb: np.ndarray, path: np.ndarray, scale: float) -> dict:
    h, w = rgb.shape[:2]
    yy, xx = np.mgrid[:h, :w]
    lum = np.mean(rgb, axis=2)
    bright = lum > 150.0
    radius = 43.0 * scale

    def disk(point):
        return (xx - point[0]) ** 2 + (yy - point[1]) ** 2 < radius ** 2

    tip_mask = disk(path[0]) | disk(path[-1])
    apex_mask = disk(path[len(path) // 2])
    tip_area = int(np.count_nonzero(bright & tip_mask))
    apex_area = int(np.count_nonzero(bright & apex_mask))
    edge = np.hypot(sobel(lum.astype(np.float32), axis=0), sobel(lum.astype(np.float32), axis=1))
    return {
        "tip_bright_area": tip_area,
        "apex_bright_area": apex_area,
        "tip_to_apex_ratio": float(tip_area / max(1, apex_area)),
        "tip_edge_p95": float(np.percentile(edge[tip_mask], 95)),
    }


def paint(width: int, mode: str, out: Path) -> dict:
    height = width * 16 // 9
    res = PlannerResolution(width, height)
    scale = res.scale
    path, distance = crest_path(res)
    started = perf_counter()
    with panel(res) as eng:
        sea(eng, scale)
        crest(eng, res, *crest_reference(albedo_rgb(eng), distance))
        foam_started = perf_counter()
        foam_count = constant_foam(eng, scale) if mode == "constant" else tapered_foam(eng, res, path)
        foam_seconds = perf_counter() - foam_started
        flare_count = add_flare_and_rock(eng, scale)
        rgb = albedo_rgb(eng)
        depth = np.asarray(eng.surface("free_surface_um"), dtype=np.float32).reshape(height, width)
    paint_seconds = perf_counter() - started

    hero = save_painting(rgb, depth, out)
    save_crop(hero, out / "foam_tip.png", (0.24, 0.43, 0.52, 0.60))
    save_crop(hero, out / "flare.png", (0.39, 0.57, 0.65, 0.78))
    save_crop(hero, out / "sky.png", (0.05, 0.14, 0.33, 0.27))
    result = {
        "iteration": 90,
        "title": "The Flare Beneath the Breaker",
        "mode": mode,
        "resolution": [width, height],
        "foam_strokes": foam_count,
        "flare_strokes": flare_count,
        "paint_seconds": paint_seconds,
        "foam_seconds": foam_seconds,
        **foam_metrics(hero, path, scale),
        "scanline": check_scanline_periodicity(hero),
        "sha256": hashlib.sha256(hero.tobytes()).hexdigest(),
    }
    (out / "metrics.json").write_text(json.dumps(result, indent=2))
    print(json.dumps(result), flush=True)
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--width", type=int, default=540)
    parser.add_argument("--mode", choices=("constant", "tapered", "both"), default="both")
    parser.add_argument("--output", type=Path, default=ROOT / "work" / "iter90-foam")
    args = parser.parse_args()
    modes = ("constant", "tapered") if args.mode == "both" else (args.mode,)
    results = [paint(args.width, mode, args.output / f"{args.width}" / mode) for mode in modes]
    if len(results) == 2:
        comparison = {
            "tip_area_pct": 100.0 * (results[1]["tip_bright_area"] / results[0]["tip_bright_area"] - 1.0),
            "apex_area_pct": 100.0 * (results[1]["apex_bright_area"] / results[0]["apex_bright_area"] - 1.0),
            "tip_ratio_pct": 100.0 * (results[1]["tip_to_apex_ratio"] / results[0]["tip_to_apex_ratio"] - 1.0),
            "foam_runtime_pct": 100.0 * (results[1]["foam_seconds"] / results[0]["foam_seconds"] - 1.0),
        }
        (args.output / f"{args.width}" / "comparison.json").write_text(json.dumps(comparison, indent=2))
        print(json.dumps(comparison), flush=True)


if __name__ == "__main__":
    main()
