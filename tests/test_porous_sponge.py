"""Native and journal checks for the porous sponge."""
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

from engine import config_of
from paint import Session, new_session, session_engine
from porous_sponge import SPONGE, dab, ledger, load, panel


class PorousSponge(unittest.TestCase):
    def test_pressure_relief_workability_and_carry(self):
        doc, marks = panel()
        states = {}
        labels = {revision: label for label, revision in marks.items()}
        set_crop = (58, 85, 52, 32)
        with session_engine(doc) as engine:
            for revision, action in enumerate(doc["actions"], 1):
                engine.apply(action)
                state = ledger(engine)
                for material in ("total", "tagged"):
                    self.assertLess(abs(state[material]["error"]), .003, (revision, material))
                self.assertLessEqual(state["sponge"]["load"], state["sponge"]["capacity"] + 1e-10)
                if revision in labels:
                    states[labels[revision]] = state
                if revision == marks["before"]:
                    set_height = engine.surface("free_surface_um", set_crop)
                    set_rgb = engine.pixels(set_crop, albedo=True)
                if revision == marks["set_contact"]:
                    for a, b in zip(set_height, engine.surface("free_surface_um", set_crop), strict=True):
                        self.assertAlmostEqual(a, b, delta=.0001)
                    self.assertEqual(set_rgb, engine.pixels(set_crop, albedo=True))

        def canvas(label, material="total"):
            return states[label][material]["canvas"]

        def release(label):
            return states[label]["transfer"]["deposited"]

        self.assertGreater(release("light"), 10)
        self.assertGreater(release("compressed"), 2 * release("light"))
        self.assertGreater(release("raised_ground"), 1.07 * release("flat_ground"))
        self.assertGreater(release("drag"), 50)
        self.assertEqual(states["set_contact"]["sponge"]["load"], 0)
        self.assertGreater(canvas("set_contact") - canvas("pickup"), 5)
        self.assertGreater(states["pickup"]["sponge"]["donor"], 5)
        self.assertGreater(canvas("carry", "tagged") - canvas("pickup", "tagged"), 3)
        self.assertEqual(states["clean"]["sponge"]["load"], 0)
        self.assertEqual(canvas("clean"), canvas("clean_receiver"))

    def test_local_pattern_translation_rotation_and_saved_seed(self):
        doc, _ = panel()
        spec = doc["tools"][SPONGE]
        del spec["pattern_seed"]
        self.assertEqual(config_of(doc)["tools"][SPONGE]["pattern_seed"], 1)
        for seed in (-1, 2**32, True, 1.2):
            with self.subTest(seed=seed), self.assertRaisesRegex(ValueError, "pattern_seed"):
                config_of(dict(doc, tools={SPONGE: dict(spec, pattern_seed=seed)}))

        def print_field(seed, x, y, angle):
            with session_engine(dict(doc, tools={SPONGE: dict(spec, pattern_seed=seed)})) as engine:
                engine.apply(load("#345633"))
                engine.apply(dab(x, y, .72, angle))
                return engine.surface("free_surface_um", (x-24, y-24, 48, 48))

        field = print_field(1438, 55, 55, 0)
        self.assertEqual(field, print_field(1438, 122, 80, 0))
        self.assertNotEqual(field, print_field(1439, 55, 55, 0))
        turned = print_field(1438, 55, 55, 90)
        expected = [field[(47-x)*48+y] for y in range(48) for x in range(48)]
        self.assertLess(max(abs(a-b) for a,b in zip(expected, turned, strict=True)), .0001)

    def test_journal_checkpoint_and_native_capture(self):
        doc, marks = panel()
        doc["actions"] = doc["actions"][:marks["carry"]]
        with TemporaryDirectory() as tmp:
            base = Path(tmp)
            study, journal = base / "study.json", base / "panel.sqlite"
            study.write_text(json.dumps(doc))
            new_session(journal, doc)
            with session_engine(doc) as direct, closing(Session(journal, checkpoint_budget=256*1024**2)) as session:
                for action in doc["actions"]:
                    direct.apply(action)
                session.sync()
                self.assertEqual(session.engine.pixels(albedo=True), direct.pixels(albedo=True))
                for field in ("amount", "tracer", "free_surface_um"):
                    self.assertEqual(session.engine.surface(field), direct.surface(field))
                self.assertEqual(session.engine.stats(), direct.stats())
                inventory = session.engine.wet_tool_inventory(SPONGE)
                self.assertGreater(inventory["load"], 0.)
                session.checkpoint()
            with closing(Session(journal, checkpoint_budget=256*1024**2)) as session:
                session.sync()
                self.assertEqual(session.checkpoint_status["status"], "restored")
                self.assertEqual(session.engine.wet_tool_inventory(SPONGE), inventory)

            targets = (base / "study-capture", base / "journal-capture")
            options = ("--after", marks["before"], "--every-ms", 35)
            cli("relief-replay", "capture", study, targets[0], *options)
            cli("relief-replay", "capture", journal, targets[1], "--journal", *options)
            for name in ("manifest.json", "fields.bin"):
                self.assertEqual((targets[0] / name).read_bytes(), (targets[1] / name).read_bytes())
            frames = json.loads((targets[0] / "manifest.json").read_text())["frames"]
            drag = [frame for frame in frames if frame["revision"] == marks["drag"]-1]
            for field in ("albedo_sha256", "surface_sha256"):
                self.assertGreater(len({frame[field] for frame in drag}), 3)
            self.assertTrue(any(frame["revision"] == marks["light"]-1 for frame in frames))


if __name__ == "__main__":
    unittest.main()
