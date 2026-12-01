"""Versioned Flat mechanics and oil film remain owned by the journal that selected them."""
from contextlib import closing
from hashlib import sha256
import io
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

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
