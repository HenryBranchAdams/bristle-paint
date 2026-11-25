import unittest
from unittest.mock import patch

import numpy as np
from oil_review import oil_lift
from oil_study import drawdown, minimum_body_rate, opacity


class OilReview(unittest.TestCase):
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
