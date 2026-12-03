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

    def test_changed_action_rejects_export_and_preserves_destinations(self):
        with closing(sqlite3.connect(self.journal)) as db, db:
            db.execute("UPDATE events SET action=replace(action, '#c63536', '#009933') WHERE rev=1")
        self.assert_rejected(cli("context", self.journal, check=False))
        self.destination.write_bytes(b"existing destination")
        self.assert_rejected(self.export(check=False))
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
        report = json.loads(self.export().stdout)
        self.assertEqual(report["revision"], 3)
        self.assertEqual(json.loads(self.destination.read_bytes()), dict(config, actions=actions))
