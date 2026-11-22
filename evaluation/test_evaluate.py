"""Integration controls use the real fixture and retain each raw command log."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import evaluate as ev


class Outcomes(unittest.TestCase):
    def test_milestone_keeps_the_original_workload_set(self):
        self.assertEqual([case["id"] for case in ev.cases_for("milestone")],
                         ["mass", "appearance", "render-time"])

    def test_failure_and_skip(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            case = dict(ev.REGISTRY["cases"][0], limit_mg=0)
            failure = ev.execute(case, folder)
            self.assertEqual(failure["status"], "fail")
            self.assertIn("1.stdout", failure["artifacts"])
            with patch.dict("os.environ", PATH=""):
                skipped = ev.execute(ev.REGISTRY["cases"][-1], folder)
            self.assertEqual(skipped["status"], "capability_skip")

    def test_comparison(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            run = root / "candidate"
            self.assertFalse(ev.run(run, "mass"))
            def compare(base, name):
                output = root / name
                ev.compare(base, run, output)
                return json.loads((output / "comparison.json").read_bytes())["cases"][0]["status"]
            self.assertEqual(compare(root / "missing", "a"), "missing_baseline")
            import shutil
            base = root / "baseline"
            shutil.copytree(run, base)
            prior = json.loads((base / "result.json").read_bytes())
            prior["cases"][0]["manifest"] = "0"*64
            ev.save(base / "result.json", prior)
            self.assertEqual(compare(base, "b"), "incompatible_workload")
            (run / "mass/1.stdout").unlink()
            self.assertEqual(compare(base, "c"), "error")

    def test_dispatch_and_required_capability(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            with patch.dict("os.environ", PATH=""):
                required = dict(ev.REGISTRY["cases"][-1], optional=False)
                self.assertEqual(ev.execute(required, folder)["status"], "error")
                unknown = ev.execute(dict(required, adapter="typo"), folder)
                self.assertIn("unknown evaluation adapter", unknown["reason"])
                self.assertEqual(unknown["commands"], [])

    def test_invalid_receipts(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for index, contents in enumerate(('{', '{"version":1}', '{"duration_s":NaN}',
                                               '{"duration_s":1e999}')):
                (folder / "result.json").write_text(contents)
                out = folder / str(index)
                self.assertTrue(ev.compare(folder, folder, out))
                self.assertIn("result.json", (out / "report.md").read_text())
                self.assertEqual(json.loads((out / "comparison.json").read_bytes())["status"], "error")
