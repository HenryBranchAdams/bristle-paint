from contextlib import closing
import csv
import gzip
import io
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))

from engine import Engine, compile_native, png
from paint import (PRE_PAD_ALLOCATION_ENGINE, Session, export_study, measure,
                   new_session, revise_stroke, revise_strokes)

FIXTURE = ROOT / "tests/fixtures/pre-pad-allocation.sqlite.gz"
VIEWER_STUDY = ROOT / "integrations/web-viewer/fixtures/study.json"


class ReleaseReview(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def test_oil_fast_options_persist_and_stock_recipe_stays_distinct(self):
        def cli(*args, check=True):
            return subprocess.run([sys.executable, str(ROOT / "paint.py"), *map(str, args)],
                                  input="", capture_output=True, text=True, check=check)

        stock = self.root / "stock.sqlite"
        custom = self.root / "custom.sqlite"
        self.assertNotEqual(cli("serve", custom, "--scumble-relief", check=False).returncode, 0)
        self.assertFalse(custom.exists())
        cli("serve", stock, "--oil-fast", "--context")
        opened = cli("serve", custom, "--oil-fast", "--ground-peak-control", "--scumble-relief", "--context")
        self.assertEqual(cli("serve", custom, "--context").stdout, opened.stdout)
        mismatch = cli("serve", custom, "--oil-fast", "--context", check=False)
        self.assertIn("differ from the existing session", mismatch.stderr)
        with closing(Session(stock, read_only=True)) as a, closing(Session(custom, read_only=True)) as b:
            ground = a.config["canvas"]["ground_map"]
            new_ground = b.config["canvas"]["ground_map"]
            self.assertEqual(ground["tip_transfer"], "local_relief")
            self.assertEqual(new_ground["tip_transfer"], "scumble_relief")
            self.assertNotEqual(ground["height_um_f32le"], new_ground["height_um_f32le"])
            self.assertNotEqual(a.root_digest, b.root_digest)

    def test_unknown_observation_does_not_ask_for_an_edit_id(self):
        study = json.loads(VIEWER_STUDY.read_text())
        path = self.root / "painting.sqlite"
        new_session(path, {**study, "actions": []})
        with closing(Session(path)) as session:
            with self.assertRaisesRegex(ValueError, "unknown operation 'inspect'.*'observe'"):
                session.handle({"op": "inspect"})
            self.assertEqual(session.context()["revision"], 0)

    def test_receipt_distinguishes_preview_failure_from_rollback(self):
        study = json.loads(VIEWER_STUDY.read_text())
        path = self.root / "painting.sqlite"
        new_session(path, {**study, "actions": study["actions"][:1]})
        with closing(Session(path)) as session:
            published = []
            session.on_commit = lambda owner: published.append(owner.digest)
            stroke = {"id": "stroke", **study["actions"][1]}
            with patch.object(session, "image", side_effect=OSError("preview write failed")):
                receipt = session.handle(stroke)
            self.assertEqual(receipt["revision"], 2)
            self.assertEqual(receipt["preview_error"], "preview write failed")
            self.assertEqual(published, [receipt["revision_id"]])
            repeat = session.handle(stroke)
            self.assertTrue(repeat["repeated"])
            self.assertEqual(repeat["revision_id"], receipt["revision_id"])
            self.assertIn("image", repeat)
            self.assertNotIn("preview_error", repeat)
            self.assertEqual(len(published), 1)
            before = session.engine.pixels(albedo=True), session.engine.stats()

            session.db.execute("CREATE TEMP TRIGGER fail BEFORE INSERT ON events "
                               "BEGIN SELECT RAISE(ABORT, 'insert failed'); END")
            next_stroke = {**stroke, "id": "next", "preview": False}
            with self.assertRaisesRegex(sqlite3.IntegrityError, "insert failed"):
                session.handle(next_stroke)
            session.sync()
            self.assertEqual(session.revision, 2)
            self.assertEqual(session.digest, receipt["revision_id"])
            self.assertEqual((session.engine.pixels(albedo=True), session.engine.stats()), before)
            self.assertEqual(len(published), 1)
            session.db.execute("DROP TRIGGER fail")
            self.assertEqual(session.handle(next_stroke)["revision"], 3)

    def test_native_install_keeps_the_competing_winners_inode(self):
        library = self.root / "kernel"
        winner = []

        def compile_with_competitor(args, *, check):
            self.assertTrue(check)
            Path(args[-1]).write_bytes(b"contender")
            library.write_bytes(b"winner")
            winner.append(library.stat().st_ino)

        with patch("engine.subprocess.run", side_effect=compile_with_competitor) as build:
            compile_native(library)
            compile_native(library)
        self.assertEqual(build.call_count, 1)
        self.assertEqual(library.stat().st_ino, winner[0])
        self.assertEqual(library.read_bytes(), b"winner")

    def test_balanced_pad_lifts_from_both_halves_and_retains_old_replay(self):
        path = self.root / "old.sqlite"
        path.write_bytes(gzip.decompress(FIXTURE.read_bytes()))
        with closing(Session(path, read_only=True)) as old:
            self.assertEqual(old.history_engine, PRE_PAD_ALLOCATION_ENGINE)
            old.sync()
            study = export_study(old.db, None)
            persisted = json.loads(old.db.execute("SELECT stats FROM events WHERE rev=4").fetchone()[0])
            self.assertEqual(old.revision, 4)
            replayed = old.engine.stats()
            self.assertAlmostEqual(replayed["on_paper"], persisted["on_paper"], delta=1e-5)
            for quantity in ("load", "donor"):
                self.assertAlmostEqual(replayed["tools"]["pad"][quantity],
                                       persisted["tools"]["pad"][quantity], delta=1e-7)
        rect = (66, 43, 28, 22)

        def removal(document):
            with Engine(document) as engine:
                for action in document["actions"][:2]:
                    engine.apply(action)
                before = engine.surface("amount", rect)
                engine.apply(document["actions"][2])
                after = engine.surface("amount", rect)
                difference = [(a - b) / engine.pixels_per_unit**2 for a, b in zip(before, after, strict=True)]
                load = engine.wet_tool_inventory("pad")
                self.assertAlmostEqual(load["load"], 5, delta=1e-10)
                self.assertAlmostEqual(load["donor"], 2, delta=1e-6)
                self.assertLess(abs(engine.stats()["balance_error"]), .003)
                return sum(difference[:308]), sum(difference[308:])

        upper, lower = removal(study)
        self.assertAlmostEqual(upper, 5, delta=1e-5)
        self.assertAlmostEqual(lower, 0, delta=1e-9)
        study["tools"]["pad"]["pickup_allocation"] = "proportional"
        upper, lower = removal(study)
        self.assertAlmostEqual(upper, 2.5, delta=1e-5)
        self.assertAlmostEqual(lower, 2.5, delta=1e-5)

    def test_mixed_tool_comparison_follows_selected_implement(self):
        study = json.loads(VIEWER_STUDY.read_text())
        load, brush, knife, pad = study["actions"]
        study["actions"] = [load, brush, knife, pad, brush, knife, pad, knife]
        path = self.root / "mixed.sqlite"
        new_session(path, study)
        crop = [12, 40, 110, 40]
        out = self.root / "measure.zip"
        measure(study, out, crop=crop, trace_ms=20)
        with ZipFile(out) as archive:
            rows = list(csv.DictReader(io.StringIO(archive.read("contact.csv").decode())))
        self.assertEqual({row["revision"] for row in rows}, {"2", "5"})
        self.assertEqual({row["brush"] for row in rows}, {"flat"})
        changed = [point.copy() for point in knife["points"]]
        changed[0][3] *= .9
        report = revise_stroke(path, self.root / "fork", 3, {"op": "stroke", "points": changed}, crop)
        self.assertEqual(report["tool"], knife["tool"])
        self.assertEqual(set(report["incoming_tool"]), {"retained"})
        self.assertEqual([entry["revision"] for entry in report["strokes"]], [3, 6, 8])
        self.assertEqual(set(report["strokes"][0]["tool_stores"]), {"retained"})
        with closing(Session(Path(report["revised_journal"]), read_only=True)) as saved:
            self.assertEqual(saved.context()["revision_id"], report["revised_revision_id"])

    def test_group_revision_keeps_the_source_and_replays_mixed_gestures_together(self):
        study = json.loads(VIEWER_STUDY.read_text())
        load, brush, knife, pad = study["actions"]
        study["actions"] = [load, brush, knife, pad, brush, knife, pad, knife, brush]
        journal = self.root / "original.sqlite"
        new_session(journal, study)
        with closing(Session(journal, read_only=True)) as source:
            head = source.context()["revision_id"]
        new_points = [point.copy() for point in knife["points"]]
        new_points[0][3] *= .75
        edits = [{"at": 5, "edit": {"op": "stroke", "pressure_displacement": False}},
                 {"at": 3, "edit": {"op": "stroke", "points": new_points}}]
        crop = [12, 40, 110, 40]
        destination = self.root / "comparison"
        with self.assertRaisesRegex(ValueError, "selected twice"):
            revise_strokes(journal, destination, [edits[0], edits[0]], crop)
        with self.assertRaisesRegex(ValueError, "source revision id differs"):
            revise_strokes(journal, destination, edits, crop, "a stale revision")
        self.assertFalse(destination.exists())
        report = revise_strokes(journal, destination, edits, crop, head, full=True, guard_crops=[[0, 0, 3, 3]])
        self.assertEqual(report["edited_revisions"], [3, 5])
        self.assertEqual([frame["revision"] for frame in report["frames"]], [3, 5, 9])
        self.assertEqual([stroke["revision"] for stroke in report["strokes"]], [3, 5, 6, 8, 9])
        self.assertEqual(report["guards"], [dict(crop=[0, 0, 3, 3], rgb_equal=True, amount_equal=True,
                                                 free_surface_um_equal=True)])
        with closing(Session(journal, read_only=True)) as source:
            self.assertEqual(source.context()["revision_id"], head)
        expected = list(study["actions"])
        expected[2] = dict(knife, points=new_points)
        expected[4] = dict(brush, pressure_displacement=False)
        with closing(Session(Path(report["revised_journal"]), read_only=True)) as revised:
            self.assertEqual(export_study(revised.db, None)["actions"], expected)
            self.assertEqual(revised.context()["revision_id"], report["revised_revision_id"])
        with Engine(study) as engine:
            for action in expected:
                engine.apply(action)
            self.assertEqual(Path(report["full_images"]["revised"]).read_bytes(), png(engine.pixels()))
