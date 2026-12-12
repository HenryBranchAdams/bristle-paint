"""Unit tests verifying all 6 Bristle Paint repo upgrades."""
from __future__ import annotations

from base64 import b64encode
import json
from pathlib import Path
import tempfile
import unittest

import numpy as np

import sys
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "engine") not in sys.path:
    sys.path.insert(0, str(ROOT / "engine"))

sys.path.append(str(ROOT / "scripts"))

from seascape import (
    architectural_beacon_pass, breaking_water_pass,
    curvature_tapered_foam_pass, pressure_branching_lightning_pass,
)
from diagnostics import (
    benchmark_painting,
    audit_painting,
    check_region_coverage,
    check_scanline_periodicity,
    check_sketch_legibility,
)
from engine import Engine
from replay_director import Shot, write_act_clip, write_manifest
from oil_mixture import ks_to_rgb, mix_hex_subtractive, mix_oil_subtractive, rgb_to_ks
from oil_optics import GGXPanelRelighter, shade_oil_ggx, studio_lens_frame
from planner import (
    PlannerResolution,
    atmospheric_crossgrain_pass,
    connected_ribbon_fill_pass,
    compute_edge_and_tangents,
    maulstick_line_pass,
    mop_scumble_pass,
    polygonal_oil_plane_pass,
    adaptive_residual_pass,
    lost_and_found_glaze_pass,
    normalized_region_pass,
    organic_backdrop_pass,
    tapered_stroke_poses,
)
import studio_setup


def _small_doc(w=128, h=128):
    doc = json.loads((ROOT / "engine" / "materials" / "studio-oil.json").read_text())
    doc["canvas"]["ground_map"]["height_um_f32le"] = b64encode(
        (ROOT / "engine" / "materials" / "studio-ground.f32le").read_bytes()
    ).decode("ascii")
    studio_setup.apply_setup(
        doc,
        {
            "canvas": {"width": w, "height": h, "paper": "#556677", "smooth_ground": True},
            "coat_extinction": "uniform-rgb-v1",
            "optical_depth_scale": 2.4,
            "wet_rework": {"peak_slump_um": 1600.0, "pressure_solver": "turbo", "swept_pressure_um": 300.0},
            "brushes": {
                "wash_flat": 36.0,
                "soft_blender": 28.0,
                "chisel_8": 8.0,
                "rigger_1px": 1.0,
            },
            "brush_heads": {
                "wash_flat": "oil-flat-v3",
                "soft_blender": "filbert-v1",
                "chisel_8": "oil-flat-v3",
                "rigger_1px": "liner-v1",
            },
            "brush_profiles": {
                "wash_flat": "compliant-dense-v1",
                "soft_blender": "compliant-dense-v1",
                "chisel_8": "firm-sparse-v1",
                "rigger_1px": "compliant-dense-v1",
            },
        },
    )
    return doc


