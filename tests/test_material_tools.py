"""Direct checks of paint, light and measurements on small, known inputs."""
from __future__ import annotations

from base64 import b64encode
from math import tau
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

from test_engine_upgrades import make_studio_doc
from bristle_paint.diagnostics import (
    benchmark_painting,
    audit_painting,
    check_region_coverage,
    check_scanline_periodicity,
    check_sketch_legibility,
    paint_depth_um,
)
from bristle_paint import mix
from bristle_paint.engine import Engine
from bristle_paint.material_grid import regrid
from bristle_paint.painting import studio_document
from bristle_paint.oil_mixture import STEPS, calibration, color_table
from bristle_paint.oil_optics import GGXPanelRelighter, shade_oil_ggx, studio_lens_frame


def _write_clip(clip, frames, fps):
    height, width = frames[0].shape[:2]
    subprocess.run([
        "ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
        "-s", f"{width}x{height}", "-r", str(fps), "-i", "-", "-pix_fmt", "yuv420p", str(clip),
    ], input=np.stack(frames).tobytes(), check=True)


def _rgb(eng):
    return np.frombuffer(eng.pixels(albedo=True)[2], np.uint8).reshape(eng.height, eng.width, 3)


class MaterialToolsTest(unittest.TestCase):
    def test_clean_mop_exchanges_wet_color_without_scraping_the_paint(self):
        doc = make_studio_doc(160, 96, brushes={"flat": 38, "mop": 28},
                              brush_heads={"flat": "filbert-v1", "mop": "mop-v1"}, brush_profiles={})
        with Engine(doc) as eng:
            def across(brush, y):
                eng.apply(dict(op="stroke", brush=brush, points=[[0, 12, y, .54, 0], [400, 148, y, .54, 0]]))

            for y, color in ((36, "#16345c"), (60, "#ebc587")):
                eng.apply(dict(op="load", brush="flat", color=color, tracer=int(y == 60)))
                across("flat", y)
            before = _rgb(eng).astype(float)
            height = np.array(eng.surface("free_surface_um"))
            marker = sum(eng.surface("tracer"))
            self.assertGreater(marker, 100)
            across("mop", 48)
            after = _rgb(eng).astype(float)

            def sharpness(rgb):
                return np.abs(np.diff(rgb[38:58, 44:116], axis=0)).max(axis=0).mean()

            self.assertLess(sharpness(after), .8 * sharpness(before))
            np.testing.assert_array_equal(after[:34], before[:34])
            np.testing.assert_array_equal(after[62:], before[62:])
            np.testing.assert_allclose(eng.surface("free_surface_um"), height, atol=.001)
            self.assertAlmostEqual(sum(eng.surface("tracer")), marker, delta=marker * 1e-6)
            eng.apply(dict(op="wait", seconds=2000))
            dry = _rgb(eng)
            across("mop", 48)
            np.testing.assert_array_equal(_rgb(eng), dry)
            eng.apply(dict(op="load", brush="mop", color="#b71e0a"))
            across("mop", 48)
            self.assertGreater(np.count_nonzero(_rgb(eng) != dry), 500)

    def test_oil_mop_follows_wet_depth_across_passes_and_resolutions(self):
        # Same pair of 20 µm stripes. Label the top stripe and measure
        # the volume crossing the join under a soft brush.
        def crossing(scale, coats):
            roller = dict(kind="brayer", width=24, capacity=102/coats,
                          rolling=dict(version=1, sectors=112, radius_px=112/tau, compliance_um=500))
            panel = studio_document(dict(canvas=dict(width=128, height=64, smooth_ground=True),
                                         tools=dict(roller=roller), brushes=dict(soft=48),
                                         brush_heads=dict(soft="mop-v1")))
            for y, color in [(20, "#623632"), (44, "#efb14b")]:
                for _ in range(coats):
                    panel["actions"].append(dict(op="load", tool="roller", color=color, tracer=int(y == 20)))
                    panel["actions"].append(dict(op="stroke", tool="roller", points=[[0,8,y,1,90], [20,120,y,1,90]]))
            panel["actions"].append(dict(op="stroke", brush="soft", points=[[0,8,32,.75,0], [210,120,32,.75,0]]))
            study = regrid(panel, scale)
            with Engine(study) as engine:
                for action in study["actions"][:-1]:
                    engine.apply(action)
                height = np.array(engine.surface("amount"))
                initial = sum(engine.surface("tracer"))
                engine.apply(study["actions"][-1])
                np.testing.assert_allclose(engine.surface("amount"), height, atol=1.e-6)
                tag = np.array(engine.surface("tracer"), dtype=float)
                self.assertAlmostEqual(tag.sum(), initial, delta=initial*1.e-6)
                return tag[tag.size//2:].sum() / scale**2

        volume = crossing(4, 1)
        self.assertGreater(volume, 0.)
        self.assertAlmostEqual(crossing(4, 8), volume, delta=.0001)
        self.assertAlmostEqual(crossing(8, 1), volume, delta=.02*volume)

    def test_mop_cannot_carry_color_over_a_bare_strip(self):
        doc = make_studio_doc(96, 72, brushes={"flat": 18, "soft": 60},
                              brush_heads={"soft": "mop-v1", "flat": "oil-flat-v3"}, brush_profiles={})
        with Engine(doc) as eng:
            for y, color in ((20, "#c54025"), (52, "#27334b")):
                eng.apply(dict(op="load", brush="flat", color=color, tracer=int(y == 20)))
                eng.apply(dict(op="stroke", brush="flat", points=[[0, 4, y, .58, 0], [280, 92, y, .58, 0]]))
            paint = np.array(eng.surface("amount")).reshape(72, 96)
            self.assertFalse(paint[34:38].any())
            self.assertTrue(paint[14:26, 24:72].any() and paint[46:58, 24:72].any())
            original = np.array(eng.surface("tracer")).reshape(72, 96)
            self.assertGreater(original.sum(), 10)
            eng.apply(dict(op="stroke", brush="soft", points=[[0, 12, 36, .8, 0], [500, 84, 36, .8, 0]]))
            np.testing.assert_allclose(np.array(eng.surface("tracer")).reshape(72, 96), original, atol=1e-5)

    def test_glaze_stays_local_and_stops_at_the_cap(self):
        with Engine(make_studio_doc(160, 160)) as eng:
            eng.apply(dict(op="load", brush="flat", color="#e8c088", amount=.9, coat_fraction=.08))
            eng.apply(dict(op="stroke", brush="flat", points=[[0, 35, 80, .5, 0], [65, 125, 80, .5, 0]]))
            base = np.asarray(eng.surface("roughness")).reshape(160, 160)
            self.assertGreater(base[55, 80] - base[80, 80], .08)
            for _ in range(3):
                for y in range(-8, 180, 16):
                    eng.glaze_stroke([(90, y), (190, y)], width_px=34, thickness_um=18, cap_um=30)
            glaze = np.asarray(eng.surface("glaze_um")).reshape(160, 160)
            rough = np.asarray(eng.surface("roughness")).reshape(160, 160)
            self.assertLessEqual(float(glaze.max()), 30.05)
            self.assertFalse(glaze[:, :66].any())
            self.assertGreater(float(glaze[:, 110:].mean()), 12)
            np.testing.assert_array_equal(rough[:, :66], base[:, :66])
            self.assertGreater(float((base - rough)[:, 110:].mean()), .25)
            rgb = _rgb(eng)
            result = benchmark_painting(rgb, paint_depth_um(eng), rgb, roughness=rough)
            self.assertGreater(result["roughness"]["dynamic_range"], .25)

    def test_tracer_moves_to_the_next_stroke_only_when_loaded_paint_is_reused(self):
        for reload in (False, True):
            with self.subTest(reload=reload), Engine(make_studio_doc(128, 128)) as eng:
                for y in (32, 80):
                    if y == 32 or reload:
                        eng.apply(dict(op="load", brush="flat", color="#b43016", tracer=int(y == 32)))
                    eng.apply(dict(op="stroke", brush="flat", points=[[0, 30, y, .5, 0], [100, 95, y, .5, 0]]))
                pigment = eng.stats()["tracer"]
                self.assertEqual(pigment["last_deposited"] > 0, not reload)
                self.assertEqual(pigment["wiped"] == 0, not reload)

    def test_a_fresh_load_accounts_for_the_wet_color_it_covers(self):
        with Engine(make_studio_doc(120, 80)) as eng:
            for color, tracer in (("#f4ead8", 1), ("#241914", 0)):
                eng.apply(dict(op="load", brush="flat", color=color, tracer=tracer))
                eng.apply(dict(op="stroke", brush="flat", points=[[0, 4, 40, .67, 0], [360, 116, 40, .67, 0]]))
                if tracer:
                    first = _rgb(eng).astype(float)
            self.assertLess(_rgb(eng)[38:42, 40:80].mean(), first[38:42, 40:80].mean())
            marker = eng.stats()["tracer"]
            picked = marker["on_brushes"]["flat"]
            self.assertGreater(picked, 0)
            left = sum(eng.surface("tracer")) / eng.pixels_per_unit**2
            self.assertAlmostEqual(left + marker["wiped"] + picked, marker["supplied"], delta=.001)

    def test_flat_lift_leaves_a_continuous_mark(self):
        doc = make_studio_doc(160, 160, canvas={"paper": "#121216"},
                              brushes={"chisel_9": 9.0, "chisel_16": 16.0},
                              brush_heads={"chisel_9": "oil-flat-v3", "chisel_16": "oil-flat-v3"},
                              brush_profiles={"chisel_9": "compliant-dense-v1", "chisel_16": "compliant-dense-v1"})
        eng = Engine(doc)
        self.addCleanup(eng.close)
        for br, y0 in [("chisel_9", 35), ("chisel_16", 90), ("chisel_16", 132)]:
            eng.apply({"op": "load", "brush": br, "color": "#f4ead8", "amount": 0.85})
            pts = []
            for i in range(11):
                t = i / 10.0
                x = 20.0 + t * 120.0
                y = y0 + 10.0 * np.sin(t * np.pi)
                p = 0.08 + 0.40 * (np.sin(np.pi * t) ** 1.45)
                ang = float(np.degrees(np.arctan2(10.0 * np.pi * np.cos(t * np.pi), 120.0)))
                pts.append([round(t * 70.0, 1), round(x, 2), round(y, 2), round(p, 3), round(ang, 1)])
            eng.apply({"op": "stroke", "brush": br, "points": pts})
        lum = _rgb(eng).mean(axis=2)
        dx2 = np.abs(lum[:, 2:] - 2.0 * lum[:, 1:-1] + lum[:, :-2])
        comb_chatter_pct = float(np.mean(dx2 > 18.0) * 100.0)

        self.assertLess(comb_chatter_pct, 5.0)

    def test_palette_by_weight_matches_the_volume_proof(self):
        self.assertEqual(mix(umber=1), "#463c38")
        self.assertEqual(mix(blue=1, yellow=1), "#367242")
        self.assertEqual(mix(blue=1, yellow=1, white=1), "#5c9160")
        for weight in (1e-310, 1, 1e308):
            self.assertEqual(mix(blue=weight, red=weight, yellow=weight, umber=weight, white=weight),
                             "#695b51")

        # Equal volumes come from different weights. A tracer records volume.
        tubes = calibration()[0]["paints"]
        blue = tubes["CB"]["density_g_per_ml"]
        yellow = tubes["CY"]["density_g_per_ml"]
        table = color_table("CB", "CY")
        for i in (0, 1, STEPS // 2, STEPS - 1, STEPS):
            self.assertEqual(mix(blue=i * blue, yellow=(STEPS - i) * yellow), "#" + table[i].hex())

    def test_palette_requires_some_paint_and_valid_weights(self):
        with self.assertRaises(ValueError):
            mix()
        for bad in (-1., float("inf"), float("nan"), True):
            with self.subTest(weight=bad), self.assertRaises(ValueError):
                mix(red=1, white=bad)

    def test_native_optics_reject_mismatched_buffers(self):
        depth = np.zeros((8, 8), dtype=np.float32)
        rgb = np.zeros((8, 8, 3), dtype=np.uint8)
        with self.assertRaisesRegex(ValueError, "albedo_u8"):
            shade_oil_ggx(rgb[:2], depth, 0.0, 160.0)
        with self.assertRaisesRegex(ValueError, "roughness"):
            shade_oil_ggx(rgb, depth, 0.0, 160.0, roughness=depth[:2])
        with self.assertRaisesRegex(ValueError, "glaze_abs_rgb"):
            GGXPanelRelighter(rgb, depth, 160.0, glaze_abs_rgb=rgb[:2]).render(0, 45)
        with self.assertRaisesRegex(ValueError, "ground_um"):
            shade_oil_ggx(rgb, depth, depth[:1], 160.0)
        with self.assertRaisesRegex(ValueError, "src_rgb"):
            studio_lens_frame(depth, 8, 8)

    def test_relit_panel_changes_with_the_light_and_can_be_restored(self):
        h, w = 96, 96
        alb = np.full((h, w, 3), 140, dtype=np.uint8)
        yy, xx = np.mgrid[0:h, 0:w]
        dep = (40.0 + 180.0 * np.exp(-((xx - 48) ** 2 + (yy - 48) ** 2) / 180.0)).astype(np.float32)
        out1 = shade_oil_ggx(alb, dep, 0.0, 160.0)
        rel = GGXPanelRelighter(alb, dep, 160.0)
        out2 = rel.render(130.0, 32.0)
        self.assertEqual(out1.shape, (h, w, 3))
        self.assertEqual(out2.shape, (h, w, 3))
        self.assertTrue(np.array_equal(out2, rel.render(130.0, 32.0)))
        self.assertFalse(np.array_equal(out2, rel.render(310.0, 32.0)))
        self.assertGreater(np.ptp(out1), 0)

    def test_parallel_ggx_matches_serial_across_glazed_ridges(self):
        # Uneven row partitions with both relief and glaze crossing each seam.
        y, x = np.ogrid[:691, :769]
        depth = ((3 * x + y) % 173).astype(np.float32)
        glaze = np.where((x + 2 * y) % 65 < 24, 27, 0).astype(np.float32)
        rgb = np.full((*depth.shape, 3), [140, 110, 85], dtype=np.uint8)

        def view(threads):
            with patch.dict(os.environ, BRISTLE_RENDER_THREADS=threads):
                return shade_oil_ggx(rgb, depth, 0.0, 50.0, glaze_um=glaze)

        serial = view("1")
        self.assertGreater(np.ptp(serial[..., 0]), 0)
        np.testing.assert_array_equal(view("8"), serial)

    def test_clear_glaze_has_local_support_and_zero_is_invisible(self):
        y, x = np.mgrid[:82, :142]
        relief = (120 + 110 * np.sin(x / 4.2) * np.sin(y / 5.7)).astype(np.float32)
        rgb = np.full((*relief.shape, 3), 96, dtype=np.uint8)

        def view(layer=None):
            return GGXPanelRelighter(rgb, relief, 50, glaze_um=layer).render(240, 77)

        bare = view()
        glaze = np.zeros_like(relief)
        np.testing.assert_array_equal(view(glaze), bare)
        glaze[:, 105:] = 27
        coated = view(glaze)
        np.testing.assert_array_equal(coated[:, :60], bare[:, :60])
        self.assertFalse(np.array_equal(coated[:, 120:], bare[:, 120:]))

    def test_one_coat_changes_roughness_once(self):
        with Engine(make_studio_doc(96, 96)) as eng:
            eng.apply(dict(op="glaze", thickness_um=18, region=[48, 0, 48, 96]))
            rgb = _rgb(eng)
            rough = np.asarray(eng.surface("roughness")).reshape(96, 96)
            glaze = np.asarray(eng.surface("glaze_um")).reshape(96, 96)
            report = benchmark_painting(rgb, paint_depth_um(eng), rgb, roughness=rough, glaze_um=glaze)
            self.assertEqual(report["roughness"]["p10"], round(float(rough[0, 70]), 3))
            self.assertEqual(report["glaze_um"]["p90"], 18.)

        # On a level, opaque bed, the renderer estimates .18 before glazing.
        # Giving it the measured value after glazing must produce the same view.
        depth = np.full_like(glaze, 120)
        layer = np.full_like(glaze, 36)
        measured = .05 + (.18 - .05) * np.exp(-layer / 18)
        neutral = np.full_like(rgb, 96)
        expected = GGXPanelRelighter(neutral, depth, 50, glaze_um=layer)
        actual = GGXPanelRelighter(neutral, depth, 50, roughness=measured, glaze_um=layer)
        np.testing.assert_array_equal(actual.render(240, 77), expected.render(240, 77))

    def test_studio_lens_optimized_and_no_black_borders(self):
        src = np.full((256, 144, 3), [140, 110, 85], dtype=np.uint8)
        out = studio_lens_frame(
            src, 144, 256, aim_x=0.5, aim_y=0.5, zoom=1.12,
            tilt_x=0.14, tilt_y=-0.10, focus_x=0.5, focus_y=0.4,
            blur_strength=0.45, vignette_strength=0.0,
        )
        self.assertEqual(out.shape, (256, 144, 3))
        # Edge clamping guarantees zero black-border leaks
        self.assertGreater(int(out.min()), 70)

    def test_bare_textured_canvas_has_no_paint(self):
        doc = make_studio_doc(128, 128)
        ground = doc["canvas"]["ground_map"]
        ridges = np.linspace(-40, 40, 128 * 128, dtype="<f4")
        ground["height_um_f32le"] = b64encode(ridges.tobytes()).decode("ascii")
        with Engine(doc) as eng:
            self.assertGreater(max(eng.surface("free_surface_um")), 24)
            depth = paint_depth_um(eng)
            self.assertFalse(depth.any())
            eng.apply({"op": "load", "brush": "flat", "color": "#864223"})
            eng.apply({"op": "stroke", "brush": "flat", "points": [[0, 10, 16, .7, 0], [100, 100, 110, .7, 0]]})
            depth = paint_depth_um(eng)
            self.assertGreater(depth.max(), 0)
            np.testing.assert_allclose(depth.ravel() + ridges, eng.surface("free_surface_um"), atol=1e-4)

    def test_measurements_require_evidence(self):
        ref = np.zeros((128, 128, 3), dtype=np.uint8)
        ref[:, 64:] = 255
        full = np.ones(ref.shape[:2], dtype=bool)
        depth = full * 32.
        blank = np.zeros_like(ref)
        for target in (ref, ref.transpose(1, 0, 2)):
            perfect = audit_painting(target, depth, target, {"panel": full})
            self.assertTrue(perfect["passed"], perfect["warnings"])
            self.assertEqual(perfect["benchmark"]["value_structure_corr"], 1.)
            self.assertEqual(benchmark_painting(255 - target, depth, target)["value_structure_corr"], -1.)
            self.assertIsNone(benchmark_painting(blank, depth, target)["value_structure_corr"])
        self.assertIsNone(perfect["sketch"]["passed"])
        self.assertIsNone(benchmark_painting(blank, depth, blank)["focal_edge_coherence"])
        self.assertIsNone(benchmark_painting(blank, depth, blank)["impasto_um"]["highlight_to_shadow_depth_ratio"])
        with self.assertRaisesRegex(ValueError, "focal mask"):
            benchmark_painting(ref, depth, ref, focal_mask=~full)
        for regions in ({}, {"empty": ~full}, {"panel": full, "empty": ~full}):
            self.assertFalse(audit_painting(blank, depth, blank, regions)["passed"])
        for invalid in (depth * np.nan, depth[:-1]):
            with self.assertRaises(ValueError):
                audit_painting(blank, invalid, ref, {"panel": full})

    def test_diagnostics_catches_robotic_scanlines_and_faint_sketch(self):
        # Synthetic horizontal brick scanlines -> MUST fail periodicity check
        yy, _ = np.mgrid[0:128, 0:128]
        stripes = (128.0 + 45.0 * np.sin(2.0 * np.pi * yy / 8.0)).astype(np.uint8)
        striped_rgb = np.stack([stripes, stripes, stripes], axis=-1)
        res = check_scanline_periodicity(striped_rgb)
        self.assertFalse(res["passed"])
        self.assertGreater(res["horiz_ratio"], 3.2)

        # Faint sketch check
        base = np.full((64, 64, 3), 80, dtype=np.uint8)
        faint = base.copy()
        faint[10:12, 10:12] = 85
        self.assertFalse(check_sketch_legibility(faint, base)["passed"])

        # Region coverage check
        dep = np.zeros((64, 64), dtype=np.float32)
        cov = check_region_coverage(base, dep, base, {"all": np.ones((64, 64), dtype=np.float32)})
        self.assertFalse(cov["passed"])
        coated = check_region_coverage(base, dep + 50, 255 - base, {"all": np.ones_like(dep)})
        self.assertFalse(coated["passed"])
        self.assertEqual(coated["regions"]["all"]["bare_pct"], 0.0)
        self.assertEqual(coated["warnings"], ["region 'all' color RMSE=95.00 > 30.00"])

    def test_a_small_moving_mark_is_distinguishable_from_a_frozen_panel(self):
        from bristle_paint.diagnostics import audit_replay_video

        with tempfile.TemporaryDirectory() as folder:
            clip = Path(folder) / "detail.mp4"
            frames = []
            for step in range(60):
                panel = np.full((208, 320, 3), 64, dtype=np.uint8)
                panel[96:100, 24:28 + step * 3] = [248, 214, 162]
                frames.append(panel)
            for moving in (False, True):
                _write_clip(clip, frames if moving else frames[:1] * 60, 30)
                report = audit_replay_video(clip)
                self.assertEqual(report["passed"], moving, report)

    def test_video_audit_checks_the_whole_clip_at_its_own_frame_rate(self):
        from bristle_paint.diagnostics import audit_replay_video

        # A half-second of motion in the middle used to hide four frozen seconds.
        frames = [np.full((40, 80, 3), 20 + i * 3, np.uint8) for i in range(36)]
        with tempfile.TemporaryDirectory() as folder:
            clip = Path(folder) / "landscape.mp4"
            sheet = Path(folder) / "frames.png"
            frozen = [frames[0]] * 14 + frames[:4] + [frames[3]] * 18
            _write_clip(clip, frozen, 8)
            self.assertFalse(audit_replay_video(clip)["passed"])
            _write_clip(clip, frames, 8)
            audit = audit_replay_video(clip, sheet, 5)
            self.assertTrue(audit["passed"], audit["warnings"])
            self.assertEqual(audit["frames_checked"], len(frames))
            from PIL import Image
            with Image.open(sheet) as image:
                self.assertEqual(image.width, image.height * 10)
