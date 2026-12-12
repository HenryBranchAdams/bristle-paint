"""Exercise canvas wiping through the public engine and saved journal."""
from contextlib import closing
import json
from math import sqrt
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

from test_relief_replay import cli

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))

from fixtures.canvas_wiping_pad import PAD, WINDOWS, panel, wipe_path
from painting import Session, new_session, session_engine


class CanvasWipingPad(unittest.TestCase):
    def test_layered_panel_and_material_accounting(self):
        doc, marks = panel()
        doc["tools"][PAD]["pickup_allocation"] = "proportional"
        crops = tuple(WINDOWS.values())
        observations: dict[str, dict] = {}
        names = {revision: name for name, revision in marks.items()}

        with session_engine(doc) as engine:
            for revision, action in enumerate(doc["actions"], 1):
                engine.apply(action)
                stats = engine.stats()
                self.assertLess(abs(stats["balance_error"]), .003, f"at action {revision}")
                pad = engine.wet_tool_inventory(PAD)
                donor = engine.lib.bp_canvas_donor(engine.handle)
                tracer = stats.get("tracer")
                if tracer:
                    donor_error = (tracer["supplied"] - tracer["wiped"] - donor
                                   - sum(tracer["on_brushes"].values()) - pad["donor"])
                    self.assertLess(abs(donor_error), .003, f"donor at action {revision}")
                self.assertLessEqual(pad["load"], pad["capacity"] + 1e-10)
                if revision not in names:
                    continue
                observations[names[revision]] = {
                    "canvas": engine.canvas_amount(),
                    "donor": donor,
                    "pad": pad,
                    "wiped": stats["wiped"],
                    "rgb": [engine.pixels(crop, albedo=True)[2] for crop in crops],
                    "height": [engine.surface("free_surface_um", crop) for crop in crops],
                }

        def mean_change(before, after, crop_index):
            a = observations[before]["height"][crop_index]
            b = observations[after]["height"][crop_index]
            return sum(y - x for x, y in zip(a, b, strict=True)) / len(a)

        def rgb_distance(first, second, crop_index):
            a = observations[first]["rgb"][crop_index]
            b = observations[second]["rgb"][crop_index]
            return sum(abs(y - x) for x, y in zip(a, b, strict=True))

        self.assertLess(mean_change("before", "dab", 0), 0)
        self.assertLess(mean_change("dab", "light_ground_wipe", 1), -.5)
        self.assertLess(rgb_distance("lower", "light_ground_wipe", 1),
                        rgb_distance("lower", "before", 1))
        self.assertLess(mean_change("before", "wet_over_set", 2), -.5)
        self.assertLess(rgb_distance("lower", "wet_over_set", 2),
                        rgb_distance("lower", "before", 2))
        self.assertGreaterEqual(mean_change("lower", "wet_over_set", 2), -.001)
        self.assertEqual(mean_change("before", "set_control", 3), 0)
        self.assertEqual(rgb_distance("before", "set_control", 3), 0)
        dab_load = observations["dab"]["pad"]["load"]
        drag_load = observations["light_ground_wipe"]["pad"]["load"]
        self.assertGreater(dab_load, 0)
        self.assertGreater(drag_load, 3 * dab_load)
        loaded = observations["loaded"]["pad"]
        self.assertGreater(loaded["load"] / loaded["capacity"], .98)
        self.assertEqual(observations["cleaned"]["pad"]["load"], 0)
        self.assertAlmostEqual(
            observations["cleaned"]["wiped"] - observations["loaded_receiver"]["wiped"],
            observations["loaded_receiver"]["pad"]["load"], delta=.00002)
        self.assertGreater(mean_change("loaded", "loaded_receiver", 4), 0)
        self.assertGreater(observations["loaded_receiver"]["donor"], observations["loaded"]["donor"])
        self.assertGreater(observations["cleaned"]["wiped"], observations["loaded_receiver"]["wiped"])
        self.assertEqual(observations["cleaned"]["canvas"], observations["loaded_receiver"]["canvas"])
        self.assertEqual(observations["clean_receiver"]["canvas"], observations["cleaned"]["canvas"])
        self.assertGreater(rgb_distance("wet_over_set", "repaint", 2), 0)

    def test_progressive_setting_and_clean_brush_control(self):
        doc, marks = panel()
        collected = []
        for age in (0, 12, 36, 150):
            with session_engine(doc) as engine:
                for action in doc["actions"][:marks["before"]]:
                    engine.apply(action)
                engine.apply(dict(op="wait", seconds=age))
                engine.apply(wipe_path(244, 344, 43))
                collected.append(engine.wet_tool_inventory(PAD)["load"])
        self.assertGreater(collected[0], collected[1])
        self.assertGreater(collected[1], collected[2])
        self.assertGreater(collected[2], 0)
        self.assertEqual(collected[3], 0)

        with session_engine(doc) as engine:
            for action in doc["actions"][:marks["lower"]]:
                engine.apply(action)
            before = engine.surface("amount")
            engine.apply(dict(op="stroke", points=[[0, 242, 189, .98, 90], [540, 342, 189, .98, 90]]))
            self.assertEqual(engine.stats()["last_stroke"]["picked_up"], 0)
            self.assertEqual(engine.surface("amount"), before)

    def test_small_pad_contacts_at_cell_corner(self):
        doc = {
            "format": "bristle-paint/2",
            "canvas": {"width": 120, "height": 80},
            "brushes": {"flat": 24},
            "tools": {PAD: {"kind": "pad", "width": 1, "depth": 1, "capacity": 1}},
        }
        with session_engine(doc) as engine:
            engine.apply(dict(op="load", color="#913b29", amount=.9))
            engine.apply(dict(op="stroke", points=[[0, 30, 40, .85, 90], [160, 90, 40, .85, 90]]))
            before = engine.canvas_amount()
            engine.apply(dict(op="stroke", tool=PAD, points=[[0, 60, 40, .9, 17]]))
            self.assertGreater(engine.wet_tool_inventory(PAD)["load"], 0)
            self.assertLess(engine.canvas_amount(), before)

    def test_reversal_and_motion_sampling(self):
        doc, marks = panel()
        out = [0, 262, 43, .72, 90], [270, 305, 43, .72, 90]
        end = [560, 262, 43, .72, 90]
        base = [*out, end]
        # A tiny cross-track offset keeps the waypoints through canonical pose
        # reduction, refining motion steps without materially changing the path.
        outward = [[270 * i / 4, 262 + 43 * i / 4, 43.0001, .72, 90] for i in range(1, 4)]
        inward = [[270 + 290 * i / 4, 305 - 43 * i / 4, 43.0001, .72, 90] for i in range(1, 4)]
        refined = [out[0], *outward, out[1], *inward, end]
        lifted = [*out, [271, 305, 43, 0, 90], [279, 305, 43, 0, 90],
                  [280, 305, 43, .72, 90], end]

        def run(poses):
            with session_engine(doc) as engine:
                for action in doc["actions"][:marks["before"]]:
                    engine.apply(action)
                before = engine.canvas_amount()
                engine.apply(dict(op="stroke", tool=PAD, points=poses))
                return before - engine.canvas_amount(), engine.surface("free_surface_um", (247, 20, 72, 46))

        loss, height = run(base)
        self.assertGreater(loss, 0)
        for name, variant in (("refined", refined), ("lifted", lifted)):
            with self.subTest(name=name):
                other_loss, other_height = run(variant)
                self.assertAlmostEqual(loss, other_loss, delta=.03 * loss)
                rms = sqrt(sum((a - b)**2 for a, b in zip(height, other_height, strict=True)) / len(height))
                self.assertLess(rms, .1)

    def test_saved_tool_state_and_native_replay(self):
        doc, marks = panel()
        doc["tools"][PAD]["pickup_allocation"] = "proportional"
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            study, journal = folder / "panel.json", folder / "panel.sqlite"
            study.write_text(json.dumps(doc))
            new_session(journal, doc)
            with session_engine(doc) as direct, closing(Session(journal, read_only=True)) as saved:
                for action in doc["actions"]:
                    direct.apply(action)
                saved.sync()
                self.assertEqual(saved.revision, marks["repaint"])
                self.assertEqual(saved.engine.stats(), direct.stats())
                self.assertEqual(saved.engine.pixels(albedo=True), direct.pixels(albedo=True))
                for field in ("amount", "tracer", "free_surface_um"):
                    self.assertEqual(saved.engine.surface(field), direct.surface(field))

            prefix = folder / "loaded.sqlite"
            new_session(prefix, dict(doc, actions=doc["actions"][:marks["loaded"]]))
            budget = 256 * 1024**2
            with closing(Session(prefix, checkpoint_budget=budget)) as session:
                session.checkpoint()
                load = session.engine.wet_tool_inventory(PAD)
                self.assertGreater(load["load"], 0)
            with closing(Session(prefix, checkpoint_budget=budget)) as restored:
                restored.sync()
                assert restored.checkpoint_status is not None
                self.assertEqual(restored.checkpoint_status["status"], "restored")
                self.assertEqual(restored.engine.wet_tool_inventory(PAD), load)
                for action in doc["actions"][marks["loaded"]:]:
                    restored.engine.apply(action)
                with closing(Session(journal, read_only=True)) as saved:
                    saved.sync()
                    self.assertEqual(restored.engine.stats(), saved.engine.stats())
                    self.assertEqual(restored.engine.surface("free_surface_um"),
                                     saved.engine.surface("free_surface_um"))

            options = ("--after", marks["before"], "--every-ms", 75, "--crop", 222, 91, 140, 48)
            captures = folder / "study", folder / "journal"
            cli("relief-replay", "capture", study, captures[0], *options)
            cli("relief-replay", "capture", journal, captures[1], "--journal", *options)
            for name in ("manifest.json", "fields.bin"):
                self.assertEqual((captures[0] / name).read_bytes(), (captures[1] / name).read_bytes())
            manifest = json.loads((captures[0] / "manifest.json").read_text())
            frames = [f for f in manifest["frames"] if f["revision"] == marks["wet_over_set"]]
            self.assertGreater(len({f["albedo_sha256"] for f in frames}), 2)
            self.assertGreater(len({f["surface_sha256"] for f in frames}), 2)


if __name__ == "__main__":
    unittest.main()
