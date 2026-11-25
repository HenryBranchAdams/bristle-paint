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
from material_grid import regrid
import relief_replay
from paint import (PRE_PAD_ALLOCATION_ENGINE, Session, export_study, measure,
                   new_session, revise_stroke, revise_strokes)

FIXTURE = ROOT / "tests/fixtures/pre-pad-allocation.sqlite.gz"
VIEWER_STUDY = ROOT / "integrations/web-viewer/fixtures/study.json"


class ReleaseReview(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def test_new_journals_use_the_studio_surface_and_old_oil_journals_resume(self):
        def cli(*args, check=True):
            return subprocess.run([sys.executable, str(ROOT / "paint.py"), *map(str, args)],
                                  input="", capture_output=True, text=True, check=check)

        stock = self.root / "stock.sqlite"
        custom = self.root / "custom.sqlite"
        self.assertNotEqual(cli("serve", custom, "--scumble-relief", check=False).returncode, 0)
        self.assertFalse(custom.exists())
        cli("serve", stock, "--context")
        fast = self.root / "fast.sqlite"
        cli("serve", fast, "--oil-fast", "--ground-peak-control", "--context")
        slow = self.root / "leveling.sqlite"
        cli("serve", slow, "--oil", "--context")
        opened = cli("serve", custom, "--oil-fast", "--ground-peak-control", "--scumble-relief", "--context")
        self.assertEqual(cli("serve", custom, "--context").stdout, opened.stdout)
        mismatch = cli("serve", custom, "--oil-fast", "--context", check=False)
        self.assertIn("differ from the existing session", mismatch.stderr)
        with closing(Session(stock, read_only=True)) as a, closing(Session(custom, read_only=True)) as b:
            ground = a.config["canvas"]["ground_map"]
            new_ground = b.config["canvas"]["ground_map"]
            self.assertEqual(ground["tip_transfer"], "local_relief")
            self.assertEqual(new_ground["tip_transfer"], "scumble_relief")
            self.assertEqual(ground["height_um_f32le"], new_ground["height_um_f32le"])
            self.assertEqual(a.config["wet_exchange"], "shared_receding_contact")
            self.assertEqual(a.config["wet_rework"]["swept_pressure_um"], "cell")
            self.assertEqual(a.config["wet_rework"]["buried_optics"], "ordered")
            with closing(Session(fast, read_only=True)) as explicit, closing(Session(slow, read_only=True)) as leveled:
                self.assertEqual(a.root_digest, explicit.root_digest)
                self.assertEqual(leveled.config["canvas"]["ground_map"], ground)
                self.assertEqual(leveled.config["wet_exchange"], "shared_receding_contact")
                self.assertIn("leveling", leveled.config)
                self.assertNotIn("buried_optics", leveled.config["wet_rework"])
            self.assertNotEqual(a.root_digest, b.root_digest)
        legacy = json.loads((ROOT/"studies/artist-flat.json").read_text())
        legacy.pop("leveling")
        legacy["wet_rework"]["pressure_solver"] = "fast"
        legacy["brush_feed"]["light_contact"] = "local"
        legacy["canvas"]["ground_map"].update(tip_transfer="local_relief", surface_response="local_relief")
        self.assertNotEqual(legacy["canvas"]["ground_map"]["height_um_f32le"], ground["height_um_f32le"])
        previous = self.root/"previous.sqlite"
        new_session(previous, dict(legacy, actions=[]))
        with closing(sqlite3.connect(previous)) as db:
            db.execute("update meta set engine=?", ("277fc1f111aaf09ee2b00f0b84df6ace2f51cc75f8f5f897fc28232a16e8ad70",))
            db.commit()
        bare = cli("serve", previous, "--context")
        self.assertEqual(cli("serve", previous, "--oil-fast", "--context").stdout, bare.stdout)
        independent = self.root/"independent.sqlite"
        studio = json.loads((ROOT/"studies/studio-oil.json").read_text())
        studio["wet_rework"].pop("buried_optics")
        new_session(independent, dict(studio, wet_exchange="receding_contact", actions=[]))
        with closing(sqlite3.connect(independent)) as db:
            db.execute("update meta set engine=?", ("1a2ce3e5f8300e70a024e3d6fac79b462ac06076c858a4fc35c4f505fb866585",))
            db.commit()
        self.assertEqual(cli("serve", independent, "--oil-fast", "--context").stdout,
                         cli("serve", independent, "--context").stdout)

    def test_one_volume_dose_survives_a_rejected_load_and_three_pulls(self):
        study = json.loads((ROOT/"studies/studio-oil.json").read_text())
        actions = [json.loads(line) for line in (ROOT/"paintings/one-brushload/gestures.jsonl").read_text().splitlines()]
        load, *pulls = actions
        journal = self.root/"charge.sqlite"
        new_session(journal, dict(study, actions=[]))
        with closing(Session(journal)) as session:
            def held():
                inventory = session.handle({"op":"inventory", "bins":3})
                self.assertAlmostEqual(inventory["total"]["volume_mm3"], sum(b["total"]["volume_mm3"] for b in inventory["across"]))
                return inventory["total"]["volume_mm3"]
            session.handle(load)
            self.assertAlmostEqual(held(), 2., places=5)
            for changes, message in (({"volume_mm3":200}, "mm³ available"), ({"volume_mm3":-1}, "volume"),
                                     ({"mass_mg":3.2}, "single dose"), ({"amount":1}, "single dose")):
                with self.assertRaisesRegex(ValueError, message):
                    session.handle(dict(load, **changes, id="retry"))
                self.assertAlmostEqual(held(), 2., places=5)
                self.assertEqual(session.revision, 1)
            previous, deposits = 0., []
            for action in pulls:
                session.handle(action)
                if action["op"] == "stroke":
                    paint = session.handle({"op":"observe", "view_divisor":8, "paint_summary":True})["paint_summary"]
                    canvas = paint["volume_mm3"]
                    self.assertAlmostEqual(canvas + held(), 2., places=5)
                    deposits.append(canvas-previous)
                    previous = canvas
            self.assertGreater(deposits[0], deposits[1])
            self.assertGreater(deposits[1], deposits[2])
            self.assertGreater(deposits[2], 0)
            self.assertGreater(held(), 0)
            inventory = session.handle({"op":"inventory", "bins":3})
        with closing(Session(journal)) as reopened:
            self.assertEqual(reopened.handle({"op":"inventory", "bins":3}), inventory)

        # A tracer mixture has the same occupied volume at either dose.
        material = {"base_density_mg_per_mm3":1.6, "donor_density_mg_per_mm3":2.4}
        mixture = dict(op="load",color="#2f3f71",donor_color="#edcf4a",tracer=.25,range=[.1,.9],mode="topup")
        with Engine(dict(study,charge_calibration=material)) as by_mass, Engine(study) as by_volume:
            by_mass.apply(dict(mixture, mass_mg=1.8))
            by_volume.apply(dict(mixture, volume_mm3=1))
            self.assertEqual(by_mass.hair_states("flat"), by_volume.hair_states("flat"))
        bare = dict(format="bristle-paint/2", canvas=dict(width=20,height=20), brushes={"flat":8}, actions=[])
        with Engine(bare) as unitless:
            with self.assertRaisesRegex(ValueError,"physical length"):
                unitless.apply(dict(mixture, volume_mm3=1))

    def test_unknown_observation_does_not_ask_for_an_edit_id(self):
        study = json.loads(VIEWER_STUDY.read_text())
        path = self.root / "painting.sqlite"
        new_session(path, {**study, "actions": []})
        with closing(Session(path)) as session:
            with self.assertRaisesRegex(ValueError, "unknown operation 'inspect'.*'observe'"):
                session.handle({"op": "inspect"})
            self.assertEqual(session.context()["revision"], 0)

    def test_receding_wet_contact_on_a_vertical_lift(self):
        study = json.loads((ROOT/"studies/studio-oil.json").read_text())
        press = dict(op="stroke", points=[[0,100,80,0,90],[120,100,80,.75,90],
                                         [220,100,80,.75,90],[300,100,80,0,90]])
        deposited = []
        for grid in (4, 8):
            doc = regrid(dict(study, actions=[press]), grid)
            with Engine(doc) as brush:
                brush.apply(doc["actions"][0])
                self.assertEqual(brush.canvas_amount(), 0)
                brush.apply(dict(op="load", color="#ecad45", amount=.9, coat_fraction=.3, tracer=1))
                brush.apply(dict(op="stroke", points=[[0,20,20,0,90],[140,80,20,0,90]]))
                self.assertEqual(brush.canvas_amount(), 0)
                brush.apply(doc["actions"][0])
                stats = brush.stats()
                self.assertGreater(stats["last_stroke"]["release_bead_deposited"], 0)
                self.assertAlmostEqual(stats["on_paper"] + stats["tracer"]["on_brushes"]["flat"],
                                       stats["tracer"]["supplied"], places=3)
                self.assertLess(abs(stats["balance_error"]), .0002)
                deposited.append(stats["on_paper"])
        self.assertLess(abs(deposited[1]-deposited[0]), .03*deposited[0])

    def test_live_relief_matches_a_cold_replay_without_reapplying_a_stroke(self):
        doc = json.loads((ROOT/"studies/studio-oil.json").read_text())
        doc["actions"] = doc["actions"][:2]
        journal = self.root/"wet.sqlite"
        new_session(journal, doc)
        crop = [75,48,115,90]
        with closing(Session(journal)) as session:
            session.sync()
            request = dict(op="capture-relief", output=str(self.root/"live"), crop=crop)
            with patch.object(Engine, "apply", side_effect=AssertionError("replayed an action")):
                saved = session.handle(request)
                with self.assertRaises(FileExistsError):
                    session.handle(request)
            self.assertEqual(saved["end_revision_id"], session.digest)
            history = {k:saved[k] for k in ("start_revision","end_revision","start_revision_id","end_revision_id","history_engine")}
        relief_replay.capture(doc, history, self.root/"cold", crop, 100)
        for name in ("manifest.json","fields.bin"):
            self.assertEqual((self.root/"live"/name).read_bytes(), (self.root/"cold"/name).read_bytes())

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
