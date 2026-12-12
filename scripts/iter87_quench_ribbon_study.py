#!/usr/bin/env python3
"""Iteration 87 matched ribbon study: The Quench Below Midnight.

Compares grid-seeded correction against connected mask-clipped ribbons on the
same diagonal incandescent blade while holding every other physical paint
operation fixed.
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

from diagnostics import audit_painting, benchmark_painting
from engine import Engine
from oil_optics import GGXPanelRelighter
from planner import (
    PlannerResolution,
    compute_edge_and_tangents,
    connected_ribbon_fill_pass,
    impasto_crest_pass,
    normalized_region_pass,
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
    quench_glow = np.exp(-((x - 0.46) / 0.42) ** 2 - ((y - 0.69) / 0.30) ** 2)
    ref = np.stack([
        8.0 + 43.0 * quench_glow,
        13.0 + 16.0 * quench_glow,
        23.0 + 9.0 * quench_glow,
    ], axis=-1)

    trough = (y > 0.70) & (y < 0.88) & (x > 0.08) & (x < 0.91)
    rim = (y > 0.69) & (y < 0.735) & (x > 0.06) & (x < 0.94)
    trough |= rim
    steel = np.clip(1.0 - y, 0.0, 1.0)
    ref[..., 0] = np.where(trough, 34.0 + 35.0 * steel, ref[..., 0])
    ref[..., 1] = np.where(trough, 48.0 + 42.0 * steel, ref[..., 1])
    ref[..., 2] = np.where(trough, 64.0 + 52.0 * steel, ref[..., 2])
    ref[rim] += np.array([37.0, 42.0, 48.0])

    water = (y > 0.715) & (y < 0.79) & (x > 0.10) & (x < 0.89)
    wave = 0.018 * np.sin(x * 55.0) + 0.009 * np.sin(x * 113.0 + 0.8)
    water &= y < 0.755 + wave
    ref[water] = [38.0, 86.0, 112.0]
    water_glint = water & (np.abs(y - (0.738 + wave)) < 0.004)
    ref[water_glint] = [158.0, 194.0, 207.0]

    x0, y0, x1, y1 = 0.76, 0.13, 0.43, 0.74
    blade_d = segment_distance(x, y, x0, y0, x1, y1)
    blade = blade_d < 0.030
    blade_core = blade_d < 0.010
    ref[blade] = [232.0, 59.0, 13.0]
    ref[blade_core] = [255.0, 196.0, 62.0]
    blade_edge = blade & (blade_d > 0.022)
    ref[blade_edge] = [111.0, 30.0, 19.0]

    hilt_d = segment_distance(x, y, 0.70, 0.15, 0.84, 0.23)
    hilt = hilt_d < 0.018
    grip_d = segment_distance(x, y, 0.80, 0.11, 0.89, 0.05)
    grip = grip_d < 0.025
    ref[hilt] = [158.0, 112.0, 48.0]
    ref[grip] = [65.0, 34.0, 27.0]

    steam = np.zeros((h, w), dtype=bool)
    for sx, sy, ex, ey, radius in (
        (0.42, 0.72, 0.27, 0.45, 0.018),
        (0.45, 0.71, 0.51, 0.38, 0.021),
        (0.48, 0.72, 0.68, 0.48, 0.017),
    ):
        steam |= segment_distance(x, y, sx, sy, ex, ey) < radius
    steam &= ~blade
    ref[steam] = 0.62 * ref[steam] + 0.38 * np.array([156.0, 176.0, 190.0])

    sparks = np.zeros((h, w), dtype=bool)
    for sx, sy, ex, ey in (
        (0.43, 0.70, 0.28, 0.61), (0.44, 0.70, 0.35, 0.54),
        (0.46, 0.70, 0.60, 0.58), (0.47, 0.69, 0.66, 0.65),
    ):
        sparks |= segment_distance(x, y, sx, sy, ex, ey) < 0.0028
    ref[sparks] = [255.0, 172.0, 42.0]

    ref = np.clip(ref, 0.0, 255.0).astype(np.float32)
    focal = blade | hilt | grip | water_glint | sparks
    backdrop = ~(trough | blade | hilt | grip | steam | sparks)
    return ref, {
        "trough": trough.astype(np.float32),
        "water": water.astype(np.float32),
        "blade": blade.astype(np.float32),
        "blade_core": blade_core.astype(np.float32),
        "hardware": (hilt | grip).astype(np.float32),
        "steam": steam.astype(np.float32),
        "sparks": sparks.astype(np.float32),
        "focal": focal.astype(np.float32),
        "backdrop": backdrop.astype(np.float32),
    }


def make_document(w: int, h: int, res: PlannerResolution):
    doc = json.loads((ROOT / "engine/materials/studio-oil.json").read_text())
    doc["canvas"]["ground_map"]["height_um_f32le"] = b64encode(
        (ROOT / "engine/materials/studio-ground.f32le").read_bytes()
    ).decode("ascii")
    brushes = res.brushes({
        "wash_flat": 44.0, "chisel_16": 16.0, "chisel_8": 8.0,
        "chisel_5": 5.0, "rigger_2": 2.0,
    })
    studio_setup.apply_setup(doc, {
        "canvas": {"width": w, "height": h, "paper": "#09101c", "smooth_ground": True},
        "brushes": brushes,
        "brush_heads": {name: ("liner-v1" if name == "rigger_2" else "oil-flat-v3") for name in brushes},
        "brush_profiles": {name: "compliant-dense-v1" for name in brushes},
        "tools": {
            "knife_detail": {
                "kind": "knife", "width": res.px(8.0), "depth": res.px(16.0), "capacity": 450.0,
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


def blade_ladder_energy(rgb: np.ndarray, mask: np.ndarray):
    lum = np.mean(rgb, axis=2).astype(np.float32)
    gx, gy = sobel(lum, axis=1) / 8.0, sobel(lum, axis=0) / 8.0
    axis = np.array([-0.33, 0.61], dtype=np.float32)
    axis /= np.linalg.norm(axis)
    normal = np.array([-axis[1], axis[0]], dtype=np.float32)
    along = np.abs(gx * axis[0] + gy * axis[1])[mask]
    across = np.abs(gx * normal[0] + gy * normal[1])[mask]
    return float(np.mean(along) / (np.mean(along) + np.mean(across) + 1e-6))


def paint_arm(w: int, h: int, out: Path, use_ribbons: bool):
    res = PlannerResolution(w, h)
    ref, masks = make_reference(w, h)
    edge, tx, ty = compute_edge_and_tangents(ref)
    counts = {}
    started = time.perf_counter()
    with Engine(make_document(w, h, res)) as eng:
        counts["ground"] = organic_backdrop_pass(
            eng, ref, "wash_flat", weight_map=masks["backdrop"], min_weight=0.10,
            fast_native=True, sweeping_curtain=True,
            native_width_px=res.px(88.0), native_depth_um=23.0,
            rng_seed=870,
        )

        for path, color, width in (
            ([(0.07*w, 0.72*h), (0.93*w, 0.72*h)], "#657583", 48.0),
            ([(0.09*w, 0.80*h), (0.91*w, 0.80*h)], "#344b60", 142.0),
            ([(0.11*w, 0.74*h), (0.89*w, 0.745*h)], "#286079", 54.0),
            ([(0.76*w, 0.13*h), (0.43*w, 0.74*h)], "#9b2d14", 42.0),
            ([(0.70*w, 0.15*h), (0.84*w, 0.23*h)], "#9f7739", 22.0),
            ([(0.80*w, 0.11*h), (0.89*w, 0.05*h)], "#43241e", 30.0),
        ):
            eng.broad_wash_stroke(
                path, color, width_px=res.px(width), depth_um=29.0,
                opacity=0.91, bristle_rib_strength=0.16, seed=8750,
            )
        counts["connected_blockin"] = 6

        counts["trough_planes"] = planar_shape_pass(
            eng, ref, edge, tx, ty, brush="chisel_16", weight_map=masks["trough"],
            brush_width_px=res.px(16.0), grid_step=res.step(18), max_strokes=80,
            min_len_px=res.px(20.0), max_len_px=res.px(86.0), step_px=res.px(3.0),
            planar_angle_deg=0.0, rng_seed=871,
        )

        if use_ribbons:
            counts["blade"] = connected_ribbon_fill_pass(
                eng, ref, "chisel_8", masks["blade"],
                brush_width_px=res.px(8.0), step_px=res.px(3.0),
                min_len_px=res.px(44.0), max_strokes=22,
            )
        else:
            counts["blade"] = normalized_region_pass(
                eng, ref, edge, tx, ty, "chisel_8", masks["blade"],
                brush_width_px=res.px(8.0), grid_step=res.step(7), max_steps=17,
                step_px=res.px(2.6), min_steps=4, max_strokes=90,
                full_coverage=True, color_tol=52.0, rng_seed=872,
            )
        eng.soft_mop_stroke(
            [(0.755*w, 0.14*h), (0.60*w, 0.42*h), (0.435*w, 0.735*h)],
            radius_px=res.px(4.8), strength=0.13, ridge_leveling=0.04,
        )
        counts["blade_unify"] = 1

        counts["hardware"] = connected_ribbon_fill_pass(
            eng, ref, "chisel_5", masks["hardware"],
            brush_width_px=res.px(5.0), step_px=res.px(2.4),
            min_len_px=res.px(24.0), min_elongation=2.2, max_strokes=10,
        )
        for sx, sy, mx, my, ex, ey in (
            (0.42, 0.72, 0.34, 0.60, 0.27, 0.45),
            (0.45, 0.71, 0.48, 0.55, 0.51, 0.38),
            (0.48, 0.72, 0.58, 0.59, 0.68, 0.48),
        ):
            path = [(sx*w, sy*h), (mx*w, my*h), (ex*w, ey*h)]
            eng.broad_wash_stroke(
                path, "#9ab3c5", width_px=res.px(22.0), depth_um=9.0,
                opacity=0.24, bristle_rib_strength=0.08,
                seed=int(8800 + sx * 1000),
            )
            eng.soft_mop_stroke(
                path, radius_px=res.px(9.0), strength=0.16, ridge_leveling=0.05,
            )
        counts["steam_scumble"] = 6
        counts["blade_impasto"] = impasto_crest_pass(
            eng, ref, edge, tx, ty, masks["blade_core"], tool="knife_detail",
            blade_width_px=res.px(8.0), n_rounds=1, strokes_per_round=30,
            min_len_px=res.px(16.0), max_len_px=res.px(72.0), step_px=res.px(2.2),
            min_depth_um=145.0, stack_passes=1, rng_seed=873,
        )
        for i, (sx, sy, ex, ey) in enumerate((
            (0.43, 0.70, 0.28, 0.61), (0.44, 0.70, 0.35, 0.54),
            (0.46, 0.70, 0.60, 0.58), (0.47, 0.69, 0.66, 0.65),
        )):
            eng.broad_wash_stroke(
                [(sx*w, sy*h), (ex*w, ey*h)], "#ffad31",
                width_px=res.px(2.0), depth_um=38.0, opacity=0.97,
                bristle_rib_strength=0.0, seed=8790 + i,
            )
        counts["sparks"] = 4

        albedo = rgb_from_engine(eng, w, h)
        depth = np.asarray(eng.surface("free_surface_um"), dtype=np.float32).reshape(h, w)
        roughness = np.asarray(eng.surface("roughness"), dtype=np.float32).reshape(h, w)

    hero = GGXPanelRelighter(albedo, depth, 170.0).render(142.0, 29.0)
    Image.fromarray(albedo).save(out / "final_albedo.png")
    Image.fromarray(hero).save(out / "final_hero.png")
    save_crop(hero, out / "macro_blade.png", (0.35, 0.08, 0.82, 0.76))
    save_crop(hero, out / "macro_quench.png", (0.18, 0.52, 0.72, 0.82))
    blade = masks["blade"] > 0.25
    metrics = {
        "mode": "connected_ribbons" if use_ribbons else "grid_seeded",
        "resolution": [w, h],
        "stroke_counts": counts,
        "stroke_total": int(sum(counts.values())),
        "elapsed_sec": time.perf_counter() - started,
        "blade_rmse": float(np.sqrt(np.mean((albedo[blade].astype(np.float32) - ref[blade]) ** 2))),
        "blade_ladder_energy": blade_ladder_energy(albedo, blade),
        "audit": audit_painting(
            albedo, depth, ref,
            {"trough": masks["trough"], "blade": masks["blade"], "hardware": masks["hardware"]},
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
    parser.add_argument("--output", type=Path, default=ROOT / "work/iter87-quench")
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
        "iteration": 87,
        "title": "The Quench Below Midnight",
        "baseline": old,
        "candidate": new,
        "delta": {
            "blade_rmse_pct": (new["blade_rmse"] / old["blade_rmse"] - 1.0) * 100.0,
            "blade_ladder_pct": (new["blade_ladder_energy"] / old["blade_ladder_energy"] - 1.0) * 100.0,
            "runtime_pct": (new["elapsed_sec"] / old["elapsed_sec"] - 1.0) * 100.0,
            "stroke_count": new["stroke_total"] - old["stroke_total"],
        },
    }
    (out / "comparison.json").write_text(json.dumps(comparison, indent=2))
    print(json.dumps(comparison, indent=2))


if __name__ == "__main__":
    main()
