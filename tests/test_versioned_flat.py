"""Versioned Flat mechanics and oil film remain owned by the journal that selected them."""
from contextlib import closing
from hashlib import sha256
import io
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from bristle_paint import painting as paint
from bristle_paint.engine import Engine
from bristle_paint.restart import native_stream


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
    def test_oil_flat_opens_progressively_across_and_along_the_edge(self):
        doc = panel({"flat": "oil-flat-v4"})
        for dx, dy in [(72, 0), (64, 24), (0, 54)]:
            with self.subTest(dx=dx, dy=dy), Engine(doc) as engine:
                engine.apply(charge("flat", "#176580"))
                spans = []

                def measure(ms, spans=spans):
                    count, _, _, _, _, lo, _, hi, _ = engine.contact("flat")
                    if count:
                        spans.append((ms, (hi - lo) / doc["brushes"]["flat"]))

                engine.apply(dict(op="stroke", brush="flat", points=[
                    [0, 32, 21, .18, 90], [600, 32+dx, 21+dy, .95, 90],
                    [720, 32+dx, 21+dy, .95, 90]]), observer=measure, interval_ms=10)
                widths = [w for _, w in spans]
                self.assertGreater(len(widths), 25)
                self.assertTrue(.65 < max(widths) < 1.25)
                self.assertLess(max(abs(b-a) for a, b in zip(widths, widths[1:], strict=False)), .25)
                self.assertTrue(any(.3 < w < .6 for ms, w in spans if 160 < ms < 470))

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
        with patch("bristle_paint.engine.binding") as binding:
            lib = binding.return_value
            lib.bp_create.return_value = 123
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
        for build in (owner, paint.OIL_HEAD_ENGINE):
            for config, message in [(panel({"flat": "oil-flat-v3"}), "oil-flat-v3"),
                                    (panel({"flat": "oil-flat-v2"}, film=True), "oil_film_response")]:
                with self.subTest(build=build, message=message), self.assertRaisesRegex(ValueError, message):
                    paint.validate_saved_setup(config, build)

    def test_checkpoint_rejects_incompatible_optics_and_per_brush_head_ownership(self):
        selection = {"a": "oil-flat-v2", "b": "oil-flat-v3"}
        with Engine(panel(selection, film=True)) as e:
            e.apply(charge("b", "#52747d"))
            e.apply(pull("b", 37))
            state = io.BytesIO()
            native_stream(e, state, True)
            intact = fields(e)
        for heads, film in [(selection, False), (dict(selection, b="oil-flat-v2"), True),
                            (dict(selection, b="oil-flat-v4"), True),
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
