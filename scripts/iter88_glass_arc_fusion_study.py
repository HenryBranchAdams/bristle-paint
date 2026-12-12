#!/usr/bin/env python3
"""Iteration 88 matched wet-fusion study: The Glassblower's Arc.

Paints the same whipping ribbon of molten glass twice.  The control uses the
Iteration 87 connected lanes unchanged; the candidate adds only the new
mask-safe longitudinal badger-mop fusion and pressure modulation.
"""
from __future__ import annotations

import argparse
from base64 import b64encode
import json
from pathlib import Path
import sys
import time

import numpy as np
from PIL import Image
from scipy.ndimage import sobel

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))

from diagnostics import audit_painting, benchmark_painting, check_scanline_periodicity
from engine import Engine
from oil_optics import GGXPanelRelighter
from planner import (
    PlannerResolution,
    compute_edge_and_tangents,
    connected_ribbon_fill_pass,
    impasto_crest_pass,
    organic_backdrop_pass,
    planar_shape_pass,
)
import studio_setup


def segment_distance(x, y, x0, y0, x1, y1):
    dx, dy = x1 - x0, y1 - y0
    t = np.clip(((x - x0) * dx + (y - y0) * dy) / (dx * dx + dy * dy), 0.0, 1.0)
    return np.hypot(x - (x0 + t * dx), y - (y0 + t * dy))


def make_reference(w: int, h: int):
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    x, y = xx / w, yy / h
    furnace_glow = np.exp(-((x - 0.84) / 0.31) ** 2 - ((y - 0.70) / 0.24) ** 2)
    ref = np.stack([
        7.0 + 63.0 * furnace_glow,
        11.0 + 25.0 * furnace_glow,
        19.0 + 8.0 * furnace_glow,
    ], axis=-1)

    furnace = ((x - 0.88) / 0.18) ** 2 + ((y - 0.72) / 0.16) ** 2 <= 1.0
    opening = ((x - 0.86) / 0.105) ** 2 + ((y - 0.70) / 0.092) ** 2 <= 1.0
    lip = furnace & ~(((x - 0.88) / 0.145) ** 2 + ((y - 0.72) / 0.128) ** 2 <= 1.0)
    ref[furnace] = [82.0, 39.0, 24.0]
    ref[lip] = [139.0, 67.0, 30.0]
    ref[opening] = [237.0, 72.0, 12.0]
    opening_core = ((x - 0.85) / 0.055) ** 2 + ((y - 0.69) / 0.050) ** 2 <= 1.0
    ref[opening_core] = [255.0, 207.0, 68.0]

    in_arc = (x >= 0.10) & (x <= 0.84)
    t = np.clip((x - 0.10) / 0.74, 0.0, 1.0)
    center_y = 0.665 - 0.235 * np.sin(np.pi * t) + 0.020 * np.sin(2.0 * np.pi * t)
    glass_distance = np.abs(y - center_y)
    glass = in_arc & (glass_distance < 0.030)
    glass_core = in_arc & (glass_distance < 0.009)
    glass_edge = glass & (glass_distance > 0.021)
    temperature = np.clip((x - 0.10) / 0.74, 0.0, 1.0)
    ref[..., 0] = np.where(glass, 205.0 + 38.0 * temperature, ref[..., 0])
    ref[..., 1] = np.where(glass, 50.0 + 67.0 * temperature, ref[..., 1])
    ref[..., 2] = np.where(glass, 14.0 + 15.0 * temperature, ref[..., 2])
    ref[glass_edge] *= np.array([0.52, 0.43, 0.50])
    ref[glass_core] = np.stack([
        250.0 + 5.0 * temperature[glass_core],
        151.0 + 64.0 * temperature[glass_core],
        39.0 + 38.0 * temperature[glass_core],
    ], axis=-1)

    blowpipe = segment_distance(x, y, 0.10, 0.665, 0.025, 0.40) < 0.013
    forceps = segment_distance(x, y, 0.44, 0.44, 0.28, 0.20) < 0.010
    ref[blowpipe] = [119.0, 147.0, 164.0]
    ref[forceps] = [92.0, 116.0, 132.0]

    sparks = np.zeros((h, w), dtype=bool)
    for sx, sy, ex, ey in (
        (0.77, 0.61, 0.63, 0.31),
        (0.81, 0.63, 0.70, 0.22),
        (0.84, 0.62, 0.91, 0.30),
        (0.74, 0.66, 0.57, 0.51),
    ):
        sparks |= segment_distance(x, y, sx, sy, ex, ey) < 0.0024
    ref[sparks] = [255.0, 177.0, 39.0]

    ref = np.clip(ref, 0.0, 255.0).astype(np.float32)
    hardware = blowpipe | forceps
    focal = glass | opening | hardware | sparks
    backdrop = ~(furnace | glass | hardware | sparks)
    return ref, {
        "backdrop": backdrop.astype(np.float32),
        "furnace": furnace.astype(np.float32),
        "opening": opening.astype(np.float32),
        "glass": glass.astype(np.float32),
        "glass_core": glass_core.astype(np.float32),
        "hardware": hardware.astype(np.float32),
        "sparks": sparks.astype(np.float32),
        "focal": focal.astype(np.float32),
    }