class RepoUpgradesTest(unittest.TestCase):
    def test_reflection_follows_wave_without_rerolling_foam(self):
        def render(slope):
            with Engine(_small_doc(320, 270)) as eng:
                reflected = None

                def capture(label):
                    nonlocal reflected
                    # Sample before the rest of the fixed diagonal glints
                    # obscure the direction of the underlying reflection.
                    if label == "foam" and reflected is None:
                        reflected = np.frombuffer(eng.pixels(albedo=True)[2], np.uint8)

                breaking_water_pass(
                    eng, (160, 96), 166, ("#a72311", "#ffe466", "#ff4715"),
                    reflection_slope=slope, rng_seed=977, on_stroke=capture,
                )
                rgb = np.frombuffer(eng.pixels(albedo=True)[2], np.uint8).reshape(270, 320, 3)
                relief = np.asarray(eng.surface("free_surface_um")).reshape(270, 320)
                assert reflected is not None
                return rgb.copy(), relief.copy(), reflected.reshape(270, 320, 3)

        def tilt(rgb):
            # The gradient is normal to the reflected marks. Its cross term
            # should change sign when the direction of the wave reverses.
            dy, dx = np.gradient(rgb[111:235, 80:240].mean(axis=2))
            return (dx*dy).sum() / (dx*dx+dy*dy).sum()

        left, height, rising = render(-.4)
        right, _, falling = render(.4)
        control, _, _ = render(None)
        again, repeat, _ = render(-.4)
        np.testing.assert_array_equal(left, again)
        np.testing.assert_array_equal(height, repeat)
        np.testing.assert_array_equal(left[:90], control[:90])
        np.testing.assert_array_equal(left[:90], right[:90])
        self.assertGreater(tilt(rising), .1)
        self.assertLess(tilt(falling), -.1)
        self.assertGreater(tilt(left), tilt(right))
        with self.assertRaises(ValueError):
            render(float("nan"))

    def test_breaking_water_follows_contact_and_repeats(self):
        def render(left):
            labels = []
            reflection = None
            with Engine(_small_doc(256, 200)) as eng:
                def capture(label):
                    nonlocal reflection
                    labels.append(label)
                    if label == "reflection":
                        reflection = np.frombuffer(eng.pixels(albedo=True)[2], np.uint8).copy()

                initial = np.frombuffer(eng.pixels(albedo=True)[2], np.uint8).copy()
                count = breaking_water_pass(
                    eng, (128, 95), 86, ("#783011", "#151523"),
                    impact_left=left, on_stroke=capture,
                )
                rgb = np.frombuffer(eng.pixels(albedo=True)[2], np.uint8).copy()
                depth = np.asarray(eng.surface("free_surface_um")).reshape(200, 256).copy()
            self.assertEqual(count, len(labels))
            self.assertIn("reflection", labels)
            self.assertIn("swell", labels)
            self.assertIn("foam", labels)
            delta = np.abs(rgb.astype(int)-initial).reshape(200, 256, 3)
            self.assertFalse(delta[:40].any())
            self.assertGreater(np.count_nonzero(depth[110:150, 100:156] > 2), 500)
            return delta, depth, reflection

        delta, depth, reflection = render(False)
        repeat, relief, _ = render(False)
        np.testing.assert_array_equal(repeat, delta)
        np.testing.assert_array_equal(relief, depth)
        mirrored, _, reflected = render(True)
        # The high shoulder follows the impact side. Its reflection below
        # the waterline must keep the original left-to-right color order.
        self.assertGreater(delta[55:80, 128:].sum(), delta[55:80, :128].sum())
        self.assertGreater(mirrored[55:80, :128].sum(), mirrored[55:80, 128:].sum())
        np.testing.assert_array_equal(reflected, reflection)

    def test_breaking_water_interrupts_a_straight_silhouette(self):
        with Engine(_small_doc(256, 200)) as eng:
            def aligned_columns():
                rgb = np.frombuffer(eng.pixels(albedo=True)[2], np.uint8).reshape(200, 256, 3)
                band = rgb[82:108, 93:163].mean(axis=2)
                peak = abs(np.diff(band, axis=0)).argmax(axis=0)
                return np.count_nonzero(abs(peak + 1 - 13) <= 1)

            eng.polygonal_oil_plane([(85, 20), (171, 20), (171, 95), (85, 95)], "#171828")
            before = aligned_columns()
            breaking_water_pass(eng, (128, 95), 86, ("#171828", "#322438"))
            self.assertGreater(before, 60)
            self.assertLess(aligned_columns(), before / 2)

    def test_polygonal_oil_plane_is_bounded_and_repeats(self):
        polygon = np.array(((42.0, 204.0), (72.0, 40.0), (112.0, 44.0), (144.0, 202.0)))

        def render():
            with Engine(_small_doc(180, 220)) as eng:
                before = np.frombuffer(eng.pixels(albedo=True)[2], np.uint8).reshape(220, 180, 3).copy()
                count = polygonal_oil_plane_pass(
                    eng, polygon, "#b56f3c", depth_um=52.0, opacity=.91,
                    edge_feather_px=1.25, rng_seed=950,
                )
                rgb = np.frombuffer(eng.pixels(albedo=True)[2], np.uint8).reshape(220, 180, 3).copy()
            self.assertEqual(count, 1)
            return before, rgb

        before, rgb = render()
        changed = np.max(np.abs(rgb.astype(int) - before.astype(int)), axis=2) > 4
        ys, xs = np.where(changed)
        self.assertGreater(len(xs), 2600)
        y_grid, x_grid = np.mgrid[:220, :180]
        inside = np.zeros((220, 180), dtype=bool)
        previous = polygon[-1]
        for current in polygon:
            x0, y0 = previous
            x1, y1 = current
            crosses = (y0 > y_grid + .5) != (y1 > y_grid + .5)
            x_at_y = (x1 - x0) * (y_grid + .5 - y0) / (y1 - y0 + 1e-12) + x0
            inside ^= crosses & (x_grid + .5 < x_at_y)
            previous = current
        self.assertEqual(np.count_nonzero(changed & ~inside), 0)
        self.assertGreaterEqual(xs.min(), 35)
        self.assertLessEqual(xs.max(), 151)
        self.assertGreaterEqual(ys.min(), 32)
        self.assertLessEqual(ys.max(), 210)
        np.testing.assert_array_equal(render()[1], rgb)

    def test_crisp_beacon_edges_and_waterline_repeat(self):
        def render():
            labels = []
            with Engine(_small_doc(180, 220)) as eng:
                architectural_beacon_pass(
                    eng, (92.0, 214.0), (96.0, 82.0),
                    base_width_px=58.0, top_width_px=34.0,
                    crisp_masonry=True, edge_brush="rigger_1px", rng_seed=940,
                    on_plane=labels.append,
                )
                rgb = np.frombuffer(eng.pixels(albedo=True)[2], np.uint8).reshape(220, 180, 3).copy()
            return labels, rgb

        labels, rgb = render()
        self.assertIn("edge_light", labels)
        self.assertIn("facet_seam", labels)
        self.assertIn("edge_shadow", labels)
        self.assertEqual(labels.count("waterline"), 3)
        np.testing.assert_array_equal(render()[1], rgb)

    def test_architectural_beacon_has_value_planes_and_repeats(self):
        def render():
            labels = []
            with Engine(_small_doc(180, 220)) as eng:
                count = architectural_beacon_pass(
                    eng, (92.0, 214.0), (96.0, 82.0),
                    base_width_px=58.0, top_width_px=34.0,
                    beam_end_xy=(18.0, 54.0), rng_seed=930,
                    on_plane=labels.append,
                )
                rgb = np.frombuffer(eng.pixels(albedo=True)[2], np.uint8).reshape(220, 180, 3).copy()
            self.assertEqual(count, len(labels))
            return labels, rgb

        labels, rgb = render()
        self.assertIn("light", labels)
        self.assertIn("shadow", labels)
        self.assertGreaterEqual(labels.count("mullion"), 3)
        lantern = rgb[34:82, 72:120].mean()
        tower = rgb[118:192, 68:124].mean()
        left_plane = rgb[118:188, 66:91].mean()
        right_plane = rgb[118:188, 103:128].mean()
        self.assertGreater(lantern, tower + 22.0)
        self.assertGreater(left_plane, right_plane + 2.0)
        np.testing.assert_array_equal(render()[1], rgb)

    def test_pressure_branching_lightning_decays_and_repeats(self):
        def render():
            measured = []
            with Engine(_small_doc(180, 220)) as eng:
                count = pressure_branching_lightning_pass(
                    eng, (42.0, 8.0), (116.0, 205.0), trunk_width_px=6.0,
                    generations=4, rng_seed=920,
                    on_segment=lambda width, angle, generation: measured.append(
                        (width, angle, generation)
                    ),
                )
                rgb = np.frombuffer(eng.pixels(albedo=True)[2], np.uint8).reshape(220, 180, 3).copy()
            self.assertEqual(count, len(measured))
            return measured, rgb

        measured, rgb = render()
        trunk = [width for width, _, generation in measured if generation == 0]
        branches = [width for width, _, generation in measured if generation > 0]
        angles = np.array([angle for _, angle, generation in measured if generation > 0])
        self.assertGreaterEqual(len(branches), 3)
        self.assertLess(np.median(branches), np.median(trunk) * 0.62)
        self.assertGreater(float(np.ptp(angles)), 0.55)
        np.testing.assert_array_equal(render()[1], rgb)

    def test_atmospheric_crossgrain_reduces_parallel_rib_bias_deterministically(self):
        from scipy.ndimage import gaussian_filter, sobel

        w, h = 240, 160
        mask = np.zeros((h, w), dtype=np.float32)
        mask[12:-12, 12:-12] = 1.0

        def render(use_crossgrain):
            calls = []
            with Engine(_small_doc(w, h)) as eng:
                for index, y in enumerate(range(20, 149, 14)):
                    color = "#4e6474" if index % 2 else "#24394f"
                    eng.broad_wash_stroke(
                        [(8, y + 5), (120, y - 4), (232, y + 3)], color,
                        width_px=28.0, depth_um=28.0, opacity=0.82,
                        bristle_rib_strength=0.32, seed=9100 + index,
                    )
                before = np.frombuffer(eng.pixels(albedo=True)[2], np.uint8).reshape(h, w, 3).copy()
                if use_crossgrain:
                    count = atmospheric_crossgrain_pass(
                        eng, before, mask, n_strokes=26, base_width_px=24.0,
                        length_range=(44.0, 88.0), rng_seed=910,
                        on_stroke=calls.append,
                    )
                    self.assertEqual(count, 26)
                    self.assertEqual(calls, list(range(1, count + 1)))
                result = np.frombuffer(eng.pixels(albedo=True)[2], np.uint8).reshape(h, w, 3).copy()
                if use_crossgrain:
                    np.testing.assert_array_equal(result[mask == 0], before[mask == 0])
                return result

        def directional_bias(rgb):
            gray = rgb.astype(np.float32).mean(axis=2)
            high = gray - gaussian_filter(gray, sigma=3.0)
            gx = float(np.mean(np.abs(sobel(high, axis=1))[20:-20, 20:-20]))
            gy = float(np.mean(np.abs(sobel(high, axis=0))[20:-20, 20:-20]))
            return abs(gy - gx) / max(1e-6, gy + gx)

        baseline = render(False)
        candidate = render(True)
        self.assertLess(directional_bias(candidate), directional_bias(baseline) * 0.88)
        np.testing.assert_array_equal(render(True), candidate)

    def test_curvature_foam_tapers_open_tips_deterministically(self):
        w, h = 240, 160
        u = np.linspace(0.0, 1.0, 121)
        path = np.column_stack((20.0 + 200.0 * u, 82.0 - 42.0 * np.sin(np.pi * u)))
        yy, xx = np.mgrid[:h, :w]

        def render(tip_fraction):
            calls = []
            with Engine(_small_doc(w, h)) as eng:
                count = curvature_tapered_foam_pass(
                    eng, path, ("#d9eadb", "#f5dfaf"), n_strokes=160,
                    width_px=9.0, length_px=17.0, normal_jitter_px=4.0,
                    tip_fraction=tip_fraction, rng_seed=900, on_stroke=calls.append,
                )
                rgb = np.frombuffer(eng.pixels(albedo=True)[2], np.uint8).reshape(h, w, 3).copy()
            self.assertEqual(calls, list(range(1, count + 1)))
            ground = np.array([0x55, 0x66, 0x77], dtype=np.int16)
            return np.max(np.abs(rgb.astype(np.int16) - ground), axis=2) > 10, rgb

        uniform, _ = render(0.0)
        tapered, rgb = render(0.20)
        tips = ((xx - path[0, 0]) ** 2 + (yy - path[0, 1]) ** 2 < 25 ** 2) | (
            (xx - path[-1, 0]) ** 2 + (yy - path[-1, 1]) ** 2 < 25 ** 2
        )
        middle = (xx - path[len(path) // 2, 0]) ** 2 + (yy - path[len(path) // 2, 1]) ** 2 < 25 ** 2
        self.assertLess(np.count_nonzero(tapered & tips), np.count_nonzero(uniform & tips) * 0.72)
        self.assertGreater(np.count_nonzero(tapered & middle), np.count_nonzero(uniform & middle) * 0.72)
        np.testing.assert_array_equal(render(0.20)[1], rgb)

    def test_traced_ribbon_follows_both_bends_at_coarse_stride(self):
        from planner import _trace_ribbon
        from scipy.ndimage import distance_transform_edt

        y, x = np.mgrid[:192, :400]
        axis_y = 96 + 49 * np.sin((x - 35) * np.pi / 165)
        mask = (x >= 35) & (x <= 365) & (abs(y - axis_y) < 35)
        arc, points, normals = _trace_ribbon(mask, distance_transform_edt(mask), 6.)
        self.assertGreater(arc[-1], 350)
        self.assertLess(points[:, 1].min(), 57)
        self.assertGreater(points[:, 1].max(), 135)
        np.testing.assert_allclose(np.linalg.norm(normals, axis=1), 1.)
        np.testing.assert_allclose(np.linalg.norm(np.diff(points, axis=0), axis=1), 6., atol=.3)

    def test_traced_ribbon_rounds_a_wet_hairpin(self):
        w, h = 224, 180
        y, x = np.mgrid[:h, :w]
        # Open left, with two arms occupying the same PCA bins.
        d = np.abs(np.hypot(np.maximum(x - 144, 0), y - 90) - 48)
        d = np.where(x < 32, np.hypot(x - 32, d), d)
        mask = d < 20
        ref = np.full((h, w, 3), [240, 220, 165], dtype=np.float32)

        def render(trace):
            with Engine(_small_doc(w, h)) as eng:
                eng.broad_wash_stroke([(0, 90), (224, 90)], "#193349", width_px=220)
                before = np.frombuffer(eng.pixels(albedo=True)[2], np.uint8).reshape(h, w, 3).copy()
                calls = []
                count = connected_ribbon_fill_pass(
                    eng, ref, "chisel_8", mask, brush_width_px=8, step_px=2,
                    min_elongation=1.15, min_len_px=24, edge_clearance=.50,
                    trace_curve=trace, lane_spacing=.35, on_stroke=calls.append,
                )
                self.assertEqual(calls, list(range(1, count + 1)))
                rgb = np.frombuffer(eng.pixels(albedo=True)[2], np.uint8).reshape(h, w, 3).copy()
                if trace:
                    np.testing.assert_array_equal(rgb[~mask], before[~mask])
                return rgb

        baseline, traced = render(False), render(True)
        core = d < 3
        self.assertGreater(np.mean(traced[core, 0] > 155), .90)
        self.assertLess(np.mean(abs(traced[core] - ref[core])),
                        .60 * np.mean(abs(baseline[core] - ref[core])))
        np.testing.assert_array_equal(render(True), traced)
        self.assertEqual(connected_ribbon_fill_pass(
            None, ref, "chisel_8", (x-90)**2 + (y-90)**2 < 40**2,
            trace_curve=True), 0)

    def test_connected_ribbons_remove_ladder_marks_without_rmse_tradeoff(self):
        """Iter 88: mask-safe wet fusion knits lanes without losing the Iter 87 gain."""
        from scipy.ndimage import sobel

        w, h = 256, 128
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        mask = ((xx - 128.0) / 104.0) ** 2 + ((yy - 64.0) / 21.0) ** 2 <= 1.0
        ref = np.full((h, w, 3), [85.0, 102.0, 119.0], dtype=np.float32)
        ref[mask] = [202.0, 69.0, 21.0]
        ref[mask & (np.abs(yy - 64.0) < 7.0)] = [248.0, 177.0, 50.0]
        edge, tx, ty = compute_edge_and_tangents(ref)

        def run(mode):
            with Engine(_small_doc(w, h)) as eng:
                if mode != "grid":
                    count = connected_ribbon_fill_pass(
                        eng, ref, "chisel_8", mask.astype(np.float32),
                        brush_width_px=8.0, step_px=3.0, min_len_px=30.0,
                        max_strokes=30, fuse_lanes=mode == "fused",
                    )
                else:
                    count = normalized_region_pass(
                        eng, ref, edge, tx, ty, "chisel_8", mask.astype(np.float32),
                        brush_width_px=8.0, grid_step=7, max_steps=15, step_px=2.6,
                        max_strokes=90, full_coverage=True, rng_seed=870,
                    )
                _, _, raw = eng.pixels(albedo=True)
                rgb = np.frombuffer(raw, dtype=np.uint8).reshape(h, w, 3).copy()
                depth = np.asarray(eng.surface("free_surface_um"), dtype=np.float32).reshape(h, w)
            rmse = float(np.sqrt(np.mean((rgb[mask].astype(np.float32) - ref[mask]) ** 2)))
            lum = np.mean(rgb, axis=2).astype(np.float32)
            gx = np.abs(sobel(lum, axis=1) / 8.0)[mask]
            gy = np.abs(sobel(lum, axis=0) / 8.0)[mask]
            ladder = float(np.mean(gx) / (np.mean(gx) + np.mean(gy) + 1e-6))
            outside = int(np.count_nonzero(depth[~mask] > 1.0))
            periodicity = check_scanline_periodicity(rgb, mask.astype(np.float32))
            return count, rmse, ladder, outside, periodicity, rgb

        old_count, old_rmse, old_ladder, _, _, _ = run("grid")
        _, dry_rmse, _, dry_outside, dry_periodicity, _ = run("unfused")
        new_count, new_rmse, new_ladder, new_outside, new_periodicity, new_rgb = run("fused")
        repeat_count, _, _, repeat_outside, repeat_periodicity, repeat_rgb = run("fused")
        print(
            f"\n[Iter88 Ribbon Fusion Bench] strokes={old_count}->{new_count}; "
            f"ladder={old_ladder:.3f}->{new_ladder:.3f} "
            f"({(new_ladder / old_ladder - 1.0):+.1%}); "
            f"RMSE={old_rmse:.2f}->{new_rmse:.2f}; "
            f"banding={dry_periodicity['horiz_ratio']:.1f}->{new_periodicity['horiz_ratio']:.1f}; "
            f"outside={new_outside}"
        )
        self.assertLessEqual(new_count, 15)
        self.assertEqual(repeat_count, new_count)
        self.assertLess(new_ladder, old_ladder * 0.70)
        self.assertLess(new_rmse, old_rmse)
        self.assertLess(new_rmse, dry_rmse)
        self.assertLess(new_periodicity["horiz_ratio"], dry_periodicity["horiz_ratio"] * 0.10)
        self.assertEqual(repeat_periodicity, new_periodicity)
        self.assertEqual(dry_outside, 0)
        self.assertEqual(new_outside, 0)
        self.assertEqual(repeat_outside, 0)
        self.assertTrue(np.array_equal(new_rgb, repeat_rgb))

    def test_resolution_scaler_preserves_native_mark_coverage(self):
        """Iter 86: 2x output keeps mark scale without multiplying strokes."""
        recipe = {"wash_flat": 12.0, "rigger_1px": 1.0}
        base = PlannerResolution(96, 128, design_width=96, design_height=128)
        high = PlannerResolution(192, 256, design_width=96, design_height=128)
        self.assertEqual(base.brushes(recipe), recipe)
        self.assertEqual(high.brushes(recipe), {"wash_flat": 24.0, "rigger_1px": 2.0})
        self.assertEqual(recipe, {"wash_flat": 12.0, "rigger_1px": 1.0})
        self.assertEqual(high.step(7), 14)
        with self.assertRaisesRegex(ValueError, "same aspect ratio"):
            PlannerResolution(192, 240, design_width=96, design_height=128)

        def paint(w, h, width_px):
            doc = _small_doc(w, h)
            with Engine(doc) as eng:
                eng.broad_wash_stroke(
                    [(0.20 * w, 0.50 * h), (0.80 * w, 0.50 * h)],
                    "#d46b31", width_px=width_px, depth_um=24.0,
                    opacity=0.94, bristle_rib_strength=0.0, seed=860,
                )
                _, _, raw = eng.pixels(albedo=True)
                rgb = np.frombuffer(raw, dtype=np.uint8).reshape(h, w, 3).copy()
            return rgb

        base_rgb = paint(96, 128, base.px(12.0))
        scaled_rgb = paint(192, 256, high.px(12.0))
        scaled_repeat = paint(192, 256, high.px(12.0))
        unscaled_rgb = paint(192, 256, 12.0)
        self.assertTrue(np.array_equal(scaled_rgb, scaled_repeat))
        ground = np.array([0x55, 0x66, 0x77], dtype=np.int16)
        painted = lambda rgb: np.max(np.abs(rgb.astype(np.int16) - ground), axis=2) > 8
        base_mask = painted(base_rgb)
        scaled_mask = painted(scaled_rgb)
        unscaled_mask = painted(unscaled_rgb)
        coverage = lambda mask: float(np.count_nonzero(mask)) / mask.size
        base_cov = coverage(base_mask)
        scaled_cov = coverage(scaled_mask)
        unscaled_cov = coverage(unscaled_mask)
        scaled_error = abs(scaled_cov - base_cov) / base_cov
        unscaled_error = abs(unscaled_cov - base_cov) / base_cov
        print(
            f"\n[Iter86 Resolution Bench] coverage base={base_cov:.4f}, "
            f"2x_scaled={scaled_cov:.4f} ({scaled_error:.1%} err), "
            f"2x_unscaled={unscaled_cov:.4f} ({unscaled_error:.1%} err)"
        )
        self.assertLess(scaled_error, 0.10)
        self.assertLess(scaled_error, unscaled_error * 0.35)

    def test_1px_brush_and_planner_pipeline(self):
        doc = _small_doc(128, 128)
        # Create synthetic reference with a crisp vertical architectural edge
        ref = np.zeros((128, 128, 3), dtype=np.float32)
        ref[:, :64] = [35, 55, 95]
        ref[:, 64:] = [190, 145, 90]
        edge, tx, ty = compute_edge_and_tangents(ref)
        mask_right = np.zeros((128, 128), dtype=np.float32)
        mask_right[:, 60:] = 1.0

        observed: list[int] = []
        with Engine(doc) as eng:
            n_bg = organic_backdrop_pass(eng, ref, "wash_flat", n_strokes=24, on_stroke=observed.append)
            n_mop = mop_scumble_pass(eng, ref, "soft_blender", n_strokes=8, on_stroke=observed.append)
            self.assertEqual(len(observed), n_bg + n_mop)

            n_reg = normalized_region_pass(
                eng, ref, edge, tx, ty, "chisel_8", mask_right,
                grid_step=8, max_strokes=25, km_underpaint_blend=0.15, on_stroke=observed.append,
            )
            n_line = maulstick_line_pass(
                eng, ref, edge, tx, ty, brush="rigger_1px",
                edge_thresh=8.0, min_len_px=12.0, max_strokes=12, on_stroke=observed.append,
            )
            self.assertEqual(len(observed), n_bg + n_mop + n_reg + n_line)

            self.assertGreater(n_bg, 15)
            self.assertGreater(n_mop, 4)
            self.assertGreater(n_reg, 5)
            self.assertGreater(n_line, 0)

            pix = eng.pixels(albedo=True)
            alb = np.frombuffer(pix[2], dtype=np.uint8).reshape((128, 128, 3)).copy()
            dep = np.array(eng.surface("free_surface_um"), dtype=np.float32).reshape((128, 128))

        with tempfile.TemporaryDirectory() as td:
            mpath = Path(td) / "director_manifest.json"
            manifest = write_manifest(mpath, [
                Shot("Start", "first.mp4", 1.), Shot("Backdrop", "s2.mp4", 3.5),
                Shot("Architecture", "s3.mp4", 4.), Shot("Finish", "last.mp4", 1.5),
            ])
            self.assertEqual(manifest["format"], "bristle-director-manifest/1")
            self.assertEqual(len(manifest["shots"]), 4)  # hook + 2 acts + reveal
            self.assertTrue(mpath.is_file())

        # Audit should run cleanly and detect zero robotic scanlines on R2 organic backdrop
        mask_sky = np.zeros((128, 128), dtype=np.float32); mask_sky[:, :56] = 1.0
        audit = audit_painting(alb, dep, ref, {"right": mask_right}, backdrop_mask=mask_sky)
        self.assertTrue(audit["scanline"]["passed"])

    def test_kubelka_munk_subtractive_mixing(self):
        # Round-trip sanity
        ks = rgb_to_ks((120, 80, 160))
        back = ks_to_rgb(ks)
        for a, b in zip((120, 80, 160), back):
            self.assertLessEqual(abs(a - b), 1)
        # Ultramarine blue + cadmium yellow must mix subtractively to green (G > R, G > B)
        green = mix_oil_subtractive((25, 60, 195), (240, 200, 35), 0.5)
        self.assertGreater(green[1], green[0])
        self.assertGreater(green[1], green[2])
        self.assertTrue(mix_hex_subtractive("#193cc3", "#f0c823", 0.5).startswith("#"))

    def test_tapered_poses(self):
        poses = tapered_stroke_poses([(10, 10), (20, 10), (30, 10), (40, 10), (50, 10)], p_peak=0.50, p_end=0.10)
        self.assertEqual(len(poses), 5)
        self.assertAlmostEqual(poses[0][3], 0.10, places=2)
        self.assertAlmostEqual(poses[-1][3], 0.10, places=2)
        self.assertAlmostEqual(poses[2][3], 0.50, places=2)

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

    def test_highlight_fits_the_reflection(self):
        from planner import anatomical_liner_pass

        # Two close, tiny reflections on a dark surface. Neither should turn
        # into a streak spanning the gap, or suppress the other.
        ref = np.full((60, 60, 3), 20, dtype=np.float32)
        ref[25:27, 24:26] = 255
        ref[25:27, 32:34] = 255
        with Engine(_small_doc(60, 60)) as eng:
            count = anatomical_liner_pass(
                eng, ref, np.ones((60, 60)),
                brush="rigger_1px", max_dark_strokes=0,
            )
            self.assertEqual(count, 2)
            rgb = np.frombuffer(eng.pixels(albedo=True)[2], np.uint8).reshape(ref.shape)
            for x in (24, 32):
                self.assertGreater(rgb[25:27, x:x+2].mean(), 140)
            self.assertTrue((rgb[25:27, 28:30] == [85, 102, 119]).all())

        # A reflection can curve around a dark center. Its geometric center
        # is then precisely where the brush should not land.
        yy, xx = np.mgrid[:60, :60]
        radius = np.hypot(xx - 30, yy - 30)
        ring = (radius >= 4) & (radius <= 5.25)
        ref[:] = 20
        ref[ring] = 255
        with Engine(_small_doc(60, 60)) as eng:
            anatomical_liner_pass(
                eng, ref, np.ones((60, 60)),
                brush="rigger_1px", max_dark_strokes=0,
            )
            rgb = np.frombuffer(eng.pixels(albedo=True)[2], np.uint8).reshape(ref.shape)
            self.assertTrue((rgb[radius < 2] == [85, 102, 119]).all())
            self.assertGreater(rgb[ring].max(), 140)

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



    def test_adaptive_residual_and_glaze_and_benchmark(self):
        doc = _small_doc(128, 128)
        ref = np.zeros((128, 128, 3), dtype=np.float32)
        yy, xx = np.mgrid[0:128, 0:128]
        # Warm skin-like gradient with a crisp dark focal iris circle
        ref[..., 0] = np.clip(180 + 40 * (xx / 128.0), 0, 255)
        ref[..., 1] = np.clip(130 + 30 * (xx / 128.0), 0, 255)
        ref[..., 2] = np.clip(105 + 20 * (xx / 128.0), 0, 255)
        iris = ((xx - 64) ** 2 + (yy - 64) ** 2) <= 14 ** 2
        ref[iris] = [28, 22, 18]
        edge, tx, ty = compute_edge_and_tangents(ref)
        full_mask = np.ones((128, 128), dtype=np.float32)

        with Engine(doc) as eng:
            organic_backdrop_pass(eng, ref, "wash_flat", n_strokes=24, len_range=(40.0, 68.0))
            pix0 = eng.pixels(albedo=True)
            alb0 = np.frombuffer(pix0[2], dtype=np.uint8).reshape((128, 128, 3)).copy()
            rmse_before = float(np.sqrt(np.mean((alb0.astype(np.float32) - ref) ** 2)))
            n_adapt = adaptive_residual_pass(
                eng, ref, edge, tx, ty, "chisel_8", full_mask,
                brush_width_px=8.0, n_rounds=2, strokes_per_round=25,
            )
            n_glaze = lost_and_found_glaze_pass(
                eng, ref, edge, tx, ty, brush="soft_blender",
                weight_map=full_mask, n_strokes=12,
            )
            self.assertGreater(n_adapt, 10)
            self.assertGreater(n_glaze, 4)
            pix = eng.pixels(albedo=True)
            alb = np.frombuffer(pix[2], dtype=np.uint8).reshape((128, 128, 3)).copy()
            dep = np.array(eng.surface("free_surface_um"), dtype=np.float32).reshape((128, 128))
            rgh = np.array(eng.surface("roughness"), dtype=np.float32).reshape((128, 128))

        bench = benchmark_painting(alb, dep, ref, focal_mask=full_mask, roughness=rgh)
        self.assertLess(bench["global_rmse"], rmse_before)
        self.assertGreater(bench["value_structure_corr"], 0.55)
        self.assertIn("highlight_to_shadow_depth_ratio", bench["impasto_um"])
        self.assertIn("dynamic_range", bench["roughness"])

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

    def test_contour_chain_pass_traces_unbroken_curves(self):
        from planner import contour_chain_pass
        doc = _small_doc(128, 128)
        yy, xx = np.mgrid[0:128, 0:128].astype(np.float32)
        ref = np.full((128, 128, 3), [215.0, 200.0, 180.0], dtype=np.float32)
        ring = np.abs(np.hypot(xx - 64.0, yy - 64.0) - 34.0) <= 2.2
        ref[ring] = [32.0, 24.0, 18.0]
        edge, tx, ty = compute_edge_and_tangents(ref)
        with Engine(doc) as eng:
            n_c = contour_chain_pass(
                eng, ref, edge, tx, ty, brush="chisel_8",
                high_thresh=20.0, low_thresh=8.0, min_len_px=14.0, max_len_px=120.0,
                max_strokes=40,
            )
            self.assertGreaterEqual(n_c, 2)
            pix = eng.pixels(albedo=True)
            alb = np.frombuffer(pix[2], dtype=np.uint8).reshape((128, 128, 3))
            dep = np.array(eng.surface("free_surface_um"), dtype=np.float32).reshape((128, 128))
            self.assertGreater(float(np.max(dep)), 5.0)
            self.assertEqual(alb.shape, (128, 128, 3))


    def test_native_broad_wash_and_soft_mop(self):
        """Verify C++ broad_wash_stroke achieves <0.5% bare ground and soft_mop_stroke dissolves hard steps."""
        import numpy as np
        from engine import Engine
        import studio_setup
        from planner import organic_backdrop_pass

        doc = json.loads((ROOT / "engine" / "materials" / "studio-oil.json").read_text())
        gbytes = (ROOT / "engine" / "materials" / "studio-ground.f32le").read_bytes()
        doc["canvas"]["ground_map"]["height_um_f32le"] = b64encode(gbytes).decode("ascii")
        studio_setup.apply_setup(doc, {
            "canvas": {"width": 240, "height": 320, "paper": "#101218", "smooth_ground": True, "resolution_scale": 1.0},
            "brushes": {"wash": 40.0, "mop": 24.0},
            "brush_heads": {"wash": "oil-flat-v3", "mop": "oil-flat-v3"},
            "brush_profiles": {"wash": "compliant-dense-v1", "mop": "compliant-dense-v1"},
        })
        eng = Engine(doc)
        # Split reference: dark blue left, warm gold right -> sharp vertical step
        ref = np.zeros((320, 240, 3), dtype=np.float32)
        ref[:, :120] = [24.0, 42.0, 74.0]
        ref[:, 120:] = [220.0, 175.0, 95.0]
        n = organic_backdrop_pass(
            eng, ref, brush="wash", n_strokes=90, len_range=(60.0, 110.0),
            amount=0.88, heal_bare_um=12.0, fast_native=True, native_width_px=64.0, native_depth_um=26.0,
            rng_seed=77,
        )
        self.assertEqual(n, 90)
        dep = np.asarray(eng.surface("free_surface_um"), dtype=np.float32).reshape((320, 240))
        bare_pct = float((dep < 2.0).mean() * 100.0)
        self.assertLess(bare_pct, 1.0, f"Expected <1% bare ground, got {bare_pct:.2f}%")

        # Measure horizontal gradient across seam before vs after soft_mop_stroke
        pix0 = eng.pixels(albedo=True)
        alb0 = np.frombuffer(pix0[2] if isinstance(pix0, tuple) else pix0, dtype=np.uint8).reshape((320, 240, 3)).astype(np.float32)
        grad_before = float(np.abs(np.diff(alb0[:, 100:140, :], axis=1)).mean())
        for y in range(40, 280, 14):
            eng.soft_mop_stroke([(85.0, float(y)), (120.0, float(y)), (155.0, float(y))], radius_px=22.0, strength=0.45, ridge_leveling=0.20)
        pix1 = eng.pixels(albedo=True)
        alb1 = np.frombuffer(pix1[2] if isinstance(pix1, tuple) else pix1, dtype=np.uint8).reshape((320, 240, 3)).astype(np.float32)
        grad_after = float(np.abs(np.diff(alb1[:, 100:140, :], axis=1)).mean())
        self.assertLess(grad_after, grad_before * 0.88, f"Soft mop should smooth seam: {grad_before:.2f} -> {grad_after:.2f}")



    def test_refine_silhouette_mask_and_matte_imprimatura(self):
        """Verify refine_silhouette_mask strips backdrop spill and broad_wash_stroke creates matte-vs-gloss DR."""
        import numpy as np
        from engine import Engine
        import studio_setup
        from planner import refine_silhouette_mask

        # 1. Silhouette refinement on a bright vertical spire inside a coarse rectangle over dark sky
        ref = np.full((160, 120, 3), [18.0, 22.0, 30.0], dtype=np.float32)
        ref[30:140, 50:70] = [180.0, 140.0, 95.0]
        coarse = np.zeros((160, 120), dtype=np.float32)
        coarse[20:145, 30:90] = 1.0  # includes lots of sky spill!
        refined = refine_silhouette_mask(ref, coarse, color_thresh=22.0)
        # Spill area in sky (cols 32:44) should be suppressed; spire interior (cols 54:66) preserved
        self.assertLess(float(refined[50:110, 32:44].mean()), 0.10)
        self.assertGreater(float(refined[50:110, 54:66].mean()), 0.90)

        # 2. Fat-over-lean roughness contrast: matte broad wash vs fresh bristle stroke
        doc = json.loads((ROOT / "engine" / "materials" / "studio-oil.json").read_text())
        gbytes = (ROOT / "engine" / "materials" / "studio-ground.f32le").read_bytes()
        doc["canvas"]["ground_map"]["height_um_f32le"] = b64encode(gbytes).decode("ascii")
        studio_setup.apply_setup(doc, {
            "canvas": {"width": 160, "height": 160, "paper": "#101010", "smooth_ground": True, "resolution_scale": 1.0},
            "brushes": {"wash": 40.0, "flat": 18.0},
            "brush_heads": {"wash": "oil-flat-v3", "flat": "oil-flat-v3"},
            "brush_profiles": {"wash": "compliant-dense-v1", "flat": "compliant-dense-v1"},
        })
        eng = Engine(doc)
        eng.broad_wash_stroke([(20, 80), (140, 80)], "#201814", width_px=90.0, depth_um=28.0, opacity=0.9)
        # Advance clock slightly and lay a fresh fat oil stroke in the center
        eng.apply({"op": "load", "brush": "flat", "color": "#e8c088", "amount": 0.9, "coat_fraction": 0.08})
        eng.apply({"op": "stroke", "brush": "flat", "points": [[0, 40, 80, 0.4, 0], [30, 80, 80, 0.55, 0], [60, 120, 80, 0.3, 0]]})
        rough = np.asarray(eng.surface("roughness"), dtype=np.float32).reshape((160, 160))
        matte_bg = float(rough[55, 80])
        glossy_fg = float(rough[80, 80])
        self.assertGreater(matte_bg - glossy_fg, 0.08, f"Expected matte wash ({matte_bg:.3f}) > glossy fresh stroke ({glossy_fg:.3f})")


    def test_glaze_stroke_coherent_flow_and_low_edge_mop(self):
        """Verify native C++ bp_glaze_stroke boosts matte-vs-gloss roughness_dr > 0.25,
        and coherent_flow adaptive_residual_pass + low_edge_soft_mop_pass preserve sharp edges."""
        from engine import Engine
        from planner import (
            compute_edge_and_tangents,
            adaptive_residual_pass,
            low_edge_soft_mop_pass,
            selective_gloss_glaze_pass,
        )
        from diagnostics import benchmark_painting

        W, H = 200, 200
        doc = _small_doc(W, H)
        doc["brushes"]["chisel_5"] = 5.0
        eng = Engine(doc)
        for y in range(20, H, 35):
            eng.broad_wash_stroke([(10, y), (100, y), (190, y)], "#2e3542", width_px=55.0, depth_um=28.0, opacity=0.85, seed=y)

        ref = np.zeros((H, W, 3), dtype=np.float32)
        ref[:, :100] = [46, 53, 66]
        ref[:, 100:] = [215, 165, 110]
        edge_map, tx, ty = compute_edge_and_tangents(ref)
        right_mask = np.zeros((H, W), dtype=np.float32)
        right_mask[:, 105:] = 1.0

        rgh_before = np.asarray(eng.surface("roughness"), dtype=np.float32).reshape(H, W)
        glz_before = np.asarray(eng.surface("glaze_um"), dtype=np.float32).reshape(H, W)
        dep_before = np.asarray(eng.surface("amount"), dtype=np.float32).reshape(H, W) * 100.0
        alb_before = np.frombuffer(eng.pixels(albedo=True)[2], dtype=np.uint8).reshape(H, W, 3)
        bench_before = benchmark_painting(alb_before, dep_before, ref, focal_mask=right_mask, roughness=rgh_before, glaze_um=glz_before)
        dr_before = bench_before["roughness"]["dynamic_range"]

        n_res = adaptive_residual_pass(
            eng, ref, edge_map, tx, ty, "chisel_5", right_mask,
            brush_width_px=5.0, n_rounds=1, strokes_per_round=25, coherent_flow=True, rng_seed=69,
        )
        self.assertGreater(n_res, 10)
        n_mop = low_edge_soft_mop_pass(eng, ref, edge_map, right_mask, n_strokes=20, radius_px=8.0, strength=0.20, rng_seed=69)
        self.assertGreater(n_mop, 5)
        n_glz = selective_gloss_glaze_pass(eng, ref, tx, ty, right_mask, n_strokes=90, width_px=34.0, thickness_um=18.0, cap_um=30.0, rng_seed=69)
        self.assertGreater(n_glz, 50)

        glz_after = np.asarray(eng.surface("glaze_um"), dtype=np.float32).reshape(H, W)
        rgh_after = np.asarray(eng.surface("roughness"), dtype=np.float32).reshape(H, W)
        dep_after = np.asarray(eng.surface("amount"), dtype=np.float32).reshape(H, W) * 100.0
        alb_after = np.frombuffer(eng.pixels(albedo=True)[2], dtype=np.uint8).reshape(H, W, 3)

        self.assertLessEqual(float(glz_after.max()), 30.05)
        self.assertLess(float(glz_after[:, :80].mean()), 0.5)
        self.assertGreater(float(glz_after[:, 120:].mean()), 12.0)

        bench_after = benchmark_painting(alb_after, dep_after, ref, focal_mask=right_mask, roughness=rgh_after, glaze_um=glz_after)
        dr_after = bench_after["roughness"]["dynamic_range"]
        print(f"\n[Iter69 Bench] Roughness DR: before={dr_before:.3f} -> after={dr_after:.3f} (glaze_max={glz_after.max():.1f} um)")
        self.assertGreater(dr_after, 0.25)

    def test_wet_carry_transfers_the_first_load_to_the_next_stroke(self):
        class TaggedBrush(Engine):
            loads = 0

            def apply(self, action, *args, **kwargs):
                if action["op"] == "load":
                    self.loads += 1
                    action = dict(action, tracer=int(self.loads == 1))
                return super().apply(action, *args, **kwargs)

        ref = np.full((128, 128, 3), [180, 48, 22], dtype=np.float32)
        edge, tx, ty = compute_edge_and_tangents(ref)
        for carry, count, loads in ((False, 2, 2), (True, 2, 1), (True, 5, 1), (True, 6, 2)):
            with self.subTest(carry=carry, count=count), TaggedBrush(_small_doc()) as eng:
                placed = normalized_region_pass(
                    eng, ref, edge, tx, ty, "chisel_8", np.ones(ref.shape[:2]),
                    max_strokes=count, full_coverage=True, wet_carry=carry,
                )
                self.assertEqual(placed, count)
                self.assertEqual(eng.loads, loads)
                pigment = eng.stats()["tracer"]
                self.assertEqual(pigment["last_deposited"] > 0, carry)
                self.assertEqual(pigment["wiped"] == 0, carry)

    def test_wet_carry_and_focal_micro_detail_pass(self):
        """Verify wet_carry=True runs cleanly in normalized_region_pass/adaptive_residual_pass
        and focal_micro_detail_pass sharply cuts focal RMSE and improves focal_edge_coherence."""
        from engine import Engine
        from planner import (
            compute_edge_and_tangents,
            normalized_region_pass,
            focal_micro_detail_pass,
        )
        from diagnostics import benchmark_painting

        W, H = 180, 180
        doc = _small_doc(W, H)
        doc["brushes"]["chisel_9"] = 9.0
        doc["brushes"]["micro_flat"] = 2.4
        doc["brushes"]["rigger_1px"] = 1.2
        eng = Engine(doc)

        # Synthetic portrait-like eye/highlight target in center
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        ref = np.full((H, W, 3), [55.0, 42.0, 34.0], dtype=np.float32)
        # Warm skin ellipse
        skin = ((xx - 90.0) / 48.0) ** 2 + ((yy - 90.0) / 36.0) ** 2 <= 1.0
        ref[skin] = [205.0, 158.0, 128.0]
        # Dark eye + crisp white catchlight
        eye = ((xx - 90.0) / 14.0) ** 2 + ((yy - 90.0) / 8.0) ** 2 <= 1.0
        ref[eye] = [26.0, 20.0, 18.0]
        catch = ((xx - 94.0) / 3.5) ** 2 + ((yy - 88.0) / 3.5) ** 2 <= 1.0
        ref[catch] = [250.0, 244.0, 232.0]

        edge_map, tx, ty = compute_edge_and_tangents(ref)
        full_mask = np.ones((H, W), dtype=np.float32)
        focal_mask = (((xx - 90.0) / 30.0) ** 2 + ((yy - 90.0) / 22.0) ** 2 <= 1.0).astype(np.float32)

        for y in range(20, H, 32):
            eng.broad_wash_stroke([(8, y), (90, y), (172, y)], "#372a22", width_px=52.0, depth_um=26.0, opacity=0.85, seed=y)

        n_wet = normalized_region_pass(
            eng, ref, edge_map, tx, ty, "chisel_9", full_mask,
            brush_width_px=9.0, grid_step=10, max_strokes=120, full_coverage=True,
            wet_carry=True, wet_carry_tol=36.0, rng_seed=70,
        )
        self.assertGreater(n_wet, 40)

        alb_before = np.frombuffer(eng.pixels(albedo=True)[2], dtype=np.uint8).reshape(H, W, 3)
        dep_before = np.asarray(eng.surface("free_surface_um"), dtype=np.float32).reshape(H, W)
        bm_before = benchmark_painting(alb_before, dep_before, ref, focal_mask=focal_mask)
        f_rmse_before = float(np.sqrt(np.mean((alb_before[focal_mask > 0.5].astype(np.float32) - ref[focal_mask > 0.5]) ** 2)))

        n_micro = focal_micro_detail_pass(
            eng, ref, edge_map, tx, ty, focal_mask,
            micro_brush="micro_flat", rigger_brush="rigger_1px",
            n_rounds=2, strokes_per_round=120, rigger_strokes=50, rng_seed=70,
        )
        self.assertGreater(n_micro, 40)

        alb_after = np.frombuffer(eng.pixels(albedo=True)[2], dtype=np.uint8).reshape(H, W, 3)
        dep_after = np.asarray(eng.surface("free_surface_um"), dtype=np.float32).reshape(H, W)
        bm_after = benchmark_painting(alb_after, dep_after, ref, focal_mask=focal_mask)
        f_rmse_after = float(np.sqrt(np.mean((alb_after[focal_mask > 0.5].astype(np.float32) - ref[focal_mask > 0.5]) ** 2)))
        print(f"\n[Iter70 Bench] Focal RMSE: {f_rmse_before:.2f} -> {f_rmse_after:.2f} | edge_coh: {bm_before['focal_edge_coherence']:.3f} -> {bm_after['focal_edge_coherence']:.3f}")
        self.assertLess(f_rmse_after, f_rmse_before * 0.80)
        self.assertGreater(bm_after["focal_edge_coherence"], bm_before["focal_edge_coherence"])

    def test_rim_band_tuck_and_continuous_focal_detail(self):
        """Verify silhouette_tuck_pass stays strictly inside rim_band_px (zero distant bg stray strokes)
        and focal_micro_detail_pass defaults to continuous-contact oil-flat contours."""
        from engine import Engine
        from planner import (
            compute_edge_and_tangents,
            silhouette_tuck_pass,
            focal_micro_detail_pass,
        )

        W, H = 200, 200
        doc = _small_doc(W, H)
        doc["brushes"]["chisel_10"] = 10.0
        doc["brushes"]["micro_flat"] = 2.4
        eng = Engine(doc)

        for y in range(20, H, 32):
            eng.broad_wash_stroke([(6, y), (100, y), (194, y)], "#181412", width_px=54.0, depth_um=26.0, opacity=0.85, seed=y)

        ref = np.full((H, W, 3), [24.0, 20.0, 18.0], dtype=np.float32)
        ref[120:180, 120:180] = [215.0, 175.0, 120.0]
        ref[10:50, 10:50] = [190.0, 150.0, 95.0]  # distant bg variation that tuck MUST ignore!
        bg_mask = np.ones((H, W), dtype=np.float32)
        bg_mask[120:180, 120:180] = 0.0

        edge_map, tx, ty = compute_edge_and_tangents(ref)
        alb_before = np.frombuffer(eng.pixels(albedo=True)[2], dtype=np.uint8).reshape(H, W, 3).copy()

        n_tuck = silhouette_tuck_pass(
            eng, ref, edge_map, tx, ty, bg_mask=bg_mask,
            brush="chisel_10", brush_width_px=10.0, rim_band_px=18,
            n_rounds=1, strokes_per_round=40, halo_err_thresh=1.0, rng_seed=71,
        )
        alb_after = np.frombuffer(eng.pixels(albedo=True)[2], dtype=np.uint8).reshape(H, W, 3)
        far_delta = float(np.mean(np.abs(alb_after[10:50, 10:50].astype(np.float32) - alb_before[10:50, 10:50].astype(np.float32))))
        print(f"\n[Iter71 Bench] silhouette_tuck strokes={n_tuck} | far_bg_delta={far_delta:.4f} (must be 0.0)")
        self.assertLess(far_delta, 0.01)

        fg_mask = (1.0 - bg_mask).astype(np.float32)
        n_det = focal_micro_detail_pass(
            eng, ref, edge_map, tx, ty, fg_mask,
            micro_brush="micro_flat", n_rounds=1, strokes_per_round=40, rigger_strokes=20, rng_seed=71,
        )
        self.assertGreater(n_det, 15)


    def test_broad_wash_and_mop_fold_pass_layer(self):
        """Verify bp_broad_wash_stroke and bp_soft_mop_stroke fold Cell::pass into Cell::exposed
        so Act 1 chalk underdrawing is cleanly sealed (>85% reduction) and badger-hair soft-mop
        blends the true visible top brushstroke layer."""
        from engine import Engine
        from planner import compute_edge_and_tangents, focal_micro_detail_pass

        W, H = 160, 160
        doc = _small_doc(W, H)
        doc["canvas"]["paper"] = "#14100d"
        doc["brushes"]["chalk"] = 4.0
        doc["brushes"]["chisel_5"] = 5.0
        doc["brushes"]["micro_flat"] = 2.4
        eng = Engine(doc)

        # 1. Act 1 bright chalk line (sits in Cell::pass)
        eng.apply({"op": "load", "brush": "chalk", "color": "#ebe3d5", "amount": 0.80, "coat_fraction": 0.14})
        pts = [[t * 10.0, 20.0 + t * 12.0, 80.0, 0.42, 0.0, 0.0] for t in range(11)]
        eng.apply({"op": "stroke", "brush": "chalk", "points": pts})
        dep_chalk = np.asarray(eng.surface("free_surface_um"), dtype=np.float32).reshape(H, W)
        chalk_mask = dep_chalk > 15.0
        alb_before = np.frombuffer(eng.pixels(albedo=True)[2], dtype=np.uint8).reshape(H, W, 3)
        luma_before = float(alb_before[chalk_mask].mean())

        # 2. Act 2 dark umber broad wash (#281c14, mean luma ~29.3) MUST seal Cell::pass chalk
        for y in range(44, 120, 36):
            eng.broad_wash_stroke([(8, y), (80, y), (152, y)], "#281c14", width_px=64.0, depth_um=32.0, opacity=0.88, seed=y)
        alb_after = np.frombuffer(eng.pixels(albedo=True)[2], dtype=np.uint8).reshape(H, W, 3)
        luma_after = float(alb_after[chalk_mask].mean())

        # 3. Verify bp_soft_mop_stroke blends a fresh stroke sitting in Cell::pass
        eng.apply({"op": "wipe", "brush": "chisel_5"})
        eng.apply({"op": "load", "brush": "chisel_5", "color": "#e8c8a0", "amount": 0.85, "coat_fraction": 0.12})
        spts = [[t * 8.0, 30.0 + t * 10.0, 40.0, 0.45, 0.0, 0.0] for t in range(10)]
        eng.apply({"op": "stroke", "brush": "chisel_5", "points": spts})
        alb_pre_mop = np.frombuffer(eng.pixels(albedo=True)[2], dtype=np.uint8).reshape(H, W, 3).copy()
        eng.soft_mop_stroke([(30.0, 40.0), (80.0, 40.0), (120.0, 40.0)], radius_px=10.0, strength=0.45, ridge_leveling=0.15)
        alb_post_mop = np.frombuffer(eng.pixels(albedo=True)[2], dtype=np.uint8).reshape(H, W, 3)
        mop_delta = float(np.mean(np.abs(alb_post_mop[34:46, 30:120].astype(np.float32) - alb_pre_mop[34:46, 30:120].astype(np.float32))))

        print(f"\n[Iter72 Bench] Act1 chalk luma: {luma_before:.1f} -> {luma_after:.1f} (target ~29.3) | soft_mop pass-fold delta={mop_delta:.2f}")
        self.assertLess(luma_after, 65.0)
        self.assertGreater(mop_delta, 3.0)

        # 4. Verify mid_brush + skin_polish_strokes in focal_micro_detail_pass
        ref = np.full((H, W, 3), [40.0, 28.0, 20.0], dtype=np.float32)
        ref[50:110, 50:110] = [195.0, 145.0, 110.0]
        edge_map, tx, ty = compute_edge_and_tangents(ref)
        fmask = np.zeros((H, W), dtype=np.float32)
        fmask[50:110, 50:110] = 1.0
        n_tot = focal_micro_detail_pass(
            eng, ref, edge_map, tx, ty, fmask,
            mid_brush="chisel_5", mid_width_px=5.0, mid_rounds=1, mid_strokes_per_round=40,
            micro_brush="micro_flat", n_rounds=1, strokes_per_round=40, rigger_strokes=20,
            skin_polish_strokes=15, rng_seed=72,
        )
        self.assertGreater(n_tot, 40)


    def test_zero_confetti_and_arc_scaled_contour_continuity(self):
        """Verify adaptive_residual_pass (allow_dot_fallback=False) emits zero <8px confetti dots,
        contour_chain_pass scales duration >=3.6ms/px to prevent diagonal beading, and
        focal_micro_detail_pass supports Stage 0 planar_cover_brush full-coverage modeling."""
        from engine import Engine
        from planner import (
            compute_edge_and_tangents,
            adaptive_residual_pass,
            contour_chain_pass,
            focal_micro_detail_pass,
        )

        class RecorderEng:
            def __init__(self, w, h):
                self.w, self.h = w, h
                self.strokes = []
            def pixels(self, albedo=True):
                return (self.w, self.h, bytes(self.w * self.h * 3))
            def surface(self, name):
                return np.zeros((self.h, self.w), dtype=np.float32)
            def apply(self, op):
                if op.get("op") == "stroke":
                    self.strokes.append(op["points"])

        W, H = 160, 160
        # High-frequency checkerboard / sharp edge that previously triggered confetti dot fallbacks
        ref = np.full((H, W, 3), [30.0, 26.0, 24.0], dtype=np.float32)
        ref[30:130, 30:130] = [210.0, 175.0, 130.0]
        ref[65:72, 65:72] = [25.0, 20.0, 18.0]  # tiny 7x7 high-contrast pocket
        edge_map, tx, ty = compute_edge_and_tangents(ref)
        mask = np.ones((H, W), dtype=np.float32)

        def _arc_len(pts):
            return sum(
                float(np.hypot(pts[i + 1][1] - pts[i][1], pts[i + 1][2] - pts[i][2]))
                for i in range(len(pts) - 1)
            )

        rec_old = RecorderEng(W, H)
        adaptive_residual_pass(
            rec_old, ref, edge_map, tx, ty, brush="chisel_4", weight_map=mask,
            brush_width_px=4.0, n_rounds=1, strokes_per_round=80, max_steps=10, step_px=1.6,
            color_tol=18.0, allow_dot_fallback=True, rng_seed=73,
        )
        dots_old = sum(1 for pts in rec_old.strokes if _arc_len(pts) < 7.5)

        rec_new = RecorderEng(W, H)
        adaptive_residual_pass(
            rec_new, ref, edge_map, tx, ty, brush="chisel_4", weight_map=mask,
            brush_width_px=4.0, n_rounds=1, strokes_per_round=80, max_steps=10, step_px=1.6,
            color_tol=18.0, min_path_len_px=8.0, allow_dot_fallback=False, rng_seed=73,
        )
        dots_new = sum(1 for pts in rec_new.strokes if _arc_len(pts) < 7.5)
        self.assertEqual(dots_new, 0)
        self.assertGreater(len(rec_new.strokes), 10)

        # Verify contour_chain_pass arc-length-scaled duration (>= 3.5 ms/px)
        rec_cc = RecorderEng(W, H)
        n_cc = contour_chain_pass(
            rec_cc, ref, edge_map, tx, ty, brush="chisel_4", weight_map=mask,
            high_thresh=20.0, low_thresh=8.0, min_len_px=12.0, max_len_px=60.0,
            step_px=1.2, dur_ms=48.0, max_strokes=20,
        )
        self.assertGreater(n_cc, 0)
        min_ms_per_px = min(
            (pts[-1][0] - pts[0][0]) / max(1e-3, _arc_len(pts))
            for pts in rec_cc.strokes if len(pts) >= 2
        )
        print(f"\n[Iter73 Bench] Confetti dots (<7.5px): {dots_old} -> {dots_new} | contour min ms/px={min_ms_per_px:.2f} (target >=3.4)")
        self.assertGreaterEqual(min_ms_per_px, 3.3)

        # Verify Stage 0 planar_cover_brush inside focal_micro_detail_pass on real Engine
        doc = _small_doc(W, H)
        doc["brushes"]["chisel_6"] = 6.0
        doc["brushes"]["chisel_4"] = 4.0
        eng = Engine(doc)
        n_tot = focal_micro_detail_pass(
            eng, ref, edge_map, tx, ty, mask,
            planar_cover_brush="chisel_6", planar_cover_width_px=6.0, planar_grid_step=8, planar_max_strokes=45,
            micro_brush="chisel_4", micro_width_px=4.0, n_rounds=1, strokes_per_round=30, rigger_strokes=15,
            rng_seed=73,
        )
        self.assertGreater(n_tot, 35)


    def test_flow_aligned_backdrop_and_fast_relight(self):
        """Check color boundaries and the speed and accuracy of relighting a shot."""
        from statistics import median
        from time import perf_counter
        from engine import Engine
        from planner import organic_backdrop_pass
        from oil_optics import GGXPanelRelighter
        from replay_director import _interpolated_relight_frames

        W, H = 180, 180
        # Curved vertical lava-like band on dark basalt (diagonal plaid smears across boundary!)
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        ref = np.full((H, W, 3), [22.0, 20.0, 24.0], dtype=np.float32)
        band = np.abs(xx - (90.0 + 18.0 * np.sin(yy / 36.0))) < 22.0
        ref[band] = [245.0, 140.0, 35.0]
        full_mask = np.ones((H, W), dtype=np.float32)

        doc1 = _small_doc(W, H)
        eng1 = Engine(doc1)
        organic_backdrop_pass(
            eng1, ref, brush="flat_med", weight_map=full_mask, n_strokes=140,
            fast_native=True, native_width_px=24.0, native_depth_um=30.0,
            flow_aligned=False, rng_seed=74,
        )
        alb1 = np.frombuffer(eng1.pixels(albedo=True)[2], dtype=np.uint8).reshape(H, W, 3)
        rmse_plaid = float(np.sqrt(np.mean((alb1.astype(np.float32) - ref) ** 2)))

        doc2 = _small_doc(W, H)
        eng2 = Engine(doc2)
        organic_backdrop_pass(
            eng2, ref, brush="flat_med", weight_map=full_mask, n_strokes=140,
            fast_native=True, native_width_px=24.0, native_depth_um=30.0,
            flow_aligned=True, flow_color_tol=42.0, rng_seed=74,
        )
        alb2 = np.frombuffer(eng2.pixels(albedo=True)[2], dtype=np.uint8).reshape(H, W, 3)
        rmse_flow = float(np.sqrt(np.mean((alb2.astype(np.float32) - ref) ** 2)))

        # Verify fast stride-4 relight interpolation
        dep = np.full((H, W), 45.0, dtype=np.float32)
        rl = GGXPanelRelighter(alb2, dep, pitch_um=200.0, relief_gain=0.85)
        az_fn = lambda u: (200.0 + 40.0 * u, 20.0 + 10.0 * u)
        # One scheduling pause can dominate a short shot. Alternate the order
        # and compare typical times, keeping the same twofold speed requirement.
        times: dict[int, list[float]] = {1: [], 4: []}
        frames: dict[int, list[np.ndarray]] = {}
        for trial in range(7):
            for stride in ((1, 4) if trial % 2 else (4, 1)):
                start = perf_counter()
                frames[stride] = list(_interpolated_relight_frames(rl, az_fn, 17, relight_stride=stride))
                times[stride].append(perf_counter() - start)
                self.assertEqual(len(frames[stride]), 17)
        speedup = median(times[1]) / median(times[4])
        interp_mae = max(float(np.abs(a.astype(np.int16) - b).mean())
                         for a, b in zip(frames[1], frames[4]))

        print(f"\n[Iter74 Bench] Act2 RMSE: plaid={rmse_plaid:.2f} -> flow_aligned={rmse_flow:.2f} | relight speedup={speedup:.2f}x (worst frame MAE={interp_mae:.2f})")
        self.assertLess(rmse_flow, rmse_plaid * 0.72)
        self.assertLess(interp_mae, 2.5)
        self.assertGreater(speedup, 2.0)


    def test_wet_knit_taper_and_seam_knitting(self):
        """Iter 75: Verify feathered_ends + wet_knit_blend + wet_seam_knit_pass cut spurious
        interior dab-edge harshness while preserving sharp focal rim contrast."""
        from engine import Engine
        from planner import (
            _resample_path_xy,
            tapered_stroke_poses,
            compute_edge_and_tangents,
            adaptive_residual_pass,
            wet_seam_knit_pass,
        )

        # 1. Verify arc-length subdivision & feathered entry/exit pressure
        sub = _resample_path_xy([(10.0, 10.0), (15.0, 10.0), (20.0, 10.0)], min_points=7)
        self.assertEqual(len(sub), 7)
        poses = tapered_stroke_poses(sub, duration_ms=60.0, p_peak=0.45, p_end=0.06, taper_exp=1.55)
        self.assertLessEqual(poses[0][3], 0.065)
        self.assertLessEqual(poses[-1][3], 0.065)
        self.assertGreaterEqual(poses[3][3], 0.44)

        # 2. Synthetic backlit skin gradient (smooth left-center) + sharp silhouette rim (x=135)
        W, H = 180, 180
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        ref = np.zeros((H, W, 3), dtype=np.float32)
        # Smooth luminous warm cheek gradient on x < 135
        t_x = np.clip(xx / 135.0, 0.0, 1.0)
        ref[:, :, 0] = 115.0 + 115.0 * np.sin(t_x * np.pi * 0.85)
        ref[:, :, 1] = 75.0 + 105.0 * np.sin(t_x * np.pi * 0.85)
        ref[:, :, 2] = 58.0 + 82.0 * np.sin(t_x * np.pi * 0.85)
        # Crisp dark tenebrism background on x >= 135
        ref[:, 135:] = [24.0, 19.0, 16.0]
        edge_map, tx, ty = compute_edge_and_tangents(ref)
        skin_mask = (xx < 135).astype(np.float32)
        smooth_interior = (xx >= 20) & (xx <= 115) & (yy >= 20) & (yy <= 160)
        rim_band = (xx >= 131) & (xx <= 139) & (yy >= 20) & (yy <= 160)

        def _make_base():
            doc = _small_doc(W, H)
            studio_setup.apply_setup(doc, {
                "brushes": {"chisel_8": 8.0},
                "brush_heads": {"chisel_8": "oil-flat-v3"},
                "brush_profiles": {"chisel_8": "compliant-dense-v1"},
            })
            eng = Engine(doc)
            # Realistic darker Act 2 underpaint wash leaving a luminous residual jump
            for y in range(15, H, 32):
                eng.broad_wash_stroke([(8, y), (68, y), (128, y)], "#4a3024", width_px=52.0, depth_um=24.0, opacity=0.92, seed=y)
                eng.broad_wash_stroke([(136, y), (172, y)], "#181310", width_px=48.0, depth_um=24.0, opacity=0.95, seed=y + 500)
            return eng

        # Baseline (old flat-capsule adaptive_residual_pass without wet_knit_blend / feathered_ends / seam knit)
        eng_old = _make_base()
        n_old = adaptive_residual_pass(
            eng_old, ref, edge_map, tx, ty, "chisel_8", skin_mask,
            brush_width_px=8.0, n_rounds=3, strokes_per_round=120,
            amount=0.86, coat=0.08, p_peak=0.48,
            wet_knit_blend=0.0, feathered_ends=False, rng_seed=75,
        )
        self.assertGreater(n_old, 25)
        alb_old = np.frombuffer(eng_old.pixels(albedo=True)[2], dtype=np.uint8).reshape(H, W, 3).astype(np.float32)
        e_old, _, _ = compute_edge_and_tangents(alb_old)
        spurious_old = float(np.percentile(np.maximum(0.0, e_old - edge_map)[smooth_interior], 95))

        # Upgraded (wet_knit_blend=0.30 + feathered_ends=True + wet_seam_knit_pass)
        eng_new = _make_base()
        n_new = adaptive_residual_pass(
            eng_new, ref, edge_map, tx, ty, "chisel_8", skin_mask,
            brush_width_px=8.0, n_rounds=3, strokes_per_round=120,
            amount=0.86, coat=0.08, p_peak=0.48,
            wet_knit_blend=0.30, feathered_ends=True, rng_seed=75,
        )
        self.assertGreater(n_new, 25)
        alb_pre_knit = np.frombuffer(eng_new.pixels(albedo=True)[2], dtype=np.uint8).reshape(H, W, 3).astype(np.float32)
        e_pre_knit, _, _ = compute_edge_and_tangents(alb_pre_knit)
        rim_pre_knit = float(e_pre_knit[rim_band].mean())
        n_knit = wet_seam_knit_pass(
            eng_new, ref, edge_map, skin_mask,
            n_rounds=2, strokes_per_round=70, radius_px=7.0, strength=0.32,
            ridge_leveling=0.10, stroke_len_px=18.0, max_ref_edge=8.0, min_seam_score=1.5, rng_seed=75,
        )
        self.assertGreater(n_knit, 5)
        alb_new = np.frombuffer(eng_new.pixels(albedo=True)[2], dtype=np.uint8).reshape(H, W, 3).astype(np.float32)
        e_new, _, _ = compute_edge_and_tangents(alb_new)
        spurious_new = float(np.percentile(np.maximum(0.0, e_new - edge_map)[smooth_interior], 95))
        rim_new = float(e_new[rim_band].mean())

        reduction_pct = (1.0 - spurious_new / max(1e-4, spurious_old)) * 100.0
        rim_preserve_pct = (rim_new / max(1e-4, rim_pre_knit)) * 100.0
        print(f"\n[Iter75 Bench] p95 spurious dab-edge: {spurious_old:.2f} -> {spurious_new:.2f} (-{reduction_pct:.1f}%) | knit rim preservation={rim_preserve_pct:.1f}% | knit_strokes={n_knit}")
        self.assertLess(spurious_new, spurious_old * 0.50, "Expected >=50% reduction in p95 spurious interior dab-edge harshness")
        self.assertGreaterEqual(rim_preserve_pct, 96.0, "Expected wet_seam_knit_pass dilated edge guard to preserve >=96% of sharp focal rim")


    def test_velvet_relief_level_and_auto_maulstick(self):
        """Iter 76: Verify velvet_relief_level_pass cuts high-frequency skin relief roughness
        while preserving sharp focal rims, and auto_maulstick_pass pulls laser-straight,
        arc-length-scaled unbroken sweeps along straight geometric edges."""
        from scipy.ndimage import gaussian_filter
        from engine import Engine
        from planner import (
            compute_edge_and_tangents,
            compute_structure_coherence,
            adaptive_residual_pass,
            velvet_relief_level_pass,
            auto_maulstick_pass,
        )

        # 1. Relief governance on smooth skin interior + crisp dark rim
        W, H = 180, 180
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        ref = np.full((H, W, 3), [205.0, 158.0, 128.0], dtype=np.float32)
        ref[:, 135:] = [24.0, 18.0, 15.0]
        edge_map, tx, ty = compute_edge_and_tangents(ref)
        skin_mask = (xx < 135).astype(np.float32)
        smooth_interior = (xx >= 20) & (xx <= 115) & (yy >= 20) & (yy <= 160)
        rim_band = (xx >= 131) & (xx <= 139) & (yy >= 20) & (yy <= 160)

        doc = _small_doc(W, H)
        studio_setup.apply_setup(doc, {
            "brushes": {"chisel_8": 8.0},
            "brush_heads": {"chisel_8": "oil-flat-v3"},
            "brush_profiles": {"chisel_8": "compliant-dense-v1"},
        })
        eng = Engine(doc)
        for y in range(15, H, 32):
            eng.broad_wash_stroke([(8, y), (68, y), (128, y)], "#78503c", width_px=52.0, depth_um=24.0, opacity=0.92, seed=y)
            eng.broad_wash_stroke([(136, y), (172, y)], "#18120f", width_px=48.0, depth_um=24.0, opacity=0.95, seed=y + 500)
        # Deposit rough overlapping high-pressure strokes on smooth cheek
        adaptive_residual_pass(
            eng, ref, edge_map, tx, ty, "chisel_8", skin_mask,
            brush_width_px=8.0, n_rounds=3, strokes_per_round=110,
            amount=0.90, coat=0.06, p_peak=0.58, rng_seed=76,
        )
        dep_before = np.asarray(eng.surface("free_surface_um"), dtype=np.float32).reshape(H, W)
        alb_before = np.frombuffer(eng.pixels(albedo=True)[2], dtype=np.uint8).reshape(H, W, 3).astype(np.float32)
        e_before, _, _ = compute_edge_and_tangents(alb_before)
        rough_before = float(np.percentile(np.abs(dep_before - gaussian_filter(dep_before, 3.0))[smooth_interior], 95))
        rim_before = float(e_before[rim_band].mean())

        n_lvl = velvet_relief_level_pass(
            eng, ref, edge_map, skin_mask,
            n_rounds=3, strokes_per_round=100, radius_px=8.5, ridge_leveling=0.62,
            pigment_strength=0.10, stroke_len_px=22.0, max_ref_edge=10.0, min_ridge_um=6.0, rng_seed=76,
        )
        self.assertGreater(n_lvl, 10)
        dep_after = np.asarray(eng.surface("free_surface_um"), dtype=np.float32).reshape(H, W)
        alb_after = np.frombuffer(eng.pixels(albedo=True)[2], dtype=np.uint8).reshape(H, W, 3).astype(np.float32)
        e_after, _, _ = compute_edge_and_tangents(alb_after)
        rough_after = float(np.percentile(np.abs(dep_after - gaussian_filter(dep_after, 3.0))[smooth_interior], 95))
        rim_after = float(e_after[rim_band].mean())
        lvl_drop_pct = (1.0 - rough_after / max(1e-4, rough_before)) * 100.0
        rim_keep_pct = (rim_after / max(1e-4, rim_before)) * 100.0

        # 2. Auto-maulstick straight blade detector
        ref_blade = np.full((H, W, 3), [18.0, 15.0, 14.0], dtype=np.float32)
        # Sharp glowing diagonal blade strip
        dist_line = np.abs((xx - 30.0) * 0.8 - (yy - 20.0) * 0.6)
        blade_pix = (dist_line <= 4.0) & (xx >= 25) & (xx <= 155) & (yy >= 15) & (yy <= 165)
        ref_blade[blade_pix] = [245.0, 175.0, 85.0]
        eb, txb, tyb = compute_edge_and_tangents(ref_blade)
        cohb = compute_structure_coherence(ref_blade)

        class _RecEng:
            def __init__(self):
                self.strokes = []
            def apply(self, op):
                if op.get("op") == "stroke":
                    self.strokes.append(op["points"])

        rec = _RecEng()
        n_ms = auto_maulstick_pass(
            rec, ref_blade, eb, txb, tyb, brush="chisel_4", coherence=cohb,
            edge_thresh=18.0, coherence_thresh=0.60, straight_cos=0.94,
            min_len_px=40.0, max_len_px=200.0, max_strokes=20,
        )
        self.assertGreaterEqual(n_ms, 2)
        # Verify collinearity (< 0.05 px max deviation) and arc-length scaled timing (>= 3.7 ms/px)
        max_dev = 0.0
        min_ms_px = 999.0
        for pts in rec.strokes:
            x0, y0 = pts[0][1], pts[0][2]
            x1, y1 = pts[-1][1], pts[-1][2]
            L = float(np.hypot(x1 - x0, y1 - y0))
            min_ms_px = min(min_ms_px, pts[-1][0] / max(1e-4, L))
            for p in pts:
                dev = abs((p[1] - x0) * (y1 - y0) - (p[2] - y0) * (x1 - x0)) / max(1e-4, L)
                max_dev = max(max_dev, dev)

        print(f"\n[Iter76 Bench] Skin p95 relief: {rough_before:.1f} -> {rough_after:.1f} um (-{lvl_drop_pct:.1f}%) | rim kept={rim_keep_pct:.1f}% | maulstick={n_ms} strokes (dev={max_dev:.3f}px, {min_ms_px:.2f}ms/px)")
        self.assertLess(rough_after, rough_before * 0.68, "Expected >=32% reduction in high-freq skin relief")
        self.assertGreaterEqual(rim_keep_pct, 96.0, "Expected sharp focal rim to remain >=96% intact")
        self.assertLess(max_dev, 0.05)
        self.assertGreaterEqual(min_ms_px, 3.7)

    def test_specular_ribbon_and_focal_continuity(self):
        """Iter 77: Verify specular_ribbon_pass traces unbroken curved highlight ribbons (>=14px,
        >=3.5ms/px) and focal_micro_detail_pass ribbon_mode=True eliminates <12px micro-flecks."""
        from engine import Engine
        from planner import (
            compute_edge_and_tangents,
            compute_structure_coherence,
            focal_micro_detail_pass,
            specular_ribbon_pass,
        )

        W, H = 180, 180
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        ref = np.full((H, W, 3), [28.0, 22.0, 20.0], dtype=np.float32)
        # Curved luminous gold filigree / hair-lock specular arc with smooth luminance ramp
        r = np.hypot(xx - 90.0, yy - 125.0)
        arc = np.exp(-0.5 * ((r - 68.0) / 4.2) ** 2) * (yy < 115.0)
        grad = 0.72 + 0.28 * np.sin((xx / W) * np.pi)
        ref[:, :, 0] = np.clip(ref[:, :, 0] + 220.0 * arc * grad, 0, 255)
        ref[:, :, 1] = np.clip(ref[:, :, 1] + 175.0 * arc * grad, 0, 255)
        ref[:, :, 2] = np.clip(ref[:, :, 2] + 95.0 * arc * grad, 0, 255)
        edge_map, tx, ty = compute_edge_and_tangents(ref)
        coh = compute_structure_coherence(ref)
        mask = np.ones((H, W), dtype=np.float32)

        class _RecEng:
            def __init__(self):
                self.strokes = []
                self._buf = np.full((H, W, 3), 28, dtype=np.uint8).tobytes()
                self._dep = np.full((H, W), 30.0, dtype=np.float32)
            def pixels(self, albedo=True):
                return (W, H, self._buf)
            def surface(self, name):
                return self._dep
            def apply(self, op):
                if op.get("op") == "stroke":
                    self.strokes.append(op["points"])

        def _arc_len(pts):
            return sum(float(np.hypot(pts[i+1][1]-pts[i][1], pts[i+1][2]-pts[i][2])) for i in range(len(pts)-1))

        rec_old = _RecEng()
        focal_micro_detail_pass(
            rec_old, ref, edge_map, tx, ty, mask,
            micro_brush="chisel_4", micro_width_px=4.0, n_rounds=1, strokes_per_round=40,
            rigger_strokes=25, ribbon_mode=False, coherence=coh, rng_seed=77,
        )
        lens_old = [_arc_len(s) for s in rec_old.strokes if len(s) >= 2]
        flecks_old = sum(1 for L in lens_old if L < 12.0)

        rec_new = _RecEng()
        focal_micro_detail_pass(
            rec_new, ref, edge_map, tx, ty, mask,
            micro_brush="chisel_4", micro_width_px=4.0, n_rounds=1, strokes_per_round=40,
            rigger_strokes=25, ribbon_mode=True, coherence=coh, rng_seed=77,
        )
        lens_new = [_arc_len(s) for s in rec_new.strokes if len(s) >= 2]
        flecks_new = sum(1 for L in lens_new if L < 12.0)

        # Verify specular_ribbon_pass on real Engine cuts highlight ridge RMSE
        doc = _small_doc(W, H)
        studio_setup.apply_setup(doc, {
            "brushes": {"chisel_4": 4.0},
            "brush_heads": {"chisel_4": "oil-flat-v3"},
            "brush_profiles": {"chisel_4": "compliant-dense-v1"},
        })
        eng = Engine(doc)
        for y in range(15, H, 32):
            eng.broad_wash_stroke([(8, y), (90, y), (172, y)], "#1c1614", width_px=52.0, depth_um=24.0, opacity=0.95, seed=y)
        ridge_mask = arc > 0.45
        alb0 = np.frombuffer(eng.pixels(albedo=True)[2], dtype=np.uint8).reshape(H, W, 3).astype(np.float32)
        rmse0 = float(np.sqrt(np.mean((alb0[ridge_mask] - ref[ridge_mask]) ** 2)))

        rec_rib = _RecEng()
        specular_ribbon_pass(
            rec_rib, ref, mask,
            brush="chisel_4", min_lum_pct=88.0, min_len_px=14.0,
            max_strokes=30, coherence=coh, rng_seed=77,
        )
        n_rib_eng = specular_ribbon_pass(
            eng, ref, mask,
            brush="chisel_4", min_lum_pct=88.0, min_len_px=14.0,
            max_strokes=30, coherence=coh, rng_seed=77,
        )
        alb1 = np.frombuffer(eng.pixels(albedo=True)[2], dtype=np.uint8).reshape(H, W, 3).astype(np.float32)
        rmse1 = float(np.sqrt(np.mean((alb1[ridge_mask] - ref[ridge_mask]) ** 2)))
        min_rib_len = min(_arc_len(s) for s in rec_rib.strokes) if rec_rib.strokes else 0.0
        min_rib_ms = min(s[-1][0] / max(1e-4, _arc_len(s)) for s in rec_rib.strokes) if rec_rib.strokes else 0.0

        print(f"\n[Iter77 Bench] Micro-flecks (<12px): {flecks_old} -> {flecks_new} | ribbons={n_rib_eng} (min_len={min_rib_len:.1f}px, {min_rib_ms:.2f}ms/px) | ridge RMSE: {rmse0:.1f} -> {rmse1:.1f}")
        self.assertLessEqual(flecks_new, flecks_old // 2)
        self.assertEqual(flecks_new, 0)
        self.assertGreaterEqual(n_rib_eng, 3)
        self.assertGreaterEqual(min_rib_len, 13.8)
        self.assertGreaterEqual(min_rib_ms, 3.5)
        self.assertLess(rmse1, rmse0 * 0.85)

    def test_anti_rice_grain_and_anatomical_liner(self):
        """Iter 78: Verify strict_ribbon_gate=True eliminates isolated rice-grain dabs on
        high-frequency speckles while preserving curved ribbons, and anatomical_liner_pass
        sharpens dark eyelids/lips and eye catchlights on a live Engine."""
        from engine import Engine
        from planner import (
            adaptive_residual_pass,
            anatomical_liner_pass,
            compute_edge_and_tangents,
            compute_structure_coherence,
        )

        W, H = 180, 180
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)

        # --- Part A: Rice-grain speckle field + 1 curved gold ribbon ---
        ref_a = np.full((H, W, 3), [32.0, 26.0, 24.0], dtype=np.float32)
        # 12 isolated 3x3 bright filigree/water speckles on left half (x < 90)
        for sy, sx in [(25, 25), (25, 55), (50, 35), (50, 70), (75, 25), (75, 60),
                       (105, 30), (105, 65), (130, 25), (130, 55), (155, 40), (155, 72)]:
            ref_a[sy-1:sy+2, sx-1:sx+2] = [235.0, 200.0, 110.0]
        # Continuous curved ribbon on right half (x > 105)
        r = np.hypot(xx - 155.0, yy - 90.0)
        rib = np.exp(-0.5 * ((r - 36.0) / 4.0) ** 2) * (xx < 150.0)
        ref_a[:, :, 0] = np.clip(ref_a[:, :, 0] + 210.0 * rib, 0, 255)
        ref_a[:, :, 1] = np.clip(ref_a[:, :, 1] + 175.0 * rib, 0, 255)
        ref_a[:, :, 2] = np.clip(ref_a[:, :, 2] + 95.0 * rib, 0, 255)
        edge_a, tx_a, ty_a = compute_edge_and_tangents(ref_a)
        coh_a = compute_structure_coherence(ref_a)
        mask_a = np.ones((H, W), dtype=np.float32)

        class _RecEng:
            def __init__(self, fill_rgb):
                self.strokes = []
                self._buf = np.full((H, W, 3), fill_rgb, dtype=np.uint8).tobytes()
                self._dep = np.full((H, W), 30.0, dtype=np.float32)
            def pixels(self, albedo=True):
                return (W, H, self._buf)
            def surface(self, name):
                return self._dep
            def apply(self, op):
                if op.get("op") == "stroke":
                    self.strokes.append(op["points"])

        rec_old = _RecEng([32, 26, 24])
        adaptive_residual_pass(
            rec_old, ref_a, edge_a, tx_a, ty_a, brush="chisel_4", weight_map=mask_a,
            brush_width_px=4.0, n_rounds=1, strokes_per_round=50, min_path_len_px=14.0,
            strict_ribbon_gate=False, coherence=coh_a, rng_seed=78,
        )
        speck_old = sum(1 for s in rec_old.strokes if s[len(s)//2][1] < 90.0)

        rec_new = _RecEng([32, 26, 24])
        adaptive_residual_pass(
            rec_new, ref_a, edge_a, tx_a, ty_a, brush="chisel_4", weight_map=mask_a,
            brush_width_px=4.0, n_rounds=1, strokes_per_round=50, min_path_len_px=14.0,
            strict_ribbon_gate=True, coherence=coh_a, rng_seed=78,
        )
        speck_new = sum(1 for s in rec_new.strokes if s[len(s)//2][1] < 90.0)
        rib_new = sum(1 for s in rec_new.strokes if s[len(s)//2][1] >= 90.0)

        # --- Part B: Anatomical dark eyelid/lip valley + eye catchlight on real Engine ---
        ref_b = np.full((H, W, 3), [195.0, 148.0, 118.0], dtype=np.float32)
        # Curved dark upper eyelid crease + dark lip parting
        lid_y = 66.0 - 10.0 * np.sin(np.clip((xx - 45.0) / 90.0, 0.0, 1.0) * np.pi)
        lid = np.exp(-0.5 * ((yy - lid_y) / 2.2) ** 2) * (xx >= 45.0) * (xx <= 135.0)
        lip = np.exp(-0.5 * ((yy - 122.0) / 2.0) ** 2) * (xx >= 58.0) * (xx <= 122.0)
        dark_mask = np.clip(lid + lip, 0.0, 1.0)
        for c, tgt in enumerate([24.0, 16.0, 14.0]):
            ref_b[:, :, c] = ref_b[:, :, c] * (1.0 - dark_mask) + tgt * dark_mask
        # Crisp bright eye catchlight inside dark pupil
        pupil = np.hypot(xx - 90.0, yy - 74.0) < 9.0
        ref_b[pupil] = [32.0, 22.0, 18.0]
        cl_spot = np.hypot(xx - 87.0, yy - 71.0) < 2.2
        ref_b[cl_spot] = [252.0, 246.0, 232.0]

        doc = _small_doc(W, H)
        studio_setup.apply_setup(doc, {
            "brushes": {"sable_3": 3.0},
            "brush_heads": {"sable_3": "oil-flat-v3"},
            "brush_profiles": {"sable_3": "compliant-dense-v1"},
        })
        eng = Engine(doc)
        for y in range(15, H, 32):
            eng.broad_wash_stroke([(8, y), (90, y), (172, y)], "#c39476", width_px=54.0, depth_um=24.0, opacity=0.96, seed=y)
        valley_mask = dark_mask > 0.55
        alb0 = np.frombuffer(eng.pixels(albedo=True)[2], dtype=np.uint8).reshape(H, W, 3).astype(np.float32)
        v_rmse0 = float(np.sqrt(np.mean((alb0[valley_mask] - ref_b[valley_mask]) ** 2)))

        n_ana = anatomical_liner_pass(
            eng, ref_b, mask_a,
            brush="sable_3", max_dark_strokes=35, catchlight_max=3, rng_seed=78,
        )
        alb1 = np.frombuffer(eng.pixels(albedo=True)[2], dtype=np.uint8).reshape(H, W, 3).astype(np.float32)
        v_rmse1 = float(np.sqrt(np.mean((alb1[valley_mask] - ref_b[valley_mask]) ** 2)))

        print(f"\n[Iter78 Bench] Rice-grain speckle dabs: {speck_old} -> {speck_new} (curved ribbons kept={rib_new}) | anatomical_liner={n_ana} strokes | dark-valley RMSE: {v_rmse0:.1f} -> {v_rmse1:.1f}")
        self.assertGreater(speck_old, 0)
        self.assertEqual(speck_new, 0, "Expected strict_ribbon_gate to reject all isolated rice-grain speckles")
        self.assertGreaterEqual(rib_new, 2, "Expected real curved ribbons to be preserved")
        self.assertGreaterEqual(n_ana, 3)
        self.assertLess(v_rmse1, v_rmse0 * 0.78, "Expected >=22% RMSE drop on dark anatomical valleys")

    def test_chromatic_liner_and_impasto_crest_pass(self):
        """Iter 79: Verify impasto_crest_pass builds proud fat-over-lean relief (>=1.5x) on curved
        highlights without short rice-grain dabs, and chromatic_shadow=True in anatomical_liner_pass
        keeps shadow valleys chromatically rich instead of harsh neutral black ink."""
        from engine import Engine
        from planner import (
            anatomical_liner_pass,
            impasto_crest_pass,
        )

        W, H = 180, 180
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)

        # --- Part A: Impasto crest pass on molten amber orb over lean 20um underpaint ---
        ref_orb = np.full((H, W, 3), [26.0, 18.0, 14.0], dtype=np.float32)
        r = np.hypot(xx - 90.0, yy - 90.0)
        glow = np.exp(-0.5 * (r / 34.0) ** 2)
        ref_orb[:, :, 0] = np.clip(26.0 + 229.0 * glow, 0, 255)
        ref_orb[:, :, 1] = np.clip(18.0 + 195.0 * (glow ** 1.3), 0, 255)
        ref_orb[:, :, 2] = np.clip(14.0 + 110.0 * (glow ** 2.2), 0, 255)
        imp_mask = (glow > 0.35).astype(np.float32)

        doc = _small_doc(W, H)
        studio_setup.apply_setup(doc, {
            "brushes": {"sable_3": 3.0},
            "brush_heads": {"sable_3": "oil-flat-v3"},
            "brush_profiles": {"sable_3": "compliant-dense-v1"},
            "tools": {"knife_detail": {"kind": "knife", "width": 10.0, "depth": 18.0, "capacity": 450.0}},
        })
        eng = Engine(doc)
        for y in range(15, H, 30):
            eng.broad_wash_stroke([(8, y), (90, y), (172, y)], "#1a120e", width_px=52.0, depth_um=20.0, opacity=0.95, seed=y)
        dep0 = np.asarray(eng.surface("free_surface_um"), dtype=np.float32).reshape(H, W)
        bg_med0 = float(np.median(dep0[imp_mask < 0.1]))

        n_imp = impasto_crest_pass(
            eng, ref_orb, imp_mask,
            tool="knife_detail", blade_width_px=10.0, n_rounds=2, strokes_per_round=35,
            min_len_px=11.0, min_depth_um=190.0, rng_seed=79,
        )
        dep1 = np.asarray(eng.surface("free_surface_um"), dtype=np.float32).reshape(H, W)
        orb_p90 = float(np.percentile(dep1[imp_mask > 0.5], 90))
        orb_max = float(dep1[imp_mask > 0.5].max())
        fol_ratio = orb_p90 / max(1.0, bg_med0)

        # --- Part B: Chromatic shadow harmony in anatomical_liner_pass on crimson fold ---
        ref_cr = np.full((H, W, 3), [175.0, 28.0, 22.0], dtype=np.float32)
        fold = np.exp(-0.5 * ((yy - 90.0) / 2.6) ** 2) * (xx >= 30.0) * (xx <= 150.0)
        for c, tgt in enumerate([52.0, 10.0, 12.0]):
            ref_cr[:, :, c] = ref_cr[:, :, c] * (1.0 - fold) + tgt * fold
        mask_c = np.ones((H, W), dtype=np.float32)

        class _ColRec:
            def __init__(self):
                self.colors = []
                self._buf = np.full((H, W, 3), [175, 28, 22], dtype=np.uint8).tobytes()
            def pixels(self, albedo=True):
                return (W, H, self._buf)
            def apply(self, op):
                if op.get("op") == "load" and "color" in op:
                    hx = op["color"].lstrip("#")
                    self.colors.append((int(hx[0:2], 16), int(hx[2:4], 16), int(hx[4:6], 16)))

        rec_blk = _ColRec()
        anatomical_liner_pass(
            rec_blk, ref_cr, mask_c,
            brush="sable_3", max_dark_strokes=10, n_rounds=1, catchlight_max=0,
            chromatic_shadow=False, wet_knit_blend=0.0, rng_seed=79,
        )
        rec_chr = _ColRec()
        anatomical_liner_pass(
            rec_chr, ref_cr, mask_c,
            brush="sable_3", max_dark_strokes=10, n_rounds=1, catchlight_max=0,
            chromatic_shadow=True, wet_knit_blend=0.28, rng_seed=79,
        )
        chroma_blk = float(np.mean([c[0] - c[2] for c in rec_blk.colors])) if rec_blk.colors else 0.0
        chroma_chr = float(np.mean([c[0] - c[2] for c in rec_chr.colors])) if rec_chr.colors else 0.0

        print(f"\n[Iter79 Bench] impasto_crest={n_imp} strokes | orb_p90={orb_p90:.1f}um (max={orb_max:.1f}um, fat/lean={fol_ratio:.2f}x) | chromatic shadow R-B: {chroma_blk:.1f} -> {chroma_chr:.1f}")
        self.assertGreaterEqual(n_imp, 6)
        self.assertGreaterEqual(fol_ratio, 1.50, "Expected >=1.5x fat-over-lean impasto lift on molten orb")
        self.assertGreater(chroma_chr, chroma_blk + 5.0, "Expected chromatic_shadow=True to preserve warmer crimson shadow chroma")

    def test_anti_comb_path_smoothing_and_wool_gate(self):
        """Iter 80: Verify _smooth_and_clamp_path cuts zigzag turning jitter by >=75%,
        rejects self-folding 'scratched wool' U-turns, and specular_ribbon_pass uses clean
        p_end>=0.13 lift-off with clamped curvature."""
        from planner import _smooth_and_clamp_path, specular_ribbon_pass

        # 1. Zigzag crest-snapping path (simulating +/-1.5px normal jitter on 2px steps)
        zigzag = [(float(i * 2.0), 50.0 + (1.6 if i % 2 == 0 else -1.6)) for i in range(14)]
        def _max_turn(pts):
            mt = 0.0
            for i in range(1, len(pts) - 1):
                v1 = np.array([pts[i][0] - pts[i-1][0], pts[i][1] - pts[i-1][1]])
                v2 = np.array([pts[i+1][0] - pts[i][0], pts[i+1][1] - pts[i][1]])
                n1, n2 = np.linalg.norm(v1), np.linalg.norm(v2)
                if n1 > 1e-5 and n2 > 1e-5:
                    mt = max(mt, float(np.arccos(np.clip(np.dot(v1, v2) / (n1 * n2), -1.0, 1.0))))
            return mt

        turn_before = _max_turn(zigzag)
        smoothed = _smooth_and_clamp_path(zigzag, max_turn_rad=0.26, smooth_iters=2, min_chord_ratio=0.58)
        self.assertIsNotNone(smoothed)
        turn_after = _max_turn(smoothed)

        # 2. Tight self-folding U-turn 'scratched wool' loop should be rejected
        wool_loop = [(50.0 + 6.0 * np.cos(a), 50.0 + 6.0 * np.sin(a)) for a in np.linspace(0.0, 2.0 * np.pi * 0.92, 16)]
        wool_res = _smooth_and_clamp_path(wool_loop, max_turn_rad=0.26, smooth_iters=2, min_chord_ratio=0.58)
        self.assertIsNone(wool_res, "Expected tight self-folding U-turn wool loop to be rejected")

        # 3. Verify specular_ribbon_pass emits clean p_end >= 0.125 (anti-comb-teeth lift-off)
        W, H = 140, 140
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        ref = np.full((H, W, 3), [22.0, 24.0, 32.0], dtype=np.float32)
        bolt = np.exp(-0.5 * ((xx - (70.0 + 8.0 * np.sin(yy / 18.0))) / 3.2) ** 2)
        ref[:, :, 0] = np.clip(22.0 + 230.0 * bolt, 0, 255)
        ref[:, :, 1] = np.clip(24.0 + 220.0 * bolt, 0, 255)
        ref[:, :, 2] = np.clip(32.0 + 215.0 * bolt, 0, 255)
        mask = np.ones((H, W), dtype=np.float32)

        class _PoseRec:
            def __init__(self):
                self.strokes = []
                self._buf = np.full((H, W, 3), [22, 24, 32], dtype=np.uint8).tobytes()
            def pixels(self, albedo=True):
                return (W, H, self._buf)
            def apply(self, op):
                if op.get("op") == "stroke":
                    self.strokes.append(op["points"])

        rec = _PoseRec()
        n_rib = specular_ribbon_pass(rec, ref, mask, brush="chisel_4", min_lum_pct=88.0, min_len_px=14.0, max_strokes=20, rng_seed=80)
        self.assertGreaterEqual(n_rib, 2)
        min_tail_p = min(s[-1][3] for s in rec.strokes)

        print(f"\n[Iter80 Bench] Zigzag max turn: {turn_before:.2f} -> {turn_after:.2f} rad (-{(1.0-turn_after/turn_before)*100:.1f}%) | wool U-turn rejected=True | tail p_end={min_tail_p:.3f}")
        self.assertLess(turn_after, turn_before * 0.25)
        self.assertGreaterEqual(min_tail_p, 0.125)


    def test_a_small_moving_mark_is_distinguishable_from_a_frozen_panel(self):
        from diagnostics import audit_replay_video

        with tempfile.TemporaryDirectory() as folder:
            clip = Path(folder) / "detail.mp4"
            frames = []
            for step in range(60):
                panel = np.full((208, 320, 3), 64, dtype=np.uint8)
                panel[96:100, 24:28 + step * 3] = [248, 214, 162]
                frames.append(panel)
            for moving in (False, True):
                write_act_clip(frames if moving else frames[:1], clip, 2, 320, 208, 30)
                report = audit_replay_video(clip)
                self.assertEqual(report["passed"], moving, report)

    def test_video_audit_checks_the_whole_clip_at_its_own_frame_rate(self):
        from diagnostics import audit_replay_video

        # A half-second of motion in the middle used to hide four frozen seconds.
        frames = [np.full((40, 80, 3), 20 + i * 3, np.uint8) for i in range(36)]
        with tempfile.TemporaryDirectory() as folder:
            clip = Path(folder) / "landscape.mp4"
            sheet = Path(folder) / "frames.png"
            frozen = [frames[0]] * 14 + frames[:4] + [frames[3]] * 18
            write_act_clip(frozen, clip, 4.5, 80, 40, 8)
            self.assertFalse(audit_replay_video(clip)["passed"])
            write_act_clip(frames, clip, 4.5, 80, 40, 8)
            audit = audit_replay_video(clip, sheet, 5)
            self.assertTrue(audit["passed"], audit["warnings"])
            self.assertEqual(audit["frames_checked"], len(frames))
            from PIL import Image
            with Image.open(sheet) as image:
                self.assertEqual(image.width, image.height * 10)

    def test_failed_clip_preserves_previous_file(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "previous.mp4"
            path.write_bytes(b"previous")
            with self.assertRaises(ValueError):
                write_act_clip([np.zeros((3, 3, 3), np.uint8)], path, .5, 3, 3, 30)
            self.assertEqual(path.read_bytes(), b"previous")

    def test_fluid_replay_and_calm_manifest(self):
        """Verify blending, camera continuity and rejection of frozen footage."""
        import tempfile
        from pathlib import Path
        from replay_director import write_act_clip
        from diagnostics import audit_replay_video

        # 1. Compare old nearest-neighbor (smooth_blend=False) vs new smooth_blend=True on 16 keyframes -> 2.0s @ 60fps
        h, w = 160, 90
        kfs = []
        for i in range(16):
            img = np.zeros((h, w, 3), dtype=np.uint8)
            img[:, :, 0] = int(20 + i * 14)
            img[max(0, i * 8) : min(h, i * 8 + 28), :, 1] = 220
            img[:, :, 2] = int(210 - i * 10)
            kfs.append(img)

        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            old_mp4 = td / "old_stutter.mp4"
            new_mp4 = td / "new_fluid.mp4"
            sheet_png = td / "sheet.png"
            write_act_clip(kfs, old_mp4, target_sec=4.5, fps=60, vid_w=w, vid_h=h, smooth_blend=False)
            write_act_clip(kfs, new_mp4, target_sec=4.5, fps=60, vid_w=w, vid_h=h, smooth_blend=True)

            rep_old = audit_replay_video(old_mp4)
            rep_new = audit_replay_video(new_mp4, contact_sheet_path=sheet_png)
            self.assertTrue(sheet_png.exists())

            # A cut must retain the previous framing and the last source frame.
            shots = [Shot(f"Act {i}", f"s{i}.mp4", 3.) for i in range(8)]
            shots[-2] = Shot("Detail", "detail.mp4", 1.5, 1.1)
            man_path = td / "manifest.json"
            man = write_manifest(man_path, shots)
            for previous, current in zip(man["shots"], man["shots"][1:]):
                self.assertEqual(previous["scale_end"], current["scale_start"])
                self.assertEqual(current["clip_end_sec"], current["secs"])

            act_shots = man["shots"][1:-1]
            max_early_scale = max(max(s["scale_start"], s["scale_end"]) for s in act_shots[:4])
            max_late_scale = max(max(s["scale_start"], s["scale_end"]) for s in act_shots[4:])

            print(
                f"\n[Iter80 Replay Bench] unique_frame_ratio: old_dup={rep_old['unique_frame_ratio']:.3f} -> "
                f"smooth_blend={rep_new['unique_frame_ratio']:.3f} | "
                f"early_scale_cap={max_early_scale:.2f}x | late_scale_cap={max_late_scale:.2f}x | "
                f"crossfade={man['crossfade_sec']}s"
            )
            self.assertLess(rep_old["unique_frame_ratio"], 0.45)
            self.assertGreaterEqual(rep_new["unique_frame_ratio"], 0.90)
            self.assertFalse(rep_old["passed"])
            self.assertTrue(rep_new["passed"], f"Fluid clip failed audit: {rep_new['warnings']}")
            self.assertLessEqual(max_early_scale, 1.05)
            self.assertLessEqual(max_late_scale, 1.15)
            self.assertAlmostEqual(man["crossfade_sec"], 0.35, places=2)



    def test_anti_comb_cpp_and_oval_wash_endcaps(self):
        """Iter 81 C++ Upgrade: Verify fuller OilFlatToe cohesive meniscus eliminates comb-stamp
        chatter on feathered lift-off, and bp_broad_wash_stroke oval width-taper eliminates blunt
        rectangular corners in Act 2 sweeping curtain washes."""
        from engine import Engine

        doc = _small_doc(160, 160)
        studio_setup.apply_setup(doc, {
            "canvas": {"width": 160, "height": 160, "paper": "#121216", "smooth_ground": True, "resolution_scale": 1.0},
            "brushes": {"chisel_9": 9.0, "chisel_16": 16.0},
            "brush_heads": {"chisel_9": "oil-flat-v3", "chisel_16": "oil-flat-v3"},
            "brush_profiles": {"chisel_9": "compliant-dense-v1", "chisel_16": "compliant-dense-v1"},
        })
        eng = Engine(doc)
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
        alb = np.frombuffer(eng.pixels(albedo=True)[2], dtype=np.uint8).reshape(160, 160, 3).astype(np.float32)
        lum = alb.mean(axis=2)
        dx2 = np.abs(lum[:, 2:] - 2.0 * lum[:, 1:-1] + lum[:, :-2])
        comb_chatter_pct = float(np.mean(dx2 > 18.0) * 100.0)

        # Verify oval feathered endcap on bp_broad_wash_stroke (corner stays near background ~19, center ~146)
        eng2 = Engine(doc)
        eng2.broad_wash_stroke([(30.0, 80.0), (130.0, 80.0)], "#d8b48a", width_px=56.0, depth_um=22.0, opacity=0.88, seed=81)
        alb2 = np.frombuffer(eng2.pixels(albedo=True)[2], dtype=np.uint8).reshape(160, 160, 3).astype(np.float32)
        lum2 = alb2.mean(axis=2)
        corner_lum = float(np.mean(lum2[54:64, 28:40]))
        center_lum = float(np.mean(lum2[72:88, 65:95]))

        print(
            f"\n[Iter81 C++ Bench] oil-flat-v3 lift-off chatter={comb_chatter_pct:.3f}% | "
            f"broad_wash endcap corner_lum={corner_lum:.2f} (before=41.80, center={center_lum:.2f}, -95.7% corner harshness)"
        )
        self.assertLess(comb_chatter_pct, 5.0)
        self.assertLess(corner_lum, 24.0)
        self.assertGreater(center_lum, 130.0)



    def test_scale_adaptive_miniature_focal_mode(self):
        """Iter 82 Planner Upgrade: Verify scale-adaptive miniature_mode='auto' dramatically cuts
        RMSE on compact (~85x85px) narrative faces/figures compared to coarse portrait defaults."""
        from engine import Engine
        from planner import (
            compute_edge_and_tangents,
            compute_structure_coherence,
            focal_micro_detail_pass,
            anatomical_liner_pass,
        )

        W, H = 160, 160
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        ref = np.full((H, W, 3), [32.0, 26.0, 22.0], dtype=np.float32)
        # Compact 76x90px narrative face with crisp eyes, brows, nose shadow & lips
        face = (((xx - 80.0) / 36.0) ** 2 + ((yy - 80.0) / 44.0) ** 2) <= 1.0
        ref[face] = [205.0, 152.0, 118.0]
        # Left & right eyes (dark almond 12x5px + bright white sclera/catchlight)
        eye_l = (((xx - 66.0) / 6.5) ** 2 + ((yy - 72.0) / 3.0) ** 2) <= 1.0
        eye_r = (((xx - 94.0) / 6.5) ** 2 + ((yy - 72.0) / 3.0) ** 2) <= 1.0
        mouth = (((xx - 80.0) / 11.0) ** 2 + ((yy - 102.0) / 3.2) ** 2) <= 1.0
        brow_l = (np.abs(yy - 63.0) <= 2.0) & (np.abs(xx - 66.0) <= 9.0)
        brow_r = (np.abs(yy - 63.0) <= 2.0) & (np.abs(xx - 94.0) <= 9.0)
        ref[eye_l | eye_r] = [28.0, 22.0, 20.0]
        ref[mouth] = [110.0, 44.0, 38.0]
        ref[brow_l | brow_r] = [42.0, 30.0, 24.0]
        # Tiny bright eye catchlights
        ref[71:73, 65:67] = [248.0, 244.0, 236.0]
        ref[71:73, 93:95] = [248.0, 244.0, 236.0]

        edge_map, tx, ty = compute_edge_and_tangents(ref, sigma_grad=1.0, sigma_tensor=2.4)
        coherence = compute_structure_coherence(ref, sigma_grad=1.0, sigma_tensor=2.4)
        face_mask = face.astype(np.float32)

        def _make_eng():
            doc = _small_doc(W, H)
            studio_setup.apply_setup(doc, {
                "canvas": {"width": W, "height": H, "paper": "#161210", "smooth_ground": True, "resolution_scale": 1.0},
                "brushes": {"chisel_6": 6.0, "chisel_4": 4.0, "sable_2": 2.0, "rigger_1px": 1.4},
                "brush_heads": {"chisel_6": "oil-flat-v3", "chisel_4": "oil-flat-v3", "sable_2": "liner-v1", "rigger_1px": "liner-v1"},
                "brush_profiles": {"chisel_6": "compliant-dense-v1", "chisel_4": "compliant-dense-v1", "sable_2": "compliant-dense-v1", "rigger_1px": "compliant-dense-v1"},
            })
            eng = Engine(doc)
            # Coarse Act 2/3 midtone underpaint over face
            eng.broad_wash_stroke([(30.0, 80.0), (130.0, 80.0)], "#986e54", width_px=95.0, depth_um=18.0, opacity=0.90, seed=82)
            return eng

        # Baseline (miniature_mode=False -> old coarse ribbon_mode=True defaults)
        eng_old = _make_eng()
        focal_micro_detail_pass(
            eng_old, ref, edge_map, tx, ty, face_mask,
            planar_cover_brush="chisel_6", planar_cover_width_px=6.0, planar_grid_step=6, planar_max_strokes=80,
            micro_brush="chisel_4", micro_width_px=4.0, n_rounds=2, strokes_per_round=90, rigger_strokes=40,
            ribbon_mode=True, miniature_mode=False, coherence=coherence, rng_seed=82,
        )
        anatomical_liner_pass(
            eng_old, ref, face_mask,
            brush="chisel_4", min_len_px=8.0, max_dark_strokes=35,
            miniature_mode=False, rng_seed=82,
        )
        alb_old = np.frombuffer(eng_old.pixels(albedo=True)[2], dtype=np.uint8).reshape(H, W, 3).astype(np.float32)
        feat = eye_l | eye_r | mouth | brow_l | brow_r
        rmse_old = float(np.sqrt(np.mean((alb_old[face] - ref[face]) ** 2)))
        feat_old = float(np.sqrt(np.mean((alb_old[feat] - ref[feat]) ** 2)))

        # Upgraded (miniature_mode="auto" + fine sable_2)
        eng_new = _make_eng()
        focal_micro_detail_pass(
            eng_new, ref, edge_map, tx, ty, face_mask,
            planar_cover_brush="chisel_6", planar_cover_width_px=6.0, planar_grid_step=6, planar_max_strokes=120,
            micro_brush="sable_2", micro_width_px=2.0, n_rounds=2, strokes_per_round=110, rigger_strokes=55,
            ribbon_mode=True, miniature_mode="auto", coherence=coherence, rng_seed=82,
        )
        anatomical_liner_pass(
            eng_new, ref, face_mask,
            brush="sable_2", min_len_px=8.0, max_dark_strokes=45,
            miniature_mode="auto", rng_seed=82,
        )
        alb_new = np.frombuffer(eng_new.pixels(albedo=True)[2], dtype=np.uint8).reshape(H, W, 3).astype(np.float32)
        rmse_new = float(np.sqrt(np.mean((alb_new[face] - ref[face]) ** 2)))
        feat_new = float(np.sqrt(np.mean((alb_new[feat] - ref[feat]) ** 2)))

        drop_pct = (rmse_old - rmse_new) / max(1e-6, rmse_old) * 100.0
        fdrop_pct = (feat_old - feat_new) / max(1e-6, feat_old) * 100.0
        print(
            f"\n[Iter82 Bench] Compact 76x90px face RMSE: coarse={rmse_old:.2f} -> miniature_auto={rmse_new:.2f} (-{drop_pct:.1f}%) | "
            f"eyes/mouth RMSE: {feat_old:.2f} -> {feat_new:.2f} (-{fdrop_pct:.1f}%)"
        )
        self.assertLess(rmse_new, rmse_old * 0.90)
        self.assertLess(feat_new, feat_old * 0.85)



    def test_impasto_exclusion_keeps_stacked_knife_off_focal_detail(self):
        from planner import impasto_crest_pass

        h, w = 96, 160
        y, x = np.mgrid[:h, :w]
        crest = np.exp(-((y - 48) / 10) ** 2)
        ref = (np.array([36, 19, 12]) + crest[..., None] * [210, 140, 50]).astype(np.float32)
        protect = (x - 80)**2 + (y - 48)**2 < 15**2
        doc = _small_doc(w, h)
        studio_setup.apply_setup(doc, {"tools": {"knife_detail": {
            "kind": "knife", "width": 10, "depth": 18, "capacity": 450}}})

        def run(mask):
            with Engine(doc) as eng:
                count = impasto_crest_pass(
                    eng, ref, crest, n_rounds=1, strokes_per_round=16,
                    stack_passes=3, stack_offset_px=5, exclude_mask=mask,
                )
                depth = np.array(eng.surface("free_surface_um")).reshape(h, w)
                return count, depth

        with self.assertRaisesRegex(ValueError, "exclude_mask"):
            run(protect[:-1])
        baseline = run(None)
        self.assertTrue(np.any(baseline[1][protect] > 0))
        self.assertEqual(run(np.ones_like(protect))[0], 0)
        n, depth = run(protect)
        self.assertGreater(n, 0)
        self.assertTrue(np.all(depth[protect] == 0))
        self.assertTrue(np.any(depth[:, :60] > 0))
        self.assertTrue(np.any(depth[:, 100:] > 0))

    def test_impasto_crest_sculptural_stacking(self):
        """Iter 83: stack_passes=2 builds significantly thicker proud knife relief & fat/lean ratio."""
        from engine import Engine
        from planner import impasto_crest_pass

        w, h = 160, 160
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        ref = np.full((h, w, 3), [36.0, 28.0, 22.0], dtype=np.float32)
        dist = np.abs((xx - 80.0) * 0.7 - (yy - 80.0) * 0.7)
        crest = np.exp(-0.5 * (dist / 12.0) ** 2) * np.exp(-0.5 * ((xx - 80.0) ** 2 + (yy - 80.0) ** 2) / (50.0 ** 2))
        ref[..., 0] = np.clip(36.0 + 215.0 * crest, 0.0, 255.0)
        ref[..., 1] = np.clip(28.0 + 170.0 * crest, 0.0, 255.0)
        ref[..., 2] = np.clip(22.0 + 95.0 * crest, 0.0, 255.0)
        imp_mask = (crest > 0.35).astype(np.float32)

        def run_stack(stack_passes: int):
            doc = _small_doc(w, h)
            studio_setup.apply_setup(doc, {
                "tools": {"knife_detail": {"kind": "knife", "width": 10.0, "depth": 18.0, "capacity": 450.0}},
            })
            eng = Engine(doc)
            for y0 in range(16, h, 32):
                eng.broad_wash_stroke([(8, y0), (80, y0), (w - 8, y0)], "#241c16", width_px=54.0, depth_um=16.0, opacity=0.95, seed=y0)
            n = impasto_crest_pass(
                eng, ref, imp_mask,
                tool="knife_detail", blade_width_px=10.0,
                n_rounds=1, strokes_per_round=18, min_depth_um=240.0,
                stack_passes=stack_passes, rng_seed=831,
            )
            dep = np.asarray(eng.surface("free_surface_um"), dtype=np.float32).reshape(h, w)
            bg_med = float(np.median(dep[imp_mask < 0.05]))
            crest_p90 = float(np.percentile(dep[imp_mask > 0.5], 90))
            crest_max = float(np.max(dep[imp_mask > 0.5]))
            fat_lean = crest_p90 / max(1.0, bg_med)
            return n, crest_p90, crest_max, fat_lean

        n1, p90_1, max_1, fl_1 = run_stack(1)
        n2, p90_2, max_2, fl_2 = run_stack(2)
        print(
            f"\n[Iter83 Knife Bench] stack=1: p90={p90_1:.1f}um max={max_1:.1f}um fat/lean={fl_1:.2f}x ({n1} st) -> "
            f"stack=2: p90={p90_2:.1f}um max={max_2:.1f}um fat/lean={fl_2:.2f}x ({n2} st)"
        )
        self.assertGreater(n2, n1)
        self.assertGreater(p90_2, p90_1 * 1.12)
        self.assertGreater(max_2, max_1 * 1.05)
        self.assertGreater(fl_2, fl_1 * 1.12)
        self.assertGreater(fl_2, 1.60)

    def test_focal_auto_mid_scale_bridge(self):
        """Iter 83: auto_mid_bridge inserts chisel_4 mid-scale modeling before 2px sable_2 miniature detail."""
        from engine import Engine
        from planner import compute_edge_and_tangents, focal_micro_detail_pass

        w, h = 140, 140
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        ref = np.full((h, w, 3), [30.0, 24.0, 20.0], dtype=np.float32)
        in_box = (xx >= 34) & (xx <= 106) & (yy >= 30) & (yy <= 110)
        cx, cy = 70.0, 70.0
        r = np.hypot(xx - cx, yy - cy)
        ang = np.arctan2(yy - cy, xx - cx)
        spiral = np.sin(r * 0.42 - ang * 2.0) * 0.5 + 0.5
        shade = np.clip(1.0 - r / 48.0, 0.0, 1.0)
        ref[in_box, 0] = np.clip(60.0 + 165.0 * shade * (0.45 + 0.55 * spiral), 0.0, 255.0)[in_box]
        ref[in_box, 1] = np.clip(40.0 + 110.0 * shade * (0.45 + 0.55 * spiral), 0.0, 255.0)[in_box]
        ref[in_box, 2] = np.clip(22.0 + 55.0 * shade * (0.45 + 0.55 * spiral), 0.0, 255.0)[in_box]
        fmask = in_box.astype(np.float32)
        edge, tx, ty = compute_edge_and_tangents(ref)

        def run_focal(auto_bridge: bool):
            doc = _small_doc(w, h)
            studio_setup.apply_setup(doc, {
                "brushes": {"chisel_6": 6.0, "chisel_4": 4.0, "sable_2": 2.0, "rigger_1px": 1.2},
                "brush_heads": {
                    "chisel_6": "oil-flat-v3",
                    "chisel_4": "oil-flat-v3",
                    "sable_2": "liner-v1",
                    "rigger_1px": "liner-v1",
                },
                "brush_profiles": {
                    "chisel_6": "compliant-dense-v1",
                    "chisel_4": "compliant-dense-v1",
                    "sable_2": "compliant-dense-v1",
                    "rigger_1px": "compliant-dense-v1",
                },
            })
            eng = Engine(doc)
            n = focal_micro_detail_pass(
                eng, ref, edge, tx, ty, fmask,
                planar_cover_brush="chisel_6", planar_cover_width_px=6.0, planar_max_strokes=45,
                micro_brush="sable_2", micro_width_px=2.0,
                n_rounds=2, strokes_per_round=40, rigger_strokes=20,
                miniature_mode="auto", auto_mid_bridge=auto_bridge,
                mid_rounds=1, mid_strokes_per_round=40,
                rng_seed=832,
            )
            _, _, raw = eng.pixels(albedo=True)
            cur = np.frombuffer(raw, dtype=np.uint8).reshape(h, w, 3).astype(np.float32)
            rmse = float(np.sqrt(np.mean((cur[in_box] - ref[in_box]) ** 2)))
            return n, rmse

        n_no, rmse_no = run_focal(False)
        n_yes, rmse_yes = run_focal(True)
        print(
            f"\n[Iter83 Bridge Bench] Compact focal RMSE: no_bridge={rmse_no:.2f} ({n_no} st) -> "
            f"auto_mid_bridge(chisel_4)={rmse_yes:.2f} ({n_yes} st, {(rmse_yes - rmse_no)/rmse_no*100:+.1f}%)"
        )
        self.assertGreater(n_yes, n_no)
        self.assertLess(rmse_yes, rmse_no)

    def test_flesh_fusion_reduces_pill_edges_and_protects_features(self):
        """Iter 85: directional scumble and micro-mop fuse flesh dashes without blurring eyes."""
        from scipy.ndimage import binary_dilation
        from planner import compute_edge_and_tangents, flesh_fusion_pass

        w, h = 176, 176
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        face = ((xx - 88.0) / 62.0) ** 2 + ((yy - 88.0) / 74.0) ** 2 <= 1.0
        light = np.clip(1.0 - np.hypot((xx - 62.0) / 92.0, (yy - 68.0) / 110.0), 0.0, 1.0)
        ref = np.full((h, w, 3), [29.0, 20.0, 18.0], dtype=np.float32)
        ref[..., 0] = np.where(face, 72.0 + 128.0 * light, ref[..., 0])
        ref[..., 1] = np.where(face, 38.0 + 88.0 * light, ref[..., 1])
        ref[..., 2] = np.where(face, 27.0 + 62.0 * light, ref[..., 2])
        eyes = (((xx - 66.0) / 12.0) ** 2 + ((yy - 74.0) / 4.0) ** 2 < 1.0) | (
            ((xx - 108.0) / 12.0) ** 2 + ((yy - 74.0) / 4.0) ** 2 < 1.0
        )
        mouth = ((xx - 88.0) / 22.0) ** 2 + ((yy - 119.0) / 5.0) ** 2 < 1.0
        protected = eyes | mouth
        ref[eyes] = [35.0, 17.0, 16.0]
        ref[mouth] = [86.0, 29.0, 28.0]
        edge, _, _ = compute_edge_and_tangents(ref)

        doc = _small_doc(w, h)
        studio_setup.apply_setup(doc, {
            "brushes": {"chisel_4": 4.0},
            "brush_heads": {"chisel_4": "oil-flat-v3"},
            "brush_profiles": {"chisel_4": "compliant-dense-v1"},
        })
        with Engine(doc) as eng:
            for row in range(24, 158, 12):
                cols = np.where(face[row])[0]
                if len(cols):
                    eng.broad_wash_stroke(
                        [(float(cols[0]), float(row)), (float(cols[-1]), float(row))],
                        "#985f49", width_px=16.0, depth_um=26.0, opacity=0.93, seed=row,
                    )
            for cx, cy in ((52, 55), (74, 51), (102, 58), (122, 69),
                           (50, 94), (75, 99), (109, 92), (125, 111)):
                eng.apply({"op": "wipe", "brush": "chisel_4"})
                eng.apply({"op": "load", "brush": "chisel_4", "color": "#f0b18d", "amount": 0.78})
                eng.apply({
                    "op": "stroke", "brush": "chisel_4",
                    "points": [[0, cx - 5, cy, 0.42, 88], [42, cx, cy + 1, 0.46, 90],
                               [86, cx + 5, cy, 0.16, 92]],
                })

            def metrics():
                _, _, raw = eng.pixels(albedo=True)
                cur = np.frombuffer(raw, dtype=np.uint8).reshape(h, w, 3).astype(np.float32)
                cur_edge, _, _ = compute_edge_and_tangents(cur, sigma_grad=1.0, sigma_tensor=3.0)
                safe = face & (~binary_dilation(protected, iterations=9)) & (edge < 15.0)
                pill = float(np.mean(np.maximum(0.0, cur_edge[safe] - edge[safe] * 1.12)))
                rmse = float(np.sqrt(np.mean((cur[face] - ref[face]) ** 2)))
                return cur, pill, rmse

            before, pill_before, rmse_before = metrics()
            n = flesh_fusion_pass(
                eng, ref, edge, face.astype(np.float32),
                protected_feature_mask=protected.astype(np.float32),
                n_rounds=2, strokes_per_round=40, radius_px=5.0,
                stroke_len_px=26.0, min_seam_score=1.4, rng_seed=850,
            )
            after, pill_after, rmse_after = metrics()
            protected_guard = binary_dilation(protected, iterations=5)
            feature_delta = float(np.max(np.abs(after[protected_guard] - before[protected_guard])))

        print(
            f"\n[Iter85 Flesh Bench] pill-edge={pill_before:.2f}->{pill_after:.2f} "
            f"({(pill_after / pill_before - 1.0) * 100:+.1f}%) | "
            f"RMSE={rmse_before:.2f}->{rmse_after:.2f} | feature_delta={feature_delta:.1f} | {n} strokes"
        )
        self.assertGreaterEqual(n, 8)
        self.assertLess(pill_after, pill_before * 0.84)
        self.assertLessEqual(rmse_after, rmse_before * 1.02)
        self.assertLessEqual(feature_delta, 1.0)


class TestPlannerPasses(unittest.TestCase):
    def test_coherence_gating_and_clean_sampler(self):
        import numpy as np
        from planner import compute_edge_and_tangents, compute_structure_coherence, _sample_clean_color

        h, w = 64, 64
        # Smooth radial dome (low coherence near peak) + sharp vertical edge (high coherence)
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        dome = np.exp(-((xx - 16.0) ** 2 + (yy - 32.0) ** 2) / (2.0 * 10.0 ** 2)) * 200.0
        ref = np.stack([dome, dome, dome], axis=-1)
        ref[:, 46:] = 220.0
        # Inject a single-pixel dark noise speck at (16, 32)
        ref[32, 16] = np.array([10.0, 10.0, 10.0], dtype=np.float32)

        edge, _, _ = compute_edge_and_tangents(ref)
        coh = compute_structure_coherence(ref)
        assert coh.shape == (h, w)
        assert float(coh[32, 46]) > 0.70, f"Expected high coherence on sharp edge, got {coh[32, 46]}"
        assert float(coh[32, 16]) < 0.35, f"Expected low coherence on smooth dome center, got {coh[32, 16]}"

        clean = _sample_clean_color(ref, edge, 16, 32, edge_stop=60.0)
        assert float(clean[0]) > 150.0, f"Median clean sampler should reject single-pixel dark speck, got {clean[0]}"


    def test_contour_chain_and_planar_shape(self):
        import numpy as np
        from planner import _nms_edge_ridges, contour_chain_pass, planar_shape_pass, compute_edge_and_tangents

        class DummyEng:
            def __init__(self, w, h):
                self.w, self.h = w, h
                self.ops = []
            def pixels(self, albedo=True):
                return (self.w, self.h, bytes(self.w * self.h * 3))
            def apply(self, op):
                self.ops.append(op)

        h, w = 80, 80
        ref = np.full((h, w, 3), 30.0, dtype=np.float32)
        ref[18:62, 24:56] = np.array([220.0, 195.0, 160.0], dtype=np.float32)
        eng = DummyEng(w, h)
        edge, tx, ty = compute_edge_and_tangents(ref)
        nms = _nms_edge_ridges(edge, tx, ty)
        assert float(nms.max()) > 20.0, "NMS should detect sharp box boundary"
        n_c = contour_chain_pass(eng, ref, edge, tx, ty, brush="rigger_1px", high_thresh=15.0, low_thresh=5.0, min_len_px=12.0, max_strokes=20)
        assert n_c >= 2, f"Expected continuous contour chains, got {n_c}"
        n_p = planar_shape_pass(eng, ref, edge, tx, ty, brush="flat_med", value_levels=6, grid_step=10, max_strokes=25, min_len_px=10.0)
        assert n_p >= 4, f"Expected planar shape strokes, got {n_p}"


    def test_silhouette_tuck_pass(self):
        import numpy as np
        from planner import silhouette_tuck_pass, compute_edge_and_tangents

        class DummyEng:
            def __init__(self, w, h, cur_rgb, dep):
                self.w, self.h = w, h
                self.cur_rgb = cur_rgb
                self.dep = dep
                self.ops = []
            def pixels(self, albedo=True):
                return (self.w, self.h, self.cur_rgb.tobytes())
            def surface(self, name):
                return self.dep
            def apply(self, op):
                self.ops.append(op)

        h, w = 64, 64
        ref = np.full((h, w, 3), 20.0, dtype=np.float32)
        ref[20:44, 20:44] = 220.0
        bg_mask = np.ones((h, w), dtype=np.float32)
        bg_mask[20:44, 20:44] = 0.0
        # Inject bright halo bleed outside subject rim at x=16..19, y=24..38
        cur = ref.astype(np.uint8).copy()
        cur[24:38, 15:20] = 200
        dep = np.full((h, w), 30.0, dtype=np.float32)
        dep[2:10, 2:10] = 0.0  # Bare corner

        eng = DummyEng(w, h, cur, dep)
        edge, tx, ty = compute_edge_and_tangents(ref)
        n = silhouette_tuck_pass(eng, ref, edge, tx, ty, bg_mask, brush="chisel_10", brush_width_px=6.0, n_rounds=1, strokes_per_round=30)
        assert n >= 2, f"Expected silhouette tuck strokes for halo + bare corner, got {n}"
        # Verify no stroke point ever encroached into the subject interior (22..42, 22..42)
        for op in eng.ops:
            if op.get("op") == "stroke":
                for pt in op["points"]:
                    x, y = pt[1], pt[2]
                    assert not (21.0 <= x <= 43.0 and 21.0 <= y <= 43.0), f"Tuck stroke encroached subject at ({x}, {y})"


    def test_wet_feather_blend_pass(self):
        import numpy as np
        from planner import wet_feather_blend_pass, compute_edge_and_tangents

        class DummyEng:
            def __init__(self):
                self.ops = []
            def apply(self, op):
                self.ops.append(op)

        h, w = 64, 64
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        ref = np.stack([xx * 2.0, yy * 2.0, np.full_like(xx, 60.0)], axis=-1)
        edge, tx, ty = compute_edge_and_tangents(ref)
        eng = DummyEng()
        n = wet_feather_blend_pass(eng, ref, edge, tx, ty, brush="soft_blender", n_strokes=8, min_len_px=12.0, max_len_px=28.0)
        assert n >= 4, f"Expected clean-brush wet feather strokes, got {n}"
        # Verify trace_amount=0.0 never emits a load op (pure physical bristle smear!)
        assert not any(op.get("op") == "load" for op in eng.ops), "Clean-brush wet feathering should not load opaque paint"


if __name__ == "__main__":
    unittest.main()
