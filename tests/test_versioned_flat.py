"""Versioned Flat mechanics and oil film remain owned by the journal that selected them."""
from contextlib import closing
from hashlib import sha256
import io
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))
import paint
from engine import Engine
from restart import native_stream


def panel(heads, *, film=False):
    doc = {
        "format": "bristle-paint/2", "seed": 2026,
        "canvas": {"width": 128, "height": 96, "paper": "#ffffff",
                   "ground_map": {"sample_id": "flat", "width": 1, "height": 1,
                                  "pitch_mm": [12.8, 9.6], "mm_per_unit": .1, "datum_um": 0,
                                  "full_indent_um": 500, "paint_unit_um": 40, "height_um_f32le": "AAAAAA=="}},
        "brushes": {name: 20 for name in heads}, "brush_heads": heads,
        "footprint": "cell_integral", "pose_sampling": "contact_clock",
    }
    if film:
        doc["oil_film_response"] = "layered-coverage-v1"
    return doc


def charge(brush, color):
    return {"op": "load", "brush": brush, "color": color, "tracer": .35, "amount": .86}


def pull(brush, y):
    return {"op": "stroke", "brush": brush, "points": [
        [0, 13, y, .25, 90], [55, 40, y, .25, 90], [75, 52, y, .75, 90],
        [165, 103, y, .75, 90], [190, 116, y, 0, 90]]}


def fields(engine, crop=None):
    return (engine.pixels(crop, albedo=True)[2], engine.pixels(crop)[2],
            engine.surface("free_surface_um", crop).tobytes(), engine.surface("amount", crop).tobytes(),
            engine.surface("tracer", crop).tobytes())


