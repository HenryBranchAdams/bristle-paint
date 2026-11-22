"""Exercise canvas wiping through the public engine and saved journal."""
from contextlib import closing
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

from test_relief_replay import cli

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))
sys.path.insert(0, str(ROOT / "bench"))

from canvas_wiping_pad import panel
from engine import Engine
from paint import Session, new_session


class CanvasWipingPad(unittest.TestCase):
    def test_layered_panel_and_material_accounting(self):
        doc, marks = panel()
        light_dab = (132, 36, 24, 14)
        ground_wipe = (270, 36, 55, 14)
        layered_wipe = (270, 109, 55, 12)
        fixed_control = (270, 182, 55, 14)
        receiver = (564, 177, 20, 26)
        crops = (light_dab, ground_wipe, layered_wipe, fixed_control, receiver)
        observations = {}
        names = {revision: name for name, revision in marks.items()}

        with Engine(doc) as engine:
            for revision, action in enumerate(doc["actions"], 1):
                engine.apply(action)
                stats = engine.stats()
                self.assertLess(abs(stats["balance_error"]), .003, f"at action {revision}")
                if revision not in names:
                    continue
                observations[names[revision]] = {
                    "canvas": engine.canvas_amount(),
                    "donor": engine.lib.bp_canvas_donor(engine.handle),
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
        self.assertGreater(mean_change("loaded", "loaded_receiver", 4), 0)
        self.assertGreater(observations["loaded_receiver"]["donor"], observations["loaded"]["donor"])
        self.assertGreater(observations["cleaned"]["wiped"], observations["loaded_receiver"]["wiped"])
        self.assertEqual(observations["cleaned"]["canvas"], observations["loaded_receiver"]["canvas"])
        self.assertEqual(observations["clean_receiver"]["canvas"], observations["cleaned"]["canvas"])
        self.assertGreater(rgb_distance("wet_over_set", "repaint", 2), 0)

    def test_saved_tool_state_and_native_replay(self):
        doc, marks = panel()
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            study, journal = folder / "panel.json", folder / "panel.sqlite"
            study.write_text(json.dumps(doc))
            new_session(journal, doc)
            with Engine(doc) as direct, closing(Session(journal, read_only=True)) as saved:
                for action in doc["actions"]:
                    direct.apply(action)
                saved.sync()
                self.assertEqual(saved.revision, marks["repaint"])
                self.assertEqual(saved.engine.stats(), direct.stats())
                self.assertEqual(saved.engine.pixels(albedo=True), direct.pixels(albedo=True))
                for field in ("amount", "tracer", "free_surface_um"):
                    self.assertEqual(saved.engine.surface(field), direct.surface(field))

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
