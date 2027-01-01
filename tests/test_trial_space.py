"""Abandoned gestures must not consume a slab per decision."""

import os
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from bristle_paint import Impasto


class TrialSpace(unittest.TestCase):
    @unittest.skipUnless(sys.platform.startswith("linux"), "scratch reservations are Linux-only")
    def test_short_edits_do_not_pin_long_rejected_strokes(self):
        with TemporaryDirectory() as scratch, patch.dict(os.environ, BRISTLE_PAINT_SCRATCH=scratch):
            with Impasto(136, 120, pitch_um=18, brushes={"a": 34, "b": 12}, steps=1,
                         _format="bristle-impasto-v3") as p:
                for i in range(3):
                    p.stroke((8, 32 + 31*i), (124, 36 + 31*i), brush="a", color="#6b4835")
                for i in range(3):
                    p.stroke((33 + 31*i, 8), (35 + 31*i, 112), brush="a", color="#a8624f")
                initial = p.storage()["scratch_bytes"]
                self.assertGreater(initial, 0)
                with p.fork() as before:
                    relief = before.surface()
                    for i in range(12):
                        reserved = p.storage()["scratch_bytes"]
                        with p.trial():
                            p.stroke((8, 40+i), (121, 73+i), brush="a", color="#bd4030")
                            self.assertGreater(p.storage()["scratch_bytes"], reserved)
                        self.assertEqual(p.storage()["scratch_bytes"], reserved)
                        p.stroke((90-i*2.25, 30+i), (84-i*2.25, 40+i), brush="b", color="#385474")
                    self.assertEqual(p.revision, 18)
                    self.assertNotEqual(relief, p.surface())
                    self.assertEqual(before.surface(), relief)
                    self.assertLessEqual(p.storage()["scratch_bytes"], 2 * initial)
