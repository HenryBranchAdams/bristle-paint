"""Discover a guarded trial and keep its returned choice through the public journal."""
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
        _, accepted, repeated, head = serve(self.journal, choice, choice, dict(op="context"))
        self.assertTrue(accepted["ok"], accepted)
        self.assertEqual((accepted["revision"], repeated["revision"], head["revision"]), (2, 2, 2))
        self.assertEqual(repeated, dict(accepted, repeated=True))
        self.assertEqual([entry["op"] for entry in head["recent_actions"]], ["load", "stroke"])

    def test_named_pad_lifts_workable_paint_beside_its_guard(self):
        kit = self.journal.with_suffix(".json")
        kit.write_text(json.dumps(dict(canvas=dict(width=97, height=61), brushes={"sash": 16},
            tools={"linen": dict(kind="pad", width=9, depth=8, capacity=45)})))
        ready, = serve(self.journal, options=("--setup", kit))
        _, catalog = serve(self.journal, ready["discover"])
        brush = self.detail(catalog["implements"]["sash"]["lookup"])
        wall = self.detail(brush["operations"]["preview-stroke"])
        _, donor = serve(self.journal, wall["single_example"])
        _, prepared = serve(self.journal, donor["keep"])
        self.assertEqual(prepared["revision"], 2)

        tool = self.detail(catalog["implements"]["linen"]["lookup"])
        card = self.detail(tool["operations"]["preview-stroke"])
        request = card["example"]
        self.assertGreaterEqual(len(request["variants"]), 2)
        for variant in request["variants"]:
            self.assertEqual([action["tool"] for action in variant["actions"]], ["linen"])
        _, wet, trial, still_empty = serve(self.journal, card["check_passage"], request, dict(op="inventory", tool="linen"))
        self.assertGreater(wet["paint_summary"]["native_mobile_volume"], 0)
        self.assertEqual((trial["revision"], still_empty["load"]), (2, 0))
        self.assertTrue(Path(trial["comparison_image"]).is_file())
        self.assertTrue(Path(trial["overlay_image"]).is_file())
        lift = trial["variants"][0]
        self.assertGreater(lift["trial_stats"]["last_stroke"]["picked_up"], 0)
        self.assertGreater(lift["trial_stats"]["tools"]["linen"]["load"], 0)
        self.assertEqual(lift["guard"], dict(crop=request["guard_crop"], rgb_equal=True,
                                             amount_equal=True, free_surface_um_equal=True))
        _, accepted, charge, head = serve(self.journal, lift["keep"], dict(op="inventory", tool="linen"),
                                           dict(op="context", action_revision=3))
        self.assertEqual(accepted["revision"], 3)
        self.assertEqual(charge["load"], lift["trial_stats"]["tools"]["linen"]["load"])
        self.assertEqual(head["selected_action"]["action"], request["variants"][0]["actions"][0])
