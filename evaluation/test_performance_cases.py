import unittest

import performance_cases as perf


class PerformanceReceipts(unittest.TestCase):
    def test_median_and_mad(self):
        self.assertEqual(perf.summary([0.01, 0.02, 1.0]), dict(n=3, median=.02, mad=.01, min=.01, max=1.0))

    def test_missing_repeat(self):
        with self.assertRaisesRegex(ValueError, "incomplete"):
            perf.validate({"repeats":[]}, {"samples":3})

    def test_environment_and_output_checks(self):
        a = dict(dependencies={"numpy":"1"}, repeats=[dict(image_sha256="a")])
        old = dict(workload={"quality":"oil-fast"}, metrics=a)
        for field, change, expected in (
            ("workload", {"quality":"settling-flow"}, "incompatible_workload"),
            ("metrics", dict(a, dependencies={}), "incompatible_environment"),
            ("metrics", dict(a, repeats=[dict(image_sha256="b")]), "fail"),
        ):
            self.assertEqual(perf.comparison(old, dict(old, **{field:change}))[0], expected)
