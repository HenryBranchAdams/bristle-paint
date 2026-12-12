#!/usr/bin/env python3
"""Iteration 93 matched beacon study: The Watchtower in the Undertow."""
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
    PlannerResolution, architectural_beacon_pass, atmospheric_crossgrain_pass,
    breaking_water_pass, connected_ribbon_fill_pass, curvature_tapered_foam_pass,
    pressure_branching_lightning_pass,
)
from iter89_breaker import lip, make_document, rgb_from_engine, save_crop, sea
from iter90_tapered_foam import FOAM_COLORS
from iter92_branching_lightning import ROOTS, add_beacon


def beacon_metrics(rgb: np.ndarray, scale: float) -> dict:
    def luma(box):
        x0, y0, x1, y1 = (int(round(value * scale)) for value in box)
        crop = rgb[y0:y1, x0:x1].astype(np.float32)
        return float((crop @ np.array([.299, .587, .114], dtype=np.float32)).mean())

    lantern = luma((398, 505, 468, 580))
    tower = luma((397, 620, 475, 805))
    light_plane = luma((397, 625, 430, 805))
    shadow_plane = luma((440, 625, 473, 805))
    return {
        "lantern_luma": lantern,
        "tower_luma": tower,
        "lantern_tower_contrast": lantern - tower,
        "tower_plane_separation": abs(light_plane - shadow_plane),
    }


def paint(width: int, mode: str, out: Path, *, crisp_masonry: bool = False,
          polygonal_facets: bool = False, breaking_water: bool = False,
          reflection_slope: float | None = None,
          iteration: int = 93, title: str = "The Watchtower in the Undertow") -> dict:
    height = width * 16 // 9
    res = PlannerResolution(width, height)
    scale = res.scale
    crest_path = np.column_stack(lip(np.linspace(0.0, 1.0, 500))) * scale
    line = Image.new("L", (width, height))
    ImageDraw.Draw(line).line(list(map(tuple, crest_path)), fill=1, width=1)
    distance = distance_transform_edt(np.asarray(line) == 0) / scale
    crest = distance < 19.0
    plane_labels = []
    started = perf_counter()

    with Engine(make_document(width, height, res)) as eng:
        sea(eng, scale)
        sky_ref = rgb_from_engine(eng, width, height)
        sky_mask = np.zeros((height, width), dtype=np.float32)
        margin = int(round(res.px(24.0)))
        sky_mask[margin:int(round(res.px(405.0))), margin:-margin] = 1.0
        atmospheric_crossgrain_pass(
            eng, sky_ref, sky_mask, n_strokes=72, base_width_px=res.px(34.0),
            length_range=(res.px(78.0), res.px(178.0)), cross_angle_deg=(9.0, 29.0),
            depth_um=24.0, opacity=.14, mop_strength=.25, rng_seed=911,
        )
        ref = rgb_from_engine(eng, width, height).astype(np.float32)
        ref[crest] = np.array([225.0, 234.0, 207.0]) - distance[crest, None] * [5.0, 3.0, 2.0]
        connected_ribbon_fill_pass(
            eng, ref, "chisel_8", crest, brush_width_px=res.px(8.0),
            step_px=res.px(2.0), min_len_px=res.px(28.0), min_elongation=1.15,
            edge_clearance=.50, lane_spacing=.35, trace_curve=True,
        )
        curvature_tapered_foam_pass(
            eng, crest_path, FOAM_COLORS, n_strokes=540, width_px=res.px(9.0),
            length_px=res.px(22.0), depth_um=115.0, opacity=.81,
            tip_fraction=.20, curvature_gain=.62, normal_jitter_px=res.px(13.0),
            rng_seed=891,
        )
        if mode == "soft":
            add_beacon(eng, scale)
        else:
            architectural_beacon_pass(
                eng, np.array((444.0, 859.0)) * scale,
                np.array((432.0, 580.0)) * scale,
                base_width_px=res.px(98.0), top_width_px=res.px(55.0),
                beam_end_xy=np.array((252.0, 500.0)) * scale,
                crisp_masonry=crisp_masonry, polygonal_facets=polygonal_facets,
                rng_seed=930, on_plane=plane_labels.append,
            )
        for index, (start, end) in enumerate(ROOTS):
            pressure_branching_lightning_pass(
                eng, np.asarray(start) * scale, np.asarray(end) * scale,
                trunk_width_px=res.px(5.2), generations=4,
                width_decay=.55, branch_probability=.76, rng_seed=922 + index,
            )
        if breaking_water:
            breaking_water_pass(eng, np.array((444., 859.)) * scale, res.px(108.),
                                ("#31515a", "#17313a", "#06131b"),
                                reflection_slope=reflection_slope)
        rgb = rgb_from_engine(eng, width, height)
        depth = np.asarray(eng.surface("free_surface_um"), np.float32).reshape(height, width)

    hero = GGXPanelRelighter(rgb, depth, 170.0).render(132.0, 31.0)
    out.mkdir(parents=True, exist_ok=True)
    Image.fromarray(hero).save(out / "painting.png")
    Image.fromarray(hero).resize((540, 960), Image.Resampling.LANCZOS).save(out / "preview.png")
    save_crop(hero, out / "beacon.png", (.62, .48, .96, .94))
    result = {
        "iteration": iteration, "title": title, "mode": mode,
        "crisp_masonry": crisp_masonry,
        "polygonal_facets": polygonal_facets,
        "resolution": [width, height], "paint_seconds": perf_counter() - started,
        "architectural_planes": len(plane_labels), **beacon_metrics(hero, scale),
        "scanline": check_scanline_periodicity(hero),
        "sha256": hashlib.sha256(hero.tobytes()).hexdigest(),
    }
    (out / "metrics.json").write_text(json.dumps(result, indent=2))
    print(json.dumps(result), flush=True)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--width", type=int, default=540)
    parser.add_argument("--mode", choices=("soft", "architectural", "both"), default="both")
    args = parser.parse_args()
    modes = ("soft", "architectural") if args.mode == "both" else (args.mode,)
    for selected in modes:
        paint(args.width, selected, ROOT / "work" / "iter93-beacon" / str(args.width) / selected)
