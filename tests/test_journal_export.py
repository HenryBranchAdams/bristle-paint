"""Verify exported journal prefixes through the public command."""
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from test_relief_replay import cli


def digest(parent, text):
    return sha256(f"{parent}\n{text}".encode()).hexdigest()


class JournalExport(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        self.journal = self.folder / "painting.sqlite"
        self.destination = self.folder / "study.json"
        commands = [
            dict(op="load", id="load", color="#c63536", amount=.7),
            dict(op="stroke", id="stroke", points=[[0, 12, 14, .5, 0], [100, 27, 14, .4, 0]], preview=False),
            dict(op="load", id="reload", color="#003366", amount=.5),
            dict(op="quit"),
        ]
        result = cli("serve", self.journal, "--context",
                     "--setup", '{"canvas":{"width":40,"height":40},"brushes":{"flat":8}}',
                     commands="\n".join(map(json.dumps, commands)) + "\n")
        self.assertEqual([json.loads(line).get("revision") for line in result.stdout.splitlines()],
                         [0, 1, 2, 3, None])

    def export(self, *args, destination=None, check=True):
        return cli("export", self.journal, destination or self.destination, *args, check=check)

    def assert_rejected(self, result, error="stored gesture history failed its revision check"):
        self.assertEqual(result.returncode, 1)
        self.assertIn(error, result.stderr)

    def test_render_and_replay_read_the_same_verified_painting(self):
        source = self.journal.rename(self.folder / "no-extension")
        before = source.read_bytes()
        study = self.folder / "study.json.gz"
        cli("export", source, study)
        for revision in (0, 2, 3):
            images = []
            for path in (source, study):
                png = path.with_suffix(".png")
                result = cli("render", path, png, "--at", revision)
                self.assertEqual(json.loads(result.stdout)["revision"], revision)
                images.append(png.read_bytes())
            self.assertEqual(*images)
        for path in (source, study):
            cli("relief-replay", "capture", path, self.folder / (path.name + "-capture"), "--after", 1)
        for asset in ("manifest.json", "fields.bin"):
            self.assertEqual(*[(self.folder / (p.name + "-capture") / asset).read_bytes()
                               for p in (source, study)])
        self.assertEqual(source.read_bytes(), before)

    def test_panel_from_before_output_protection_still_renders_and_continues(self):
        from bristle_paint.painting import studio_document

        # The kernel at 258bd43 already supports ground_gain and these brush heads.
        author = "1f66f29152447878404f74abad4d123985a649de5d82746dd061ef216fe1ef80"
        self.export()
        doc = studio_document(dict(canvas=dict(width=40, height=40), brushes=dict(flat=8)), legacy=True)
        doc["actions"] = json.loads(self.destination.read_bytes())["actions"]
        self.destination.write_text(json.dumps(doc))
        self.journal = self.folder / "historical.sqlite"
        cli("serve", self.journal, "--study", self.destination, commands='{"op":"quit"}\n')
        expected = self.folder / "expected.png"
        cli("render", self.journal, expected)
        with closing(sqlite3.connect(self.journal)) as db, db:
            db.execute("UPDATE meta SET engine=?", (author,))
            parent = digest(author, db.execute("SELECT config FROM meta").fetchone()[0])
            for rev, raw in db.execute("SELECT rev,action FROM events ORDER BY rev").fetchall():
                parent = digest(parent, raw)
                db.execute("UPDATE events SET digest=? WHERE rev=?", (parent, rev))
        actual = self.folder / "reopened.png"
        cli("render", self.journal, actual)
        self.assertEqual(actual.read_bytes(), expected.read_bytes())
        wait = dict(op="wait", id="dry", seconds=1, if_revision_id=parent)
        result = cli("serve", self.journal, commands=json.dumps(wait) + '\n{"op":"quit"}\n')
        self.assertEqual(json.loads(result.stdout.splitlines()[1])["revision"], 4)

    def calibrated_panel(self):
        self.export()
        doc = json.loads(self.destination.read_bytes())
        doc["charge_calibration"] = {"base_density_mg_per_mm3": 1.2}
        self.destination.write_text(json.dumps(doc))
        self.journal = self.folder / "calibrated.sqlite"
        cli("serve", self.journal, "--study", self.destination, commands='{"op":"quit"}\n')

    def test_outputs_cannot_replace_another_journal(self):
        # The destination may have no file extension or a misleading one.
        self.calibrated_panel()
        original = self.journal.read_bytes()
        other = self.folder / "other.png"
        for op in ("render", "export", "measure", "trace", "backings"):
            with self.subTest(op=op):
                other.write_bytes(original)
                self.assert_rejected(cli(op, self.journal, other, check=False), "SQLite")
                self.assertEqual(other.read_bytes(), original)

    def test_one_painting_input_for_measurement_and_edits(self):
        self.calibrated_panel()
        self.export()  # Compare with this journal’s normalized calibration.
        for op, args in (("weigh", []), ("inventory", ["--brush", "flat"]), ("carry", ["--after", 1])):
            with self.subTest(op=op):
                self.assertEqual(*(json.loads(cli(op, source, "--at", 2, *args).stdout)
                                   for source in (self.journal, self.destination)))
        for op, args in (("measure", ["--layers"]), ("backings", []), ("trace", []),
                         ("move-stroke", ["--at", 2, "--by-widths", ".5", "0"]),
                         ("resample", []), ("regrid", ["--pixels-per-unit", 2])):
            with self.subTest(op=op):
                outputs = []
                for source in (self.journal, self.destination):
                    output = self.folder / (source.name + "-output")
                    cli(op, source, output, *args)
                    outputs.append(output.read_bytes())
                self.assertEqual(*outputs)

    def test_measurements_use_the_exact_stored_revision(self):
        self.calibrated_panel()
        # Formatting is part of the historical digest, even for equivalent JSON.
        with closing(sqlite3.connect(self.journal)) as db, db:
            parent = db.execute("SELECT digest FROM events WHERE rev=2").fetchone()[0]
            text = " " + db.execute("SELECT action FROM events WHERE rev=3").fetchone()[0]
            stored = digest(parent, text)
            db.execute("UPDATE events SET action=?, digest=? WHERE rev=3", (text, stored))
        self.assertEqual(json.loads(cli("weigh", self.journal).stdout)["revision_id"], stored)
        self.assertEqual(json.loads(cli("weigh", self.journal, "--at", 2).stdout)["revision_id"], parent)
        self.assertEqual(json.loads(cli("inventory", self.journal, "--brush", "flat").stdout)["revision_id"], stored)

    def test_changed_action_rejects_export_and_preserves_destinations(self):
        with closing(sqlite3.connect(self.journal)) as db, db:
            db.execute("UPDATE events SET action=replace(action, '#c63536', '#009933') WHERE rev=1")
        self.assert_rejected(cli("context", self.journal, check=False))
        self.destination.write_bytes(b"existing destination")
        self.assert_rejected(self.export(check=False))
        self.assert_rejected(cli("render", self.journal, self.destination, check=False))
        self.assert_rejected(cli("fork", self.journal, 2, self.folder / "bad.sqlite", check=False))
        self.assertFalse((self.folder / "bad.sqlite").exists())
        self.assertEqual(self.destination.read_bytes(), b"existing destination")
        compressed = self.folder / "new.json.gz"
        self.assert_rejected(self.export(destination=compressed, check=False))
        self.assertFalse(compressed.exists())

    def test_missing_revision_inside_history_or_at_end_of_prefix(self):
        with closing(sqlite3.connect(self.journal)) as db, db:
            db.execute("DELETE FROM events WHERE rev=2")
        for args in ((), ("--at", 2)):
            with self.subTest(args=args):
                self.assert_rejected(self.export(*args, check=False))
                self.assertFalse(self.destination.exists())

    def test_valid_prefix_and_setup_only_with_corrupt_suffix(self):
        with closing(sqlite3.connect(self.journal)) as db, db:
            db.execute("UPDATE events SET action='{' WHERE rev=2")
            config = json.loads(db.execute("SELECT config FROM meta").fetchone()[0])
        self.assert_rejected(self.export(check=False))
        for end, actions in ((1, [dict(op="load", color="#c63536", amount=.7)]), (0, [])):
            with self.subTest(end=end):
                cli("render", self.journal, self.folder / "valid.png", "--at", end)
                report = json.loads(self.export("--at", end).stdout)
                self.assertEqual(report["revision"], end)
                self.assertEqual(json.loads(self.destination.read_bytes()), dict(config, actions=actions))

    def test_malformed_selected_json_with_matching_digest(self):
        with closing(sqlite3.connect(self.journal)) as db, db:
            parent = db.execute("SELECT digest FROM events WHERE rev=1").fetchone()[0]
        for action in ('{"op":', '{"op":"load","amount":NaN}'):
            with self.subTest(action=action):
                with closing(sqlite3.connect(self.journal)) as db, db:
                    db.execute("UPDATE events SET action=?, digest=? WHERE rev=2", (action, digest(parent, action)))
                self.assert_rejected(self.export("--at", 2, check=False), "invalid stored action JSON at revision 2")
                self.assert_rejected(cli("relief-replay", "capture", self.journal, self.folder / "bad",
                                         "--journal", "--at", 2, check=False), "invalid stored action JSON at revision 2")
                self.assertFalse(self.destination.exists())

    def test_unsupported_saved_kernel_with_valid_chain_remains_exportable(self):
        saved_engine = "unsupported-historical-kernel"
        with closing(sqlite3.connect(self.journal)) as db, db:
            config = json.loads(db.execute("SELECT config FROM meta").fetchone()[0])
            config["canvas"]["light"].pop("ground_gain", None)
            serialized = json.dumps(config, sort_keys=True, separators=(",", ":"))
            parent = digest(saved_engine, serialized)
            db.execute("UPDATE meta SET engine=?, config=?", (saved_engine, serialized))
            actions = []
            for revision, raw in db.execute("SELECT rev,action FROM events ORDER BY rev").fetchall():
                action = json.loads(raw)
                actions.append(action)
                raw = json.dumps(action, indent=2)
                parent = digest(parent, raw)
                db.execute("UPDATE events SET action=?, digest=? WHERE rev=?", (raw, parent, revision))
        self.assert_rejected(cli("context", self.journal, check=False), "session belongs to another kernel build")
        rejected = cli("render", self.journal, self.folder / "unknown.png", check=False)
        self.assert_rejected(rejected, "session belongs to another kernel build")
        self.assertIn(saved_engine, rejected.stderr)
        self.assertIn("exact replay", rejected.stderr)
        report = json.loads(self.export().stdout)
        self.assertEqual(report["revision"], 3)
        self.assertEqual(report["history_engine"], saved_engine)
        self.assertEqual(json.loads(self.destination.read_bytes()), dict(config, actions=actions))