class VersionedFlatTests(unittest.TestCase):
    def test_film_uses_explicit_physical_units_without_a_ground_map(self):
        doc = panel({"flat": "oil-flat-v3"}, film=True)
        del doc["canvas"]["ground_map"]
        with self.assertRaisesRegex(ValueError, "paint_unit_um"):
            Engine(doc)
        doc["charge_calibration"] = {"mm_per_unit": .1, "paint_unit_um": 40,
                                     "base_density_mg_per_mm3": 1}
        with Engine(doc) as e:
            blank = e.pixels(albedo=True)
            e.apply(charge("flat", "#425d62"))
            e.apply(pull("flat", 22))
            self.assertNotEqual(blank, e.pixels(albedo=True))

    def test_film_allocation_failure_releases_the_native_canvas(self):
        for constructor in ("bp_create_mapped", "bp_create"):
            with self.subTest(constructor=constructor), patch("engine.binding") as binding:
                lib = binding.return_value
                if constructor == "bp_create":
                    del lib.bp_create_mapped
                getattr(lib, constructor).return_value = 123
                lib.bp_local_film_response.return_value = 0
                with self.assertRaises(MemoryError):
                    Engine(panel({"flat": "oil-flat-v3"}, film=True))
                lib.bp_destroy.assert_called_once_with(123)

    def test_mixed_heads_keep_released_mechanics_when_another_brush_opts_in(self):
        plain = {"a": "oil-flat-v1", "b": "oil-flat-v2", "c": "oil-flat-v2"}
        selected = dict(plain, c="oil-flat-v3")
        routes = [("a", 16), ("b", 45), ("c", 77), ("b", 47), ("a", 17)]
        def paint_heads(heads):
            transfers = []
            with Engine(panel(heads)) as e:
                for name in heads:
                    e.apply(charge(name, "#425d62"))
                for name, y in routes:
                    events = sha256()
                    e.apply(pull(name, y), transfer_sink=events.update)
                    transfers.append(events.digest())
                return transfers, fields(e, (0, 0, 128, 60))
        legacy, old_region = paint_heads(plain)
        candidate, new_region = paint_heads(selected)
        self.assertEqual(old_region, new_region)
        self.assertEqual(legacy[:2], candidate[:2])
        self.assertNotEqual(legacy[2], candidate[2])
        self.assertEqual(legacy[3:], candidate[3:])

    def test_reload_and_cold_journal_replay_keep_the_deposited_color(self):
        doc = panel({"flat": "oil-flat-v3"}, film=True)
        actions = [charge("flat", "#425d62"), pull("flat", 22),
                   charge("flat", "#ae341c"), pull("flat", 75)]
        with Engine(doc) as e:
            for action in actions[:2]:
                e.apply(action)
            before = fields(e)
            e.apply(actions[2])
            self.assertEqual(before, fields(e))
            saved_region = fields(e, (0, 0, 128, 44))
            e.apply(actions[3])
            self.assertEqual(saved_region, fields(e, (0, 0, 128, 44)))
            expected = fields(e)
        with TemporaryDirectory() as tmp:
            journal = Path(tmp) / "two-colors.sqlite"
            paint.new_session(journal, dict(doc, actions=actions))
            with closing(paint.Session(journal)) as session:
                saved = session.handle({"op": "capabilities"})["saved_journal"]
                self.assertEqual(saved["oil_film_response"], doc["oil_film_response"])
                self.assertEqual(saved["brushes"]["flat"]["head"], "oil-flat-v3")
                session.sync()
                self.assertEqual([sha256(v).digest() for v in expected],
                                 [sha256(v).digest() for v in fields(session.engine)])

    def test_immobilizing_a_two_color_stack_preserves_film_coverage_through_restart(self):
        doc = panel({"flat": "oil-flat-v3"}, film=True)
        doc["wet_rework"] = {"full_contact_depth": .75, "buried_optics": "ordered",
                             "contact_boundary": "lift_off", "drying_clock": "deposition",
                             "pickup_layers": "workable"}
        colors = ("#425d62", "#b33720")
        dry_views = []
        for bottom, top in (colors, colors[::-1]):
            with self.subTest(bottom=bottom), Engine(doc) as engine, Engine(doc) as restored:
                for action in (charge("flat", bottom), pull("flat", 37),
                               charge("flat", top), pull("flat", 40)):
                    engine.apply(action)
                wet = fields(engine)
                mobile = sum(engine.surface("mobile"))
                self.assertGreater(mobile, 0)
                engine.apply({"op": "wait", "seconds": 2})
                self.assertLess(sum(engine.surface("mobile")), mobile)
                state = io.BytesIO()
                native_stream(engine, state, True)
                state.seek(0)
                native_stream(restored, state, False)
                for current in (engine, restored):
                    current.apply({"op": "wait", "seconds": 900})
                    self.assertEqual(sum(current.surface("mobile")), 0.)
                    self.assertEqual(fields(current)[:2], wet[:2])
                dry_views.append(engine.pixels(albedo=True)[2])
                for current in (engine, restored):
                    current.apply(charge("flat", bottom))
                    current.apply(pull("flat", 39))
                self.assertEqual(fields(engine), fields(restored))
        self.assertNotEqual(*dry_views)

    def test_old_history_cannot_claim_new_head_or_finish(self):
        owner = paint.PRE_SETTLING_FLAT_ENGINE
        legacy = panel({"flat": "oil-flat-v2"})
        paint.validate_saved_setup(legacy, owner)
        paint.validate_saved_setup(dict(legacy, brush_tint={"flat": "pressure-release-v1"}), owner)
        for build in (owner, *paint.OIL_HEAD_JOURNAL_ENGINES):
            for config, message in [(panel({"flat": "oil-flat-v3"}), "oil-flat-v3"),
                                    (panel({"flat": "oil-flat-v2"}, film=True), "oil_film_response")]:
                with self.subTest(build=build, message=message), self.assertRaisesRegex(ValueError, message):
                    paint.validate_saved_setup(config, build)

        travel_flat = panel({"flat": "oil-flat-v4"}, film=True)
        for build in (paint.STABLE_RELEASE_ENGINE, paint.REPLAY_PERFORMANCE_ENGINE):
            with self.subTest(build=build):
                paint.validate_saved_setup(panel({"flat": "oil-flat-v3"}, film=True), build)
                with self.assertRaisesRegex(ValueError, "oil-flat-v4"):
                    paint.validate_saved_setup(travel_flat, build)
        paint.validate_saved_setup(travel_flat, paint.EXPERIMENTAL_OIL_TOOLS_ENGINE)

    def test_travel_flat_preserves_paint_during_a_stationary_pressure_excursion(self):
        control = pull("flat", 45)
        points = control["points"]
        points[2:2] = [[60, 40, 45, .25, 90], [65, 40, 45, .25, 90], [70, 40, 45, .25, 90]]
        pulse = dict(control, points=[row.copy() for row in points])
        pulse["points"][2][3] = .85
        pulse["points"][3][3] = .85
        roll = dict(pulse, points=[row.copy() for row in pulse["points"]])
        roll["points"][2][4] = 120
        roll["points"][3][4] = 120
        departure = dict(pulse, points=[row.copy() for row in pulse["points"]])
        departure["points"][4][3] = .85

        def paint_action(head, action):
            with Engine(panel({"flat": head}, film=True)) as engine:
                engine.apply(charge("flat", "#425d62"))
                engine.apply(action)
                return fields(engine)

        stationary = paint_action("oil-flat-v4", control)
        self.assertEqual(stationary, paint_action("oil-flat-v4", pulse))
        self.assertNotEqual(stationary, paint_action("oil-flat-v4", roll))
        self.assertNotEqual(stationary, paint_action("oil-flat-v4", departure))
        self.assertNotEqual(paint_action("oil-flat-v3", control), paint_action("oil-flat-v3", pulse))

    def test_travel_flat_starts_moving_at_the_last_stationary_pressure(self):
        def departure_amount(pressure_while_still):
            with Engine(panel({"flat": "oil-flat-v4"}, film=True)) as engine:
                engine.apply(charge("flat", "#425d62"))
                engine.apply({"op": "stroke", "brush": "flat", "points": [
                    [0, 13, 45, .25, 90], [50, 33, 45, .25, 90], [100, 33, 45, pressure_while_still, 90],
                    [110, 37, 45, .85, 90], [140, 45, 45, .85, 90], [160, 56, 45, 0, 90]]})
                return sum(engine.surface("amount", (33, 27, 10, 38)))

        # A stationary rise is already commanded when the brush starts moving.
        # The old seating integral lost enough early delivery to miss this gap.
        self.assertGreater(departure_amount(.85) - departure_amount(.25), 6.5)

    def test_checkpoint_rejects_incompatible_optics_and_per_brush_head_ownership(self):
        selection = {"a": "oil-flat-v2", "b": "oil-flat-v3"}
        with Engine(panel(selection, film=True)) as e:
            e.apply(charge("b", "#52747d"))
            e.apply(pull("b", 37))
            state = io.BytesIO()
            native_stream(e, state, True)
            intact = fields(e)
        for heads, film in [(selection, False), (dict(selection, b="oil-flat-v2"), True),
                            ({"a": "oil-flat-v3", "b": "oil-flat-v2"}, True)]:
            with self.subTest(heads=heads, film=film), Engine(panel(heads, film=film)) as e:
                before = fields(e)
                state.seek(0)
                with self.assertRaisesRegex(ValueError, "invalid native checkpoint"):
                    native_stream(e, state, False)
                self.assertEqual(before, fields(e))
        with Engine(panel(selection, film=True)) as e:
            state.seek(0)
            native_stream(e, state, False)
            self.assertEqual(intact, fields(e))
