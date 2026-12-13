"""A remote ridge can change a cropped replay's light without changing its local material."""
import json
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from test_brush_heads import Engine, coupon, dab
from test_oil_relief_lighting import LAMP, SHADOW
from test_relief_replay import cli
from bristle_paint.engine import png
from bristle_paint.texture_replay import write_replay


def remote_stroke(light):
    document = coupon()
    document["canvas"].update(paper="#ffffff", light=light)
    load, stroke = dab("stamp", 42, 42, 90)
    stroke["points"] = [[0, 42, 42, .95, 90], [250, 47, 42, .95, 90]]
    document["actions"] = [load, stroke]
    return document


class CastShadowReplay(unittest.TestCase):
    def test_remote_shadow_is_visible_on_the_first_stroke_sample(self):
        crop = (45, 64, 1, 1)
        shadow = dict(SHADOW, elevation_low_deg=0, elevation_high_deg=3)
        document = remote_stroke(dict(LAMP, cast_shadow=shadow))
        load, stroke = document["actions"]

        with Engine(document) as brush:
            brush.apply(load)
            before = brush.pixels(crop)[2]
            at_touchdown = []

            def observe(ms):
                if ms == 0:
                    at_touchdown.append(brush.pixels(crop)[2])

            brush.apply(stroke, observer=observe, interval_ms=100)
        self.assertEqual(len(at_touchdown), 1)
        self.assertNotEqual(before, at_touchdown[0])

        with TemporaryDirectory() as temp:
            root = Path(temp)
            source, journal, bundle = root / "study.json", root / "paint.sqlite", root / "texture.zip"
            source.write_text(json.dumps(document))
            cli("serve", journal, "--study", source, "--checkpoint-mib", 0, commands='{"op":"quit"}\n')
            cli("texture-replay", journal, bundle, "--journal", "--crop", *crop, "--every-ms", 100)
            with ZipFile(bundle) as archive:
                frames = json.loads(archive.read("manifest.json"))["frames"]
                first, touchdown = frames[:2]
                self.assertEqual((touchdown["phase"], touchdown["time_ms"]), ("stroke-start", 0))
                self.assertEqual(first["albedo_rgb_sha256"], touchdown["albedo_rgb_sha256"])
                self.assertEqual(first["height_f32le_sha256"], touchdown["height_f32le_sha256"])
                self.assertEqual(first["directional_rgb_sha256"], sha256(before).hexdigest())
                self.assertEqual(touchdown["directional_rgb_sha256"], sha256(at_touchdown[0]).hexdigest())
                self.assertEqual(archive.read(touchdown["folder"] + "/directional.png"),
                                 png((1, 1, at_touchdown[0])))

    def test_inactive_shadows_elide_unchanged_touchdown_before_relighting(self):
        for lamp in (LAMP, dict(LAMP, cast_shadow=dict(SHADOW, direct_fraction=0)),
                     dict(LAMP, cast_shadow=dict(SHADOW, elevation_low_deg=90, elevation_high_deg=90))):
            with self.subTest(lamp=lamp), TemporaryDirectory() as temp:
                bundle = Path(temp) / "texture.zip"
                with patch.object(Engine, "illuminate", autospec=True, side_effect=Engine.illuminate) as light:
                    write_replay(remote_stroke(lamp), bundle, (45, 64, 1, 1), 100, None, 0, {})
                with ZipFile(bundle) as archive:
                    frames = json.loads(archive.read("manifest.json"))["frames"]
                self.assertNotIn("stroke-start", [frame["phase"] for frame in frames])
                self.assertEqual(light.call_count, len(frames))


if __name__ == "__main__":
    unittest.main()
