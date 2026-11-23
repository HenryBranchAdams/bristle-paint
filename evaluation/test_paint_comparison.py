from copy import deepcopy
import json
import unittest

import evaluate as ev
from paint_comparison import pair_cases, read_protocol, verified_file


class ControlledSpecimens(unittest.TestCase):
    def setUp(self):
        self.v2 = read_protocol(2)

    def documents(self, name):
        return [json.loads(verified_file(ev.ROOT, arm["source"], arm["source_sha256"]).read_bytes())
                for arm in self.v2["operations"][name]["arms"]]

    def test_v1_excludes_controlled_cases(self):
        v1 = read_protocol()
        self.assertIsNone(v1["operations"]["ground"]["bristle"])
        self.assertIsNone(v1["operations"]["layer-order"]["bristle"])
        self.assertEqual(pair_cases(v1), {})
        self.assertEqual(len(pair_cases(self.v2)), 4)
        self.assertTrue(pair_cases(self.v2).keys().isdisjoint(
            case["id"] for case in ev.cases_for("visual-corpus")))

    def test_ground_changes_only_sampled_plane(self):
        smooth, prepared = self.documents("ground")
        smooth_inputs, prepared_inputs = deepcopy(smooth), deepcopy(prepared)
        for doc in (smooth_inputs, prepared_inputs):
            ground = doc["canvas"]["ground_map"]
            del ground["height_um_f32le"]
            del ground["sample_id"]
        self.assertEqual(smooth_inputs, prepared_inputs)
        self.assertNotEqual(smooth["canvas"]["ground_map"], prepared["canvas"]["ground_map"])

    def test_order_swaps_fixed_passes_and_retains_reset(self):
        thick_base, thin_base = self.documents("layer-order")
        first, second = thick_base.pop("actions"), thin_base.pop("actions")
        self.assertEqual(thick_base, thin_base)
        self.assertEqual(first[:2], second[4:])
        self.assertEqual(first[4:], second[:2])
        self.assertEqual(first[2:4], second[2:4])
        self.assertEqual(first[2]["op"], "wipe")
        self.assertEqual(first[3], {"op": "wait", "seconds": 105})
        self.assertGreater(first[0]["mass_mg"], second[0]["mass_mg"])
