#!/usr/bin/env python3
"""Iteration 86 resolution-aware forge study: The Hammer's Wake.

Paints the same deterministic molten-billet composition at any 9:16 native
resolution.  All pixel-space brush and path geometry comes from a 540x960
design canvas through :class:`PlannerResolution`; stroke budgets stay fixed.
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

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))

from diagnostics import audit_painting, benchmark_painting
from engine import Engine
from oil_optics import GGXPanelRelighter
from planner import (
    PlannerResolution,
    compute_edge_and_tangents,
    impasto_crest_pass,
    normalized_region_pass,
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
    furnace = np.exp(-((x - 0.14) / 0.32) ** 2 - ((y - 0.55) / 0.31) ** 2)
    floor_glow = np.exp(-((x - 0.48) / 0.62) ** 2 - ((y - 0.78) / 0.20) ** 2)
    ref = np.stack([
        12.0 + 54.0 * furnace + 25.0 * floor_glow,
        16.0 + 22.0 * furnace + 9.0 * floor_glow,
        23.0 + 8.0 * furnace + 5.0 * floor_glow,
    ], axis=-1)

    # A massive anvil is built from connected planes rather than stamped marks.
    anvil_top = (y > 0.565) & (y < 0.655) & (x > 0.12) & (x < 0.88)
    horn = (y > 0.565) & (y < 0.635) & (x >= 0.72) & (x < 0.95) & (
        y < 0.635 - 0.18 * (x - 0.72)
    )
    waist = (y >= 0.65) & (y < 0.80) & (np.abs(x - 0.51) < 0.18 + 0.30 * (y - 0.65))
    foot = (y >= 0.79) & (y < 0.865) & (x > 0.19) & (x < 0.83)
    anvil = anvil_top | horn | waist | foot
    steel_light = np.clip(1.0 - (x - 0.19) / 0.78, 0.0, 1.0)
    ref[..., 0] = np.where(anvil, 35.0 + 48.0 * steel_light, ref[..., 0])
    ref[..., 1] = np.where(anvil, 43.0 + 48.0 * steel_light, ref[..., 1])
    ref[..., 2] = np.where(anvil, 52.0 + 49.0 * steel_light, ref[..., 2])
    top_light = anvil_top & (y < 0.592)
    ref[top_light] += np.array([34.0, 30.0, 23.0])

    billet_d = segment_distance(x, y, 0.20, 0.548, 0.78, 0.585)
    billet = billet_d < 0.035
    billet_core = billet_d < 0.014
    ref[billet] = [241.0, 69.0, 13.0]
    ref[billet_core] = [255.0, 218.0, 82.0]
    scale = billet & (np.sin(x * 94.0 + y * 37.0) > 0.72)
    ref[scale] = [119.0, 30.0, 15.0]

    # Raised hammer: one connected head and a diagonal wooden handle.
    handle_d = segment_distance(x, y, 0.49, 0.49, 0.76, 0.17)
    handle = handle_d < 0.020
    head_d = segment_distance(x, y, 0.66, 0.13, 0.86, 0.27)
    head = head_d < 0.048
    hammer = handle | head
    ref[handle] = [112.0, 59.0, 28.0]
    handle_glint = handle & (handle_d < 0.007)
    ref[handle_glint] = [205.0, 121.0, 58.0]
    ref[head] = [49.0, 59.0, 72.0]
    head_edge = head & (head_d > 0.033)
    ref[head_edge] = [112.0, 126.0, 139.0]

    sparks = np.zeros((h, w), dtype=bool)
    for sx, sy, ex, ey in (
        (0.44, 0.53, 0.31, 0.36), (0.50, 0.53, 0.46, 0.29),
        (0.56, 0.53, 0.64, 0.34), (0.60, 0.55, 0.78, 0.42),
        (0.39, 0.55, 0.23, 0.46), (0.53, 0.54, 0.57, 0.20),
    ):
        sparks |= segment_distance(x, y, sx, sy, ex, ey) < 0.0032
    ref[sparks] = [255.0, 183.0, 47.0]

    ref = np.clip(ref, 0.0, 255.0).astype(np.float32)
    focal = billet | hammer | sparks | top_light
    backdrop = ~(anvil | billet | hammer | sparks)
    return ref, {
        "anvil": anvil.astype(np.float32),
        "billet": billet.astype(np.float32),
        "hammer": hammer.astype(np.float32),
        "sparks": sparks.astype(np.float32),
        "impasto": billet_core.astype(np.float32),
        "focal": focal.astype(np.float32),
        "backdrop": backdrop.astype(np.float32),
    }


def make_document(w: int, h: int, res: PlannerResolution):
    doc = json.loads((ROOT / "engine/materials/studio-oil.json").read_text())
    doc["canvas"]["ground_map"]["height_um_f32le"] = b64encode(
        (ROOT / "engine/materials/studio-ground.f32le").read_bytes()
    ).decode("ascii")
    brushes = res.brushes({
        "wash_flat": 44.0, "chisel_16": 16.0, "chisel_10": 10.0,
        "chisel_6": 6.0, "rigger_2": 2.0,
    })
    studio_setup.apply_setup(doc, {
        "canvas": {"width": w, "height": h, "paper": "#111720", "smooth_ground": True},
        "brushes": brushes,
        "brush_heads": {name: ("liner-v1" if name == "rigger_2" else "oil-flat-v3") for name in brushes},
        "brush_profiles": {name: "compliant-dense-v1" for name in brushes},
        "tools": {
            "knife_detail": {
                "kind": "knife", "width": res.px(10.0), "depth": res.px(18.0), "capacity": 450.0,
            },
        },
    })
    return doc


def save_crop(image: np.ndarray, path: Path, box):
    h, w = image.shape[:2]
    x0, y0, x1, y1 = box
    Image.fromarray(image[int(y0*h):int(y1*h), int(x0*w):int(x1*w)]).save(path)


def paint(w: int, h: int, out: Path):
    out.mkdir(parents=True, exist_ok=True)
    res = PlannerResolution(w, h)
    ref, masks = make_reference(w, h)
    Image.fromarray(ref.astype(np.uint8)).save(out / "reference.png")
    edge, tx, ty = compute_edge_and_tangents(ref)
    counts = {}
    started = time.perf_counter()

    with Engine(make_document(w, h, res)) as eng:
        # Seamless directional imprimatura. Count is resolution invariant.
        n_ground = 0
        for i in range(40):
            yn = (i + 0.5) / 40.0
            col = ref[min(h - 1, int(yn * h)), int(0.08 * w)]
            eng.broad_wash_stroke(
                [(0.0, yn * h), (w - 1.0, yn * h)],
                "#{:02x}{:02x}{:02x}".format(*np.clip(col, 0, 255).astype(np.uint8)),
                width_px=res.px(42.0), depth_um=22.0, opacity=0.95,
                bristle_rib_strength=0.14, seed=8600 + i,
            )
            n_ground += 1
        for i, xn in enumerate(np.linspace(0.07, 0.93, 12)):
            eng.soft_mop_stroke(
                [(xn*w, 0.02*h), ((xn - 0.025)*w, 0.98*h)],
                radius_px=res.px(26.0), strength=0.31, ridge_leveling=0.10,
            )
        counts["imprimatura"] = n_ground + 12

        # Connected mass block-in establishes readable silhouettes before the
        # planner adds physical directional variation.
        for path, color, width in (
            ([(0.12*w, 0.61*h), (0.88*w, 0.60*h)], "#596471", 76.0),
            ([(0.50*w, 0.63*h), (0.51*w, 0.81*h)], "#48535f", 142.0),
            ([(0.20*w, 0.825*h), (0.82*w, 0.825*h)], "#3d4855", 64.0),
            ([(0.20*w, 0.555*h), (0.78*w, 0.585*h)], "#d73b0b", 48.0),
            ([(0.20*w, 0.552*h), (0.78*w, 0.582*h)], "#ff7815", 29.0),
            ([(0.21*w, 0.550*h), (0.77*w, 0.580*h)], "#ffd057", 11.0),
            ([(0.49*w, 0.49*h), (0.76*w, 0.17*h)], "#82451f", 27.0),
            ([(0.65*w, 0.13*h), (0.86*w, 0.27*h)], "#586675", 72.0),
            ([(0.66*w, 0.13*h), (0.85*w, 0.26*h)], "#788694", 21.0),
        ):
            eng.broad_wash_stroke(
                path, color, width_px=res.px(width), depth_um=30.0,
                opacity=0.91, bristle_rib_strength=0.18, seed=8650,
            )
        for i, (sx, sy, ex, ey) in enumerate((
            (0.44, 0.53, 0.31, 0.36), (0.50, 0.53, 0.46, 0.29),
            (0.56, 0.53, 0.64, 0.34), (0.60, 0.55, 0.78, 0.42),
            (0.39, 0.55, 0.23, 0.46), (0.53, 0.54, 0.57, 0.20),
        )):
            eng.broad_wash_stroke(
                [(sx*w, sy*h), (ex*w, ey*h)], "#ffc04d",
                width_px=res.px(2.4), depth_um=44.0, opacity=0.96,
                bristle_rib_strength=0.0, seed=8680 + i,
            )
        counts["connected_blockin"] = 15

        counts["anvil_planes"] = planar_shape_pass(
            eng, ref, edge, tx, ty, brush="chisel_16", weight_map=masks["anvil"],
            brush_width_px=res.px(16.0), grid_step=res.step(20), max_strokes=60,
            min_len_px=res.px(18.0), max_len_px=res.px(72.0), step_px=res.px(2.8),
            edge_stop=52.0, planar_angle_deg=-4.0, rng_seed=861,
        )
        counts["billet"] = normalized_region_pass(
            eng, ref, edge, tx, ty, "chisel_10", masks["billet"],
            brush_width_px=res.px(10.0), grid_step=res.step(7), max_steps=17,
            step_px=res.px(2.6), max_strokes=30, min_steps=4, full_coverage=False,
            color_tol=48.0, amount=0.86, rng_seed=862,
        )
        counts["hammer"] = normalized_region_pass(
            eng, ref, edge, tx, ty, "chisel_6", masks["hammer"],
            brush_width_px=res.px(6.0), grid_step=res.step(5), max_steps=19,
            step_px=res.px(2.2), max_strokes=40, min_steps=4, full_coverage=False,
            color_tol=36.0, amount=0.82, rng_seed=863,
        )
        # A transparent heat glaze and soft physical blending unify the billet.
        eng.glaze_stroke(
            [(0.20*w, 0.548*h), (0.49*w, 0.565*h), (0.78*w, 0.585*h)],
            width_px=res.px(32.0), thickness_um=12.0, color_hex="#ff6b18",
            opacity=0.22, cap_um=32.0,
        )
        eng.soft_mop_stroke(
            [(0.21*w, 0.55*h), (0.50*w, 0.565*h), (0.77*w, 0.583*h)],
            radius_px=res.px(13.0), strength=0.18, ridge_leveling=0.08,
        )
        counts["heat_unification"] = 2
        counts["knife_crests"] = impasto_crest_pass(
            eng, ref, edge, tx, ty, masks["impasto"], tool="knife_detail",
            blade_width_px=res.px(10.0), n_rounds=2, strokes_per_round=30,
            min_len_px=res.px(9.0), max_len_px=res.px(48.0), step_px=res.px(2.2),
            min_depth_um=175.0, stack_passes=1, rng_seed=864,
        )

        _, _, raw = eng.pixels(albedo=True)
        albedo = np.frombuffer(raw, dtype=np.uint8).reshape(h, w, 3).copy()
        depth = np.asarray(eng.surface("free_surface_um"), dtype=np.float32).reshape(h, w)
        roughness = np.asarray(eng.surface("roughness"), dtype=np.float32).reshape(h, w)

    lit = GGXPanelRelighter(albedo, depth, 180.0).render(138.0, 31.0)
    Image.fromarray(albedo).save(out / "final_albedo.png")
    Image.fromarray(lit).save(out / "final_hero.png")
    save_crop(lit, out / "macro_billet.png", (0.14, 0.46, 0.84, 0.65))
    save_crop(lit, out / "macro_hammer.png", (0.40, 0.08, 0.92, 0.53))
    audit = audit_painting(
        albedo, depth, ref,
        {"anvil": masks["anvil"], "billet": masks["billet"], "hammer": masks["hammer"]},
        backdrop_mask=masks["backdrop"],
    )
    bench = benchmark_painting(albedo, depth, ref, focal_mask=masks["focal"], roughness=roughness)
    painted = depth > 1.0
    metrics = {
        "iteration": 86,
        "title": "The Hammer's Wake",
        "resolution": [w, h],
        "design_resolution": [540, 960],
        "resolution_scale": res.scale,
        "stroke_counts": counts,
        "stroke_total": int(sum(counts.values())),
        "painted_coverage": float(np.mean(painted)),
        "elapsed_sec": time.perf_counter() - started,
        "audit": audit,
        "benchmark": bench,
    }
    (out / "metrics.json").write_text(json.dumps(metrics, indent=2))
    print(json.dumps(metrics, indent=2))
    return metrics


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--width", type=int, default=540)
    parser.add_argument("--height", type=int, default=960)
    parser.add_argument("--output", type=Path, default=ROOT / "work/iter86-hammers-wake")
    args = parser.parse_args()
    paint(args.width, args.height, args.output.resolve())


if __name__ == "__main__":
    main()
