import json
from pathlib import Path
from tempfile import TemporaryDirectory
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))
from pose_clock import retime_stroke, shape_lift

from test_relief_replay import cli


class LiftSpeed(unittest.TestCase):
    def setUp(self):
        self.points = [
            [0, 12, 14, 0, 15, -.2], [10, 14, 16, .6, 15, 0], [30, 15, 16, 0, 18, 0],
            [60, 17, 16, 0, 22, 0], [80, 30, 18, .7, 22, .1], [90, 35, 18, .3, 35, .2],
            [100, 41, 19, .65, 165, .3], [120, 41, 19, .40, -174, .2],
            [140, 41, 19, 0, -140, .1], [170, 48, 16, 0, -135, 0],
        ]
        self.stroke = dict(op="stroke", brush="flat", pressure_displacement=False, points=self.points)
        self.config = {"brushes": {"flat": 12}, "canvas": {"width": 64, "height": 48}}

    def test_final_release_uses_shared_clock_and_keeps_hover_duration(self):
        pressure, window = shape_lift(self.stroke, self.config, 90, .5, .25)
        for speed in (.5, 2.):
            with self.subTest(speed=speed):
                stroke, clock = shape_lift(self.stroke, self.config, 90, .5, .25, speed=speed)
                reference, timing = retime_stroke(pressure, self.config, 100, 140, speed)
                self.assertEqual(stroke, reference)
                self.assertEqual(stroke["points"][:7], self.points[:7])
                self.assertEqual(clock["start_ms"], 100)
                self.assertEqual(clock["original_lift_off_ms"], window["lift_off_ms"])
                self.assertEqual(clock["lift_off_ms"], timing["new_end_ms"])
                self.assertEqual(clock["duration_ms"]-clock["lift_off_ms"], 30)
                held_pose = next(row for row in pressure["points"] if row[0] == window["release_start_ms"])
                self.assertIn([clock["release_start_ms"], *held_pose[1:]], stroke["points"])

    def test_identity_and_clock_guards(self):
        baseline = shape_lift(self.stroke, self.config, 35)
        self.assertIs(baseline[0], self.stroke)
        self.assertEqual(shape_lift(self.stroke, self.config, 35, speed=1.), baseline)
        for rate in (False, 0, -1, float("inf"), float("nan"), 1e-12, 1e30):
            with self.subTest(rate=rate), self.assertRaises(ValueError):
                shape_lift(self.stroke, self.config, 35, speed=rate)

    def test_cli_and_session_preview_agree_and_do_not_edit_the_journal(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            study, edited, journal = root/"original.json", root/"edited.json", root/"painting.sqlite"
            document = {"format":"bristle-paint/2","seed":12,"open_seconds":60,
                        **self.config,"canvas":dict(self.config["canvas"],paper="#9a9082"),
                        "actions":[{"op":"load","brush":"flat","color":"#93644a","amount":.7},self.stroke]}
            study.write_text(json.dumps(document))
            file_receipt = json.loads(cli("shape-lift", study, edited, "--last-ms", "35", "--speed", ".5",
                                          "--exponent", ".5", "--hold-fraction", ".2").stdout)
            requests = [
                dict(op="shape-lift",stroke=self.stroke,last_ms=35,speed=.5,exponent=.5,hold_fraction=.2),
                dict(op="context"), dict(op="quit")]
            result = cli("serve", journal, "--study", study, "--context",
                         commands="".join(json.dumps(request) + "\n" for request in requests))
            start, reply, context, closed = map(json.loads, result.stdout.splitlines())
            self.assertTrue(all(row["ok"] for row in (start, reply, context, closed)))
            self.assertEqual(json.loads(edited.read_bytes())["actions"][-1], reply["stroke"])
            self.assertEqual(file_receipt["lift_off_ms"], reply["lift_off_ms"])
            self.assertEqual(file_receipt["release_start_ms"], reply["release_start_ms"])
            self.assertEqual(start["revision"], context["revision"])
            self.assertEqual(start["revision_id"], context["revision_id"])


if __name__ == "__main__":
    unittest.main()
