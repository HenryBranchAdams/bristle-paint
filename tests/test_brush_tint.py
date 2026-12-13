"""Exercise saved pressure-release tint through the public configuration and journal."""
from importlib.util import find_spec
import json
from pathlib import Path
import shlex
from tempfile import TemporaryDirectory
import unittest

from test_brush_blend import BLEND
from test_brush_heads import Engine, config_of
from test_painter_setup import exchange
from test_relief_replay import cli
from test_setup_discovery import offline
from bristle_paint.painting import validate_saved_setup


TINT = "pressure-release-v1"
STUDY = {"format": "bristle-paint/2", "canvas": {"width": 16, "height": 12}}


class BrushTint(unittest.TestCase):
    def test_saved_setting_validates_and_empty_is_canonical(self):
        valid = [
            dict(STUDY, brush_tint={"flat": TINT}),
            dict(STUDY, brushes={"mix": 8, "blend": 12},
                 brush_tint={"mix": TINT}, brush_blend={"blend": BLEND}),
            dict(STUDY, brush_tint={}),
        ]
        invalid = [
            dict(STUDY, brush_tint={"flat": "pressure-release-v2"}),
            dict(STUDY, brush_tint={"flat": {"version": 1}}),
            dict(STUDY, brush_tint={"unknown": TINT}),
            dict(STUDY, brush_tint=[]),
            dict(STUDY, format="bristle-paint/1", brush_tint={}),
        ]
        validator = None
        if find_spec("jsonschema"):
            from jsonschema import Draft202012Validator
            validator = Draft202012Validator(offline({"configuration": "study"})["input_schema"])
        for document in valid:
            with self.subTest(document=document):
                if validator is not None:
                    validator.validate(document)
                self.assertEqual(config_of(document).get("brush_tint", {}), document["brush_tint"])
        for document in invalid:
            with self.subTest(document=document):
                if validator is not None:
                    self.assertFalse(validator.is_valid(document))
                with self.assertRaisesRegex(ValueError, "brush_tint"):
                    config_of(document)
        self.assertEqual(config_of(dict(STUDY, brush_tint={})), config_of(STUDY))
        with self.assertRaisesRegex(ValueError, r"brush_tint.flat cannot coexist with brush_blend.flat"):
            config_of(dict(STUDY, brush_tint={"flat": TINT}, brush_blend={"flat": BLEND}))

    def test_prior_named_oil_release_can_resume_without_tint(self):
        old_engine = "eccea26129979e3cc881d3b767b6670d299483ad65d2a3c6a31b836782f2a32b"
        for doc in (
            dict(STUDY, brush_heads={"flat": "oil-flat-v2"}),
            dict(STUDY, brush_blend={"flat": BLEND}),
        ):
            validate_saved_setup(config_of(doc), old_engine)
        with self.assertRaisesRegex(ValueError, "brush_tint unavailable"):
            validate_saved_setup(config_of(dict(STUDY, brush_tint={"flat": TINT})), old_engine)

    def test_pressure_release_tints_later_paint_without_carrying_donor_material(self):
        document = dict(STUDY, seed=2026, canvas={"width": 160, "height": 130},
                        brushes={"donor": 36, "receiver": 36}, brush_heads={"receiver": "oil-flat-v2"},
                        brush_tint={"receiver": TINT}, footprint="cell_integral", pose_sampling="contact_clock")

        def landing(start_pressure, with_donor, single_stroke):
            with Engine(document) as engine:
                if with_donor:
                    engine.apply({"op": "load", "brush": "donor", "amount": .86,
                                  "color": "#425d62", "tracer": 1})
                    engine.apply({"op": "stroke", "brush": "donor", "points": [
                        [0, 30, 41, .75, 90], [160, 130, 41, .75, 90], [180, 141, 41, 0, 90],
                    ]})
                engine.apply({"op": "load", "brush": "receiver", "amount": .56, "color": "#ad6343",
                              "tip_fraction": .3, "coat_fraction": .25})
                crossing = [
                    [0, 80, 22, start_pressure, 0], [30, 80, 35, (start_pressure + .21) / 2, 0],
                    [52, 80, 45, .21, 0], [110, 80, 66, .21, 0], [140, 80, 71, 0, 0],
                ]
                points = [
                    [0, 25, 103, .55, 90], [180, 120, 103, .55, 90], [200, 128, 103, 0, 90],
                ]
                if single_stroke:
                    path = crossing + [[340, 25, 103, 0, 90]] + [[ms + 360, *pose] for ms, *pose in points]
                    engine.apply({"op": "stroke", "brush": "receiver", "points": path})
                else:
                    engine.apply({"op": "stroke", "brush": "receiver", "points": crossing})
                    engine.apply({"op": "wait", "seconds": .2})
                    engine.apply({"op": "stroke", "brush": "receiver", "points": points})
                crop = (44, 91, 62, 24)
                rgb = engine.pixels(crop, albedo=True)[2]
                self.assertGreater(sum(engine.surface("amount", crop)), 0.)
                self.assertEqual(sum(engine.surface("tracer", crop)), 0.)
                self.assertAlmostEqual(engine.stats()["balance_error"], 0., delta=.01)
                return (sum(rgb[0::3]) - sum(rgb[2::3])) / (crop[2] * crop[3])

        for single_stroke in (False, True):
            with self.subTest(single_stroke=single_stroke):
                self.assertAlmostEqual(landing(.21, True, single_stroke), landing(.21, False, single_stroke), delta=1.)
                self.assertLess(landing(.65, True, single_stroke), landing(.65, False, single_stroke) - 15.)

    def test_unsupported_mode_and_conflict_recover_to_the_named_setting(self):
        kit = {"canvas": STUDY["canvas"], "brushes": {"mix": 8}}
        invalid = [
            dict(kit, brush_tint={"mix": "pressure-release-v2"}),
            dict(kit, brush_tint={"mix": TINT}, brush_blend={"mix": BLEND}),
        ]
        with TemporaryDirectory() as folder:
            journal = Path(folder) / "invalid.sqlite"
            source = Path(folder) / "study.json"
            for setup in invalid:
                source.write_text(json.dumps(dict(setup, format=STUDY["format"])))
                for kind, supplied in (("setup", json.dumps(setup)), ("study", source)):
                    with self.subTest(kind=kind, setup=setup):
                        rejected = cli("serve", journal, "--context", "--" + kind, supplied, check=False)
                        self.assertEqual(rejected.returncode, 1, rejected.stderr)
                        self.assertFalse(journal.exists())
                        self.assertIn("(field brush_tint.mix)", rejected.stderr)
                        command = shlex.split(rejected.stderr.splitlines()[-1])
                        self.assertEqual(command[2:], ["capabilities", "--configuration", kind,
                                                       "--field", "brush_tint.<name>"])
                        card = json.loads(cli(*command[2:]).stdout)
                        self.assertEqual(card["input_schema"]["const"], TINT)

    def test_configured_brush_is_discoverable_and_survives_export_import(self):
        settings = {"mix": TINT}
        kit = {"canvas": {"width": 52, "height": 28}, "brushes": {"flat": 12, "mix": 14},
               "brush_tint": settings}
        with TemporaryDirectory() as folder:
            root = Path(folder)
            journal = root / "kit.sqlite"
            ready, catalog, detail, stroke, default_stroke, field = exchange(
                journal, {"op": "capabilities"}, {"op": "capabilities", "brush": "mix"},
                {"op": "capabilities", "operation": "stroke", "brush": "mix"},
                {"op": "capabilities", "operation": "stroke"},
                {"op": "capabilities", "configuration": "study", "field": "brush_tint.mix"},
                options=("--setup", json.dumps(kit)),
            )
            self.assertEqual(ready["settings"]["brush_tint"], settings)
            self.assertEqual(catalog["saved_journal"]["brushes"]["mix"]["tint"], TINT)
            self.assertNotIn("tint", catalog["saved_journal"]["brushes"]["flat"])
            self.assertEqual(detail["settings"]["tint"], TINT)
            self.assertIn("without picking up", detail["charge"])
            self.assertEqual(stroke["tint"], TINT)
            self.assertIn("tint the brush's retained charge", stroke["controls"])
            self.assertNotIn("brush_tint", stroke["input_schema"]["properties"])
            self.assertNotIn("tint", default_stroke)
            self.assertEqual(field["saved_journal"]["value"], TINT)
            study = root / "export.json"
            cli("export", journal, study)
            self.assertEqual(json.loads(study.read_bytes())["brush_tint"], settings)
            imported, = exchange(root / "import.sqlite", options=("--study", study))
            self.assertEqual(ready["revision_id"], imported["revision_id"])
            self.assertEqual(ready["settings"], imported["settings"])


if __name__ == "__main__":
    unittest.main()
