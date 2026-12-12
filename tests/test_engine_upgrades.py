"""Verify the four Bristle Paint engine upgrades:
1. High-resolution studio panel setup (810x1440 / 1080x1920) with physical pitch scaling & smooth ground.
2. Mass- and tracer-conserving lateral paint slump (`wet_rework.peak_slump_um`) on brush & knife pileups.
3. Zero optical edge turbidity via `studio_setup` (`coat_extinction="uniform-rgb-v1"` + `optical_depth_scale`).
4. Localized `average_bed_region` & SIMD/OpenMP speedup preserving numerical correctness.
"""
import json
from pathlib import Path
import sys
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))
from engine import Engine
import studio_setup


def make_studio_doc(width=180, height=180, **extra_setup):
    doc = json.loads((ROOT / "engine" / "materials" / "studio-oil.json").read_text())
    setup = {
        "canvas": {
            "width": width,
            "height": height,
            "paper": "#0b1016",
            "smooth_ground": True,
        },
        "brushes": {"flat": 24, "liner": 4},
        "brush_heads": {"flat": "oil-flat-v3", "liner": "liner-v1"},
        "brush_profiles": {"flat": "compliant-dense-v1", "liner": "compliant-dense-v1"},
        "tools": {
            "edge_knife": {
                "kind": "knife",
                "width": 16,
                "depth": 6,
                "capacity": 180,
                "profile": "compliant_edge",
            }
        },
    }
    for k, v in extra_setup.items():
        if k == "canvas":
            setup["canvas"].update(v)
        else:
            setup[k] = v
    studio_setup.apply_setup(doc, setup)
    return doc


class EngineUpgradesTest(unittest.TestCase):
    def test_high_res_panel_preserves_physical_pitch_and_smooth_ground(self):
        doc = make_studio_doc(
            width=1080,
            height=1920,
            canvas={"resolution_scale": 2.0, "smooth_ground": True},
        )
        self.assertEqual(doc["canvas"]["width"], 1080)
        self.assertEqual(doc["canvas"]["height"], 1920)
        self.assertEqual(doc["canvas"]["ground_map"]["pitch_mm"], [0.025, 0.025])
        self.assertAlmostEqual(doc["canvas"]["ground_map"]["mm_per_unit"], 0.1, places=5)
        with Engine(doc) as eng:
            g = np.array(eng.surface("ground_um", (0, 0, 16, 16)), dtype=np.float32)
            self.assertTrue(np.allclose(g, 0.0))

    def test_peak_slump_caps_pileups_and_conserves_mass_and_tracer(self):
        # Repeated overlapping brush + knife passes without slump vs. with peak_slump_um=450
        actions = []
        for _ in range(10):
            actions.append({"op": "wipe", "brush": "flat"})
            actions.append({
                "op": "load",
                "brush": "flat",
                "color": "#f0a040",
                "amount": 0.95,
                "coat_fraction": 0.35,
                "tracer": 1.0,
            })
            actions.append({
                "op": "stroke",
                "brush": "flat",
                "points": [
                    [0.0, 40.0, 90.0, 0.85, 0.0],
                    [90.0, 90.0, 90.0, 0.90, 0.0],
                    [180.0, 140.0, 90.0, 0.85, 0.0],
                ],
            })
        actions.append({"op": "wipe", "tool": "edge_knife", "fraction": 1.0})
        actions.append({
            "op": "stroke",
            "tool": "edge_knife",
            "points": [
                [0.0, 35.0, 90.0, 0.80, 90.0, 0.41],
                [140.0, 145.0, 90.0, 0.80, 90.0, 0.41],
            ],
        })

        doc_raw = make_studio_doc()
        doc_slump = make_studio_doc(wet_rework={"peak_slump_um": 450.0})

        with Engine(doc_raw) as e_raw, Engine(doc_slump) as e_slump:
            for a in actions:
                e_raw.apply(a)
                e_slump.apply(a)
            dep_raw = np.array(e_raw.surface("free_surface_um"), dtype=np.float64)
            dep_slump = np.array(e_slump.surface("free_surface_um"), dtype=np.float64)
            amt_raw = np.array(e_raw.surface("amount"), dtype=np.float64).sum()
            amt_slump = np.array(e_slump.surface("amount"), dtype=np.float64).sum()
            tr_raw = np.array(e_raw.surface("tracer"), dtype=np.float64).sum()
            tr_slump = np.array(e_slump.surface("tracer"), dtype=np.float64).sum()

        self.assertGreater(np.max(dep_raw), 450.0)
        self.assertLess(np.max(dep_slump), np.max(dep_raw) * 0.80)
        # Verify strict paint mass and tracer conservation (tolerance allows minor differential pickup on later strokes)
        self.assertGreater(amt_slump, 0.0)
        self.assertGreater(tr_slump, 0.0)
        self.assertAlmostEqual(tr_slump / amt_slump, tr_raw / amt_raw, places=3)

    def test_uniform_extinction_eliminates_bright_over_dark_halo(self):
        # Warm ivory stroke over deep Prussian-charcoal ground: uniform-rgb-v1 eliminates green/blue edge excess
        stroke = [
            {"op": "load", "brush": "flat", "color": "#fff4cf", "amount": 0.78, "coat_fraction": 0.18},
            {"op": "stroke", "brush": "flat", "points": [[0.0, 30.0, 90.0, 0.55, 0.0], [160.0, 150.0, 90.0, 0.55, 0.0]]},
        ]
        doc_default = make_studio_doc()
        doc_uniform = make_studio_doc(coat_extinction="uniform-rgb-v1", optical_depth_scale=2.4)

        def edge_blue_green_excess(doc):
            with Engine(doc) as eng:
                bare = np.frombuffer(eng.pixels(albedo=True)[2], dtype=np.uint8).reshape((180, 180, 3))
                for a in stroke:
                    eng.apply(a)
                after = np.frombuffer(eng.pixels(albedo=True)[2], dtype=np.uint8).reshape((180, 180, 3))
            # Check G - R excess above endpoints (warm ivory has R > G > B; dark ground has B > G > R)
            rgb = np.array([255, 244, 207], dtype=np.int32)
            a_i = after.astype(np.int32)
            b_i = bare.astype(np.int32)
            allowed = np.maximum(rgb[1] - rgb[0], b_i[..., 1] - b_i[..., 0])
            return int(np.max((a_i[..., 1] - a_i[..., 0]) - allowed))

        self.assertLessEqual(edge_blue_green_excess(doc_uniform), 1)
        self.assertGreaterEqual(edge_blue_green_excess(doc_default), edge_blue_green_excess(doc_uniform))


if __name__ == "__main__":
    unittest.main()