def make_document(w: int, h: int, res: PlannerResolution):
    doc = json.loads((ROOT / "engine/materials/studio-oil.json").read_text())
    doc["canvas"]["ground_map"]["height_um_f32le"] = b64encode(
        (ROOT / "engine/materials/studio-ground.f32le").read_bytes()
    ).decode("ascii")
    brushes = res.brushes({
        "wash_flat": 48.0, "chisel_16": 16.0, "chisel_8": 8.0,
        "chisel_5": 5.0, "rigger_2": 2.0,
    })
    studio_setup.apply_setup(doc, {
        "canvas": {"width": w, "height": h, "paper": "#080d17", "smooth_ground": True},
        "brushes": brushes,
        "brush_heads": {
            name: ("liner-v1" if name == "rigger_2" else "oil-flat-v3")
            for name in brushes
        },
        "brush_profiles": {name: "compliant-dense-v1" for name in brushes},
        "tools": {
            "knife_detail": {
                "kind": "knife", "width": res.px(8.0),
                "depth": res.px(16.0), "capacity": 450.0,
            },
        },
    })
    return doc


def rgb_from_engine(eng, w, h):
    _, _, raw = eng.pixels(albedo=True)
    return np.frombuffer(raw, dtype=np.uint8).reshape(h, w, 3).copy()


def save_crop(image, path, box):
    h, w = image.shape[:2]
    x0, y0, x1, y1 = box
    Image.fromarray(image[int(y0*h):int(y1*h), int(x0*w):int(x1*w)]).save(path)


def transverse_comb_energy(rgb: np.ndarray, mask: np.ndarray):
    lum = np.mean(rgb, axis=2).astype(np.float32)
    gx = np.abs(sobel(lum, axis=1) / 8.0)[mask]
    gy = np.abs(sobel(lum, axis=0) / 8.0)[mask]
    return float(np.mean(gx) / (np.mean(gx) + np.mean(gy) + 1e-6))


