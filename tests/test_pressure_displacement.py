"""Check a per-gesture pressure-displacement override against public replay."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from test_relief_replay import cli


class PressureDisplacement(unittest.TestCase):
    def test_preview_commit_and_the_next_stroke_use_their_own_setting(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            journal = root / "painting.sqlite"
            path = {"op": "stroke", "points": [[0, 82, 85, .72, 90], [190, 176, 89, .72, 90]]}
            crossing = {"op": "stroke", "points": [[0, 109, 58, .68, 0], [210, 128, 115, .67, 0]]}
            crop = [73, 50, 125, 76]
            load = {"op": "load", "color": "#ad6343", "amount": .88}
            off = dict(crossing, pressure_displacement=False)
            actions = [
                dict(load, id="blue", color="#274a87", tracer=1),
                dict(path, id="base", preview=False),
                dict(load, id="warm"),
                dict(op="preview-stroke", actions=[crossing], crop=crop, if_revision=3),
                dict(op="preview-stroke", actions=[dict(crossing, pressure_displacement=1)], crop=crop, if_revision=3),
                dict(op="preview-stroke", actions=[off], crop=crop, if_revision=3),
                dict(off, id="fine-contact", preview=crop),
                dict(crossing, id="regular", preview=False),
            ]
            responses = cli("serve", journal, "--oil-fast", "--context",
                            commands="".join(json.dumps(a) + "\n" for a in actions))
            _, _, _, _, regular, invalid, trial, committed, following = map(json.loads, responses.stdout.splitlines())
            self.assertFalse(invalid["ok"])
            self.assertIn("pressure_displacement", invalid["error"])
            self.assertGreater(regular["trial_stats"]["last_stroke"]["displaced_volume"], 0)
            self.assertEqual(trial["trial_stats"]["last_stroke"]["displaced_volume"], 0)
            self.assertGreater(trial["trial_stats"]["last_stroke"]["picked_up"], 0)
            self.assertGreater(following["last_stroke"]["displaced_volume"], 0)
            self.assertEqual(Path(trial["image"]).read_bytes(), Path(committed["image"]).read_bytes())
            self.assertNotEqual(Path(trial["image"]).read_bytes(), Path(regular["image"]).read_bytes())

            export, cold = root / "paint.json", root / "cold.png"
            cli("export", journal, export, "--at", 4)
            saved = json.loads(export.read_bytes())
            self.assertEqual(saved["actions"][-1], off)
            edits = {"set-pressure": ("--at", 4, "--peak", .55), "resample": ("--hz", 80),
                     "regrid": ("--pixels-per-unit", 8)}
            for source, args in edits.items():
                cli(source, export, root / f"{source}.json", *args)
                edited = json.loads((root / f"{source}.json").read_bytes())
                self.assertIs(edited["actions"][-1]["pressure_displacement"], False)
            cli("render", export, cold)
            fork = root / "at-four.sqlite"
            cli("fork", journal, 4, fork)
            viewed = json.loads(cli("serve", fork).stdout.splitlines()[0])
            self.assertEqual(Path(viewed["image"]).read_bytes(), cold.read_bytes())

            options = ("--after", 3, "--crop", *crop, "--every-ms", 65)
            study_capture, journal_capture = root / "study-fields", root / "journal-fields"
            cli("relief-replay", "capture", export, study_capture, *options)
            cli("relief-replay", "capture", fork, journal_capture, "--journal", *options)
            for name in ("manifest.json", "fields.bin"):
                self.assertEqual((study_capture / name).read_bytes(), (journal_capture / name).read_bytes())

            changed = cli("revise-stroke", journal, root / "restore-pressure", "--at", 4, "--edit",
                          json.dumps({"op": "stroke", "pressure_displacement": True}), "--crop", *crop)
            replacement = Path(json.loads(changed.stdout)["revised_journal"])
            context = json.loads(cli("context", replacement, "--action", 4).stdout)
            self.assertEqual(context["selected_action"]["action"], dict(crossing, pressure_displacement=True))


if __name__ == "__main__":
    unittest.main()
