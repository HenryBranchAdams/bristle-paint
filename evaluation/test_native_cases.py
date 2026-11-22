"""Exercise failure reporting against an actually damaged copy of a committed frame."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import evaluate as ev


class NativeCases(unittest.TestCase):
    def test_corrupt_knife_frame(self):
        case = next(c for c in ev.REGISTRY["cases"] if c["id"] == "native-wire")
        # Use a disposable input; keep the original conformance oracle and decoder.
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            knife = root / "knife.brsl"
            source = next(p for p in case["inputs"] if p.endswith("/knife.brsl"))
            data = bytearray((ev.ROOT / source).read_bytes())
            data[-1] ^= 1
            knife.write_bytes(data)
            damaged = dict(case, inputs=[str(knife) if p == source else p for p in case["inputs"]])
            out = root / "run"
            with patch.dict(ev.REGISTRY, cases=[damaged]):
                self.assertTrue(ev.run(out, "native-wire"))
            receipt = ev.read_receipt(out)["cases"][0]
            self.assertEqual(receipt["status"], "fail")
            self.assertIn("frame='knife'", receipt["reason"])
            self.assertIn(ev.sha(data), (out / "native-wire/1.stderr").read_text())
            self.assertEqual(receipt["artifacts"]["wire/knife.brsl"], ev.sha(data))
            self.assertIn("frame='knife'", (out / "report.md").read_text())

    def test_mass_limit_reports_actual_component_and_revision(self):
        case = next(c for c in ev.REGISTRY["cases"] if c["id"] == "native-material")
        with TemporaryDirectory() as tmp:
            failure = ev.execute(dict(case, limits={"mass_residual_mg": 0}), Path(tmp))
            self.assertEqual(failure["status"], "fail")
            self.assertIn("deep rev 1 blue charge", failure["reason"])
            self.assertIn("residual", failure["reason"])
            self.assertIn("deep.jsonl", failure["artifacts"])

    def test_plane_drift_names_frame_and_field(self):
        from copy import deepcopy
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertFalse(ev.run(root / "run", "native-fields"))
            receipt = ev.read_receipt(root / "run")
            original = receipt["cases"][0]
            changed = deepcopy(original)
            changed["metrics"]["frames"][3]["height_sha256"] = "0" * 64
            host = receipt["environment"]
            for other, expected in ((host, "fail"), (dict(host, host="other"), "review")):
                status, reason = ev.native_cases.comparison(original, changed, host, other)
                self.assertEqual(status, expected)
                self.assertIn("knife rev 3 height_sha256", reason)

    def test_legacy_abort_preserves_completed_checks_and_inputs(self):
        import sys
        with patch.object(sys, "path", [str(ev.ROOT / "bench"), *sys.path]):
            from regression import regression_workspace
        with TemporaryDirectory() as tmp:
            evidence = Path(tmp) / "legacy"
            partial = {"images": {}}
            with self.assertRaisesRegex(AssertionError, "later invariant"):
                with regression_workspace(evidence, partial) as folder:
                    (folder / "used.json").write_text("[]")
                    partial["completed"] = True
                    raise AssertionError("later invariant")
            self.assertIn('"completed": true', (evidence / "partial.json").read_text())
            self.assertEqual((evidence / "failed-work/used.json").read_text(), "[]")
