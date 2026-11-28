"""Pressure sampling must not steer a spatially authored flat brush."""
from bisect import bisect_right
import json
from math import remainder
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

from test_painter_setup import exchange
from test_relief_replay import ROOT, cli
from test_stroke_preview import rgb_rows

sys.path.insert(0, str(ROOT / "engine"))
from brush_path import cubic_centerline, timed_path


def pose_at(poses, time):
    i = min(bisect_right([row[0] for row in poses], time) - 1, len(poses) - 2)
    a, b = poses[i:i + 2]
    q = (time - a[0]) / (b[0] - a[0])
    result = [x + (y - x) * q for x, y in zip(a, b)]
    result[4] = a[4] + remainder(b[4] - a[4], 360) * q
    return result


class FollowingPath(unittest.TestCase):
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
            path = dict(polyline=[[12, 18], [40, 18], [52, 34], [80, 34]], duration_ms=300,
                        pressure=[[0, .2], [.2, .6], [.7, .6], [1, 0]])
            stroke = dict(op="stroke", path=path)
            _, saved, measured, inventory = exchange(direct, dict(stroke, id="edge"),
                                                    dict(op="measure"), dict(op="inventory"))
            extra = dict(stroke, path=dict(path, pressure=[*path["pressure"][:2], [.4, .6], *path["pressure"][2:]]))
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
            with sqlite3.connect(cold) as db:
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
            with sqlite3.connect(cold) as db:
                self.assertEqual(db.execute("SELECT * FROM events ORDER BY rev").fetchall(), before)


if __name__ == "__main__":
    unittest.main()
