"""Check thin-film hue, material fields and saved coat response."""
from contextlib import closing
import gzip
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))
from engine import Engine, config_of, encode, png
import painting as paint

from fixtures.oil import legacy_study
from test_relief_replay import cli


class CoatExtinction(unittest.TestCase):
    def test_new_panels_use_uniform_hiding_and_reopening_preserves_the_saved_coat(self):
        setup = {"canvas": {"width": 80, "height": 48, "paper": "#162b25"}}
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "panel.sqlite"

            def open_panel(*args):
                cli("serve", path, *args, commands='{"op":"quit"}\n')
                with closing(paint.connect(path, read_only=True)) as db:
                    return paint.export_study(db, None)

            fresh = open_panel("--setup", json.dumps(setup))
            self.assertEqual(fresh["coat_extinction"], "uniform-rgb-v1")
            self.assertEqual(open_panel("--setup", json.dumps(setup)), fresh)

            # Replay a study written before the new default, even when its
            # original creation command is repeated.
            old = path.with_suffix(".json")
            del fresh["coat_extinction"]
            old.write_text(encode(fresh))
            path = Path(tmp) / "previous.sqlite"
            self.assertEqual(open_panel("--study", old), fresh)
            self.assertEqual(open_panel("--setup", json.dumps(setup)), fresh)
            explicit = json.dumps(dict(setup, coat_extinction="uniform-rgb-v1"))
            self.assertNotEqual(cli("serve", path, "--setup", explicit, check=False, commands="").returncode, 0)

    def test_uniform_hiding_keeps_the_blue_edge_between_its_endpoints(self):
        study = legacy_study()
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

    def test_compatible_build_reopens_and_continues_coat_extinction_journal(self):
        actions = [dict(op="load", color="#2c509a", amount=.83),
                   dict(op="stroke", points=[[0, 5, 12, .75, 90], [180, 51, 14, .65, 90],
                                             [220, 58, 14, 0, 100]])]
        next_stroke = dict(op="stroke", points=[[0, 6, 26, .67, 85], [150, 54, 26, .55, 85],
                                                [190, 60, 25, 0, 95]])
        study = dict(format="bristle-paint/2", canvas=dict(width=72, height=40),
                     brushes={"flat": 12}, coat_extinction="uniform-rgb-v1", actions=actions)
        # Use the released extinction-capable identity even when the running
        # engine has since changed. Only the writing identity is simulated here.
        author = paint.COAT_EXTINCTION_JOURNAL_ENGINES[0]
        with TemporaryDirectory() as temp, Engine(study) as direct:
            source, branch = (Path(temp) / name for name in ("source.sqlite", "fork.sqlite"))
            with patch.object(paint, "ENGINE_ID", author):
                paint.new_session(source, study)
            before = source.read_bytes()

            for action in actions:
                direct.apply(action)
            self.assertGreater(direct.stats()["last_stroke"]["deposited"], 0)
            # Force a distinct running identity even while the native code is
            # unchanged. Both replay paths run the same kernel on this host.
            with patch.object(paint, "ENGINE_ID", "a" * 64):
                with closing(paint.Session(source)) as reopened:
                    saved = reopened.handle({"op": "capabilities"})["saved_journal"]
                    self.assertEqual(saved["engine"], author)
                    self.assertNotEqual(saved["engine"], paint.ENGINE_ID)
                    self.assertEqual(saved["coat_extinction"], study["coat_extinction"])
                    self.assertEqual(saved["canvas_px"], [72, 40])
                    self.assertEqual(saved["brushes"], {"flat": {"width": 12, "profile": None}})
                    observed = reopened.handle({"op": "observe"})
                    self.assertEqual(observed["revision"], len(actions))
                    revision_id = observed["revision_id"]
                    self.assertEqual(Path(observed["image"]).read_bytes(), png(direct.pixels()))
                    self.assertEqual(observed["brushes"], direct.stats()["brushes"])

                self.assertEqual(paint.fork(source, len(actions), branch)["revision"], len(actions))
                with closing(paint.Session(branch)) as forked:
                    self.assertEqual(forked.history_engine, author)
                    self.assertEqual(forked.context()["revision_id"], revision_id)
                    appended = forked.handle(dict(next_stroke, id="next-pull", if_revision=len(actions),
                                                  if_revision_id=revision_id))
                    self.assertEqual(appended["revision"], len(actions) + 1)
                    self.assertEqual(appended["revision_id"], paint.revision_id(revision_id, encode(next_stroke)))
                    direct.apply(next_stroke)
                    self.assertGreater(direct.stats()["last_stroke"]["deposited"], 0)
                    self.assertEqual(Path(appended["image"]).read_bytes(), png(direct.pixels()))
                    self.assertEqual(appended["brushes"], direct.stats()["brushes"])
            self.assertEqual(source.read_bytes(), before)

    def test_released_journals_cannot_claim_later_settings(self):
        fixtures = ROOT / "tests/fixtures"
        cases = (
            ("recent-journals/103c61a.sqlite.gz", {"coat_extinction": "uniform-rgb-v1"}, "coat_extinction"),
            ("recent-journals/103c61a.sqlite.gz", {"brush_heads": {"flat": "round-v1"}}, "brush_heads"),
            ("pre-sponge-defaults.sqlite.gz", {"brush_profiles": {"flat": "firm-sparse-v1"}}, "tools"),
        )
        with TemporaryDirectory() as temp:
            source, altered = (Path(temp) / name for name in ("original.sqlite", "altered.sqlite"))
            for name, later_settings, setting in cases:
                with self.subTest(fixture=name):
                    archive = gzip.decompress((fixtures / name).read_bytes())
                    source.write_bytes(archive)
                    original = json.loads(cli("context", source).stdout)
                    self.assertGreater(original["revision"], 0)
                    self.assertEqual(source.read_bytes(), archive)

                    altered.write_bytes(archive)
                    with closing(paint.connect(altered)) as db:
                        config, saved_engine = paint.load_meta(db)
                        self.assertEqual(saved_engine, original["history_engine"])
                        self.assertTrue(later_settings.keys().isdisjoint(config))
                        db.execute("UPDATE meta SET config=?", (encode({**config, **later_settings}),))
                    rejected = cli("capabilities", altered, check=False)
                    self.assertEqual(rejected.returncode, 1)
                    self.assertIn(f"{setting} unavailable in its saved kernel", rejected.stderr)

            altered.write_bytes(archive)
            with closing(paint.connect(altered)) as db:
                db.execute("UPDATE meta SET engine=?", ("0" * 64,))
            rejected = cli("capabilities", altered, check=False)
            self.assertEqual(rejected.returncode, 1)
            self.assertIn("session belongs to another kernel build", rejected.stderr)
            self.assertIn("0" * 64, rejected.stderr)
            self.assertIn("the image may change", rejected.stderr)

    def test_unknown_response_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "coat_extinction"):
            config_of(dict(format="bristle-paint/2", canvas=dict(width=48, height=64),
                           coat_extinction="unknown"))


if __name__ == "__main__":
    unittest.main()
