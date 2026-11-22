import contextlib
import io
import json
from pathlib import Path
import shutil
import tempfile
import unittest

from history import HISTORY, ev, load, propose, report, selected
from lane import SELECTIONS


class BaselineHistory(unittest.TestCase):
    def test_manual_companions_leave_automatic_smoke_small(self):
        companions = {case["id"] for case in ev.cases_for(SELECTIONS["companions"])}
        self.assertEqual(companions, {"native-fields", "native-browser", "visual-tools", "native-compact"})
        smoke = {case["id"] for case in ev.cases_for(SELECTIONS["smoke"])}
        self.assertTrue(companions.isdisjoint(smoke))

    def test_proposal_preserves_before_and_after(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "history"
            shutil.copytree(HISTORY, root)
            before = selected(root)
            run = Path(tmp) / "candidate"
            shutil.copytree(before, run)
            data = ev.read_receipt(run)
            data["environment"]["host"] = "different-host-control"
            ev.save(run / "result.json", data)
            propose(run, "control", "Exercise review path", "alternate-quality", "Test only", root)
            self.assertEqual(selected(root).name, "control")
            self.assertEqual(load(root)["records"][-1]["supersedes"], before.name)
            self.assertEqual(selected(root, before.name), before)
            with contextlib.redirect_stdout(io.StringIO()) as output:
                report(root)
            self.assertIn("alternate-quality", output.getvalue())
            self.assertIn("different-host-control", output.getvalue())
            comparison = Path(tmp) / "comparison"
            with contextlib.redirect_stdout(io.StringIO()):
                ev.compare(before, selected(root), comparison)
            rows = json.loads((comparison / "comparison.json").read_bytes())["cases"]
            timing = next(r for r in rows if r["id"] == "render-time")
            self.assertEqual(timing["status"], "incompatible_environment")
            with self.assertRaises(ValueError):
                propose(run, "control", "duplicate", "test", "test", root)

    def test_reject_dirty_or_damaged_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "history"
            shutil.copytree(HISTORY, root)
            run = Path(tmp) / "candidate"
            shutil.copytree(selected(root), run)
            receipt = ev.read_receipt(run)
            receipt["dirty"] = True
            ev.save(run / "result.json", receipt)
            with self.assertRaisesRegex(ValueError, "clean"):
                propose(run, "bad", "reject", "native", "test", root)
            receipt["dirty"] = False
            ev.save(run / "result.json", receipt)
            (run / "appearance/render.png").write_bytes(b"damaged")
            with self.assertRaisesRegex(ValueError, "invalid evidence"):
                propose(run, "bad", "reject", "native", "test", root)
            self.assertFalse((root / "bad").exists())
