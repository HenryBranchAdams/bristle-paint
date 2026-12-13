"""Exercise saved Brush Blend settings and continuation through the public journal."""
from contextlib import closing
from importlib.util import find_spec
import json
from pathlib import Path
import shlex
from tempfile import TemporaryDirectory
import unittest

from test_brush_heads import config_of, coupon
from test_painter_setup import exchange
from test_relief_replay import cli
from test_setup_discovery import offline
from bristle_paint import painting as paint


BLEND = dict(version=1, span=1, length=.7, travel_gain=.7, falloff=2, leading_bias=.2)
FRACTIONAL = dict(BLEND, version=2, travel_gain=.37, transfer_rate=12.4)


class BrushBlend(unittest.TestCase):
    def test_saved_config_and_public_schema_enforce_the_same_controls(self):
        document = {"format": "bristle-paint/2", "canvas": {"width": 24, "height": 24}}
        validator = None
        if find_spec("jsonschema"):
            from jsonschema import Draft202012Validator
            validator = Draft202012Validator(offline({"configuration": "study"})["input_schema"])
        bounds = {"span": (.15, 4), "length": (.15, 4), "travel_gain": (.001, 16),
                  "falloff": (.10, 8), "leading_bias": (-1, 1)}
        for spec in (BLEND, FRACTIONAL, dict(FRACTIONAL, transfer_rate=.01), dict(FRACTIONAL, transfer_rate=32),
                     *(dict(BLEND, **{field: value}) for field, limits in bounds.items() for value in limits)):
            doc = dict(document, brush_blend={"flat": spec})
            with self.subTest(spec=spec):
                if validator is not None:
                    validator.validate(doc)
                self.assertEqual(config_of(doc)["brush_blend"], {"flat": spec})
        invalid = [dict(BLEND, version=2), dict(BLEND, version=True), dict(BLEND, pressure_gain=1),
                   dict(BLEND, transfer_rate=2), dict(FRACTIONAL, version=3),
                   *(dict(FRACTIONAL, transfer_rate=value) for value in (0, .009, 32.001, True))]
        for field in BLEND:
            invalid.append({key: value for key, value in BLEND.items() if key != field})
        for field, (lower, upper) in bounds.items():
            invalid.extend(dict(BLEND, **{field: value}) for value in (lower - .001, upper + .001))
        for doc in ([dict(document, brush_blend={"flat": spec}) for spec in invalid] +
                    [dict(document, brush_blend={"unknown": BLEND}),
                     dict(document, brush_blend=[]),
                     dict(document, format="bristle-paint/1", brush_blend={})]):
            with self.subTest(doc=doc):
                if validator is not None:
                    self.assertFalse(validator.is_valid(doc))
                with self.assertRaisesRegex(ValueError, "brush_blend"):
                    config_of(doc)
        self.assertEqual(config_of(dict(document, brush_blend={})), config_of(document))

    def test_invalid_version_and_rate_link_to_the_specific_control(self):
        field = "brush_blend.mixer.transfer_rate"
        lookup = "brush_blend.<name>.transfer_rate"
        with TemporaryDirectory() as folder:
            path = Path(folder)
            journal = path / "invalid.sqlite"
            source = path / "study.json"
            for spec in (dict(BLEND, version=2), dict(BLEND, transfer_rate=2)):
                kit = dict(canvas={"width": 16, "height": 12}, brushes={"mixer": 8}, brush_blend={"mixer": spec})
                source.write_text(json.dumps(dict(kit, format="bristle-paint/2")))
                for kind, supplied in (("setup", json.dumps(kit)), ("study", source)):
                    with self.subTest(version=spec["version"], kind=kind):
                        failure = cli("serve", journal, "--context", "--" + kind, supplied, check=False)
                        self.assertEqual(failure.returncode, 1)
                        self.assertFalse(journal.exists())
                        self.assertIn(f"(field {field})", failure.stderr)
                        recovery = shlex.split(failure.stderr.splitlines()[-1])
                        self.assertEqual(recovery[2:], ["capabilities", "--configuration", kind, "--field", lookup])
                        card = json.loads(cli(*recovery[2:]).stdout)
                        self.assertEqual(card["field"], lookup)
                        self.assertIn("Version 2 only", card["input_schema"]["description"])

    def test_named_blend_is_discoverable_after_setup_export_and_import(self):
        setting = {"feather": BLEND}
        kit = {"canvas": {"width": 68, "height": 40}, "brushes": {"flat": 16, "feather": 18},
               "brush_heads": {"feather": "fan-v1"}, "brush_blend": setting}
        with TemporaryDirectory() as folder:
            journal = Path(folder) / "kit.sqlite"
            ready, catalog, detail, stroke, field = exchange(
                journal, {"op": "capabilities"}, {"op": "capabilities", "brush": "feather"},
                {"op": "capabilities", "operation": "stroke", "brush": "feather"},
                {"op": "capabilities", "configuration": "study", "field": "brush_blend.feather.leading_bias"},
                options=("--setup", json.dumps(kit)),
            )
            self.assertEqual(ready["settings"]["brush_blend"], setting)
            self.assertEqual(catalog["saved_journal"]["brushes"]["feather"]["blend"], BLEND)
            self.assertNotIn("blend", catalog["saved_journal"]["brushes"]["flat"])
            self.assertEqual(detail["settings"]["blend"], BLEND)
            self.assertEqual(detail["head"], "fan-v1")
            self.assertEqual(stroke["blend"], BLEND)
            self.assertEqual(stroke["example"]["brush"], "feather")
            self.assertIn("workable paint", stroke["controls"])
            self.assertNotIn("brush_blend", stroke["input_schema"]["properties"])
            self.assertEqual(field["saved_journal"]["value"], BLEND["leading_bias"])
            export = Path(folder) / "study.json"
            cli("export", journal, export)
            original = json.loads(export.read_bytes())
            self.assertEqual(original["brush_blend"], setting)
            reopened, = exchange(Path(folder) / "import.sqlite", options=("--study", export))
            self.assertEqual(reopened["revision_id"], ready["revision_id"])
            self.assertEqual(reopened["settings"], ready["settings"])

    def test_checkpoint_restores_blend_and_continues_like_cold_replay(self):
        document = coupon()
        document["brushes"]["blend"] = 25
        document["brush_blend"] = {"blend": FRACTIONAL}
        document["actions"] = [
            {"op": "load", "brush": "stamp", "amount": .9, "color": "#425d62", "tracer": 1},
            {"op": "stroke", "brush": "stamp", "points": [[0, 20, 45, .65, 90], [240, 58, 45, .65, 90]]},
        ]
        follow = {"op": "stroke", "id": "blend-first", "brush": "blend", "preview": False,
                  "points": [[0, 35, 44, .8, 50], [210, 81, 44, .8, 50]]}
        with TemporaryDirectory() as folder:
            path, cold_path = (Path(folder) / name for name in ("paint.sqlite", "cold.sqlite"))
            for journal in (path, cold_path):
                paint.new_session(journal, document)
            with closing(paint.Session(path, checkpoint_budget=4 * paint.MIB)) as warm:
                self.assertEqual(warm.checkpoint()["revision"], 2)
            with (closing(paint.Session(path, checkpoint_budget=4 * paint.MIB)) as warm,
                  closing(paint.Session(cold_path, checkpoint_budget=0)) as cold):
                warm.sync()
                cold.sync()
                self.assertEqual(warm.checkpoint_status, {"status": "restored", "revision": 2})
                before = cold.engine.surface("amount")
                warm_reply = warm.handle(follow)
                self.assertEqual(warm_reply["revision"], 3)
                self.assertEqual(warm_reply, cold.handle(follow))
                self.assertNotEqual(cold.engine.surface("amount"), before)
                self.assertEqual(warm.engine.surface("amount"), cold.engine.surface("amount"))
                self.assertEqual(warm.engine.surface("tracer"), cold.engine.surface("tracer"))
                self.assertEqual(warm.engine.pixels(), cold.engine.pixels())


if __name__ == "__main__":
    unittest.main()
