import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import evaluate as ev
from paint_comparison import verified_file
import rebelle_events as rb


class RebelleFixtureTest(unittest.TestCase):
    def test_export_preserves_native_path_and_save_order(self):
        with TemporaryDirectory() as temp:
            directory = Path(temp) / "fixture"
            rb.export(directory, "8.4", "Illustrative/oil", 40, "/tmp/vendor-output")
            manifest = rb.validate_export(directory)
            self.assertEqual(manifest["status"], "unrun")
            frames = json.loads((directory / "events.json").read_bytes())["frames"]
            self.assertEqual(frames[0]["events"][1], {"event_type": "SET_RANDOM_SEED", "seed": 2026})
            pointer = [(i * 5, e["pos"]["x"], e["pos"]["y"], e["pressure"], e["rotation"])
                       for i, frame in enumerate(frames) for e in frame["events"]
                       if e["event_type"].startswith("POINTER_")]
            self.assertEqual(pointer[0][:3], (0, 22, 31))
            self.assertEqual(pointer, [tuple(point) for point in rb.target()["path"]])
            self.assertEqual([e["event_type"] for e in frames[-1]["events"]], ["SAVE", "BOOKMARK"])

    def test_semantic_changes_rejected_even_with_updated_hash(self):
        with TemporaryDirectory() as temp:
            directory = Path(temp) / "fixture"
            rb.export(directory, "8.4", "Illustrative/oil", 40, "/tmp/vendor-output")
            manifest = rb.validate_export(directory)
            path = directory / "events.json"
            events = json.loads(path.read_bytes())
            events["frames"][-1]["events"].reverse()
            ev.save(path, events)
            with self.assertRaisesRegex(ValueError, "provenance check"):
                rb.validate_export(directory)
            manifest["events_sha256"] = ev.sha(path.read_bytes())
            ev.save(directory / "manifest.json", manifest)
            with self.assertRaisesRegex(ValueError, "events differ"):
                rb.validate_export(directory)

    def test_version_and_paths_are_bounded(self):
        for version, path in [("8.1", "/tmp/output"), ("9.0", "/tmp/output"),
                              ("8.4", "relative"), ("8.4", "/tmp/../output")]:
            with self.subTest(version=version, path=path), self.assertRaises(ValueError):
                rb.fixture(version, "Illustrative/oil", 40, path)
        with TemporaryDirectory() as temp:
            with self.assertRaisesRegex(ValueError, "provenance check"):
                verified_file(Path(temp), "../outside", "unused")
