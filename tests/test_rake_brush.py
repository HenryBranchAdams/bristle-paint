"""Native root packing, paint transfer and replay for a named six-tuft rake."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import unittest

from test_brush_heads import Engine, coupon
from test_relief_replay import cli


class RakeHead(unittest.TestCase):
    def test_six_ferrule_groups_survive_density_profile_and_canvas_scale(self):
        for scale, profile in ((2, None), (4, "compliant-dense-v1"), (2, "firm-sparse-v1")):
            with self.subTest(scale=scale, profile=profile):
                doc = coupon(scale)
                doc["brush_heads"] = {"stamp": "rake-v1"}
                if profile:
                    doc["brush_profiles"] = {"stamp": profile}
                with Engine(doc) as engine:
                    positions = [x for x, _ in engine.tip_profile("stamp")]
                self.assertEqual(positions, sorted(positions))
                self.assertGreaterEqual(min(positions), 0)
                self.assertLessEqual(max(positions), 1)
                gaps = [b - a for a, b in zip(positions, positions[1:])]
                self.assertEqual(sum(gap > .07 for gap in gaps), 5)

    def test_following_pull_and_checkpoint_replay_preserve_charge_and_relief(self):
        doc = coupon()
        doc["brush_heads"] = {"stamp": "rake-v1"}
        def pull(angle):
            return {"op": "stroke", "brush": "stamp", "points": [
                [0, 15, 35, .52, angle], [210, 70, 35, .52, angle], [260, 83, 42, 0, angle]]}
        load = {"op": "load", "brush": "stamp", "color": "#425d62", "amount": .86}
        controlled = []
        for angle in (0, 90):
            with Engine(doc) as engine:
                for action in (load, pull(angle)):
                    engine.apply(action)
                stats = engine.stats()
                self.assertGreater(stats["on_paper"], 0)
                self.assertGreater(stats["brushes"]["stamp"]["load"], 0)
                self.assertLess(abs(stats["balance_error"]), .001)
                controlled.append((engine.pixels(albedo=True), engine.surface("free_surface_um")))
        self.assertEqual(*controlled)

        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            source, journal, exported = folder/"rake.json", folder/"rake.sqlite", folder/"export.json"
            doc["actions"] = [load, pull(90)]
            source.write_text(json.dumps(doc))
            created = cli("serve", journal, "--study", source, "--checkpoint-mib", 4,
                          commands='{"op":"checkpoint"}\n{"op":"quit"}\n')
            self.assertTrue(json.loads(created.stdout.splitlines()[-2])["ok"])
            reopened = cli("serve", journal, "--checkpoint-mib", 4,
                           commands='{"op":"inventory","brush":"stamp"}\n{"op":"quit"}\n')
            self.assertEqual(json.loads(reopened.stdout.splitlines()[-2])["checkpoint_status"]["status"], "restored")
            cli("export", journal, exported)
            self.assertEqual(json.loads(exported.read_bytes())["brush_heads"], doc["brush_heads"])
            for label, path, flags in (("input", source, ()), ("cold", journal, ("--journal",)), ("export", exported, ())):
                cli("relief-replay", "capture", path, folder/label, "--after", 2, *flags)
            expected = (folder/"input"/"fields.bin").read_bytes()
            for label in ("cold", "export"):
                self.assertEqual((folder/label/"fields.bin").read_bytes(), expected)


if __name__ == "__main__":
    unittest.main()
