"""Check that the published oil studies travel without the studio's scratch disk."""

import csv
import gzip
import json
from pathlib import Path
import unittest

from experiments.voice.viewer.field import Field

ROOT = Path(__file__).resolve().parents[1] / "experiments" / "voice"
FILM = ROOT / "film"
VIEW = ROOT / "viewer"


def document(path):
    raw = path.read_bytes()
    return json.loads(gzip.decompress(raw) if path.suffix == ".gz" else raw)


class Paintings(unittest.TestCase):
    def test_scene_journals(self):
        # Scene files may live next to their journals, or in the studio.
        # A relative path must still resolve inside the publication.
        count = 0
        for path in ROOT.rglob("*.json"):
            if "__pycache__" in path.parts:
                continue
            scene = document(path)
            if not (isinstance(scene, dict) and "title" in scene and "journal" in scene):
                continue
            with self.subTest(path=path.relative_to(ROOT)):
                link = Path(scene["journal"])
                self.assertFalse(link.is_absolute())
                target = (path.parent / link).resolve(strict=True)
                self.assertTrue(target.is_relative_to(ROOT))
                journal = document(target)
                self.assertTrue(journal["actions"])
                setup = journal["setup"]
                for action in ("skim", "lay"):
                    for x, y in scene.get(action, []):
                        self.assertTrue(0 <= x <= setup["width"] and 0 <= y <= setup["height"])
                count += 1
        self.assertGreaterEqual(count, 3)

    def test_room_is_taken_from_the_editable_portrait(self):
        scene = document(VIEW / "scene.json")
        portrait = VIEW / scene["journal"]
        # Verify all stored checksums, including the final short band.
        field = Field(VIEW / "portrait.field", scene, portrait)
        j = document(portrait)
        self.assertEqual(j, document(FILM / "original.json.gz"))
        s = j["setup"]
        self.assertEqual(s["pitch_um"] / s["scale"], 13)
        n = s["width"] * s["height"] * s["scale"]**2
        self.assertEqual(sum(len(field.read(b)) for b in field.hashes), n * 9)

    def test_no_reload_and_no_change_of_setup(self):
        scene = document(VIEW / "scene.json")
        before = document(FILM / "original.json.gz")
        for op, name in (("skim", "charged"), ("lay", "transferred")):
            after = document(FILM / (name + ".json.gz"))
            move = after["actions"][-1]
            self.assertEqual(before, dict(after, actions=after["actions"][:-1]))
            self.assertEqual(move["op"], op)
            self.assertEqual(move["brush"], "steel")
            self.assertEqual([move["start"], move["end"]], scene[op])
            before = after
        for choice in ("in", "out"):
            echo = document(VIEW / "echo" / (choice + ".json.gz"))
            self.assertEqual(before, dict(echo, actions=echo["actions"][:-1]))
            self.assertEqual(echo["actions"][-1]["op"], "lay")
            self.assertEqual(echo["actions"][-1]["brush"], "steel")

    def test_stock_and_clock(self):
        with (FILM / "mass.csv").open() as f:
            original, lifted, laid = csv.DictReader(f)
        for event in (lifted, laid):
            self.assertEqual(event["supplied_nL"], original["supplied_nL"])
            self.assertAlmostEqual(
                float(event["wet_nL"]) + float(event["knife_nL"]), float(original["wet_nL"]), delta=1e-5
            )
            self.assertAlmostEqual(
                float(event["tracer_on_panel_nL"]) + float(event["tracer_on_knife_nL"]),
                float(original["tracer_on_panel_nL"]), delta=1e-6,
            )
        self.assertEqual(float(lifted["tracer_on_panel_nL"]), 0)
        self.assertGreater(float(laid["tracer_on_panel_nL"]), 0)
        self.assertGreater(float(laid["tracer_on_knife_nL"]), 0)
        fps = document(FILM / "scene.json")["capture"]["fps"]
        with (FILM / "frames.csv").open() as f:
            frames = list(csv.DictReader(f))
        for i, frame in enumerate(frames):
            self.assertEqual(int(frame["frame"]), i)
            self.assertAlmostEqual(float(frame["seconds"]), i / fps)
        for k in ("x", "y", "width", "height", "tilt", "azimuth", "elevation"):
            self.assertEqual(frames[0][k], frames[-1][k])
        self.assertEqual(frames[-1]["revision"], laid["revision"])
        self.assertTrue((FILM / "take.mp4").is_file())
