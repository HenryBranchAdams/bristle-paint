"""Pressure sampling must not steer a spatially authored flat brush."""
from bisect import bisect_right
import json
from math import remainder
from pathlib import Path
from contextlib import closing
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

from test_painter_setup import exchange
from test_relief_replay import cli
from test_stroke_preview import rgb_rows

from bristle_paint.brush_path import cubic_centerline, smooth_centerline, timed_path


def pose_at(poses, time):
    i = min(bisect_right([row[0] for row in poses], time) - 1, len(poses) - 2)
    a, b = poses[i:i + 2]
    q = (time - a[0]) / (b[0] - a[0])
    result = [x + (y - x) * q for x, y in zip(a, b)]
    result[4] = a[4] + remainder(b[4] - a[4], 360) * q
    return result


class FollowingPath(unittest.TestCase):
    def test_a_twist_adds_to_a_bend_even_when_their_sum_exceeds_a_half_turn(self):
        def roll(force):
            return timed_path([(20, 35), (130, 35), (20, 35)], duration_ms=440,
                              pressure=force, ferrule_offset_deg=[(0, 0), (.5, 137), (1, 170)])

        original = roll([(0, .8), (1, .8)])
        self.assertEqual(original, roll([(0, .8), (.25, .8), (1, .8)]))
        self.assertAlmostEqual(pose_at(original, 110)[4], 90 + (180 + 137) / 2)

    def test_smooth_path_passes_through_waypoints_and_distributes_the_turn(self):
        anchors = [(12, 38), (32, 14), (53, 12), (82, 35)]
        line = smooth_centerline(anchors)
        indices = [line.index(anchor) for anchor in anchors]
        self.assertEqual(indices, sorted(indices))
        self.assertGreater(len(line), len(anchors))
        pressure = [(0, .2), (.2, .6), (.7, .6), (1, 0)]
        for centerline in (line, anchors):
            poses = timed_path(centerline, duration_ms=300, pressure=pressure)
            angle_step = max(abs(remainder(b[4] - a[4], 360)) for a, b in zip(poses, poses[1:]))
            if centerline is line:
                smooth_turn = angle_step
            else:
                self.assertLess(smooth_turn, angle_step / 2)
        self.assertEqual(smooth_centerline(anchors[:2]), anchors[:2])
        with self.assertRaisesRegex(ValueError, "consecutive smooth waypoints must differ"):
            smooth_centerline([anchors[0]] * 2)

    def test_timing_changes_elapsed_time_without_moving_pressure_knots(self):
        poses = timed_path([(0, 0), (80, 0)], duration_ms=400,
                           pressure=[(0, 0), (.5, .6), (1, 0)],
                           timing=[(0, 0), (.25, .5), (1, 1)])
        self.assertEqual([pose[1] for pose in poses], [0, 20, 40, 80])
        self.assertEqual([pose[3] for pose in poses], [0, .3, .6, 0])
        self.assertEqual(poses[1][0], 200)
        self.assertAlmostEqual(poses[2][0], 400 * (2 / 3))
        self.assertEqual(poses[-1][0], 400)

    def test_timing_knot_can_land_on_a_waypoint_at_roundoff_distance(self):
        cases = [
            ([(5, 8), (6, 11), (8, 17)], 1 / 3),
            ([(5 + 9 * i, 8 + 10 * i) for i in range(10)], 1 / 9),
        ]
        for waypoints, first_span in cases:
            with self.subTest(waypoints=waypoints):
                poses = timed_path(smooth_centerline(waypoints), duration_ms=100, pressure=[(0, 0), (1, 1)],
                                   timing=[(0, 0), (first_span, .5), (1, 1)])
                self.assertEqual([(x, y) for _, x, y, *_ in poses], waypoints)
                self.assertEqual(poses[1][0], 50)

    def test_smooth_timed_stroke_matches_preview_and_reopens_as_native_poses(self):
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            source, direct, trial = [folder / f"{name}.sqlite" for name in ("source", "direct", "trial")]
            setup = json.dumps(dict(canvas=dict(width=96, height=64), brushes=dict(flat=10)))
            exchange(source, dict(op="load", id="load", color="#e2c466", amount=.65),
                     options=("--setup", setup, "--checkpoint-mib", "0"))
            for journal in (direct, trial):
                cli("fork", source, 1, journal)
            smooth = [[12, 38], [32, 14], [53, 12], [82, 35]]
            path = dict(smooth=smooth, duration_ms=300,
                        pressure=[[0, .2], [.2, .6], [.7, .6], [1, 0]],
                        timing=[[0, 0], [.25, .4], [.7, .8], [1, 1]])
            stroke = dict(op="stroke", path=path)
            request = dict(stroke, id="arc")
            _, saved, repeated = exchange(direct, request, request)
            self.assertTrue(saved["ok"], saved)
            self.assertTrue(repeated["repeated"], repeated)
            _, preview, invalid = exchange(trial, dict(op="preview-stroke", actions=[stroke]),
                dict(op="preview-stroke", actions=[dict(stroke, path=dict(path, timing=[[0, 0], [.2, 0], [1, 1]]))]))
            self.assertTrue(preview["ok"], preview)
            self.assertFalse(invalid["ok"], invalid)
            self.assertEqual(invalid["field"], "actions[0].path.timing")
            _, kept = exchange(trial, preview["keep"])
            _, reopened = exchange(trial, dict(op="observe"), options=("--checkpoint-mib", "0"))
            self.assertEqual(kept["revision_id"], saved["revision_id"])
            self.assertEqual(reopened["revision_id"], saved["revision_id"])
            self.assertEqual(rgb_rows(saved["image"]), rgb_rows(preview["image"]))
            self.assertEqual(rgb_rows(saved["image"]), rgb_rows(reopened["image"]))
            exported = folder / "study.json"
            cli("export", trial, exported)
            action = json.loads(exported.read_bytes())["actions"][-1]
            self.assertEqual(action.keys(), {"op", "points"})
            self.assertGreater(len(action["points"]), len(smooth))

    def test_pressure_sampling_preserves_following_motion(self):
        pressure = [(0, .2), (.2, .6), (.7, .6), (1, 0)]
        redundant = [*pressure[:2], (.4, .6), *pressure[2:]]
        cases = [
            ([(100, 100), (240, 100), (300, 150), (420, 150)], {}),
            (cubic_centerline([(105, 150), (170, 70), (290, 70), (425, 190)]),
             dict(ferrule_offset_deg=-25, lean=.12)),
            # Following angles cross the atan2 branch cut here. The brush must
            # keep the short rotation when a pressure station splits that turn.
            ([(50, 20), (30, 21), (10, 20)], dict(ferrule_offset_deg=-150)),
            ([(50, 20), (30, 21), (10, 20)], dict(ferrule_offset_deg=[(0, 170), (1, -170)],
                                                 lean=[(0, -.5), (.6, .7), (1, -.2)])),
            ([(0, 0), (10, 0), (0, 0), (-10, 0)], {}),
            ([(100, 100), (240, 100), (300, 150), (420, 150)], dict(ferrule_deg=90)),
        ]
        for line, options in cases:
            with self.subTest(line=line, options=options):
                a = timed_path(line, duration_ms=900, pressure=pressure, **options)
                b = timed_path(line, duration_ms=900, pressure=redundant, **options)
                for time in sorted({row[0] for row in a + b}):
                    x, y = pose_at(a, time), pose_at(b, time)
                    for field in (0, 1, 2, 3, 5):
                        self.assertAlmostEqual(x[field], y[field], delta=1e-10)
                    self.assertAlmostEqual(remainder(x[4] - y[4], 360), 0, delta=1e-10)

    def test_public_preview_keep_and_cold_replay_ignore_redundant_pressure(self):
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            source, direct, trial, cold = [folder / (n + ".sqlite") for n in ("source", "direct", "trial", "cold")]
            setup = json.dumps(dict(canvas=dict(width=96, height=64), brushes=dict(flat=10)))
            exchange(source, dict(op="load", id="load", color="#e2c466", amount=.55, tracer=1),
                     options=("--setup", setup, "--checkpoint-mib", "0"))
            for journal in (direct, trial):
                cli("fork", source, 1, journal)
            pressure = [[0, .2], [.2, .6], [.7, .6], [1, 0]]
            path = dict(polyline=[[12, 18], [40, 18], [52, 34], [80, 34]], duration_ms=300, pressure=pressure)
            stroke = dict(op="stroke", path=path)
            _, saved, measured, inventory = exchange(direct, dict(stroke, id="edge"),
                                                    dict(op="measure"), dict(op="inventory"))
            extra = dict(stroke, path=dict(path, pressure=[*pressure[:2], [.4, .6], *pressure[2:]]))
            _, preview = exchange(trial, dict(op="preview-stroke", actions=[extra]))
            _, kept, view, trial_measure, trial_inventory = exchange(
                trial, preview["keep"], dict(op="observe"), dict(op="measure"), dict(op="inventory"))
            self.assertEqual(rgb_rows(saved["image"]), rgb_rows(preview["image"]))
            self.assertEqual(rgb_rows(view["image"]), rgb_rows(preview["image"]))
            self.assertEqual(kept["revision"], 2)
            cli("fork", trial, 2, cold)
            _, cold_view, cold_measure, cold_inventory = exchange(cold, dict(op="observe"),
                                                                 dict(op="measure"), dict(op="inventory"))
            self.assertEqual(rgb_rows(view["image"]), rgb_rows(cold_view["image"]))
            self.assertEqual(trial_inventory, cold_inventory)
            self.assertEqual(inventory["total"], trial_inventory["total"])
            with ZipFile(measured["measurement"]) as original:
                for measurement in (trial_measure, cold_measure):
                    with ZipFile(measurement["measurement"]) as other:
                        for name in original.namelist():
                            if name.endswith(".npy"):
                                self.assertEqual(original.read(name), other.read(name), name)

    def test_saved_explicit_poses_and_legacy_path_retries_stay_unchanged(self):
        # This is the actual expansion saved by eee0b658, before the direction
        # fix. Keep the literal poses: recomputing them would miss replay drift.
        old_points = [[0., 12., 18., .2, 90., 0], [50., 22., 18., .6, 90., 0],
                      [100., 32., 18., .6, 135., 0], [150., 32., 28., .6, 180., 0],
                      [200., 32, 38, 0, 180., 0]]
        path = dict(polyline=[[12, 18], [32, 18], [32, 38]], duration_ms=200,
                    pressure=[[0, .2], [.25, .6], [.75, .6], [1, 0]])
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            journal, cold = folder / "old.sqlite", folder / "cold.sqlite"
            setup = json.dumps(dict(canvas=dict(width=64, height=48), brushes=dict(flat=10)))
            _, _, saved, charge = exchange(journal, dict(op="load", id="load", color="#e2c466"),
                dict(op="stroke", id="edge", points=old_points), dict(op="inventory"),
                options=("--setup", setup, "--checkpoint-mib", "0"))
            cli("fork", journal, 2, cold)
            with closing(sqlite3.connect(cold)) as db, db:
                before = db.execute("SELECT * FROM events ORDER BY rev").fetchall()
            _, view, repeated, conflict, current_charge = exchange(cold, dict(op="observe"),
                dict(op="stroke", id="edge", path=path, preview=False),
                dict(op="stroke", id="edge", path=dict(path, duration_ms=201), preview=False),
                dict(op="inventory"))
            self.assertEqual(rgb_rows(saved["image"]), rgb_rows(view["image"]))
            self.assertTrue(repeated["repeated"])
            self.assertEqual(repeated["revision_id"], saved["revision_id"])
            self.assertFalse(conflict["ok"])
            self.assertIn("different action", conflict["error"])
            self.assertEqual(charge, current_charge)
            with closing(sqlite3.connect(cold)) as db, db:
                self.assertEqual(db.execute("SELECT * FROM events ORDER BY rev").fetchall(), before)


if __name__ == "__main__":
    unittest.main()
