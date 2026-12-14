"""Pressure can move a round brush's retained belly paint to the canvas."""
import struct
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from test_brush_heads import Engine, coupon
from bristle_paint import create
from bristle_paint.engine import TRANSFER_KINDS
from bristle_paint.painting import PRE_GLAZE_LIGHT_ENGINE, PRE_METERED_ROUND_ENGINE, oil_starter, validate_saved_setup
from bristle_paint.studio_setup import apply_setup


class RoundPressureDelivery(unittest.TestCase):
    def test_detail_pull_keeps_a_thin_film_across_the_center(self):
        with TemporaryDirectory() as folder:
            for width in (.25, 1, 2, 5, 24):
                path = Path(folder) / f"{width}.sqlite"
                with self.subTest(width=width), create(path, 152, 72, brushes={"test": (width, "round-v3")}) as panel:
                    panel.stroke((22, 36.5), (130, 36.5), color="#ffdda3", amount=.65, pressure=.82)
                    engine = panel._session.engine
                    coat = [top - base for top, base in zip(engine.surface("free_surface_um"),
                                                            engine.surface("ground_um"), strict=True)]
                    # Check the whole centerline between touchdown and lift.
                    self.assertGreater(min(coat[36 * 152 + 32:36 * 152 + 120]), 1.)
                    self.assertLess(max(coat), 80.)
                    self.assertAlmostEqual(engine.stats()["balance_error"], 0, delta=.001)
        with self.assertRaisesRegex(ValueError, "round-v3"):
            validate_saved_setup(dict(oil_starter(), brush_heads={"flat": "round-v3"}), PRE_GLAZE_LIGHT_ENGINE)

    def test_loaded_round_carries_one_continuous_film_across_the_cotton(self):
        for width, rise in ((8, 0), (14, 47), (24, -63)):
            doc = oil_starter()
            apply_setup(doc, {"canvas": {"width": 240, "height": 92},
                              "brushes": {"flat": width}, "brush_heads": {"flat": "round-v2"}})
            with self.subTest(width=width), Engine(doc) as engine:
                engine.apply({"op": "load", "color": "#ddaa55", "tracer": 1})
                engine.apply({"op": "stroke", "points": [[0, 21, 45-rise/2, .61, 90],
                                                         [360, 220, 45+rise/2, .61, 90]]})
                paint = engine.surface("amount")
                centers = [round(45 + rise*((x-21)/199 - .5)) * 240 + x for x in range(55, 195)]
                # A loaded pull should not alternate between bare gaps and millimetre peaks.
                self.assertGreater(sum(paint[i] > .025 for i in centers), .95 * len(centers))
                self.assertLess(max(paint) * doc["canvas"]["ground_map"]["paint_unit_um"], 500)
                self.assertAlmostEqual(engine.stats()["balance_error"], 0, delta=.001)

        validate_saved_setup(doc, PRE_GLAZE_LIGHT_ENGINE)
        with self.assertRaisesRegex(ValueError, "round-v2"):
            validate_saved_setup(doc, PRE_METERED_ROUND_ENGINE)

    def test_pressed_paint_comes_from_finite_stock_during_firm_contact(self):
        doc = coupon()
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

        for head in ("round-v1", "round-v2", "round-v3"):
            with self.subTest(head=head):
                doc["brush_heads"] = {"stamp": head}
                low, _ = make_mark(.07)
                high, retained = make_mark(.79)
                self.assertEqual(low, 0)
                self.assertGreater(high, 0)
                self.assertLess(high, retained)


if __name__ == "__main__":
    unittest.main()
