import unittest
from unittest.mock import patch

import numpy as np
from oil_review import oil_lift
from oil_study import drawdown, minimum_body_rate, opacity
from lift_transfers import EVENT, measure_region, trace_lift


class OilReview(unittest.TestCase):
    def test_transfer_regions_count_arrivals_and_pickups_separately(self):
        events = np.array([(14., 3., 0., 0, 0, 1, 2, 4, -1),
                           (20., 2., 0., 1, 0, 3, 3, 0, 1)], dtype=EVENT)
        region = np.ones((1, 2), dtype=bool)
        result = measure_region(events, region, np.array([[10., 20.]]), .01, .002)
        self.assertEqual(result["sites_with_direct_deposit"], 1)
        self.assertEqual(result["hairs_in_deposit_events"], 2)
        self.assertEqual(result["mean_deposit_time_ms"], 14.)
        self.assertAlmostEqual(result["transfers_mm3"]["between_hairs"], .006)
        self.assertAlmostEqual(result["transfers_mm3"]["pickup"], .004)
        self.assertAlmostEqual(result["final_film_mm3"], .0003)
        empty = measure_region(events, ~region, np.zeros((1, 2)), .01, .002)
        self.assertEqual(empty["hairs_in_deposit_events"], 0)
        self.assertIsNone(empty["mean_deposit_time_ms"])

    def test_film_trace_preserves_height_color_and_both_following_prints(self):
        flick = next(oil_lift.registered_flicks())
        regular, traced = flick.replay(), trace_lift(flick, .12)
        for a, b in zip(regular[:3], traced[:3], strict=True):
            np.testing.assert_array_equal(a, b)
        ledger = dict(traced[3])
        regions = ledger.pop("terminal_transfers")
        self.assertEqual(regular[3], ledger)
        self.assertEqual(sum(region["sites"] for region in regions.values()), int(flick.areas["terminal"].sum()))
        self.assertGreater(regions["extra_paint"]["transfers_mm3"]["foot"], 0.)

    def test_withdrawal_preserves_all_other_inputs_and_archived_gesture(self):
        flick = next(oil_lift.registered_flicks())
        with patch.object(oil_lift, "paint") as paint:
            flick.replay(load=.55, release_exponent=2.)
            doc, charge, motion, size, receivers = paint.call_args.args
            self.assertEqual(size, flick.photo.size)
            self.assertIs(doc, flick.doc)
            self.assertIs(receivers, flick.receivers)
            self.assertEqual(charge, dict(flick.charge, amount=.55))
            self.assertEqual(flick.charge["amount"], .86)
            changed = False
            for source, adjusted in zip(flick.stroke["points"], motion["points"], strict=True):
                self.assertEqual(source[:3] + source[4:], adjusted[:3] + adjusted[4:])
                if source[0] <= flick.start:
                    self.assertEqual(source[3], adjusted[3])
                else:
                    self.assertLessEqual(adjusted[3], source[3])
                    changed |= adjusted[3] < source[3]
            self.assertTrue(changed)
            flick.replay()
            self.assertIs(paint.call_args.args[2], flick.stroke)

    def test_drawdown_and_body_anchors(self):
        card = drawdown()
        self.assertLess(max(card["dark_held_abs_error_rb"]), 6.)
        flick = next(oil_lift.registered_flicks())
        height = 30.
        matched_rate = minimum_body_rate(flick, height)
        endpoint = flick.paper + flick.axis/opacity(height, matched_rate)
        np.testing.assert_allclose(endpoint.max(), 255.)
        np.testing.assert_allclose(flick.contrast((endpoint-flick.paper)*opacity(height, matched_rate)), 1.)
        np.testing.assert_equal(opacity(0, matched_rate), 0.)
