"""Exercise compressed study export, replay and editing through the public CLI."""
import gzip
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from test_relief_replay import ROOT, cli


QUIT = '{"op":"quit"}\n'


class StudyCompression(unittest.TestCase):
    def export_pair(self, folder, journal, revision):
        plain = folder / "study.json"
        compressed = folder / "study.json.gz"
        for path in (plain, compressed):
            report = json.loads(cli("export", journal, path).stdout)
            self.assertEqual(report["revision"], revision)
        with gzip.open(compressed, "rb") as stream:
            self.assertEqual(stream.read(), plain.read_bytes())
        return plain, compressed

    def replay_study(self, folder, label, study, revision):
        reopened = folder / f"{label}.sqlite"
        started, _ = map(json.loads, cli("serve", reopened, "--study", study, "--context",
                                         commands=QUIT).stdout.splitlines())
        self.assertEqual(started["revision"], revision)
        return started["revision_id"], self.capture(folder / label, study)

    def capture(self, destination, source, *args):
        cli("relief-replay", "capture", source, destination, "--every-ms", 30, *args)
        # The manifest describes every frame, and the packed fields contain all native RGB and heights.
        return (destination / "manifest.json").read_bytes(), (destination / "fields.bin").read_bytes()

    def test_painted_study_can_reopen_replay_and_edit(self):
        with TemporaryDirectory() as temporary:
            folder = Path(temporary)
            journal = folder / "painting.sqlite"
            commands = (
                '{"op":"load","id":"load","brush":"flat","color":"#c63536","amount":0.7}\n'
                '{"op":"stroke","id":"stroke","brush":"flat","points":[[0,12,14,0.5,0],[100,27,14,0.4,0]]}\n'
                + QUIT
            )
            _, loaded, painted, _ = map(json.loads, cli(
                "serve", journal, "--setup", '{"canvas":{"width":40,"height":40},"brushes":{"flat":8}}',
                commands=commands).stdout.splitlines())
            self.assertTrue(loaded["ok"])
            self.assertTrue(painted["ok"])
            self.assertGreater(painted["on_paper"], 0)

            plain, compressed = self.export_pair(folder, journal, 2)
            unnamed = folder / ".gz"
            cli("export", journal, unnamed)
            self.assertEqual(gzip.decompress(unnamed.read_bytes()), plain.read_bytes())

            legacy = folder / "old-plain.json.gz"
            legacy.write_bytes(plain.read_bytes())
            expected = painted["revision_id"], self.capture(folder / "direct", journal, "--journal")
            for label, source in (("plain", plain), ("gzip", compressed), ("legacy", legacy)):
                with self.subTest(label=label):
                    self.assertEqual(self.replay_study(folder, label, source, 2), expected)

            edited = folder / "edited.json.gz"
            receipt = json.loads(cli("set-pressure", compressed, edited, "--at", 2, "--peak", .25).stdout)
            self.assertEqual((receipt["revision"], receipt["previous_peak"], receipt["peak"]), (2, .5, .25))
            with gzip.open(edited, "rb") as stream:
                document = json.load(stream)
            self.assertEqual(document["actions"][0], json.loads(plain.read_bytes())["actions"][0])
            reopened = folder / "edited.sqlite"
            cli("serve", reopened, "--study", edited, "--context", commands=QUIT)
            saved = json.loads(cli("context", reopened, "--action", 2).stdout)["selected_action"]["action"]
            self.assertEqual(saved, document["actions"][1])
            self.assertEqual(saved["points"], [[0, 12, 14, .25, 0], [100, 27, 14, .2, 0]])

    def test_archived_journal_produces_equivalent_studies(self):
        with TemporaryDirectory() as temporary:
            folder = Path(temporary)
            journal = folder / "archive.sqlite"
            fixture = ROOT / "tests" / "fixtures" / "recent-journals" / "22cf148.sqlite.gz"
            journal.write_bytes(gzip.decompress(fixture.read_bytes()))
            original = json.loads(cli("context", journal).stdout)
            self.assertEqual(original["revision"], 5)
            plain, compressed = self.export_pair(folder, journal, 5)
            self.assertEqual(self.replay_study(folder, "gzip", compressed, 5),
                             self.replay_study(folder, "plain", plain, 5))

    def test_corrupt_gzip_reports_a_command_error(self):
        valid = gzip.compress(b'{"actions":[]}\n', mtime=0)
        corrupt = {
            "truncated": valid[:-1],
            # DEFLATE block type 3 is reserved. Set the first block's type bits to 3.
            "invalid-deflate": valid[:10] + b"\x06" + valid[11:],
        }
        with TemporaryDirectory() as temporary:
            folder = Path(temporary)
            source = folder / "corrupt.json.gz"
            journal, output, replay = (folder / name for name in ("journal.sqlite", "edited.json.gz", "capture"))
            commands = [
                (journal, ("serve", journal, "--study", source)),
                (output, ("set-pressure", source, output, "--peak", .25)),
                (replay, ("relief-replay", "capture", source, replay)),
            ]
            for label, data in corrupt.items():
                source.write_bytes(data)
                for destination, command in commands:
                    with self.subTest(label=label, command=command[0]):
                        result = cli(*command, check=False)
                        self.assertEqual(result.returncode, 1)
                        self.assertRegex(result.stderr, r"\Ainvalid gzip document: [^\n]+\n\Z")
                        self.assertFalse(destination.exists())
