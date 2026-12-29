"""Sparse leveling must agree with the rectangle stored by a checkpoint."""

from io import BytesIO
import unittest

from bristle_paint.engine import Engine
from bristle_paint.painting import studio_document
from bristle_paint.restart import capture_paint_state, restore_paint_state


class RidgeWindows(unittest.TestCase):
    def test_disjoint_strokes_keep_flowing_after_restore(self):
        setup = dict(canvas=dict(width=69, height=49), brushes={"flat": 5})
        settings = dict(capillary_rate=.003, yield_threshold=.025)
        flat = dict(format="bristle-paint/2", **setup, leveling=settings)
        graph = dict(flat, leveling=dict(settings, curvature="graph", depth_to_length=.2,
                                         step_control="face_mobility"))
        # A slump can reach cells beyond the original row windows.
        slump = studio_document(dict(setup, wet_rework=dict(peak_slump_um=1)), leveling=True)
        slump["leveling"].update(capillary_rate=.0001, yield_threshold=0)
        for name, doc in (("flat", flat), ("graph", graph), ("slump", slump)):
            with self.subTest(case=name), Engine(doc) as live, Engine(doc) as resumed:
                for start, end in (((1, 2), (27, 15)), ((38, 32), (68, 48))):
                    live.apply(dict(op="load", color="#2553a5", amount=.75))
                    live.apply(dict(op="stroke", points=[[0, *start, .7, 33], [90, *end, .6, 35]]))
                snapshot = BytesIO()
                tracer = capture_paint_state(live, snapshot, packed=True)
                snapshot.seek(0)
                restore_paint_state(resumed, snapshot, tracer)
                before = live.stats()["leveling"]["volume_across_faces"]
                for engine in (live, resumed):
                    engine.apply(dict(op="wait", seconds=3))
                self.assertGreater(live.stats()["leveling"]["volume_across_faces"], before)
                self.assertEqual(live.stats()["leveling"], resumed.stats()["leveling"])
                for plane in ("amount", "mobile", "ridge_pressure"):
                    self.assertEqual(live.surface(plane), resumed.surface(plane))
