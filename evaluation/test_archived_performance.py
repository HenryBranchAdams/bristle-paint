from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import archived_performance as archive
import evaluate


class ArchivedPainting(unittest.TestCase):
    def test_stale_fork_guard_creates_no_branch(self):
        with TemporaryDirectory() as directory:
            tmp = Path(directory)
            with sqlite3.connect(tmp / "session.sqlite") as db:
                db.execute("CREATE TABLE events (rev INTEGER PRIMARY KEY, digest TEXT)")
                db.executemany("INSERT INTO events VALUES (?, ?)", [(i,str(i)) for i in range(1,62)])
            for head, prefix in (("wrong", "59"), ("61", "wrong")):
                with self.assertRaisesRegex(ValueError, "stale source"):
                    archive.guarded_fork(dict(head=head, prefix=prefix), tmp)
                self.assertFalse((tmp / "revision.sqlite").exists())

    def test_absent_video_driver_is_a_skip(self):
        case = next(c for c in evaluate.REGISTRY["cases"] if c["id"] == "last-tack-video")
        with TemporaryDirectory() as directory, patch("shutil.which", return_value=None):
            result = evaluate.execute(case, Path(directory))
        self.assertEqual(result["status"], "capability_skip")
        self.assertIn("Cargo", result["reason"])
        self.assertEqual(result["commands"], [])

    def test_malformed_archive_repeat(self):
        with self.assertRaisesRegex(ValueError, "incomplete archive identity"):
            archive.validate({"repeats":[{"identity":{"head":"a"}}]}, dict(samples=1, head="a", operation="capture"))

    def test_video_comparison_requires_compatible_tools(self):
        old = dict(video_environment={"driver_sha256": "a"},
                   repeats=[{"identity": {"video_rgb_sha256": "same"}}],
                   summary_s={"render_encode": {"median": 1, "mad": 0}})
        self.assertEqual(archive.compare(old, old, "video")[0], "pass")
        changed = dict(old, video_environment={"driver_sha256": "b"})
        self.assertEqual(archive.compare(old, changed, "video")[0], "incompatible_environment")
        self.assertEqual(archive.compare({}, changed, "video")[0], "incompatible_environment")
