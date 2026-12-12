"""Physical size, sampling, paint accounting and replay of the detail flats."""
from contextlib import closing
import math
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))

from engine import Engine, FORMAT, HAIR_FIELDS, LEGACY_FORMAT, config_of
from painting import Session, new_session


def study(width, scale, study_format=FORMAT):
    canvas = dict(width=26*scale, height=12*scale, pixels_per_unit=scale)
    doc = dict(format=study_format, seed=2026, canvas=canvas, brushes=dict(detail=width*scale))
    if study_format == FORMAT:
        canvas["ground_map"] = dict(sample_id="flat coupon", width=1, height=1, pitch_mm=[5.2, 2.4],
                                    mm_per_unit=.2, datum_um=0, full_indent_um=500, paint_unit_um=40,
                                    height_um_f32le="AAAAAA==")
        doc.update(footprint="cell_integral", pose_sampling="contact_clock",
                   brush_feed=dict(wet_length_widths=1, recharge_seconds=.16))
    return doc


def pull(scale, angle, charge, y=5.75):
    pressure = .42 if charge < .25 else .72
    return [dict(op="load", brush="detail", amount=charge, color="#34353b", tracer=1),
            dict(op="stroke", brush="detail",
                 points=[[time, x*scale, y*scale, p, angle] for time, x, p in
                         [(0, 4.5, 0), (32, 5.5, pressure), (228, 19.5, pressure), (272, 22, 0)]])]


class FineBrush(unittest.TestCase):
    def test_geometry_charge_and_native_bounds(self):
        charges = []
        for width, count in [(2, 14), (1, 7), (.625, 5), (.5, 4)]:
            materials = []
            for scale in (4, 8):
                with Engine(study(width, scale)) as engine:
                    engine.apply(dict(op="load", amount=1, color="#34353b"))
                    hairs = engine.hair_states("detail")
                    radii = hairs[HAIR_FIELDS.index("radius_px")::len(HAIR_FIELDS)]
                    self.assertEqual(len(radii), count)
                    # The reference hair radius ranges from .52*.70 to 1.20*.70 units.
                    for radius in radii:
                        self.assertLessEqual(.52*.70*width/2, radius/scale)
                        self.assertLessEqual(radius/scale, 1.20*.70*width/2)
                    materials.append(([r/scale for r in radii], engine.brush_inventory("detail")))
            self.assertEqual(materials[0], materials[1])
            charges.append(materials[0][1]["total"]["native_volume"])
        for broad, fine in zip(charges, charges[1:]):
            self.assertLess(fine, .6*broad)

        for width in (.249, 256.1):
            with self.assertRaisesRegex(ValueError, "detail.*requested"):
                config_of(study(width, 4))
        with Engine(study(.5, 4)) as engine:
            for width in (0, .249, 257, math.nan, math.inf):
                self.assertEqual(engine.lib.bp_add_brush(engine.handle, width, 9), -1)
                self.assertEqual(engine.lib.bp_add_profile_brush(engine.handle, width, 9, 1, 1, 1), -1)

    def measured_pull(self, width, scale, angle, charge, study_format=FORMAT, y=5.75):
        with Engine(study(width, scale, study_format)) as engine:
            for action in pull(scale, angle, charge, y):
                engine.apply(action)
            amount = engine.surface("amount")
            deposited = math.fsum(amount) / scale**2
            self.assertGreater(deposited, 0)
            held = engine.brush_inventory("detail")["total"]["native_donor_volume"]
            supplied = engine.stats()["tracer"]["supplied"]
            self.assertAlmostEqual(held + deposited, supplied, delta=.0001)
            # Count cells above a tenth of each section's peak deposit in the middle of the pull.
            widths = []
            for x in range(10*scale, 15*scale):
                column = amount[x::engine.width]
                threshold = .1*max(column)
                widths.append(sum(value > threshold for value in column)/scale)
            return sum(widths)/len(widths), deposited

    def test_deposited_width_grid_and_charge(self):
        for angle in (0, 45, 90):
            for charge in (.19, .86):
                widths = []
                for width in (2, 1, .625, .5):
                    with self.subTest(angle=angle, charge=charge, width=width):
                        coarse, volume = self.measured_pull(width, 4, angle, charge)
                        fine, refined_volume = self.measured_pull(width, 8, angle, charge)
                        self.assertGreater(coarse, 0)
                        self.assertAlmostEqual(coarse, fine, delta=.26)
                        self.assertAlmostEqual(volume, refined_volume, delta=.02*volume)
                        widths.append(coarse)
                self.assertLess(widths[1], widths[0])
                self.assertLess(widths[3], .7*widths[0])
                self.assertLessEqual(widths[3], widths[2])

    def test_subcell_contacts_on_legacy_point_sampled_paper(self):
        for y in (5.525, 5.75, 6):
            reference = self.measured_pull(.5, 8, 23, .86, LEGACY_FORMAT, y)[1]
            for scale in range(1, 8):
                _, deposited = self.measured_pull(.5, scale, 23, .86, LEGACY_FORMAT, y)
                self.assertAlmostEqual(deposited, reference, delta=.02*reference)

    def test_wet_pickup_and_journal_replay(self):
        doc = study(.625, 4)
        doc["brushes"]["base"] = 24
        doc["brush_profiles"] = {"detail": "compliant-dense-v1"}
        doc["actions"] = [dict(op="load", brush="base", color="#b74833"),
                          dict(op="stroke", brush="base", points=[[0, 12, 23, .8, 90], [300, 92, 23, .8, 90]]),
                          *pull(4, 45, .86)]
        def material(engine):
            return (engine.pixels(), engine.surface("amount"), engine.surface("tracer"), engine.hair_states("detail"))
        with Engine(doc) as engine:
            for action in doc["actions"]:
                engine.apply(action)
            stats = engine.stats()
            self.assertGreater(stats["last_stroke"]["picked_up"], 0)
            self.assertGreater(stats["last_stroke"]["deposited"], 0)
            self.assertAlmostEqual(stats["balance_error"], 0, delta=.0002)
            expected = material(engine)
        with TemporaryDirectory() as folder:
            path = Path(folder) / "fine.sqlite"
            new_session(path, doc)
            with closing(Session(path)) as saved:
                saved.sync()
                self.assertEqual(material(saved.engine), expected)


if __name__ == "__main__":
    unittest.main()
