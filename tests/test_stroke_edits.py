"""Compare the study, live proposal and saved revision routes for stroke edits."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from fixtures.wire_sample import study as wire_study
from test_painter_setup import exchange
from test_relief_replay import cli


class StrokeEdits(unittest.TestCase):
    def test_brush_edit_poses_and_readings_agree_in_all_three_routes(self):
        stroke = dict(op="stroke", brush="flat", pressure_displacement=False, points=[
            [0, 12, 14, 0, 15, -.2], [35, 23, 16, .7, 50, 0],
            [80, 33, 19, .6, 165, .3], [120, 41, 19, .40, -174, .2],
            [140, 45, 19, 0, -140, .1], [170, 48, 16, 0, -135, 0],
        ])
        actions = [
            dict(op="load", brush="flat", color="#93644a", amount=.7, tracer=1), stroke,
            dict(op="wait", seconds=.18),
            dict(op="stroke", points=[[0, 14, 28, .3, 90], [120, 47, 28, 0, 90]]),
            dict(op="stroke", points=[[0, 14, 37, .3, 90], [120, 47, 37, 0, 90]]),
            dict(op="wait", seconds=.15),
        ]
        document = dict(format="bristle-paint/2", seed=12, open_seconds=60,
                        canvas=dict(width=64, height=48, paper="#9a9082"), brushes=dict(flat=12),
                        actions=actions)
        cases = [
            (dict(op="taper", widths=1.5), ("--widths", 1.5), dict(from_pressure=1., requested_widths=1.5)),
            (dict(op="orient", rotation_fraction=.5), ("--rotation-fraction", .5), dict(rotation_fraction=.5)),
            (dict(op="turn-lift", widths=1, degrees=45), ("--widths", 1, "--degrees", 45), dict(degrees=45)),
            (dict(op="shape-lift", last_ms=35), ("--last-ms", 35), dict(exponent=1., lift_off_ms=140)),
            (dict(op="shape-lift", last_ms=35, exponent=.5, hold_fraction=.2, speed=.5),
             ("--last-ms", 35, "--exponent", .5, "--hold-fraction", .2, "--speed", .5),
             dict(exponent=.5, hold_fraction=.2, speed=.5, original_lift_off_ms=140, lift_off_ms=175)),
            (dict(op="retime", start_ms=35, end_ms=80, speed=.5), ("--start-ms", 35, "--end-ms", 80, "--speed", .5),
             dict(speed=.5, new_end_ms=125)),
            (dict(op="move-stroke", by_widths=[.5, -.25]), ("--by-widths", .5, -.25), dict(offset_px=[6, -3])),
            (dict(op="set-pressure", peak=.35), ("--peak", .35), dict(previous_peak=.7, peak=.35)),
        ]
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            study, source = folder / "study.json", folder / "source.sqlite"
            study.write_text(json.dumps(document))
            head, = exchange(source, options=("--study", study, "--checkpoint-mib", 0))
            original = source.read_bytes()
            ready, *replies, current = exchange(source, *(dict(edit, stroke=stroke) for edit, _, _ in cases),
                                                dict(op="context"), options=("--checkpoint-mib", 0))
            self.assertEqual(head, ready)
            self.assertEqual(head["revision"], current["revision"])
            self.assertEqual(head["revision_id"], current["revision_id"])
            self.assertEqual(source.read_bytes(), original)

            for i, ((edit, arguments, readings), live) in enumerate(zip(cases, replies, strict=True)):
                operation = edit["op"]
                with self.subTest(edit=edit):
                    output = folder / f"edit-{i}.json"
                    file_receipt = json.loads(cli(operation, study, output, "--at", 2, *arguments).stdout)
                    self.assertEqual(file_receipt.pop("study"), str(output.resolve()))
                    self.assertEqual(file_receipt.pop("revision"), 2)
                    self.assertTrue(live.pop("ok"), live)
                    updated = live.pop("stroke")
                    self.assertEqual(live, file_receipt)
                    for field, expected in readings.items():
                        self.assertEqual(live[field], expected)
                    if operation == "shape-lift" and "speed" not in edit:
                        self.assertEqual(updated, stroke)
                        self.assertNotIn("hold_fraction", live)
                        self.assertNotIn("speed", live)
                    else:
                        self.assertNotEqual(updated["points"], stroke["points"])
                    self.assertIs(updated["pressure_displacement"], False)
                    expected_actions = [actions[0], updated, *actions[2:]]
                    self.assertEqual(json.loads(output.read_bytes())["actions"], expected_actions)

                    destination = folder / f"revision-{i}"
                    comparison = json.loads(cli("revise-stroke", source, destination, "--at", 2,
                                                "--edit", json.dumps(edit), "--if-revision-id", head["revision_id"],
                                                "--crop", 0, 0, 64, 48, "--full").stdout)
                    self.assertEqual(comparison["format"], "bristle-paint/revision-comparison/1")
                    self.assertEqual(comparison["edit"], dict(live, op=operation))
                    self.assertEqual(comparison["source_revision_id"], head["revision_id"])
                    self.assertEqual(comparison["end_revision"], len(actions))
                    self.assertEqual([item["revision"] for item in comparison["strokes"]], [2, 4, 5])
                    self.assertEqual(json.loads(Path(comparison["report"]).read_bytes()), comparison)
                    branch = comparison["revised_journal"]
                    exported = folder / f"export-{i}.json"
                    cli("export", branch, exported)
                    self.assertEqual(json.loads(exported.read_bytes())["actions"], expected_actions)
                    rendered = folder / f"render-{i}.png"
                    cli("render", output, rendered)
                    self.assertEqual(Path(comparison["full_images"]["revised"]).read_bytes(), rendered.read_bytes())
                    self.assertEqual(source.read_bytes(), original)

            implicit = folder / "last-stroke.json"
            receipt = json.loads(cli("move-stroke", study, implicit, "--by-widths", .5, -.25).stdout)
            self.assertEqual(receipt["revision"], 5)
            updated_actions = json.loads(implicit.read_bytes())["actions"]
            self.assertEqual(updated_actions[:4], actions[:4])
            self.assertEqual(updated_actions[-1], actions[-1])

    def test_whole_study_resample_and_wet_tool_revision_keep_their_scope(self):
        document = wire_study()
        actions = document["actions"]
        knife = actions[2]
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            study = folder / "study.json"
            study.write_text(json.dumps(document))
            prepared, source = folder / "prepared.json", folder / "source.sqlite"
            receipt = json.loads(cli("resample", study, prepared).stdout)
            self.assertEqual(receipt["hz"], 120)
            self.assertEqual([item["revision"] for item in receipt["strokes"]], [2, 3, 4])
            resampled = json.loads(prepared.read_bytes())["actions"]
            self.assertEqual(resampled[0], actions[0])
            self.assertEqual(resampled[2]["tool"], knife["tool"])
            head, live = exchange(source, dict(op="resample", stroke=knife), options=("--study", study))
            self.assertTrue(live["ok"], live)
            self.assertEqual(live["hz"], receipt["hz"])
            self.assertEqual(live["geometry"], {key: value for key, value in receipt["strokes"][1].items()
                                                if key != "revision"})
            self.assertEqual(live["stroke"], resampled[2])
            original = source.read_bytes()

            def revise(destination, edit, *, check=True):
                return cli("revise-stroke", source, destination, "--at", 3, "--edit", json.dumps(edit),
                           "--if-revision-id", head["revision_id"], "--crop", 0, 0, 160, 150, check=check)

            refused = folder / "refused"
            rejected = revise(refused, dict(op="taper", widths=1), check=False)
            self.assertEqual(rejected.returncode, 1)
            self.assertIn("revise a wet-tool stroke with explicit points or resample", rejected.stderr)
            self.assertFalse(refused.exists())

            revised = json.loads(revise(folder / "revised", dict(op="resample")).stdout)
            self.assertEqual(revised["tool"], knife["tool"])
            self.assertEqual(revised["edit"], dict(op="resample", hz=live["hz"], geometry=live["geometry"]))
            exported = folder / "revision.json"
            cli("export", revised["revised_journal"], exported)
            self.assertEqual(json.loads(exported.read_bytes())["actions"], [*actions[:2], resampled[2], *actions[3:]])
            self.assertEqual(source.read_bytes(), original)
