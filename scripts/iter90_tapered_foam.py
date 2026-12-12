#!/usr/bin/env python3
"""Iteration 90 matched foam study: The Flare Beneath the Breaker."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys
from time import perf_counter

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import distance_transform_edt, sobel

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))
sys.path.insert(0, str(ROOT / "scripts"))

from diagnostics import check_scanline_periodicity
from engine import Engine
from oil_optics import GGXPanelRelighter
from planner import PlannerResolution, connected_ribbon_fill_pass, curvature_tapered_foam_pass
from iter89_breaker import foam as constant_foam
from iter89_breaker import lip, make_document, rgb_from_engine, save_crop, sea


FOAM_COLORS = ("#4e9293", "#80b9ae", "#bddecb", "#fff1c8", "#ffe7ba")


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
    path = np.column_stack(lip(np.linspace(0.0, 1.0, 500))) * scale
    line = Image.new("L", (width, height))
    ImageDraw.Draw(line).line(list(map(tuple, path)), fill=1, width=1)
    distance = distance_transform_edt(np.asarray(line) == 0) / scale
    mask = distance < 19.0
    started = perf_counter()
    with Engine(make_document(width, height, res)) as eng:
        sea(eng, scale)
        underpaint = rgb_from_engine(eng, width, height)
        ref = underpaint.astype(np.float32)
        ref[mask] = np.array([225.0, 234.0, 207.0]) - distance[mask, None] * [5.0, 3.0, 2.0]
        connected_ribbon_fill_pass(
            eng, ref, "chisel_8", mask, brush_width_px=res.px(8.0), step_px=res.px(2.0),
            min_len_px=res.px(28.0), min_elongation=1.15, edge_clearance=0.50,
            lane_spacing=0.35, trace_curve=True,
        )
        foam_started = perf_counter()
        if mode == "constant":
            constant_foam(eng, scale)
            foam_count = 540
        else:
            foam_count = curvature_tapered_foam_pass(
                eng, path, FOAM_COLORS, n_strokes=540,
                width_px=res.px(9.0), length_px=res.px(22.0),
                depth_um=115.0, opacity=0.81, tip_fraction=0.20,
                curvature_gain=0.62, normal_jitter_px=res.px(13.0), rng_seed=891,
            )
        foam_seconds = perf_counter() - foam_started
        flare_count = add_flare_and_rock(eng, scale)
        rgb = rgb_from_engine(eng, width, height)
        depth = np.asarray(eng.surface("free_surface_um"), dtype=np.float32).reshape(height, width)
    paint_seconds = perf_counter() - started

    hero = GGXPanelRelighter(rgb, depth, 170.0).render(132.0, 31.0)
    out.mkdir(parents=True, exist_ok=True)
    Image.fromarray(hero).save(out / "painting.png")
    Image.fromarray(hero).resize((540, 960), Image.Resampling.LANCZOS).save(out / "preview.png")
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
