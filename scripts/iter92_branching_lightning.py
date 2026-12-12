#!/usr/bin/env python3
"""Iteration 92 matched lightning study: The Beacon's Last Warning."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys
from time import perf_counter

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import distance_transform_edt

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))
sys.path.insert(0, str(ROOT / "scripts"))

from diagnostics import check_scanline_periodicity
from engine import Engine
from oil_optics import GGXPanelRelighter
from planner import (
    PlannerResolution, atmospheric_crossgrain_pass, connected_ribbon_fill_pass,
    curvature_tapered_foam_pass, pressure_branching_lightning_pass,
)
from iter89_breaker import lip, make_document, rgb_from_engine, save_crop, sea
from iter90_tapered_foam import FOAM_COLORS
from iter91_lightning_beacon import add_beacon_and_lightning


ROOTS = (((118, 18), (193, 342)), ((302, -22), (281, 381)), ((492, 44), (408, 437)))


def add_beacon(eng, scale):
    strokes = 0
    for seed, (points, color, width, depth, opacity) in enumerate((
        ([(444, 859), (432, 675), (428, 566)], "#07141d", 98, 82, .98),
        ([(420, 845), (420, 687), (426, 570)], "#18333d", 38, 64, .88),
        ([(466, 835), (449, 688), (438, 570)], "#020b13", 31, 74, .96),
        ([(391, 577), (430, 557), (469, 579)], "#13232b", 24, 90, .97),
        ([(404, 558), (431, 548), (457, 559)], "#f5bf58", 19, 112, .92),
        ([(432, 553), (350, 521), (252, 493)], "#f7d581", 19, 44, .18),
        ([(432, 554), (349, 524), (255, 500)], "#fff1ae", 6, 78, .44),
    )):
        strokes += int(eng.broad_wash_stroke(
            np.asarray(points) * scale, color, width_px=width * scale,
            depth_um=depth, opacity=opacity, bristle_rib_strength=.02,
            seed=9200 + seed,
        ) > 0)
    return strokes


def paint(width, mode, out):
    height = width * 16 // 9
    res = PlannerResolution(width, height)
    scale = res.scale
    path = np.column_stack(lip(np.linspace(0, 1, 500))) * scale
    line = Image.new("L", (width, height))
    ImageDraw.Draw(line).line(list(map(tuple, path)), fill=1, width=1)
    distance = distance_transform_edt(np.asarray(line) == 0) / scale
    crest = distance < 19
    measured = []
    started = perf_counter()
    with Engine(make_document(width, height, res)) as eng:
        sea(eng, scale)
        sky_ref = rgb_from_engine(eng, width, height)
        sky_mask = np.zeros((height, width), dtype=np.float32)
        margin = int(round(res.px(24)))
        sky_mask[margin:int(round(res.px(405))), margin:-margin] = 1
        atmospheric_crossgrain_pass(
            eng, sky_ref, sky_mask, n_strokes=72, base_width_px=res.px(34),
            length_range=(res.px(78), res.px(178)), cross_angle_deg=(9, 29),
            depth_um=24, opacity=.14, mop_strength=.25, rng_seed=911,
        )
        underpaint = rgb_from_engine(eng, width, height)
        ref = underpaint.astype(np.float32)
        ref[crest] = np.array([225, 234, 207]) - distance[crest, None] * [5, 3, 2]
        connected_ribbon_fill_pass(
            eng, ref, "chisel_8", crest, brush_width_px=res.px(8),
            step_px=res.px(2), min_len_px=res.px(28), min_elongation=1.15,
            edge_clearance=.50, lane_spacing=.35, trace_curve=True,
        )
        curvature_tapered_foam_pass(
            eng, path, FOAM_COLORS, n_strokes=540, width_px=res.px(9),
            length_px=res.px(22), depth_um=115, opacity=.81,
            tip_fraction=.20, curvature_gain=.62,
            normal_jitter_px=res.px(13), rng_seed=891,
        )
        if mode == "uniform":
            add_beacon_and_lightning(eng, scale)
        else:
            add_beacon(eng, scale)
            for index, (start, end) in enumerate(ROOTS):
                pressure_branching_lightning_pass(
                    eng, np.asarray(start) * scale, np.asarray(end) * scale,
                    trunk_width_px=res.px(5.2), generations=4,
                    width_decay=.55, branch_probability=.76,
                    rng_seed=922 + index,
                    on_segment=lambda width, angle, generation: measured.append(
                        (width, angle, generation)
                    ),
                )
        rgb = rgb_from_engine(eng, width, height)
        depth = np.asarray(eng.surface("free_surface_um"), np.float32).reshape(height, width)
    elapsed = perf_counter() - started
    hero = GGXPanelRelighter(rgb, depth, 170).render(132, 31)
    out.mkdir(parents=True, exist_ok=True)
    Image.fromarray(hero).save(out / "painting.png")
    Image.fromarray(hero).resize((540, 960), Image.Resampling.LANCZOS).save(out / "preview.png")
    save_crop(hero, out / "lightning.png", (.08, .01, .92, .48))
    widths = np.array([item[0] for item in measured], dtype=float)
    angles = np.array([item[1] for item in measured if item[2] > 0], dtype=float)
    hist = np.histogram((angles + np.pi) % (2 * np.pi), bins=12, range=(0, 2 * np.pi))[0]
    prob = hist[hist > 0] / max(1, hist.sum())
    metrics = {
        "iteration": 92, "title": "The Beacon's Last Warning", "mode": mode,
        "resolution": [width, height], "paint_seconds": elapsed,
        "lightning_segments": len(measured),
        "width_cv": float(widths.std() / widths.mean()) if len(widths) else 0.0,
        "branch_angle_entropy": float(-(prob * np.log2(prob)).sum()) if len(prob) else 0.0,
        "terminal_width_ratio": float(np.median(widths[-5:]) / widths.max()) if len(widths) else 1.0,
        "scanline": check_scanline_periodicity(hero),
        "sha256": hashlib.sha256(hero.tobytes()).hexdigest(),
    }
    (out / "metrics.json").write_text(json.dumps(metrics, indent=2))
    print(json.dumps(metrics), flush=True)
    return metrics


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--width", type=int, default=540)
    parser.add_argument("--mode", choices=("uniform", "branching", "both"), default="both")
    args = parser.parse_args()
    modes = ("uniform", "branching") if args.mode == "both" else (args.mode,)
    for mode in modes:
        paint(args.width, mode, ROOT / "work" / "iter92-lightning" / str(args.width) / mode)
