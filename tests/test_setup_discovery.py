"""Plan a fresh oil kit and recognize it when reopening the journal."""
import json
from importlib.util import find_spec
from pathlib import Path
import shlex
from tempfile import TemporaryDirectory
from typing import Any
import unittest

from test_painter_setup import exchange
from test_relief_replay import cli


def offline(request: dict[str, str], journal: Path | None = None) -> dict[str, Any]:
    args: list[str | Path] = [] if journal is None else [journal]
    for key, value in request.items():
        if key != "op":
            args.extend(("--" + key, value))
    card: dict[str, Any] = json.loads(cli("capabilities", *args).stdout)
    return card


class SetupDiscovery(unittest.TestCase):
    @unittest.skipUnless(find_spec("jsonschema"), "requires the evaluation environment's jsonschema")
    def test_omitted_kit_brushes_reserve_the_starter_names(self):
        from jsonschema import Draft202012Validator

        schema = offline({"configuration": "setup"})["input_schema"]
        validator = Draft202012Validator(schema)
        pad = dict(kind="pad", width=4, depth=4, capacity=4)
        blend = dict(version=1, span=1, length=.7, travel_gain=.7, falloff=2, leading_bias=.2)
        cases = [
            ({"brush_profiles": {"rake": "firm-sparse-v1"}}, False),
            ({"tools": {"flat": pad}}, False),
            ({"brush_heads": {"missing": "round-v1"}}, False),
            ({"brush_heads": {"flat": "round-v1"}}, True),
            ({"brushes": {"petal": 8}, "brush_heads": {"petal": "filbert-v1"}}, True),
            ({"brush_blend": {"missing": blend}}, False),
            ({"brush_blend": {"flat": blend}}, True),
            ({"brush_profiles": {"flat": "firm-sparse-v1"}, "tools": {"lift": pad}}, True),
            ({"brushes": {"rake": 8}, "brush_profiles": {"rake": "firm-sparse-v1"}, "tools": {"flat": pad}}, True),
        ]
        with TemporaryDirectory() as folder:
            for i, (kit, supported) in enumerate(cases):
                with self.subTest(kit=kit):
                    kit = dict(kit, canvas={"width": 16, "height": 12})
                    journal = Path(folder) / f"kit-{i}.sqlite"
                    opened = cli("serve", journal, "--context", "--setup", json.dumps(kit), check=False)
                    self.assertEqual(opened.returncode, 0 if supported else 1, opened.stderr)
                    self.assertEqual(validator.is_valid(kit), supported)

    def test_follow_catalog_to_a_fresh_kit_then_reopen_its_named_implements(self):
        catalog = json.loads(cli("capabilities").stdout)
        studio = catalog["fresh_study"]["studio_setup"]
        lookup = studio["describe"]
        card = offline(lookup)
        args = shlex.split(studio["describe_command"])
        self.assertEqual(args[:3], ["python3", "paint.py", "capabilities"])
        self.assertEqual(json.loads(cli(*args[2:]).stdout), card)
        self.assertEqual(card["input_schema"]["$schema"], "https://json-schema.org/draft/2020-12/schema")
        kit = card["example"]
        self.assertIn("detail", kit["brush_profiles"])
        self.assertIn("brayer", {tool["kind"] for tool in kit["tools"].values()})
        self.assertNotEqual([kit["canvas"]["width"], kit["canvas"]["height"]], [600, 300])
        with TemporaryDirectory() as tmp:
            journal = Path(tmp) / "panel.sqlite"
            created, = exchange(journal, options=("--setup", json.dumps(kit)))
            reopened, live_directory = exchange(journal, created["discover"])
            self.assertEqual(reopened["revision_id"], created["revision_id"])
            installed = live_directory["saved_journal"]
            self.assertEqual(installed["canvas_px"], [kit["canvas"]["width"], kit["canvas"]["height"]])
            self.assertEqual(installed["brushes"]["detail"], {"width": kit["brushes"]["detail"],
                                                               "profile": kit["brush_profiles"]["detail"]})
            for name, tool in kit["tools"].items():
                with self.subTest(name=name):
                    for key, value in tool.items():
                        self.assertEqual(installed["tools"][name][key], value)
            _, live_card = exchange(journal, live_directory["fresh_study"]["studio_setup"]["describe"])
            self.assertTrue(live_card.pop("ok"), live_card)
            self.assertEqual(live_card, card)
            self.assertEqual(offline(lookup, journal), card)

    def test_named_heads_survive_setup_export_and_focused_brush_lookups(self):
        kit = {"canvas": {"width": 48, "height": 24},
               "brushes": {"point": 8, "petal": 12, "teeth": 16, "feather": 20, "needle": 6, "ribbon": 12, "turn": 12, "plain": 8},
               "brush_heads": {"point": "round-v1", "petal": "filbert-v1", "teeth": "rake-v1", "feather": "fan-v1",
                               "needle": "liner-v1", "ribbon": "oil-flat-v1", "turn": "oil-flat-v2"},
               "brush_profiles": {"petal": "compliant-dense-v1"}}
        with TemporaryDirectory() as folder:
            journal, study = Path(folder) / "heads.sqlite", Path(folder) / "study.json"
            ready, = exchange(journal, options=("--setup", json.dumps(kit)))
            _, directory = exchange(journal, ready["discover"])
            self.assertEqual(ready["settings"]["brush_heads"], kit["brush_heads"])
            self.assertNotIn("head", directory["saved_journal"]["brushes"]["plain"])
            self.assertEqual(directory["implements"]["plain"]["family"], "flat")
            for name, head in kit["brush_heads"].items():
                with self.subTest(name=name):
                    expected_family = {"point": "round", "petal": "filbert", "teeth": "rake", "feather": "fan",
                                       "needle": "liner", "ribbon": "oil-flat", "turn": "oil-flat"}[name]
                    saved = directory["saved_journal"]["brushes"][name]
                    self.assertEqual(saved, {"width": kit["brushes"][name], "head": head,
                                             "profile": kit["brush_profiles"].get(name)})
                    overview = directory["implements"][name]
                    self.assertEqual((overview["family"], overview["head"]), (expected_family, head))
                    card = offline(overview["lookup"], journal)
                    self.assertEqual(card["settings"], saved)
                    for op in ("load", "stroke", "trace", "carry"):
                        self.assertIn(op, card["operations"])
                    stroke = offline(card["operations"]["stroke"], journal)
                    self.assertEqual((stroke["head"], stroke["family"]), (head, expected_family))
            cli("export", journal, study)
            self.assertEqual(json.loads(study.read_bytes())["brush_heads"], kit["brush_heads"])

    def test_every_compact_setting_is_reachable_with_family_specific_limits(self):
        # Independent inventory of inputs accepted by --setup.
        children = {
            "": {"canvas", "brushes", "brush_heads", "brush_profiles", "brush_blend", "brush_tint", "tools", "oil_film_response", "wet_rework", "optical_depth_scale", "coat_extinction"},
            "canvas": {"width", "height", "origin", "paper", "resolution_scale", "smooth_ground", "preserve_physical_size"},
            "canvas.origin": {"0", "1"},
            "brushes": {"<name>"}, "brush_profiles": {"<name>"}, "brush_heads": {"<name>"},
            "brush_blend": {"<name>"}, "brush_tint": {"<name>"},
            "brush_blend.<name>": {"version", "span", "length", "travel_gain", "falloff", "leading_bias", "transfer_rate"},
            "tools": {"knife", "pad", "sponge", "brayer"},
            "tools.knife": {"kind", "width", "depth", "capacity", "profile", "profile_version", "profile_flex_um"},
            "tools.pad": {"kind", "width", "depth", "capacity", "pickup_allocation"},
            "tools.sponge": {"kind", "width", "depth", "capacity", "pattern_seed"},
            "tools.brayer": {"kind", "width", "capacity", "rolling"},
            "tools.brayer.rolling": {"version", "radius_px", "sectors", "compliance_um"},
        }
        root = offline({"configuration": "setup"})
        cards = {"": root}
        with TemporaryDirectory() as tmp:
            journal = Path(tmp) / "fields.sqlite"
            exchange(journal, options=("--setup", '{"canvas":{"width":8,"height":8}}'))
            for parent, names in children.items():
                paths = {f"{parent}.{name}" if parent else name for name in names}
                links = cards[parent]["fields"]
                self.assertEqual(set(links), paths)
                _, *focused = exchange(journal, *links.values())
                for path, card in zip(links, focused, strict=True):
                    self.assertTrue(card["ok"], card)
                    self.assertEqual(card["field"], path)
                    self.assertTrue(card["input_schema"]["description"])
                    self.assertTrue(card["omission"])
                    self.assertIn("example", card)
                    self.assertEqual(card["lifecycle"], root["lifecycle"])
                    cards[path] = card
        self.assertEqual(root["input_schema"]["additionalProperties"], False)
        for path, bounds in {
                "canvas.width": ("integer", 1, 4096), "canvas.height": ("integer", 1, 4096),
                "brushes.<name>": ("number", 1, 1024), "tools.knife.width": ("number", 4, 1024),
                "tools.pad.depth": ("number", 4, 1024), "tools.brayer.width": ("integer", 1, 160),
                "tools.brayer.rolling.radius_px": ("number", 1, 128),
                "tools.brayer.rolling.sectors": ("integer", 2, 256),
                "tools.brayer.rolling.compliance_um": ("number", 1, 1000),
                "tools.sponge.capacity": ("number", 1e-6, 1e6),
                "tools.sponge.pattern_seed": ("integer", 0, 4294967295)}.items():
            with self.subTest(path=path):
                schema = cards[path]["input_schema"]
                self.assertEqual((schema["type"], schema["minimum"], schema["maximum"]), bounds)
        self.assertEqual(cards["canvas.width"]["input_schema"]["default"], 600)
        self.assertEqual(cards["canvas.paper"]["input_schema"]["default"], "#f1e9d9")
        self.assertEqual(cards["brushes"]["input_schema"]["default"], {"flat": 60})
        self.assertEqual(cards["tools.sponge.pattern_seed"]["input_schema"]["default"], 1)
        self.assertEqual(set(cards["tools.brayer"]["input_schema"]["required"]), {"kind", "width", "capacity", "rolling"})
        self.assertFalse(cards["tools.brayer"]["input_schema"]["additionalProperties"])
        self.assertEqual(offline(root["fields"]["canvas"])["input_schema"], cards["canvas"]["input_schema"])

    def test_rejected_kit_points_to_the_correct_field_before_creation(self):
        roller = offline({"configuration": "setup", "field": "tools.brayer"})["example"]
        with TemporaryDirectory() as tmp:
            journal = Path(tmp) / "boundary.sqlite"
            kit = {"canvas": {"width": 22, "height": 11}, "tools": {"press": dict(roller, width=160)}}
            _, installed = exchange(journal, {"op": "capabilities"}, options=("--setup", json.dumps(kit)))
            self.assertEqual(installed["saved_journal"]["tools"]["press"]["width"], 160)
            invalid = Path(tmp) / "invalid.sqlite"
            for passed, field, route in [
                    ({"tools": {"press": dict(roller, depth=5)}}, "tools.press.depth", ("setup", "tools.brayer")),
                    ({"tools": {"press": dict(roller, width=160.0)}}, "tools.press.width", ("setup", "tools.brayer.width")),
                    ({"tools": {"press": dict(roller, rolling={})}}, "tools.press.rolling.version",
                     ("setup", "tools.brayer.rolling.version")),
                    ({"brush_profiles": {"absent": "firm-sparse-v1"}}, "brush_profiles.absent", ("setup", "brush_profiles")),
                    ({"brush_heads": {"absent": "round-v1"}}, "brush_heads.absent", ("setup", "brush_heads")),
                    ({"brush_heads": {"flat": "pointed"}}, "brush_heads.flat", ("setup", "brush_heads.<name>")),
                    ({"brush_blend": {"flat": {"version": 1}}}, "brush_blend.flat.span", ("setup", "brush_blend.<name>.span")),
                    ({"canvas": {"paper": "purple"}}, "canvas.paper", ("setup", "canvas.paper")),
                    ({"open_seconds": 9}, "open_seconds", ("study", "open_seconds"))]:
                with self.subTest(field=field):
                    error = cli("serve", invalid, "--setup", json.dumps(passed), check=False)
                    self.assertEqual(error.returncode, 1)
                    self.assertIn(field, error.stderr)
                    self.assertFalse(invalid.exists())
                    command = shlex.split(error.stderr.splitlines()[-1])
                    self.assertEqual(command[:3], ["python3", "paint.py", "capabilities"])
                    correction = json.loads(cli(*command[2:]).stdout)
                    self.assertEqual((correction["configuration"], correction["field"]), route)
            study = Path(tmp) / "study.json"
            study.write_text(json.dumps({"format": "bristle-paint/2", "canvas": {"width": 22, "height": 11},
                                         "open_seconds": 9, "actions": []}))
            accepted, = exchange(invalid, options=("--study", study))
            self.assertEqual(accepted["settings"]["open_seconds"], 9)

    def test_failed_guidance_lookup_returns_a_runnable_correction(self):
        with TemporaryDirectory() as tmp:
            journal = Path(tmp) / "live.sqlite"
            bad_requests = [
                {"op": "capabilities", "configuration": "setup", "field": "tools.brayer.depth"},
                {"op": "capabilities", "configuration": "setup", "field": "open_seconds"},
                {"op": "capabilities", "configuration": "setup", "field": [1]},
                {"op": "capabilities", "field": "canvas"},
            ]
            ready, *errors = exchange(journal, *bad_requests, options=("--setup", '{"canvas":{"width":8,"height":8}}'))
            self.assertTrue(all(not row["ok"] and row["reason"] for row in errors), errors)
            self.assertEqual([row["field"] for row in errors], ["tools.brayer.depth", "open_seconds", "field", "field"])
            _, family, drying, root, root_again = exchange(journal, *(row["recover"] for row in errors))
            self.assertEqual(family["field"], "tools.brayer")
            self.assertEqual((drying["configuration"], drying["field"]), ("study", "open_seconds"))
            self.assertEqual(root, root_again)
            self.assertEqual(root["configuration"], "setup")
            for path in ("tools.brayer.depth", "open_seconds"):
                rejected = cli("capabilities", "--configuration", "setup", "--field", path, check=False)
                self.assertEqual(rejected.returncode, 1)
                self.assertIn(path, rejected.stderr)
                correction = shlex.split(rejected.stderr.splitlines()[-1])
                self.assertEqual(cli(*correction[2:]).returncode, 0)
            self.assertEqual(ready["revision_id"], exchange(journal)[0]["revision_id"])

    @unittest.skipUnless(find_spec("jsonschema"), "requires the evaluation environment's jsonschema")
    def test_setup_schema_validates_the_example_and_conditional_tool_inputs(self):
        from jsonschema import Draft202012Validator

        card = offline({"configuration": "setup"})
        schema = card["input_schema"]
        Draft202012Validator.check_schema(schema)
        validator = Draft202012Validator(schema)
        valid: dict[str, Any]
        for valid in ({}, card["example"], {"tools": {}}, {"canvas": {"origin": [-9, 7]}}):
            validator.validate(valid)
        knife = card["example"]["tools"]["blade"]
        roller = card["example"]["tools"]["roller"]
        for rejected in ({"brushes": {"bad name": 12}}, {"open_seconds": 9},
                         {"tools": {"a": dict(knife, profile="card", profile_flex_um=45)}},
                         {"tools": {"a": {k: v for k, v in knife.items() if k != "profile"}}},
                         {"tools": {"a": dict(roller, depth=4)}},
                         {"tools": {"a": dict(roller, width=1.5)}}):
            with self.subTest(rejected=rejected):
                self.assertFalse(validator.is_valid(rejected))
