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
    def test_lamp_crosses_the_finished_panel_and_lands_on_the_same_print(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "paint.sqlite"
            with create(source, 118, 86, brushes={"r": (22, "round-v2")}) as p:
                p.stroke((5, 60), (49, 16), (112, 41), pressure=.8, color="#a96630", ms=25)
                p.glaze((16, 12), (76, 45), width=27, color="#65224c")
                for turn in (0, -90, -180):
                    p.render(root / f"{turn}.png", light_turn=turn)
            plain = render(source, root / "plain.mp4", fps=12)
            movie = root / "reveal.mp4"
            result = subprocess.run([sys.executable, ROOT / "paint.py", "render", source, movie,
                                     "--light-turn", "-180", "--fps", "12"], text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            reveal = json.loads(result.stdout)
            self.assertEqual(reveal["frames"], plain["frames"] + 24)
            self.assertEqual(reveal["strokes"], 1)
            self.assertEqual(reveal["image_sha256"], hashlib.sha256((root / "-180.png").read_bytes()).hexdigest())
            self.assertNotEqual(reveal["image_sha256"], plain["image_sha256"])
            raw = subprocess.check_output(["ffmpeg", "-v", "error", "-i", movie, "-pix_fmt", "rgb24",
                                           "-f", "rawvideo", "-"])
            frames = np.frombuffer(raw, np.uint8).reshape(-1, 86, 118, 3).astype(float)
            self.assertEqual(len(frames), reveal["frames"])
            self.assertEqual(len({f.tobytes() for f in frames[3:27]}), 24)
            for i, angle in ((2, 0), (14, -90), (-1, -180)):
                with Image.open(root / f"{angle}.png") as expected:
                    self.assertLess(np.abs(frames[i] - np.asarray(expected)).mean(), 5.)

    def test_turned_light_respects_print_scale_and_invalid_turns_publish_nothing(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "paint.sqlite"
            with create(source, 77, 47, brushes={"tip": 12}) as p:
                p.stroke((2, 21), (69, 8), color="#276c8a")
                p.render(root / "turned.png", light_turn=78)
            for angle in (361, float("nan"), True):
                with self.assertRaisesRegex(ValueError, "light_turn"):
                    render(source, root / "bad.mp4", light_turn=angle)
                self.assertFalse((root / "bad.mp4").exists())
            render(source, root / "print.png", light_turn=-282)
            self.assertEqual((root / "print.png").read_bytes(), (root / "turned.png").read_bytes())
            render(source, root / "smaller.png", light_turn=78, view_divisor=2)
            with Image.open(root / "smaller.png") as small:
                self.assertEqual(small.size, (39, 24))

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
