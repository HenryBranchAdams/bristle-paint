"""Pressure can move a round brush's retained belly paint to the canvas."""
import struct
import unittest

from test_brush_heads import Engine, coupon
from engine import TRANSFER_KINDS


class RoundPressureDelivery(unittest.TestCase):
    def test_pressed_paint_comes_from_finite_stock_during_firm_contact(self):
        doc = coupon()
        doc["brush_heads"] = {"stamp": "round-v1"}
        doc["brush_feed"] = {"wet_length_widths": 1.65, "recharge_seconds": .70, "tip_affinity": .234}
        pressed_belly = TRANSFER_KINDS.index("pressed_belly")

        def make_mark(pressure):
            events = []
            with Engine(doc) as engine:
                engine.apply({"op": "load", "brush": "stamp", "color": "#425d62",
                              "amount": .86, "tip_fraction": 1, "coat_fraction": .15, "tracer": 1})
                supplied = engine.stats()["supplied"]
                engine.apply({"op": "stroke", "brush": "stamp", "points": [
                    [0, 18, 43, pressure, 90], [220, 76, 43, pressure, 90], [245, 82, 43, 0, 90],
                ]}, transfer_sink=events.append)
                final = engine.stats()
            self.assertEqual(supplied, final["supplied"])
            self.assertAlmostEqual(final["balance_error"], 0, delta=.01)
            delivered = [row for block in events for row in struct.iter_unpack("=3d6i", block)
                         if row[-2] == pressed_belly]
            for _, volume, donor, *_, contact in delivered:
                self.assertEqual(contact, 1)
                self.assertAlmostEqual(volume, donor)
            return sum(row[1] for row in delivered), final["on_paper"]

        low, _ = make_mark(.07)
        high, retained = make_mark(.79)
        self.assertEqual(low, 0)
        self.assertGreater(high, 0)
        self.assertLess(high, retained)


if __name__ == "__main__":
    unittest.main()