def paint_arm(w: int, h: int, out: Path, fuse_lanes: bool):
    res = PlannerResolution(w, h)
    ref, masks = make_reference(w, h)
    edge, tx, ty = compute_edge_and_tangents(ref)
    counts = {}
    started = time.perf_counter()
    with Engine(make_document(w, h, res)) as eng:
        counts["ground"] = organic_backdrop_pass(
            eng, ref, "wash_flat", weight_map=masks["backdrop"], min_weight=0.10,
            fast_native=True, sweeping_curtain=True,
            native_width_px=res.px(92.0), native_depth_um=23.0, rng_seed=880,
        )
        for path, color, width, depth, opacity in (
            ([(0.88*w, 0.56*h), (0.88*w, 0.87*h)], "#5f2b1c", 108.0, 32.0, 0.94),
            ([(0.86*w, 0.61*h), (0.86*w, 0.79*h)], "#df4312", 62.0, 28.0, 0.91),
            ([(0.84*w, 0.65*h), (0.84*w, 0.74*h)], "#ffd050", 30.0, 27.0, 0.97),
            ([(0.10*w, 0.665*h), (0.025*w, 0.40*h)], "#718a9d", 14.0, 24.0, 0.93),
            ([(0.44*w, 0.44*h), (0.28*w, 0.20*h)], "#5c7485", 10.0, 22.0, 0.91),
        ):
            eng.broad_wash_stroke(
                path, color, width_px=res.px(width), depth_um=depth,
                opacity=opacity, bristle_rib_strength=0.12, seed=8810,
            )
        counts["connected_blockin"] = 5

        counts["furnace_planes"] = planar_shape_pass(
            eng, ref, edge, tx, ty, "chisel_16", masks["furnace"],
            brush_width_px=res.px(16.0), grid_step=res.step(18), max_strokes=72,
            min_len_px=res.px(18.0), max_len_px=res.px(58.0), step_px=res.px(3.0),
            rng_seed=881,
        )
        counts["glass"] = connected_ribbon_fill_pass(
            eng, ref, "chisel_8", masks["glass"],
            brush_width_px=res.px(8.0), step_px=res.px(3.0),
            min_len_px=res.px(40.0), min_elongation=1.45, max_strokes=24,
            fuse_lanes=fuse_lanes, fusion_radius_scale=1.45,
            fusion_strength=0.20, fusion_ridge_leveling=0.04,
            fusion_scumble_opacity=0.45, fusion_scumble_depth_um=12.0,
        )
        counts["glass_crest"] = impasto_crest_pass(
            eng, ref, edge, tx, ty, masks["glass_core"], "knife_detail",
            blade_width_px=res.px(8.0), n_rounds=1, strokes_per_round=22,
            min_len_px=res.px(14.0), max_len_px=res.px(54.0), step_px=res.px(2.2),
            min_depth_um=135.0, stack_passes=1, rng_seed=882,
        )
        for i, (sx, sy, ex, ey) in enumerate((
            (0.77, 0.61, 0.63, 0.31), (0.81, 0.63, 0.70, 0.22),
            (0.84, 0.62, 0.91, 0.30), (0.74, 0.66, 0.57, 0.51),
        )):
            eng.broad_wash_stroke(
                [(sx*w, sy*h), (ex*w, ey*h)], "#ffad2d",
                width_px=res.px(2.0), depth_um=37.0, opacity=0.96,
                bristle_rib_strength=0.0, seed=8880 + i,
            )
        counts["sparks"] = 4

        albedo = rgb_from_engine(eng, w, h)
        depth = np.asarray(eng.surface("free_surface_um"), dtype=np.float32).reshape(h, w)
        roughness = np.asarray(eng.surface("roughness"), dtype=np.float32).reshape(h, w)

    hero = GGXPanelRelighter(albedo, depth, 170.0).render(141.0, 28.0)
    Image.fromarray(albedo).save(out / "final_albedo.png")
    Image.fromarray(hero).save(out / "final_hero.png")
    save_crop(hero, out / "macro_glass.png", (0.08, 0.32, 0.86, 0.72))
    save_crop(hero, out / "macro_furnace.png", (0.66, 0.52, 1.00, 0.90))
    glass = masks["glass"] > 0.25
    metrics = {
        "mode": "fused_ribbons" if fuse_lanes else "unfused_ribbons",
        "resolution": [w, h],
        "stroke_counts": counts,
        "stroke_total": int(sum(counts.values())),
        "elapsed_sec": time.perf_counter() - started,
        "glass_rmse": float(np.sqrt(np.mean((albedo[glass].astype(np.float32) - ref[glass]) ** 2))),
        "transverse_comb_energy": transverse_comb_energy(albedo, glass),
        "glass_periodicity": check_scanline_periodicity(albedo, masks["glass"]),
        "audit": audit_painting(
            albedo, depth, ref,
            {"furnace": masks["furnace"], "glass": masks["glass"], "hardware": masks["hardware"]},
            backdrop_mask=masks["backdrop"],
        ),
        "benchmark": benchmark_painting(
            albedo, depth, ref, focal_mask=masks["focal"], roughness=roughness,
        ),
    }
    (out / "metrics.json").write_text(json.dumps(metrics, indent=2))
    return metrics


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--width", type=int, default=540)
    parser.add_argument("--height", type=int, default=960)
    parser.add_argument("--output", type=Path, default=ROOT / "work/iter88-glass-arc")
    args = parser.parse_args()
    out = args.output.resolve()
    baseline = out / "baseline"
    candidate = out / "candidate"
    baseline.mkdir(parents=True, exist_ok=True)
    candidate.mkdir(parents=True, exist_ok=True)
    ref, _ = make_reference(args.width, args.height)
    Image.fromarray(ref.astype(np.uint8)).save(out / "reference.png")
    old = paint_arm(args.width, args.height, baseline, False)
    new = paint_arm(args.width, args.height, candidate, True)
    comparison = {
        "iteration": 88,
        "title": "The Glassblower's Arc",
        "baseline": old,
        "candidate": new,
        "delta": {
            "glass_rmse_pct": (new["glass_rmse"] / old["glass_rmse"] - 1.0) * 100.0,
            "comb_energy_pct": (new["transverse_comb_energy"] / old["transverse_comb_energy"] - 1.0) * 100.0,
            "runtime_pct": (new["elapsed_sec"] / old["elapsed_sec"] - 1.0) * 100.0,
            "stroke_count": new["stroke_total"] - old["stroke_total"],
        },
    }
    (out / "comparison.json").write_text(json.dumps(comparison, indent=2))
    print(json.dumps(comparison, indent=2))


if __name__ == "__main__":
    main()
