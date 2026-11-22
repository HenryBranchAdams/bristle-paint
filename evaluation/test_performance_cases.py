import unittest

import performance_cases as perf


class PerformanceReceipts(unittest.TestCase):
    def test_median_and_mad(self):
        self.assertEqual(perf.summary([0.01, 0.02, 1.0]), dict(n=3, median=.02, mad=.01, min=.01, max=1.0))

    def test_missing_repeat(self):
        with self.assertRaisesRegex(ValueError, "incomplete"):
            perf.validate({"repeats":[]}, {"samples":3})

    def test_environment_and_output_checks(self):
        a = dict(dependencies={"numpy":"1"}, repeats=[dict(image_sha256="a", replay_study_sha256="study")])
        old = dict(workload={"quality":"oil-fast"}, metrics=a)
        for field, change, expected in (
            ("workload", {"quality":"settling-flow"}, "incompatible_workload"),
            ("metrics", dict(a, repeats=[dict(image_sha256="a", replay_study_sha256="changed")]), "incompatible_workload"),
            ("metrics", dict(a, dependencies={}), "incompatible_environment"),
            ("metrics", dict(a, repeats=[dict(image_sha256="b", replay_study_sha256="study")]), "fail"),
        ):
            self.assertEqual(perf.comparison(old, dict(old, **{field:change}))[0], expected)

    def test_live_stamps_must_agree_with_reported_latency(self):
        samples = [dict(revision=1, commitNs="100000", observedNs="200000", ms=0.1)]
        window = dict(cycle=0, warmup=True, revision=1, committed=1, unseenRevisions=0,
                      admission_ms=perf.summary([0.1]), commitToAdmission=samples)
        metrics = dict(final=dict(revision=1), browser="test", display={"dpr":1}, lock_sha256="x",
                       windows=[window])
        perf.validate_live(metrics, {"cycles":0})
        samples[0]["observedNs"] = "50000"
        with self.assertRaisesRegex(ValueError, "inconsistent"):
            perf.validate_live(metrics, {"cycles":0})
