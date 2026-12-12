"""Discover a guarded trial and keep its returned choice through the public journal."""
from importlib.util import find_spec
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from test_operation_directory import serve
from test_relief_replay import cli


class PreviewDiscovery(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.journal = Path(folder.name) / "paint.sqlite"

    def detail(self, lookup):
        _, card = serve(self.journal, lookup)
        self.assertTrue(card.pop("ok"), card)
        options = [arg for name, value in lookup.items() if name != "op" for arg in ("--" + name, value)]
        self.assertEqual(json.loads(cli("capabilities", self.journal, *options).stdout), card)
        return card

    def test_blank_oil_single_trial_and_returned_keep_reach_zero_two_two(self):
        ready, = serve(self.journal)
        _, catalog = serve(self.journal, ready["discover"])
        keep = self.detail(catalog["directory"]["keep-preview"]["lookup"])
        preview = self.detail(keep["trial_lookup"])
        request = preview["single_example"]
        self.assertEqual([action["op"] for action in request["actions"]], ["load", "stroke"])
        self.assertIn("smooth", request["actions"][-1]["path"])
        _, trial, untouched = serve(self.journal, request, dict(op="context"))
        self.assertTrue(trial["ok"], trial)
        self.assertEqual((untouched["revision"], trial["revision_id"]), (0, ready["revision_id"]))
        self.assertGreater(trial["trial_stats"]["last_stroke"]["deposited"], 0)
        self.assertGreater(trial["rgb_change"]["changed_sites"], 0)
        self.assertTrue(Path(trial["before_image"]).is_file())
        self.assertTrue(Path(trial["image"]).is_file())
        choice = trial["keep"]
        self.assertNotIn("example", keep)
        self.assertEqual(keep["input_schema"]["properties"].keys(), {"op", "token"})
        self.assertEqual(choice.keys(), {"op", "token"})
        _, accepted, repeated, head = serve(self.journal, choice, choice, dict(op="context", action_revision=2))
        self.assertTrue(accepted["ok"], accepted)
        self.assertEqual((accepted["revision"], repeated["revision"], head["revision"]), (2, 2, 2))
        self.assertEqual(repeated, dict(accepted, repeated=True))
        self.assertEqual([entry["op"] for entry in head["recent_actions"]], ["load", "stroke"])
        self.assertIn("points", head["selected_action"]["action"])

    def test_named_pad_lifts_workable_paint_beside_its_guard(self):
        kit = self.journal.with_suffix(".json")
        kit.write_text(json.dumps(dict(canvas=dict(width=97, height=61), brushes={"sash": 16},
            tools={"linen": dict(kind="pad", width=9, depth=8, capacity=45)})))
        ready, = serve(self.journal, options=("--setup", kit))
        _, catalog = serve(self.journal, ready["discover"])
        brush = self.detail(catalog["implements"]["sash"]["lookup"])
        wall = self.detail(brush["operations"]["preview-stroke"])
        passage = wall["single_example"]
        # Begin in the neighboring crop, then lay paint through the pad's working area.
        passage["actions"][-1] = dict(op="stroke", brush="sash", points=[
            [0, 3, 3, .8, 90], [120, 24.25, 30.5, .6, 80], [320, 48.5, 30.5, .6, 90], [400, 72.75, 30.5, 0, 105],
        ])
        _, donor = serve(self.journal, passage)
        _, prepared = serve(self.journal, donor["keep"])
        self.assertEqual(prepared["revision"], 2)

        tool = self.detail(catalog["implements"]["linen"]["lookup"])
        card = self.detail(tool["operations"]["preview-stroke"])
        request = card["example"]
        self.assertGreaterEqual(len(request["variants"]), 2)
        for variant in request["variants"]:
            self.assertEqual([action["tool"] for action in variant["actions"]], ["linen"])
        read_guard = dict(op="observe", crop=request["guard_crop"], paint_summary=True)
        _, wet, neighbor, trial, still_empty = serve(self.journal, card["check_passage"], read_guard,
                                                     request, dict(op="inventory", tool="linen"))
        self.assertGreater(wet["paint_summary"]["native_mobile_volume"], 0)
        self.assertGreater(neighbor["paint_summary"]["native_volume"], 0)
        protected_rgb = Path(neighbor["image"]).read_bytes()
        self.assertEqual((trial["revision"], still_empty["load"]), (2, 0))
        self.assertTrue(Path(trial["comparison_image"]).is_file())
        self.assertTrue(Path(trial["overlay_image"]).is_file())
        lift = trial["variants"][0]
        self.assertGreater(lift["trial_stats"]["last_stroke"]["picked_up"], 0)
        self.assertGreater(lift["trial_stats"]["tools"]["linen"]["load"], 0)
        self.assertEqual(lift["guard"], dict(crop=request["guard_crop"], rgb_equal=True,
                                             amount_equal=True, free_surface_um_equal=True))
        _, accepted, charge, head, after_keep = serve(self.journal, lift["keep"], dict(op="inventory", tool="linen"),
                                                      dict(op="context", action_revision=3), read_guard)
        self.assertEqual(accepted["revision"], 3)
        for field in ("native_volume", "positive_cells", "mean_thickness_um", "peak_thickness_um"):
            self.assertEqual(after_keep["paint_summary"][field], neighbor["paint_summary"][field], field)
        self.assertEqual(Path(after_keep["image"]).read_bytes(), protected_rgb)
        self.assertEqual(charge["load"], lift["trial_stats"]["tools"]["linen"]["load"])
        self.assertEqual(head["selected_action"]["action"], request["variants"][0]["actions"][0])
        # The second, unkept pressure choice is now based on a superseded wet passage.
        _, stale, after = serve(self.journal, trial["variants"][1]["keep"], dict(op="inventory", tool="linen"))
        self.assertEqual(after, charge)
        self.assertFalse(stale["ok"])
        self.assertEqual((stale["reason"], stale["field"]), ("stale_preview", "token"))
        self.assertEqual(stale["retry_preview"]["actions"], request["variants"][1]["actions"])
        _, current, fresh = serve(self.journal, stale["recover"], stale["retry_preview"])
        self.assertTrue(fresh["ok"], fresh)
        self.assertEqual((current["revision_id"], fresh["revision_id"]), (accepted["revision_id"], accepted["revision_id"]))
        self.assertNotEqual(fresh["keep"], trial["variants"][1]["keep"])
        self.assertIn("guard_crop", stale["retry_note"])
        guarded = dict(request, if_revision=2, if_revision_id=prepared["revision_id"])
        _, expired, wrong_parent = serve(self.journal, guarded, dict(guarded, if_revision=3))
        for error, field in ((expired, "if_revision"), (wrong_parent, "if_revision_id")):
            self.assertEqual((error["reason"], error["field"]), ("stale_revision", field))
            self.assertEqual(error["retry_preview"], request)
            _, current, retried, still = serve(self.journal, error["recover"], error["retry_preview"],
                                               dict(op="inventory", tool="linen"))
            self.assertEqual(current["revision"], 3)
            self.assertTrue(retried["variants"][1]["guard"]["amount_equal"])
            self.assertEqual(still, charge)

    @unittest.skipUnless(find_spec("jsonschema"), "requires the evaluation environment's jsonschema")
    def test_trial_inputs_match_single_and_named_requests_in_this_kit(self):
        from jsonschema import Draft202012Validator

        kit = self.journal.with_suffix(".json")
        roller = dict(kind="brayer", width=5, capacity=30, rolling=dict(version=1, radius_px=3,
                                                                       sectors=8, compliance_um=100))
        tools: dict[str, dict] = {name: dict(kind=kind, width=8, depth=7, capacity=30)
                 for name, kind in (("linen", "pad"), ("blade", "knife"), ("foam", "sponge"))}
        tools["wheel"] = roller
        kit.write_text(json.dumps(dict(canvas=dict(width=48, height=35), brushes={"sash": 8},
                                       tools=tools)))
        ready, = serve(self.journal, options=("--setup", kit))
        card = self.detail(dict(op="capabilities", operation="preview-stroke"))
        schema = card["input_schema"]
        Draft202012Validator.check_schema(schema)
        validator = Draft202012Validator(schema)
        self.assertEqual(schema["properties"].keys(), {"op", "actions", "variants", "overlay", "crop", "light",
                                                       "guard_crop", "if_revision", "if_revision_id"})
        self.assertTrue({"revision", "revision_id", "crop", "before_image", "paint_before", "comparison_image",
                         "variants", "overlay_image", "image", "rgb_change", "paint_after", "guard", "trial_stats",
                         "keep"} <= card["result_fields"].keys())
        base = dict(op="preview-stroke")
        mark = dict(op="stroke", brush="sash",
                    path=dict(polyline=[[4, 12], [27, 12]], duration_ms=35, pressure=[[0, 1], [1, 0]]))
        load = dict(op="load", brush="sash", color="#9ad401", tracer=.5, donor_color="#5190a0",
                    tip_fraction=.7, coat_fraction=.1, range=[.2, .9], feather=.1)
        wipe = dict(op="wipe", tool="linen", fraction=.5)
        roll_load = dict(op="load", tool="wheel", color="#ad6343", amount=.7, sectors=[7, 8])
        light = dict(azimuth_deg=-360, elevation_deg=90, ambient=1)
        single = dict(base, actions=[load, wipe, roll_load, mark], overlay=True, crop=[0, 0, 20, 20],
                      light=light, guard_crop=[47, 34, 1, 1],
                      if_revision=0, if_revision_id=ready["revision_id"])
        variants = [dict(label=label, actions=[mark]) for label in ["one", "two", "three", "four"]]
        valid = [single, dict(base, variants=variants), dict(base, actions=[mark], crop=None, guard_crop=None,
                                                             light=None, if_revision=None, if_revision_id=None)]
        invalid = [base, dict(single, variants=variants), dict(base, actions=[]), dict(base, actions=[load]),
                   dict(base, actions=[mark, mark]), dict(base, actions=[dict(op="wait", seconds=0), mark]),
                   dict(base, variants=[]), dict(base, variants=variants + [dict(label="five", actions=[mark])]),
                   dict(base, variants=[variants[0], variants[0]]), dict(base, variants=[dict(label=" ", actions=[mark])]),
                   dict(base, variants=[dict(variants[0], crop=single["crop"])]), dict(base, variants=[dict(actions=[mark])]),
                   dict(base, actions=[dict(load, amount=.5, volume_mm3=.1), mark]),
                   dict(base, actions=[dict(roll_load, sectors=[7, 9]), mark]),
                   dict(base, actions=[dict(wipe, range=[0, 1]), mark]), dict(base, actions=[dict(mark, id="direct")]),
                   dict(base, actions=[dict(mark, points=[[0, 4, 12, 1, 70]])]),
                   dict(single, light=dict(light, ambient=1.01)), dict(single, crop=[48, 0, 1, 1]),
                   dict(single, guard_crop=[0, 0, 1, 0]), dict(single, overlay=1), dict(single, if_revision=-1)]
        for cases, accepted in ((valid, True), (invalid, False)):
            _, *replies = serve(self.journal, *cases)
            for request, result in zip(cases, replies, strict=True):
                with self.subTest(request=request):
                    self.assertEqual(validator.is_valid(request), accepted)
                    self.assertEqual(result["ok"], accepted, result)
        for name in tools:
            scoped = self.detail(dict(op="capabilities", operation="preview-stroke", tool=name))
            scoped_schema = Draft202012Validator(scoped["input_schema"])
            examples = [scoped["single_example"], scoped["example"]]
            _, *outcomes = serve(self.journal, *examples)
            for example, outcome in zip(examples, outcomes, strict=True):
                validator.validate(example)
                scoped_schema.validate(example)
                self.assertTrue(outcome["ok"], outcome)

    def test_nested_rejections_point_to_the_trial_field_and_a_usable_lookup(self):
        kit = self.journal.with_suffix(".json")
        kit.write_text(json.dumps(dict(canvas=dict(width=64, height=36), brushes={"sash": 8},
            tools={"cloth": dict(kind="pad", width=6, depth=5, capacity=30)})))
        serve(self.journal, options=("--setup", kit))
        bare = dict(op="stroke", brush="sash", points=[[0, 12, 10, 1, 90]])
        trial = dict(op="preview-stroke", actions=[bare])
        variant = dict(label="first", actions=[bare])
        def compare(*variants):
            return dict(op="preview-stroke", variants=variants)

        cases = [
            (dict(trial, actions=[dict(bare, id="direct")]), "actions[0].id"),
            (compare(variant, dict(label="pad", actions=[dict(op="load", tool="cloth", color="#8a4100"), bare])),
             "variants[1].actions[0].tool"),
            (compare(dict(label="bad", actions=[dict(bare, path={})])), "variants[0].actions[0].path"),
            (dict(trial, actions=[dict(op="wait", seconds=0), bare]), "actions[0].op"),
            (compare(variant, dict(label="first", actions=[dict(bare, tool="cloth")])), "variants[1].label"),
            (compare(dict(variant, typo=1)), "variants[0].typo"),
            (dict(trial, guard_crop=[2, 2, 0, 3]), "guard_crop[2]"),
            (dict(trial, light=dict(azimuth_deg=12, elevation_deg=35, ambient=3)), "light.ambient"),
            (dict(trial, overlay=1), "overlay"),
            (dict(trial, if_revision=-1), "if_revision"),
            (dict(op="keep-preview", token="abc"), "token"),
            (dict(op="keep-preview", token="f" * 64), "token"),
        ]
        _, before, *errors, after = serve(self.journal, dict(op="inventory", tool="cloth"),
                                          *(request for request, _ in cases), dict(op="inventory", tool="cloth"))
        self.assertEqual(before, after)
        _, *lookups = serve(self.journal, *(error["recover"] for error in errors))
        for (_, field), error, card in zip(cases, errors, lookups, strict=True):
            with self.subTest(field=field):
                self.assertFalse(error["ok"])
                self.assertEqual(error.get("field"), field)
                self.assertTrue(error["error"])
                self.assertTrue(error["reason"])
                self.assertTrue(card["ok"], card)
                self.assertIn(card["operation"], ("preview-stroke", "keep-preview"))
                self.assertNotIn("retry_preview", error)
