"""Native and journal checks for the porous sponge."""
from contextlib import closing
import gzip
import json
from math import fsum
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from test_relief_replay import cli

ROOT = Path(__file__).resolve().parents[1]

from bristle_paint.engine import Engine, config_of
from bristle_paint.painting import Session, new_session
from fixtures.porous_sponge import SPONGE, dab, gesture, ledger, load, pad_control, panel, wipe


class PorousSponge(unittest.TestCase):
    def test_a_small_loaded_press_survives_crossing_a_pixel_corner(self):
        doc = dict(format="bristle-paint/2", canvas=dict(width=16, height=16),
                   tools={SPONGE: dict(kind="sponge", width=1, depth=1, capacity=100)})
        deposits = []
        for x in (8, 8.25, 8.5, 8.75):
            for y in (8, 8.25, 8.5, 8.75):
                with Engine(doc) as engine:
                    engine.apply(load("#143859", .9, .85))
                    engine.apply(dab(x, y, .85, 30))
                    deposits.append(engine.canvas_amount())
                    self.assertLess(abs(ledger(engine)["tagged"]["error"]), .0001)
        self.assertGreater(min(deposits), .5 * max(deposits))

    def test_pressure_relief_workability_and_carry(self):
        doc, marks = panel()
        states = {}
        labels = {revision: label for label, revision in marks.items()}
        set_crop = (58, 85, 52, 32)
        with Engine(doc) as engine:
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
            with Engine(dict(doc, tools={SPONGE: dict(spec, pattern_seed=seed)})) as engine:
                engine.apply(load("#345633"))
                engine.apply(dab(x, y, .72, angle))
                return engine.surface("free_surface_um", (x-24, y-24, 48, 48))

        field = print_field(1438, 55, 55, 0)
        self.assertEqual(field, print_field(1438, 122, 80, 0))
        self.assertNotEqual(field, print_field(1439, 55, 55, 0))
        turned = print_field(1438, 55, 55, 90)
        expected = [field[(47-x)*48+y] for y in range(48) for x in range(48)]
        self.assertLess(max(abs(a-b) for a,b in zip(expected, turned, strict=True)), .0001)

    def test_matched_pad_print(self):
        doc, marks = pad_control()
        states = {}
        with Engine(doc) as engine:
            for revision, action in enumerate(doc["actions"], 1):
                engine.apply(action)
                states[revision] = ledger(engine)
            matched = states[marks["pad_matched"]]["tools"]
            self.assertGreaterEqual(matched["pad"]["load"], matched[SPONGE]["load"])
            self.assertAlmostEqual(matched["pad"]["load"], matched[SPONGE]["load"], delta=.25)
            self.assertAlmostEqual(matched["pad"]["donor"], matched[SPONGE]["donor"], delta=.25)
            pad = states[marks["pad_print"]]["transfer"]["deposited"]
            sponge = states[marks["sponge_print"]]["transfer"]["deposited"]
            self.assertGreater(pad, 1.)
            self.assertGreater(sponge, 5 * pad)
            self.assertLess(abs(ledger(engine)["tagged"]["error"]), .003)

    def test_revisited_layers_and_paint_supply(self):
        doc, _ = panel()
        with Engine(doc) as engine:
            for i in range(4):
                engine.apply(load("#ac5140" if i % 2 else "#345633", .42, i % 2))
                engine.apply(dict(load("#4a6067", .86), mode="topup"))
                self.assertEqual(engine.wet_tool_inventory(SPONGE)["load"], 155)
                engine.apply(dab(88, 70, .83, i * 10))
                engine.apply(wipe(fraction=.25))
            self.assertAlmostEqual(engine.canvas_amount(), fsum(engine.surface("amount")) / 4, delta=.003)
            for material in ("total", "tagged"):
                self.assertLess(abs(ledger(engine)[material]["error"]), .003)

    def test_drag_refinement(self):
        doc, _ = panel()
        start, finish = [0, 70, 53, .62, -18], [240, 119, 53, .62, 14]
        refined = [start, [60, 82.25, 53.0001, .62, -10], [120, 94.5, 52.9999, .62, -2],
                   [180, 106.75, 53.0001, .62, 6], finish]
        def drag(poses):
            with Engine(doc) as engine:
                engine.apply(load("#345633"))
                engine.apply(gesture(*poses))
                trail = engine.surface("amount", (70, 40, 61, 26))
                tail = sum(v for i, v in enumerate(trail) if i % 61 > 43)
                self.assertGreater(tail, .1)
                return engine.canvas_amount(), trail

        volume, trail = drag([start, finish])
        other_volume, other_trail = drag(refined)
        self.assertAlmostEqual(volume, other_volume, delta=.02 * volume)
        rms = (fsum((a-b)**2 for a,b in zip(trail, other_trail, strict=True)) / len(trail))**.5
        self.assertLess(rms, .06)

    def test_loaded_sponge_contact_stays_local(self):
        doc, marks = panel()
        contact = (40, 130, 90, 70)
        far = (220, 130, 132, 70)
        with Engine(doc) as engine:
            for action in doc["actions"][:marks["before"]]:
                engine.apply(action)
            initial_contact = engine.pixels(contact, albedo=True)
            initial_far = engine.pixels(far, albedo=True)
            engine.apply(load("#a78239", .82, .65))
            engine.apply(dab(84, 164, .85))
            state = ledger(engine)
            self.assertGreater(state["transfer"]["deposited"], 0)
            self.assertLess(abs(state["total"]["error"]), .005)
            self.assertLess(abs(state["tagged"]["error"]), .003)
            self.assertNotEqual(engine.pixels(contact, albedo=True), initial_contact)
            self.assertEqual(engine.pixels(far, albedo=True), initial_far)

    def test_pre_sponge_history_replays_with_implicit_defaults(self):
        old = ROOT / "tests" / "fixtures" / "pre-sponge-defaults.sqlite.gz"
        with TemporaryDirectory() as tmp:
            journal = Path(tmp) / "old.sqlite"
            journal.write_bytes(gzip.decompress(old.read_bytes()))
            with closing(Session(journal, read_only=True)) as saved:
                saved.sync()
                self.assertEqual(saved.config["brushes"], {"flat": 48})
                self.assertEqual(saved.revision, 5)
                self.assertEqual(saved.digest, "b0c963afbb53d011283ef2951e50d1aaeadd13c160f5ee9afa7d6db4f8a02e5e")
                with Engine(saved.config) as current:
                    for row in saved.db.execute("SELECT action FROM events ORDER BY rev"):
                        current.apply(json.loads(row["action"]))
                    self.assertEqual(saved.engine.stats(), current.stats())
                    self.assertEqual(saved.engine.pixels(albedo=True), current.pixels(albedo=True))
                    for field in ("amount", "tracer"):
                        self.assertEqual(saved.engine.surface(field), current.surface(field))

    def test_journal_checkpoint_and_native_capture(self):
        doc, marks = panel()
        doc["actions"] = doc["actions"][:marks["carry"]]
        with TemporaryDirectory() as tmp:
            base = Path(tmp)
            study, journal = base / "study.json", base / "panel.sqlite"
            study.write_text(json.dumps(doc))
            new_session(journal, doc)
            with Engine(doc) as direct, closing(Session(journal, checkpoint_budget=256*1024**2)) as session:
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
                assert session.checkpoint_status is not None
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
