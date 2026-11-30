"""Check the native imprint of each brush head and replay a mixed-head study."""
import json
import math
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

from test_relief_replay import ROOT, cli

sys.path.insert(0, str(ROOT / "engine"))
from engine import Engine, config_of


def coupon(scale=2):
    return {
        "format": "bristle-paint/2", "seed": 17,
        "canvas": {
            "width": 50 * scale, "height": 45 * scale, "pixels_per_unit": scale,
            "ground_map": {"sample_id": "level imprint coupon", "width": 1, "height": 1,
                           "pitch_mm": [10, 9], "mm_per_unit": .2, "datum_um": 0,
                           "full_indent_um": 500, "paint_unit_um": 40, "height_um_f32le": "AAAAAA=="},
        },
        "brushes": {"stamp": 20 * scale}, "footprint": "cell_integral", "pose_sampling": "contact_clock",
    }


def dab(brush, x, y, angle, color="#425d62"):
    return [
        {"op": "load", "brush": brush, "amount": .86, "color": color, "tip_fraction": 1, "coat_fraction": .15},
        {"op": "stroke", "brush": brush, "points": [[t, x, y, p, angle] for t, p in
                                                      ((0, 0), (70, .78), (140, .78), (210, 0))]},
    ]


def imprint(doc, angle):
    scale = doc["canvas"]["pixels_per_unit"]
    with Engine(doc) as engine:
        for action in dab("stamp", 25 * scale, 22 * scale, angle):
            engine.apply(action)
        return engine.pixels(albedo=True)[2], engine.surface("amount")


def spread(weights, scale):
    mass = sum(weights)
    centre = sum(i * w for i, w in enumerate(weights)) / mass
    return math.sqrt(sum(w * (i - centre) ** 2 for i, w in enumerate(weights)) / mass) / scale


def imprint_spread(head, angle, scale):
    doc = coupon(scale)
    if head:
        doc["brush_heads"] = {"stamp": head}
    _, amount = imprint(doc, angle)
    width = doc["canvas"]["width"]
    columns = [sum(amount[x::width]) for x in range(width)]
    rows = [sum(amount[i:i + width]) for i in range(0, len(amount), width)]
    return spread(columns, scale), spread(rows, scale)


class BrushHeads(unittest.TestCase):
    def test_empty_selection_and_another_named_head_preserve_the_flat_stamp(self):
        doc = coupon()
        doc["brushes"]["spare"] = doc["brushes"]["stamp"]
        self.assertEqual(config_of(doc), config_of(dict(doc, brush_heads={})))
        flat = imprint(doc, 0)
        self.assertGreater(sum(flat[1]), 0)
        for heads in ({}, {"spare": "round-v1"}):
            with self.subTest(heads=heads):
                self.assertEqual(imprint(dict(doc, brush_heads=heads), 0), flat)

    def test_front_to_back_spread_on_a_stationary_press(self):
        # A stationary dab measures the head itself without the length of a pull.
        poses = ((None, 0), ("round-v1", 0), ("filbert-v1", 0), ("filbert-v1", 90))
        grids = {}
        for scale in (2, 4):
            grid = {pose: imprint_spread(*pose, scale) for pose in poses}
            grids[scale] = grid
            with self.subTest(scale=scale):
                flat, filbert, round_head = grid[None, 0], grid["filbert-v1", 0], grid["round-v1", 0]
                self.assertLess(flat[1] / flat[0], filbert[1] / filbert[0])
                self.assertLess(max(round_head) / min(round_head), max(filbert) / min(filbert))
                self.assertGreater(filbert[0], filbert[1])
                self.assertGreater(grid["filbert-v1", 90][1], grid["filbert-v1", 90][0])
        for pose in poses:
            with self.subTest(pose=pose):
                # Both mass-weighted axes agree to one coarse cell in material coordinates.
                for coarse, fine in zip(grids[2][pose], grids[4][pose]):
                    self.assertAlmostEqual(coarse, fine, delta=.5)

    def test_round_contact_is_finite_at_very_short_intervals(self):
        doc = {"format": "bristle-paint/2", "canvas": {"width": 80, "height": 60},
               "brushes": {"b": 16}, "brush_heads": {"b": "round-v1"},
               "pose_sampling": "contact_clock", "footprint": "cell_integral"}
        imprints = []
        for elapsed_ms in (1e-32, 1e-36):
            with Engine(doc) as engine:
                engine.apply({"op": "load", "color": "#4a565e", "amount": .9})
                engine.apply({"op": "stroke", "points": [[0, 10, 30, .7, 90], [elapsed_ms, 69, 31, .7, 90]]})
                amount = engine.surface("amount")
                self.assertTrue(all(map(math.isfinite, amount)))
                self.assertGreater(sum(amount), 0)
                imprints.append(amount)
        # Both intervals are effectively instantaneous, even when speed overflows a float.
        self.assertEqual(*imprints)

    def test_moving_heads_follow_the_path_through_a_turn(self):
        def pull(head, angles):
            doc = coupon()
            if head:
                doc["brush_heads"] = {"stamp": head}
            poses = [(0, 22, 30), (130, 53, 30), (265, 54, 58), (300, 54, 65)]
            pressure = [.52, .52, .52, 0]
            with Engine(doc) as engine:
                engine.apply(dab("stamp", 22, 30, angles[0])[0])
                engine.apply({"op": "stroke", "brush": "stamp", "points": [
                    [*pose, force, angle] for pose, force, angle in zip(poses, pressure, angles)
                ]})
                return engine.pixels(albedo=True)[2], engine.surface("free_surface_um")

        fixed = (90, 90, 90, 90)
        rolling = (0, 132, -40, 180)
        self.assertNotEqual(pull(None, fixed), pull(None, rolling))
        for head in ("filbert-v1", "round-v1"):
            with self.subTest(head=head):
                self.assertEqual(pull(head, fixed), pull(head, rolling))

    def test_import_export_and_cold_replay_of_named_heads(self):
        doc = coupon()
        doc["brushes"] = {"point": 30, "oval": 34}
        doc["brush_heads"] = {"point": "round-v1", "oval": "filbert-v1"}
        doc["actions"] = [*dab("point", 29, 34, 25), *dab("oval", 70, 58, 70, color="#ac643f")]
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            source, journal, exported = folder / "input.json", folder / "painting.sqlite", folder / "export.json"
            source.write_text(json.dumps(doc))
            cli("serve", journal, "--study", source, "--checkpoint-mib", 0, commands='{"op":"quit"}\n')
            cli("export", journal, exported)
            saved = json.loads(exported.read_text())
            self.assertEqual(saved["brush_heads"], doc["brush_heads"])
            self.assertEqual(saved["actions"], doc["actions"])
            # Each process replays from a blank canvas. The packed final frame
            # contains every unlit RGB pixel and the complete native height field.
            for name, path, flags in (("source", source, ()), ("cold", journal, ("--journal",)),
                                      ("exported", exported, ())):
                cli("relief-replay", "capture", path, folder / name, "--after", len(doc["actions"]), *flags)
            expected = (folder / "source" / "fields.bin").read_bytes()
            for name in ("cold", "exported"):
                self.assertEqual((folder / name / "fields.bin").read_bytes(), expected)


if __name__ == "__main__":
    unittest.main()
