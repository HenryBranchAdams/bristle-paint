#!/usr/bin/env python3
"""Iteration 85 matched flesh-fusion study: The Furnace Oath.

Builds a deterministic candlelit fencer study, captures six painting acts,
renders a silent FFrames replay, and writes quantitative still/replay audits.
"""
from __future__ import annotations

import argparse
from base64 import b64encode
import json
from pathlib import Path
import subprocess
import sys

import numpy as np
from PIL import Image
from scipy.ndimage import binary_dilation

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))

from diagnostics import audit_painting, audit_replay_video
from engine import Engine
from oil_optics import GGXPanelRelighter, extract_optical_fields
from planner import (
    ActTelemetryRecorder,
    anatomical_liner_pass,
    auto_maulstick_pass,
    compute_edge_and_tangents,
    flesh_fusion_pass,
    focal_micro_detail_pass,
    impasto_crest_pass,
    normalized_region_pass,
    organic_backdrop_pass,
    selective_gloss_glaze_pass,
    specular_ribbon_pass,
    velvet_skin_pass,
)
from replay_director import (
    FluidFrameRecorder,
    write_act_clip,
    write_studio_lens_hook,
    write_studio_lens_reveal,
)
import studio_setup


def ellipse(xx, yy, cx, cy, rx, ry):
    return ((xx - cx) / rx) ** 2 + ((yy - cy) / ry) ** 2 <= 1.0


def segment_distance(xx, yy, x0, y0, x1, y1):
    dx, dy = x1 - x0, y1 - y0
    t = np.clip(((xx - x0) * dx + (yy - y0) * dy) / (dx * dx + dy * dy), 0.0, 1.0)
    return np.hypot(xx - (x0 + t * dx), yy - (y0 + t * dy))


