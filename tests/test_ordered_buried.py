"""Round-trip a real ordered wet stack through the journal and live preview."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from test_relief_replay import cli


class OrderedBuried(unittest.TestCase):
    def test_checkpoint_preview_and_replay_after_overpainting(self):
        with TemporaryDirectory() as folder:
            folder = Path(folder)
            source, journal = folder / "blank.json", folder / "stack.sqlite"
            blank = {
                "format": "bristle-paint/2", "seed": 17, "open_seconds": 60,
                "canvas": {"width": 120, "height": 86, "paper": "#aa9788"},
                "brushes": {"flat": 26},
                "wet_rework": {"full_contact_depth": .85, "buried_optics": "ordered",
                               "pickup_layers": "workable", "drying_clock": "deposition"},
                "actions": [],
            }
            source.write_text(json.dumps(blank))

            def serve(actions, *settings):
                body = "".join(json.dumps(action) + "\n" for action in actions)
                replies = [json.loads(line) for line in cli(
                    "serve", journal, *settings, commands=body).stdout.splitlines()]
                self.assertTrue(all(row["ok"] for row in replies), replies)
                return replies

            stroke = dict(op="stroke", points=[[0, 25, 42, .62, 90], [220, 96, 42, .61, 90]])
            initial = []
            for i, color in enumerate(("#152438", "#dadfe1", "#5d393e", "#7e876e")):
                initial.extend((dict(op="load", id=f"load{i}", color=color, amount=.85,
                                     tracer=int(i == 0), mode="replace"),
                                dict(stroke, id=f"coat{i}", preview=False)))
            before, saved = serve([*initial, dict(op="observe"), dict(op="checkpoint")],
                                  "--study", source, "--checkpoint-mib", "16")[-2:]
            self.assertEqual(saved["revision"], 8)
            load = dict(op="load", color="#dfb072", amount=.42)
            stroke = dict(op="stroke", points=[[0, 57, 26, 0, 0], [110, 58, 52, .46, 0], [210, 58, 71, 0, 0]])
            restored, trial, _, committed = serve([
                dict(op="observe"), dict(op="preview-stroke", actions=[load, stroke], if_revision_id=before["revision_id"]),
                dict(load, id="late-load"), dict(stroke, id="crossing"),
            ], "--checkpoint-mib", "16")[-4:]
            self.assertEqual(restored["revision_id"], before["revision_id"])
            self.assertEqual(trial["checkpoint_status"], {"status": "restored", "revision": 8})
            self.assertEqual(Path(restored["image"]).read_bytes(), Path(trial["before_image"]).read_bytes())
            self.assertEqual(Path(committed["image"]).read_bytes(), Path(trial["image"]).read_bytes())
            self.assertGreater(trial["trial_stats"]["last_stroke"]["picked_up"], 0)
            portable, image = folder / "replay.json", folder / "replay.png"
            cli("export", journal, portable)
            self.assertEqual(json.loads(portable.read_text())["wet_rework"]["buried_optics"], "ordered")
            cli("render", portable, image)
            self.assertEqual(image.read_bytes(), Path(committed["image"]).read_bytes())


if __name__ == "__main__":
    unittest.main()
