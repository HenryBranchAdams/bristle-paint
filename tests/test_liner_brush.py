"""A long pointed oil brush narrows with pressure and draws only its own charge."""
from pathlib import Path
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))
from engine import Engine, TRANSFER_KINDS


EVENT = struct.Struct("<dddiiiiii")


def liner(width=12):
    return {
        "format": "bristle-paint/2", "seed": 19,
        "canvas": {"width": 170, "height": 90, "pixels_per_unit": 2, "paper": "#ffffff"},
        "brushes": {"point": width}, "brush_heads": {"point": "liner-v1"},
        "pose_sampling": "contact_clock", "footprint": "cell_integral",
        "charge_calibration": {"mm_per_unit": .2, "paint_unit_um": 40,
                               "base_density_mg_per_mm3": 1.2},
    }


def draw(sim, pressure, angle, trace=None):
    sim.apply({"op": "stroke", "points": [[0, 22, 40, pressure, angle], [390, 145, 40, pressure, angle],
                                          [410, 145, 40, 0, angle]]}, transfer_sink=trace)


def section(sim):
    field = sim.surface("amount", (60, 22, 55, 36))
    rows = [sum(field[i:i + 55]) for i in range(0, len(field), 55)]
    return sum(q > .08 * max(rows) for q in rows)


class LinerBrush(unittest.TestCase):
    def test_pressure_and_size_open_a_wider_point(self):
        def width_at(size, pressure):
            with Engine(liner(size)) as sim:
                sim.apply({"op": "load", "color": "#425d62", "amount": .85})
                draw(sim, pressure, 90)
                return section(sim)

        narrow = width_at(12, .09)
        body = width_at(12, .55)
        self.assertGreater(narrow, 0)
        self.assertGreaterEqual(body, narrow + 2)
        self.assertGreater(width_at(24, .55), body)

    def test_round_point_is_independent_of_barrel_rotation(self):
        def material(angle, middle_angle=None):
            with Engine(liner()) as sim:
                sim.apply({"op": "load", "color": "#425d62", "amount": .85})
                points = [[0, 22, 40, .36, angle], [380, 145, 40, .36, angle]]
                if middle_angle is not None:
                    # This redundant pose changes only the authored barrel angle.
                    points.insert(1, [141, 22 + 123 * 141 / 380, 40, .36, middle_angle])
                sim.apply({"op": "stroke", "points": points})
                return sim.surface("amount").tobytes()

        self.assertEqual(material(0), material(75))
        self.assertEqual(material(0), material(169))
        self.assertEqual(material(90), material(90, middle_angle=75))

    def test_light_paint_and_donor_reconcile_to_finite_charge(self):
        with Engine(liner()) as sim:
            sim.apply({"op": "load", "color": "#425d62", "amount": .85, "tracer": .31})
            records = []
            draw(sim, .09, 90, records.append)
            kinds = TRANSFER_KINDS
            signed = donor = from_belly = 0.
            for _, volume, tag, _, _, _, _, kind, contact in EVENT.iter_unpack(b"".join(records)):
                sign = -1 if kinds[kind] == "pickup" else 1
                signed += sign * volume
                donor += sign * tag
                if kinds[kind] == "pressed_belly":
                    self.assertEqual(contact, 1)
                    from_belly += volume
            self.assertGreater(from_belly, 0.)
            self.assertAlmostEqual(signed, sum(sim.surface("amount")) / 4, delta=.001)
            self.assertAlmostEqual(donor, sum(sim.surface("tracer")) / 4, delta=.001)
            self.assertAlmostEqual(donor, .31 * signed, delta=.001)
            self.assertLess(abs(sim.weigh()["balance_error"]["total_mg"]), .0001)
            sim.apply({"op": "wipe"})
            sim.apply({"op": "stroke", "points": [[0, 22, 70, .55, 90], [390, 145, 70, .55, 90]]})
            self.assertEqual(sum(sim.surface("amount", (15, 60, 140, 20))), 0.)


if __name__ == "__main__":
    unittest.main()
