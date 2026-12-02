"""Checkpoint expensive interactive paint sessions on quit and EOF."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import gzip
from io import BytesIO
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory, TemporaryFile
import unittest
import zlib
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))
import paint
from restart import CHUNK, GzipMembers, HEADER_BYTES, capture_paint_state, restore_paint_state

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

    def test_restore_tracer_reporting_and_continue_from_checkpoint(self):
        for tracer in (0, 1):
            with self.subTest(tracer=tracer):
                journal = self.directory / f"tracer-{tracer}.sqlite"
                cold_journal = self.directory / f"cold-{tracer}.sqlite"
                setup = json.loads(self.study.read_bytes())
                paint.new_session(journal, dict(setup, actions=[dict(LOAD, tracer=tracer), STROKE]))
                budget = 4 * paint.MIB
                with closing(paint.Session(journal, checkpoint_budget=budget)) as session:
                    self.assertEqual(session.checkpoint()["revision"], 2)
                with closing(paint.Session(journal)) as session:
                    suffix = session.handle(dict(op="wait", id="suffix", seconds=.1, if_revision=2))
                shutil.copyfile(journal, cold_journal)
                follow = dict(op="stroke", id="next", brush="small", preview=False, if_revision=3,
                              if_revision_id=suffix["revision_id"], points=[[0, 15, 6, .5, 0], [105, 19, 25, .6, 0]])
                with (closing(paint.Session(journal, checkpoint_budget=budget)) as resumed,
                      closing(paint.Session(cold_journal)) as cold):
                    resumed.sync()
                    cold.sync()
                    self.assertEqual(resumed.checkpoint_status, {"status": "restored", "revision": 2})
                    self.assertEqual(resumed.digest, cold.digest)
                    self.assertEqual(resumed.revision, 3)
                    self.assert_paint_equal(resumed.engine, cold.engine, tracer)
                    self.assertEqual(resumed.handle(follow), cold.handle(follow))
                    self.assert_paint_equal(resumed.engine, cold.engine, tracer)
                    material = resumed.handle({"op": "measure"})["measurement"]
                    cold_material = cold.handle({"op": "measure"})["measurement"]
                    self.assertEqual(Path(material).read_bytes(), Path(cold_material).read_bytes())

    def test_stream_restore_replaces_tracer_reporting(self):
        setup = json.loads(self.study.read_bytes())
        follow = dict(STROKE, points=[[0, 15, 6, .5, 0], [105, 19, 25, .6, 0]])
        for tracer in (0, 1):
            with (self.subTest(tracer=tracer), TemporaryFile() as stream,
                  paint.session_engine(setup) as source, paint.session_engine(setup) as target):
                source.apply(dict(LOAD, tracer=tracer))
                source.apply(STROKE)
                target.apply(dict(LOAD, tracer=1-tracer))
                self.assertEqual("tracer" in target.stats(), not tracer)
                tracer_in_use = capture_paint_state(source, stream)
                stream.seek(0)
                restore_paint_state(target, stream, tracer_in_use)
                self.assert_paint_equal(target, source, tracer)
                source.apply(follow)
                target.apply(follow)
                self.assert_paint_equal(target, source, tracer)

    def assert_paint_equal(self, resumed, direct, tracer):
        self.assertNotIn("leveling", direct.config)
        self.assertEqual(resumed.pixels(), direct.pixels())
        self.assertEqual(resumed.brush_inventory("small"), direct.brush_inventory("small"))
        direct_donor = direct.surface("tracer")
        self.assertEqual(any(direct_donor), bool(tracer))
        self.assertEqual(resumed.surface("tracer"), direct_donor)
        direct_stats = direct.stats()
        self.assertEqual("tracer" in direct_stats, bool(tracer))
        self.assertEqual(resumed.stats(), direct_stats)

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

    def test_gzip_members_preserve_native_stream_order(self):
        destination = BytesIO()
        chunks = [bytes([index]) * CHUNK for index in range(1, 6)] + [b"tail"]
        with ThreadPoolExecutor(max_workers=2) as pool:
            stream = GzipMembers(destination, pool, workers=2)
            for chunk in chunks:
                self.assertEqual(stream.write(chunk), len(chunk))
            stream.finish()
        encoded = destination.getvalue()
        first_member = zlib.decompressobj(wbits=31)
        self.assertEqual(first_member.decompress(encoded), chunks[0])
        self.assertTrue(first_member.unused_data)
        self.assertEqual(gzip.decompress(encoded), b"".join(chunks))

    def test_checkpoint_worker_start_failure_keeps_journal_usable(self):
        doc = json.loads(self.study.read_bytes())
        doc["canvas"].update(width=192, height=120)
        paint.new_session(self.journal, dict(doc, actions=[LOAD]))
        with closing(paint.Session(self.journal, checkpoint_budget=16*paint.MIB)) as session:
            before = session.handle(INVENTORY)
            with (patch("restart.os.process_cpu_count", return_value=2, create=True),
                  patch("restart.os.sched_getaffinity", return_value={0, 1}, create=True),
                  patch("restart.ThreadPoolExecutor.submit", side_effect=RuntimeError("cannot start thread"))):
                with self.assertRaisesRegex(OSError, "could not start a checkpoint compression worker"):
                    session.checkpoint()
            self.assertEqual(session.handle(INVENTORY), before)
        self.assertFalse(self.cache.exists())
        self.assertFalse(list(self.directory.glob(".bristle-checkpoint-*")))

    def test_exhausted_payload_budget_cleans_staging(self):
        self.serve([dict(LOAD, id="load"), QUIT], options=("--study", self.study))
        with closing(paint.Session(self.journal, checkpoint_budget=HEADER_BYTES + 1)) as session:
            before = session.handle(INVENTORY)
            with self.assertRaisesRegex(OSError, "checkpoint exceeds the disk budget"):
                session.checkpoint()
            self.assertEqual(session.handle(INVENTORY), before)
        self.assertFalse(self.cache.exists())
        self.assertFalse(list(self.directory.glob(".bristle-checkpoint-*")))
        _, reopened, _ = self.serve([INVENTORY, QUIT])
        reopened.pop("ok")
        self.assertEqual(reopened, before)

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