def make_reference(w: int, h: int):
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    x, y = xx / w, yy / h
    glow = np.exp(-((x - 0.18) / 0.34) ** 2 - ((y - 0.67) / 0.46) ** 2)
    ref = np.stack([
        11.0 + 34.0 * glow + 8.0 * (1.0 - y),
        12.0 + 18.0 * glow + 7.0 * (1.0 - y),
        18.0 + 10.0 * glow + 8.0 * (1.0 - y),
    ], axis=-1)

    hood = ellipse(x, y, 0.53, 0.34, 0.29, 0.31)
    torso = (y > 0.48) & (np.abs(x - 0.54) < 0.38 - 0.16 * (y - 0.48))
    ref[hood | torso] = np.array([28.0, 33.0, 47.0])
    fold = np.clip(1.0 - np.abs(x - 0.50) / 0.32, 0.0, 1.0) * np.clip((y - 0.46) / 0.45, 0.0, 1.0)
    ref[..., 0] += (hood | torso) * 32.0 * fold
    ref[..., 1] += (hood | torso) * 25.0 * fold
    ref[..., 2] += (hood | torso) * 26.0 * fold

    face = ellipse(x, y, 0.53, 0.31, 0.155, 0.185)
    face_light = np.clip(1.0 - np.hypot((x - 0.44) / 0.25, (y - 0.29) / 0.29), 0.0, 1.0)
    ref[..., 0] = np.where(face, 68.0 + 152.0 * face_light, ref[..., 0])
    ref[..., 1] = np.where(face, 39.0 + 101.0 * face_light, ref[..., 1])
    ref[..., 2] = np.where(face, 31.0 + 72.0 * face_light, ref[..., 2])
    cheek = np.exp(-((x - 0.45) / 0.085) ** 2 - ((y - 0.34) / 0.065) ** 2)
    ref[..., 0] += face * 34.0 * cheek
    ref[..., 1] += face * 12.0 * cheek

    left_eye = ellipse(x, y, 0.485, 0.282, 0.038, 0.010)
    right_eye = ellipse(x, y, 0.585, 0.282, 0.038, 0.010)
    pupils = ellipse(x, y, 0.488, 0.282, 0.009, 0.008) | ellipse(x, y, 0.582, 0.282, 0.009, 0.008)
    mouth = ellipse(x, y, 0.535, 0.385, 0.065, 0.012)
    nostril = ellipse(x, y, 0.535, 0.344, 0.030, 0.008)
    features = left_eye | right_eye | pupils | mouth | nostril
    ref[left_eye | right_eye] = [61.0, 28.0, 25.0]
    ref[pupils] = [12.0, 12.0, 16.0]
    ref[mouth] = [94.0, 31.0, 32.0]
    ref[nostril] = [59.0, 23.0, 22.0]

    hand = ellipse(x, y, 0.35, 0.70, 0.105, 0.075)
    hand_light = np.clip(1.0 - np.hypot((x - 0.29) / 0.18, (y - 0.67) / 0.15), 0.0, 1.0)
    ref[..., 0] = np.where(hand, 76.0 + 132.0 * hand_light, ref[..., 0])
    ref[..., 1] = np.where(hand, 39.0 + 82.0 * hand_light, ref[..., 1])
    ref[..., 2] = np.where(hand, 29.0 + 55.0 * hand_light, ref[..., 2])
    knuckles = (
        ellipse(x, y, 0.30, 0.675, 0.025, 0.018)
        | ellipse(x, y, 0.345, 0.667, 0.025, 0.018)
        | ellipse(x, y, 0.39, 0.674, 0.025, 0.018)
    )
    ref[knuckles] = [232.0, 151.0, 108.0]

    blade_dist = segment_distance(x, y, 0.25, 0.82, 0.84, 0.10)
    blade = blade_dist < 0.014
    blade_core = blade_dist < 0.005
    ref[blade] = [95.0, 119.0, 148.0]
    ref[blade_core] = [222.0, 236.0, 246.0]
    guard = segment_distance(x, y, 0.26, 0.72, 0.43, 0.82) < 0.013
    ref[guard] = [184.0, 129.0, 58.0]

    fy = (y - 0.70) / 0.16
    flame_shape = ((x - (0.16 + 0.027 * np.sin(12.0 * y))) / (0.055 * np.maximum(0.22, 1.0 - fy))) ** 2 + fy ** 2
    flame = (fy > -0.78) & (fy < 1.0) & (flame_shape < 1.0)
    flame_core = flame & (flame_shape < 0.30)
    ref[flame] = [242.0, 93.0, 22.0]
    ref[flame_core] = [255.0, 231.0, 126.0]
    for sx, sy in ((0.12, 0.50), (0.19, 0.44), (0.25, 0.55), (0.10, 0.59), (0.28, 0.61)):
        spark = ellipse(x, y, sx, sy, 0.006, 0.012)
        ref[spark] = [255.0, 181.0, 65.0]

    ref = np.clip(ref, 0.0, 255.0).astype(np.float32)
    skin = (face | hand).astype(np.float32)
    protected = (features | binary_dilation(knuckles, iterations=max(2, w // 270))).astype(np.float32)
    # Steel is a hard planar material, not a relief crest.  Knife stacking on
    # the blade caused physically implausible millimetre-scale ridges.
    impasto = (flame | flame_core | guard).astype(np.float32)
    focal = (face | hand | blade | flame).astype(np.float32)
    backdrop = (~(hood | torso | face | hand | blade | guard | flame)).astype(np.float32)
    return ref, {
        "skin": skin, "protected": protected, "impasto": impasto,
        "focal": focal, "backdrop": backdrop, "face": face.astype(np.float32),
        "hand": hand.astype(np.float32), "blade": blade.astype(np.float32),
        "flame": flame.astype(np.float32),
    }


def make_document(w: int, h: int):
    doc = json.loads((ROOT / "engine/materials/studio-oil.json").read_text())
    doc["canvas"]["ground_map"]["height_um_f32le"] = b64encode(
        (ROOT / "engine/materials/studio-ground.f32le").read_bytes()
    ).decode("ascii")
    studio_setup.apply_setup(doc, {
        "canvas": {"width": w, "height": h, "paper": "#13141b", "smooth_ground": True},
        "brushes": {
            "wash_flat": 38.0, "chisel_14": 14.0, "chisel_8": 8.0,
            "chisel_4": 4.0, "sable_2": 2.0, "rigger_1px": 1.0,
        },
        "brush_heads": {
            "wash_flat": "oil-flat-v3", "chisel_14": "oil-flat-v3",
            "chisel_8": "oil-flat-v3", "chisel_4": "oil-flat-v3",
            "sable_2": "liner-v1", "rigger_1px": "liner-v1",
        },
        "brush_profiles": {
            "wash_flat": "compliant-dense-v1", "chisel_14": "compliant-dense-v1",
            "chisel_8": "compliant-dense-v1", "chisel_4": "compliant-dense-v1",
            "sable_2": "compliant-dense-v1", "rigger_1px": "compliant-dense-v1",
        },
        "tools": {
            "knife_detail": {"kind": "knife", "width": 10.0, "depth": 18.0, "capacity": 450.0},
        },
    })
    return doc


def rgb_from_engine(eng, w, h):
    _, _, raw = eng.pixels(albedo=True)
    return np.frombuffer(raw, dtype=np.uint8).reshape(h, w, 3)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--width", type=int, default=540)
    parser.add_argument("--height", type=int, default=960)
    parser.add_argument("--output", type=Path, default=ROOT / "work/iter85-furnace-oath")
    parser.add_argument("--skip-video", action="store_true")
    args = parser.parse_args()
    out = args.output.resolve()
    media = out / "media"
    media.mkdir(parents=True, exist_ok=True)

    w, h = args.width, args.height
    ref, masks = make_reference(w, h)
    Image.fromarray(ref.astype(np.uint8)).save(out / "reference.png")
    edge, tx, ty = compute_edge_and_tangents(ref)
    doc = make_document(w, h)
    telemetry = ActTelemetryRecorder(w, h)
    counts = {}

    with Engine(doc) as eng:
        recorder = FluidFrameRecorder(
            eng, w, h, cap_w=min(270, w), cap_h=min(480, h), relief_gain=0.92,
        )

        def run_act(name, clip_name, duration, fn, stride=32):
            telemetry.begin_act(name, clip_name, duration)
            frames = [recorder.snap()]
            calls = 0

            def capture(_):
                nonlocal calls
                calls += 1
                if calls % stride == 0:
                    frames.append(recorder.snap())

            count = int(fn(capture))
            frames.append(recorder.snap())
            write_act_clip(frames, media / clip_name, target_sec=duration, vid_w=540, vid_h=960)
            telemetry.end_act(duration)
            counts[name] = count

        run_act("Atmospheric ground", "s1_ground.mp4", 2.8, lambda cb: organic_backdrop_pass(
            eng, ref, "wash_flat", fast_native=True, sweeping_curtain=True,
            native_width_px=88.0, native_depth_um=24.0, rng_seed=851,
            telemetry=telemetry, on_stroke=cb,
        ), stride=2)
        run_act("Figure and steel", "s2_figure.mp4", 3.2, lambda cb: normalized_region_pass(
            eng, ref, edge, tx, ty, "chisel_14", np.ones((h, w), dtype=np.float32),
            brush_width_px=14.0, grid_step=11, max_steps=15, step_px=3.2,
            color_tol=36.0, norm_err_thresh=0.07, abs_err_floor=3.0,
            edge_stop=66.0, max_strokes=950, full_coverage=False,
            rng_seed=852, telemetry=telemetry, on_stroke=cb,
        ))
        run_act("Candlelit flesh", "s3_flesh.mp4", 3.3, lambda cb: velvet_skin_pass(
            eng, ref, edge, tx, ty, masks["skin"],
            brushes=("chisel_14", "chisel_8", "chisel_4"), mop_brush="chisel_8",
            edge_protect_mask=masks["protected"] > 0.35,
            counts=(260, 300, 220), mop_count=72, rng_seed=853,
            telemetry=telemetry, on_stroke=cb,
        ))
        run_act("Eyes hand and blade", "s4_detail.mp4", 3.3, lambda cb: focal_micro_detail_pass(
            eng, ref, edge, tx, ty, masks["focal"],
            planar_cover_brush="chisel_8", planar_cover_width_px=8.0, planar_max_strokes=300,
            micro_brush="sable_2", rigger_brush="rigger_1px", mid_brush="chisel_4",
            mid_rounds=2, mid_strokes_per_round=170, n_rounds=2, strokes_per_round=190,
            rigger_strokes=105, use_liner_contours=True, skin_polish_strokes=0,
            miniature_mode=False, rng_seed=854, telemetry=telemetry, on_stroke=cb,
        ))

        before_fusion = rgb_from_engine(eng, w, h).copy()
        run_act("Directional flesh fusion", "s5_fusion.mp4", 2.8, lambda cb: flesh_fusion_pass(
            eng, ref, edge, tx, ty, masks["skin"], masks["protected"],
            n_rounds=2, strokes_per_round=200, radius_px=5.0,
            stroke_len_px=30.0, min_seam_score=1.2, rng_seed=855,
            telemetry=telemetry, on_stroke=cb,
        ), stride=12)
        after_fusion = rgb_from_engine(eng, w, h).copy()
        face_box = (int(w * .30), int(h * .13), int(w * .72), int(h * .50))
        Image.fromarray(before_fusion).crop(face_box).resize(
            (1200, 1600), Image.Resampling.NEAREST,
        ).save(out / "fusion_before_macro.png")
        Image.fromarray(after_fusion).crop(face_box).resize(
            (1200, 1600), Image.Resampling.NEAREST,
        ).save(out / "fusion_after_macro.png")

        def finish(cb):
            n = normalized_region_pass(
                eng, ref, edge, tx, ty, "chisel_4", masks["blade"],
                brush_width_px=4.0, grid_step=3, max_steps=13, step_px=1.5,
                color_tol=25.0, norm_err_thresh=0.04, abs_err_floor=2.0,
                edge_stop=92.0, max_strokes=180, full_coverage=True,
                rng_seed=856, telemetry=telemetry, on_stroke=cb,
            )
            n += specular_ribbon_pass(
                eng, ref, edge, tx, ty, masks["blade"], brush="chisel_4",
                min_lum_pct=58.0, min_len_px=18.0, max_strokes=80,
                rng_seed=857, telemetry=telemetry, on_stroke=cb,
            )
            n += auto_maulstick_pass(
                eng, ref, edge, tx, ty, brush="chisel_4",
                weight_map=masks["blade"], edge_thresh=16.0,
                coherence_thresh=0.58, straight_cos=0.92,
                min_len_px=max(22.0, h * 0.18), max_len_px=h * 0.95,
                step_px=max(1.0, h / 480.0), color_tol=55.0,
                amount=0.82, coat=0.06, max_strokes=12,
                rng_seed=857, telemetry=telemetry, on_stroke=cb,
            )
            n += anatomical_liner_pass(
                eng, ref, edge, tx, ty, masks["focal"], brush="sable_2",
                max_dark_strokes=75, rng_seed=858, telemetry=telemetry, on_stroke=cb,
            )
            n += impasto_crest_pass(
                eng, ref, edge, tx, ty, masks["impasto"], tool="knife_detail",
                n_rounds=1, strokes_per_round=30, stack_passes=2, amount=0.58,
                p_peak=0.38, exclude_mask=masks["skin"], rng_seed=859,
                telemetry=telemetry, on_stroke=cb,
            )
            n += selective_gloss_glaze_pass(
                eng, ref, tx, ty, np.maximum(masks["blade"], masks["flame"]),
                n_strokes=90, width_px=16.0, thickness_um=12.0,
                rng_seed=860, telemetry=telemetry,
            )
            return n

        run_act("Steel flame and relief", "s6_finish.mp4", 3.5, finish, stride=12)
        final = rgb_from_engine(eng, w, h).copy()
        depth = np.asarray(eng.surface("free_surface_um"), dtype=np.float32).reshape(h, w)
        optical = extract_optical_fields(eng)
        relighter = GGXPanelRelighter(
            final, depth, pitch_um=200.0, relief_gain=0.95,
            roughness=optical["roughness"], glaze_um=optical["glaze_um"],
            glaze_abs_rgb=optical["glaze_abs_rgb"],
        )
        lit = relighter.render(228.0, 27.0)
        Image.fromarray(lit).resize((2160, 3840), Image.Resampling.LANCZOS).save(out / "final_4k.png")
        Image.fromarray(lit).crop((int(w * .30), int(h * .13), int(w * .72), int(h * .50))).resize(
            (1200, 1600), Image.Resampling.LANCZOS,
        ).save(out / "macro_face.png")
        Image.fromarray(lit).crop((int(w * .08), int(h * .56), int(w * .58), int(h * .88))).resize(
            (1600, 1200), Image.Resampling.LANCZOS,
        ).save(out / "macro_hand_flame.png")

        regions = {name: masks[name] for name in ("backdrop", "face", "hand", "blade", "flame")}
        still_audit = audit_painting(
            final, depth, ref, regions, backdrop_mask=masks["backdrop"],
            focal_mask=masks["focal"], roughness=optical["roughness"], glaze_um=optical["glaze_um"],
        )
        safe = (masks["skin"] > .35) & (~binary_dilation(masks["protected"] > .35, iterations=9)) & (edge < 15.0)
        before_edge = compute_edge_and_tangents(before_fusion, sigma_grad=1.0, sigma_tensor=3.0)[0]
        after_edge = compute_edge_and_tangents(after_fusion, sigma_grad=1.0, sigma_tensor=3.0)[0]
        pill_before = float(np.mean(np.maximum(0.0, before_edge[safe] - edge[safe] * 1.12)))
        pill_after = float(np.mean(np.maximum(0.0, after_edge[safe] - edge[safe] * 1.12)))
        fusion = {
            "pill_edge_before": round(pill_before, 4),
            "pill_edge_after": round(pill_after, 4),
            "reduction_pct": round(100.0 * (1.0 - pill_after / max(1e-6, pill_before)), 2),
            "skin_rmse_before": round(float(np.sqrt(np.mean((before_fusion[masks["skin"] > .35] - ref[masks["skin"] > .35]) ** 2))), 2),
            "skin_rmse_after": round(float(np.sqrt(np.mean((after_fusion[masks["skin"] > .35] - ref[masks["skin"] > .35]) ** 2))), 2),
            "protected_max_delta": int(np.max(np.abs(
                after_fusion[masks["protected"] > .35].astype(np.int16)
                - before_fusion[masks["protected"] > .35].astype(np.int16)
            ))),
        }

        if not args.skip_video:
            write_studio_lens_hook(
                relighter, media / "s0_hook.mp4", duration_sec=1.4,
                vid_w=540, vid_h=960, relight_stride=6,
            )
            write_studio_lens_reveal(
                relighter, media / "s7_reveal.mp4", duration_sec=4.2,
                vid_w=540, vid_h=960, relight_stride=6,
            )

    results = {"title": "The Furnace Oath", "native_size": [w, h], "counts": counts,
               "fusion": fusion, "still_audit": still_audit}
    # Preserve the expensive still evidence even when an external renderer is
    # unavailable or fails.  Iteration 85 originally lost these metrics after
    # painting completed because `cargo` was missing from the host PATH.
    metrics_path = out / "metrics.json"
    metrics_path.write_text(json.dumps(results, indent=2))
    if not args.skip_video:
        manifest = out / "director_manifest.json"
        telemetry.write_manifest(
            manifest, hook_secs=1.4, reveal_secs=4.2, hero_image="final_4k.png",
            bg_hex="#11131a", calm_framing=True, crossfade_sec=0.35,
        )
        replay = out / "iter85_replay.mp4"
        subprocess.run([
            "cargo", "run", "--locked", "--release", "--bin", "bristle_director", "--",
            str(media), str(manifest), str(replay),
        ], cwd=ROOT / "integrations/fframes", check=True)
        results["replay_audit"] = audit_replay_video(
            replay, contact_sheet_path=out / "replay_contact_sheet.png",
        )
        metrics_path.write_text(json.dumps(results, indent=2))
        if not results["replay_audit"]["passed"]:
            raise RuntimeError("FFrames replay failed audit; inspect replay_contact_sheet.png")
    metrics_path.write_text(json.dumps(results, indent=2))
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
