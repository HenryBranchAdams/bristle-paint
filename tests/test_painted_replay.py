"""A fixed camera should see the same paint as a panel, including the very last action."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

import numpy as np
from PIL import Image

from bristle_paint import create
from bristle_paint.painting import render

ROOT = Path(__file__).resolve().parents[1]


class PaintedReplay(unittest.TestCase):
    @unittest.skipUnless(shutil.which("ffmpeg"), "FFmpeg with libx264 required for MP4")
    def test_decode_partial_motion_fast_release_and_end_against_the_actual_panel(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "painting.sqlite"
            movie = root / "the film.mp4"
            with create(source, 175, 121, brushes={"wide": 27}) as p:
                p.render(root / "start.png")
                p.stroke((15, 40), (82, 24), (156, 43), ms=400, pressure=.83, color="#26415a")
                p.render(root / "blue.png")
                p.wait(240)
                last = p.stroke((16, 87), (160, 84), ms=24, pressure=.84, color="#992422")
                p.render(root / "end.png")
                p.stroke((79, 1), (79, 119), color="#3bc74b")
            cmd = [sys.executable, ROOT / "paint.py", "render", source, movie, "--fps", "20",
                   "--speed", "2", "--at", str(last)]
            result = subprocess.run(cmd, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            info = json.loads(result.stdout)
            self.assertEqual((info["revision"], info["strokes"], info["fps"]), (last, 2, 20))
            self.assertEqual(info["image_sha256"], hashlib.sha256((root / "end.png").read_bytes()).hexdigest())
            raw = subprocess.check_output(["ffmpeg", "-v", "error", "-i", movie, "-pix_fmt", "rgb24",
                                           "-f", "rawvideo", "-"])
            frames = np.frombuffer(raw, np.uint8).reshape(-1, 122, 176, 3)[:, :121, :175].astype(float)
            self.assertEqual(len(frames), info["frames"])
            self.assertLess(len(frames), 30)
            self.assertGreater(len(frames), 6)
            with Image.open(root / "start.png") as blank, Image.open(root / "blue.png") as blue, \
                    Image.open(root / "end.png") as end:
                for index, expected in [(0, blank), (4, blue), (-1, end)]:
                    self.assertLess(np.abs(frames[index] - np.asarray(expected)).mean(), 5.)
                mask = np.abs(frames[:5] - np.asarray(blank)).mean((1, 2, 3))
                self.assertTrue(np.all(np.diff(mask) > 1), mask)
            published = movie.read_bytes()
            self.assertNotEqual(subprocess.run(cmd, capture_output=True).returncode, 0)
            self.assertEqual(movie.read_bytes(), published)

    @unittest.skipUnless(shutil.which("ffmpeg"), "FFmpeg with libx264 required for MP4")
    def test_a_bad_action_cannot_leave_a_half_published_movie(self):
        from fixtures.oil import studio_study

        with TemporaryDirectory() as directory:
            output = Path(directory) / "partial.mp4"
            study = studio_study()
            study["actions"] = [{"op": "wait", "seconds": 1}, {"op": "bad"}]
            with self.assertRaises(ValueError):
                render(study, output)
            self.assertEqual(list(output.parent.iterdir()), [])
