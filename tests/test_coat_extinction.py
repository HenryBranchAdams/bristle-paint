"""Check the thin-film hue, material fields and cured single-pigment coating."""
import json
from pathlib import Path
import sqlite3
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))
from engine import ENGINE_ID, Engine, config_of
from paint import load_meta, setup


class CoatExtinction(unittest.TestCase):
    def test_uniform_hiding_keeps_the_blue_edge_between_its_endpoints(self):
        study = json.loads((ROOT / "studies/artist-flat.json").read_text())
        actions = study["actions"][:2]
        rgb = bytes.fromhex(actions[0]["color"][1:])
        crop = (54, 75, 110, 30)

        def sample(config):
            with Engine(config) as brush:
                bare = brush.pixels(crop, albedo=True)[2]
                for action in actions:
                    brush.apply(action)
                material = tuple(brush.surface(name, crop).tobytes()
                                 for name in ("amount", "mobile", "free_surface_um"))
                wet = brush.pixels(crop, albedo=True)[2]
                # Force a firm coat, then re-enter it with the same pigment.
                brush.apply(dict(op="wait", seconds=study["open_seconds"] * 16))
                for action in actions:
                    brush.apply(action)
                overpainted = brush.pixels(crop, albedo=True)[2]
                return bare, material, wet, overpainted

        old_bare, old_material, old_wet, _ = sample(study)
        bare, material, wet, overpainted = sample(dict(study, coat_extinction="uniform-rgb-v1"))
        self.assertEqual((old_bare, old_material), (bare, material))

        def max_excess(pixels):
            # A shared backing fraction bounds G-R by the two endpoint differences.
            return max((pixels[i+1] - pixels[i]) - max(rgb[1] - rgb[0], bare[i+1] - bare[i])
                       for i in range(0, len(pixels), 3))

        self.assertGreater(max_excess(old_wet), 10)
        self.assertLessEqual(max_excess(wet), 1)
        self.assertLessEqual(max_excess(overpainted), 1)

    def test_saved_kernel_must_support_coat_extinction(self):
        previous_engine = "569ec3b5203ae2dd263751262db931f622b614a3489910b20fa2a4619242115e"
        study = dict(format="bristle-paint/2", canvas=dict(width=48, height=64))
        uniform = dict(study, coat_extinction="uniform-rgb-v1")
        with sqlite3.connect(":memory:") as db:
            db.row_factory = sqlite3.Row
            setup(db, uniform)
            self.assertEqual(load_meta(db), (config_of(uniform), ENGINE_ID))

            db.execute("UPDATE meta SET engine=?", (previous_engine,))
            with self.assertRaisesRegex(ValueError, "coat_extinction.*saved kernel"):
                load_meta(db)

            db.execute("UPDATE meta SET config=?", (json.dumps(config_of(study)),))
            self.assertEqual(load_meta(db), (config_of(study), previous_engine))

    def test_unknown_response_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "coat_extinction"):
            config_of(dict(format="bristle-paint/2", canvas=dict(width=48, height=64),
                           coat_extinction="unknown"))


if __name__ == "__main__":
    unittest.main()
