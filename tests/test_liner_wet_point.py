"""Check the wet receiver on a named Liner with a finite, tagged oil supply."""
from pathlib import Path
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))
from engine import Engine, TRANSFER_KINDS

EVENT = struct.Struct("<dddiiiiii")


def setup():
    return {
        "format": "bristle-paint/2", "seed": 19,
        "canvas": {"width": 170, "height": 90, "pixels_per_unit": 2, "paper": "#ffffff"},
        "brushes": {"liner": 12}, "brush_heads": {"liner": "liner-v1"},
        "pose_sampling": "contact_clock", "footprint": "cell_integral",
        "charge_calibration": {"mm_per_unit": .2, "paint_unit_um": 40,
                               "base_density_mg_per_mm3": 1.2},
    }


def stroke(y, pressure):
    return {"op": "stroke", "points": [[0, 22, y, pressure, 90], [390, 145, y, pressure, 90],
                                       [415, 146, y, 0, 90]]}


class LinerWetPoint(unittest.TestCase):
    def test_a_wet_receiver_refuses_more_belly_oil(self):
        amounts = []
        for first_y in [67, 40]:
            with Engine(setup()) as sim:
                sim.apply({"op": "load", "color": "#425d62", "amount": .85})
                sim.apply(stroke(first_y, .5))
                sim.apply({"op": "wipe"})
                sim.apply({"op": "load", "color": "#6D827A", "amount": .85, "tracer": .31})
                before = sum(sim.surface("amount")) / 4
                tagged = sum(sim.surface("tracer")) / 4
                records = []
                sim.apply(stroke(40, .10), transfer_sink=records.append)
                received = tag = belly = 0.
                for _, volume, donor, _, _, _, _, kind, contact in EVENT.iter_unpack(b"".join(records)):
                    name = TRANSFER_KINDS[kind]
                    sign = -1 if name == "pickup" else 1
                    received += sign * volume
                    tag += sign * donor
                    if name == "pressed_belly":
                        self.assertEqual(contact, 1)
                        belly += volume
                self.assertAlmostEqual(received, sum(sim.surface("amount")) / 4 - before, delta=.002)
                self.assertAlmostEqual(tag, sum(sim.surface("tracer")) / 4 - tagged, delta=.002)
                self.assertLess(abs(sim.weigh()["balance_error"]["total_mg"]), .0001)
                amounts.append(belly)
        self.assertGreater(amounts[0], 0.)
        self.assertLess(amounts[1], .7 * amounts[0])

    def test_full_lift_ends_the_wet_point(self):
        with Engine(setup()) as sim:
            sim.apply({"op": "load", "color": "#425d62", "amount": .85})
            sim.apply(stroke(40, .16))
            before = sim.surface("amount").tobytes()
            records = []
            sim.apply({"op": "stroke", "points": [[0, 146, 40, 0, 90], [200, 110, 66, 0, 90],
                                                 [400, 33, 66, 0, 90]]}, transfer_sink=records.append)
            self.assertEqual(before, sim.surface("amount").tobytes())
            self.assertFalse(b"".join(records))
            self.assertEqual(sum(sim.surface("amount", (20, 60, 125, 15))), 0.)


if __name__ == "__main__":
    unittest.main()
