"""Checkpoint expensive interactive paint sessions on quit and EOF."""
from contextlib import closing
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))
import paint

LOAD = dict(op="load", brush="small", amount=.83, color="#992734")
STROKE = dict(op="stroke", brush="small", points=[[0, 7, 18, .6, 80], [160, 37, 13, .68, 65]])
INVENTORY = dict(op="inventory", brush="small")
QUIT = dict(op="quit")


class AutomaticCheckpoint(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.directory = Path(folder.name)
        self.journal = self.directory / "work.sqlite"
        self.cache = self.directory / "work.sqlite.checkpoint"
        self.study = self.directory / "study.json"
        self.study.write_text(json.dumps(dict(format="bristle-paint/2", brushes={"small": 4},
                                              canvas=dict(width=48, height=32))))

    def serve(self, requests, *, options=(), fast_threshold=False):
        # Exercise the real protocol and exact-binary cache in separate processes.
        # A smaller threshold keeps the slow-session cases inexpensive on CI.
        command = [sys.executable, str(ROOT/"paint.py")]
        if fast_threshold:
            script = "import paint; paint.AUTO_CHECKPOINT_SECONDS = 1e-9; paint.main()"
            command = [sys.executable, "-c", script]
        result = subprocess.run([*command, "serve", str(self.journal), "--context", *map(str, options)],
                                cwd=ROOT/"engine", capture_output=True, text=True, check=True,
                                input="".join(json.dumps(req)+"\n" for req in requests))
        return [json.loads(row) for row in result.stdout.splitlines()]

    def test_clean_close_after_paint_reuses_state_without_resaving(self):
        initial = [dict(LOAD, id="load"), dict(STROKE, id="stroke", preview=False), INVENTORY, QUIT]
        _, _, _, inventory, closed = self.serve(initial, options=("--study", self.study), fast_threshold=True)
        self.assertEqual(closed["checkpoint"]["revision"], 2)
        self.assertEqual(closed["checkpoint"]["bytes"], self.cache.stat().st_size)
        before = self.cache.stat()
        _, restored, closed = self.serve([INVENTORY, QUIT], fast_threshold=True)
        self.assertEqual(restored.pop("checkpoint_status"), {"status": "restored", "revision": 2})
        self.assertEqual(inventory, restored)
        self.assertEqual(closed, {"ok": True, "closed": True})
        self.assertEqual(self.cache.stat().st_ino, before.st_ino)
        self.assertEqual(self.cache.stat().st_mtime_ns, before.st_mtime_ns)

    def test_cheap_session_context_only_and_explicit_controls(self):
        initial = [dict(LOAD, id="load"), dict(STROKE, id="stroke", preview=False), QUIT]
        self.serve(initial, options=("--study", self.study))
        self.assertFalse(self.cache.exists())
        self.serve([QUIT], fast_threshold=True)
        self.assertFalse(self.cache.exists())
        _, manual, _ = self.serve([INVENTORY, QUIT], options=("--checkpoint-mib", 4), fast_threshold=True)
        self.assertEqual(manual["checkpoint_status"], {"status": "missing"})
        self.assertFalse(self.cache.exists())

        # Replay and clean EOF, without a quit request, should also save.
        self.serve([INVENTORY], fast_threshold=True)
        self.assertTrue(self.cache.is_file())
        before = self.cache.read_bytes()
        _, disabled, declined, closed = self.serve([INVENTORY, {"op":"checkpoint"}, QUIT],
                                                  options=("--checkpoint-mib", 0), fast_threshold=True)
        self.assertNotIn("checkpoint_status", disabled)
        self.assertFalse(declined["ok"])
        self.assertNotIn("checkpoint", closed)
        self.assertEqual(self.cache.read_bytes(), before)

    def test_failed_optional_save_preserves_journal_and_cleans_staging(self):
        self.cache.mkdir()
        _, _, painted, inventory, closed = self.serve(
            [dict(LOAD, id="load"), dict(STROKE, id="stroke", preview=False), INVENTORY, QUIT],
            options=("--study", self.study), fast_threshold=True)
        self.assertTrue(painted["ok"])
        self.assertTrue(closed["ok"])
        self.assertIn("checkpoint_error", closed)
        self.assertFalse(list(self.directory.glob(".bristle-checkpoint-*")))
        _, reopened, _ = self.serve([INVENTORY, QUIT])
        self.assertEqual(reopened.pop("checkpoint_status")["status"], "ignored")
        self.assertEqual(inventory, reopened)

    def test_older_open_session_leaves_newer_checkpoint_alone(self):
        self.serve([dict(LOAD, id="load"), QUIT], options=("--study", self.study))
        with closing(paint.Session(self.journal, checkpoint_budget=4*paint.MIB, auto_checkpoint=True)) as older:
            older.sync()
            _, _, saved, _ = self.serve([dict(STROKE, id="stroke", preview=False), {"op":"checkpoint"}, QUIT],
                                        options=("--checkpoint-mib", 4))
            self.assertEqual(saved["revision"], 2)
            latest = self.cache.stat()
            with patch.object(paint, "AUTO_CHECKPOINT_SECONDS", 1e-9):
                self.assertIsNone(older.checkpoint(at_close=True))
            self.assertEqual(older.revision, 1)
            self.assertEqual((latest.st_ino, latest.st_mtime_ns),
                             (self.cache.stat().st_ino, self.cache.stat().st_mtime_ns))


if __name__ == "__main__":
    unittest.main()
