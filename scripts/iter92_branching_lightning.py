#!/usr/bin/env python3
"""Iteration 92 matched lightning study: The Beacon's Last Warning."""
from __future__ import annotations

import argparse
import hashlib
import json
from time import perf_counter

import numpy as np

from study import ROOT, albedo_rgb, panel, save_crop
from seascape import add_beacon, add_beacon_and_lightning, breaker, lightning, save_painting
from planner import PlannerResolution
from diagnostics import check_scanline_periodicity


def paint(width, mode, out):
    height = width * 16 // 9
    res = PlannerResolution(width, height)
    scale = res.scale
    measured = []
    started = perf_counter()
    with panel(res) as eng:
        breaker(eng, res)
        if mode == "uniform":
            add_beacon_and_lightning(eng, scale)
        else:
            add_beacon(eng, scale)
            lightning(eng, res, lambda width, angle, generation: measured.append((width, angle, generation)))
        rgb = albedo_rgb(eng)
        depth = np.asarray(eng.surface("free_surface_um"), np.float32).reshape(height, width)
    elapsed = perf_counter() - started
    hero = save_painting(rgb, depth, out)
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
