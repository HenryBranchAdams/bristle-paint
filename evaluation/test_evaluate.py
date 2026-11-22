"""Integration controls use the real fixture and retain each raw command log."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import evaluate as ev


class Outcomes(unittest.TestCase):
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
