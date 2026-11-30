"""Relight native oil without changing its color or material state."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from test_brush_heads import Engine, coupon, dab
from test_relief_replay import cli


LAMP = {"model": "oil-relief-v1", "azimuth_deg": 275.6875, "elevation_deg": 59.75,
        "ambient": .39, "slope_gain": 2.08, "wet_depth_um": 11.27}


class OilReliefLighting(unittest.TestCase):
    def test_relight_is_crop_consistent_and_leaves_native_fields_unchanged(self):
        document = coupon()
        document["brush_heads"] = {"stamp": "round-v1"}
        document["canvas"]["paper"] = "#ffffff"
        document["canvas"]["light"] = LAMP
        with Engine(document) as engine:
            white = engine.pixels(albedo=True)[2]
            self.assertEqual(white, engine.pixels()[2])
            self.assertEqual(set(white), {255})
            for action in dab("stamp", 40, 42, 90):
                engine.apply(action)
            width, _, unlit = engine.pixels(albedo=True)
            height = engine.surface("free_surface_um")
            first = engine.pixels()[2]
            second = engine.pixels(light=dict(LAMP, azimuth_deg=95.6875))[2]
            self.assertNotEqual(first, second)
            self.assertNotEqual(first, unlit)
            self.assertEqual(engine.pixels(albedo=True)[2], unlit)
            self.assertEqual(engine.surface("free_surface_um"), height)
            self.assertEqual(engine.pixels()[2], first)
            x, y, w, h = (30, 33, 20, 20)
            expected = b"".join(first[3*(row*width+x):3*(row*width+x+w)] for row in range(y, y+h))
            self.assertEqual(engine.pixels((x, y, w, h))[2], expected)

    def test_saved_lamp_survives_cold_journal_export_and_render(self):
        doc = coupon()
        doc["canvas"]["light"] = LAMP
        doc["actions"] = dab("stamp", 42, 42, 90)
        with TemporaryDirectory() as temp:
            root = Path(temp)
            source, restored = root / "source.json", root / "restored.json"
            journal = root / "stroke.sqlite"
            source.write_text(json.dumps(doc))
            cli("serve", journal, "--study", source, "--checkpoint-mib", 0, commands='{"op":"quit"}\n')
            cli("export", journal, restored)
            self.assertEqual(json.loads(restored.read_text())["canvas"]["light"], LAMP)
            for label, path in (("source", source), ("restored", restored)):
                cli("render", path, root / (label + ".png"))
            self.assertEqual((root / "source.png").read_bytes(), (root / "restored.png").read_bytes())


if __name__ == "__main__":
    unittest.main()
