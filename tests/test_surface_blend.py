"""A named blend brush moves only workable canvas paint and conserves its tracer."""
import struct
import unittest

from test_brush_heads import Engine, coupon
from bristle_paint.engine import TRANSFER_KINDS


BLEND = {"version": 1, "span": 1.2, "length": 1.1, "travel_gain": 2.,
         "falloff": .8, "leading_bias": 0.}
FRACTIONAL = dict(BLEND, version=2, travel_gain=.45, transfer_rate=7.)


class SurfaceBlend(unittest.TestCase):
    def replay(self, initial, wait=0, blend=BLEND):
        doc = coupon()
        doc["canvas"]["paper"] = "#ffffff"
        doc["brushes"] = {"donor": 22, "mixer": 32}
        doc["brush_blend"] = {"mixer": blend}
        doc["wet_rework"] = {"full_contact_depth": .75, "pickup_layers": "workable",
                             "drying_clock": "deposition", "contact_boundary": "lift_off"}
        with Engine(doc) as engine:
            if initial:
                engine.apply({"op": "load", "brush": "donor", "color": "#425d62", "tracer": 1})
                engine.apply({"op": "stroke", "brush": "donor", "points": [
                    [0, 17, 36, .7, 90], [220, 83, 36, .7, 90], [246, 87, 36, 0, 90]]})
            if wait:
                engine.apply({"op": "wait", "seconds": wait})
            engine.apply({"op": "load", "brush": "mixer", "color": "#ad6343", "amount": .62})
            before = engine.stats()
            starting_color = engine.pixels(albedo=True)[2]
            starting_height = engine.surface("free_surface_um")
            events = []
            engine.apply({"op": "stroke", "brush": "mixer", "points": [
                [0, 50, 36, .72, 0], [135, 50, 72, .72, 0], [140, 50, 72, 0, 0]]},
                transfer_sink=events.append)
            after = engine.stats()
            self.assertEqual(after["supplied"], before["supplied"])
            self.assertEqual(after["brushes"]["mixer"]["load"], before["brushes"]["mixer"]["load"])
            self.assertAlmostEqual(after["balance_error"], 0, delta=.005)
            self.assertAlmostEqual(after["on_paper"], sum(engine.surface("amount")) / 4., delta=.005)
            donor = sum(engine.surface("tracer", (32, 59, 36, 20))) / 4.
            changed = (engine.pixels(albedo=True)[2] != starting_color or
                       engine.surface("free_surface_um") != starting_height)
        return [row for block in events for row in struct.iter_unpack("=3d6i", block)], donor, changed

    def test_workable_color_moves_without_receiving_brush_pigment(self):
        for blend in (BLEND, FRACTIONAL):
            with self.subTest(version=blend["version"]):
                events, delivered, changed = self.replay(True, blend=blend)
                self.assertTrue(changed)
                self.assertGreater(delivered, 1)
                self.assertTrue(events)
                for _, volume, tagged, _, _, hair, other, kind, mode in events:
                    self.assertAlmostEqual(volume, tagged)
                    self.assertEqual((hair, other, mode), (-1, -1, -1))
                    self.assertEqual(kind, TRANSFER_KINDS.index("blend"))

    def test_fractional_transfer_rate_limits_local_withdrawal(self):
        low, _, _ = self.replay(True, blend=dict(FRACTIONAL, transfer_rate=.1))
        high, _, _ = self.replay(True, blend=FRACTIONAL)
        moved = sum(row[1] for row in low)
        self.assertGreater(moved, 0.)
        self.assertLess(moved, sum(row[1] for row in high))

    def test_blank_canvas_and_set_paint_are_unchanged(self):
        for blend in (BLEND, FRACTIONAL):
            for settings in ((False, 0), (True, 150)):
                with self.subTest(settings=settings, version=blend["version"]):
                    self.assertEqual(self.replay(*settings, blend=blend), ([], 0, False))


if __name__ == "__main__":
    unittest.main()
