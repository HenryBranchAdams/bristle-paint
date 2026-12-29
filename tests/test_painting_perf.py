"""Keep optimized setup and RGB comparisons faithful to a cold replay."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from bristle_paint import create, engine, painting, resume


class PaintingPerformance(unittest.TestCase):
    def test_new_studio_reuses_the_canvas_for_its_first_observation(self):
        with TemporaryDirectory() as folder:
            journal = Path(folder) / "panel.sqlite"
            stdout = StringIO()
            setup = dict(canvas=dict(width=72, height=50))
            with (patch.object(painting, "Engine", wraps=engine.Engine) as prepare,
                  patch.object(sys, "stdin", StringIO()), redirect_stdout(stdout)):
                painting.serve(journal, None, studio_setup=setup)
            self.assertEqual(prepare.call_count, 1)
            image = Path(json.loads(stdout.getvalue())["image"])
            fresh = journal.with_suffix(".png")
            with resume(journal) as panel:
                panel.render(fresh)
            self.assertEqual(image.read_bytes(), fresh.read_bytes())

    def test_frame_export_reuses_only_the_final_revision(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            with create(root / "panel.sqlite", 64, 40) as panel:
                last_stroke = panel.stroke((5, 12), (54, 28), color="#2d4858")
                panel.glaze((9, 10), (50, 30), width=12, color="#772319")
            study = painting.open_painting(root / "panel.sqlite").document
            output, frames = root / "output.png", root / "frames"
            for through, encodes in ((0, 1), (last_stroke, 2), (last_stroke + 1, 3)):
                with patch.object(painting, "png", wraps=painting.png) as encode:
                    painting.render(study, output, frames=frames, through=through)
                self.assertEqual(encode.call_count, encodes)
                painting.render(study, root / "cold.png", through=through)
                self.assertEqual(output.read_bytes(), (root / "cold.png").read_bytes())

    def test_validated_canvas_is_used_once_and_released_on_publication_failure(self):
        prepared = []

        def build(document):
            prepared.append(engine.Engine(document))
            return prepared[-1]

        with TemporaryDirectory() as folder:
            journal = Path(folder) / "panel.sqlite"
            with (patch.object(painting, "Engine", build),
                  patch.object(engine, "ground_config", wraps=engine.ground_config) as ground):
                with create(journal, 64, 40, palette="winton-v1") as panel:
                    panel.stroke((5, 12), (54, 28), color={"yellow": 2, "blue": 1})
                    self.assertEqual(len(prepared), 1)
                    self.assertEqual(ground.call_count, 1)
                    live = prepared[0]
                    expected = live.pixels(), live.surface("amount"), live.stats()
                self.assertIsNone(live.handle)
                with self.assertRaises(FileExistsError), create(journal, 80, 60):
                    self.fail("a second creator replaced the first journal")
                self.assertTrue(all(item.handle is None for item in prepared))
            with resume(journal) as restored:
                replay = restored._session.engine
                self.assertEqual((replay.pixels(), replay.surface("amount"), replay.stats()), expected)

    def test_rgb_bounds_count_and_overlay_use_only_changed_pixels(self):
        crop = (13, 29, 7, 5)
        before = bytes([21, 127, 53, 11, 128, 78, 9, 10, 11] * 12)[:7 * 5 * 3]
        self.assertEqual(painting.preview_rgb_change(before, before, crop),
                         dict(changed_sites=0, bounds_xyxy_exclusive=None))
        after = bytearray(before)
        # Differences in each channel, a gap, and two changes in one pixel.
        for site, channel in ((7, 0), (10, 1), (10, 2), (12, 2), (27, 1)):
            after[3 * site + channel] ^= 128
        expected = bytearray(after)
        for site in (7, 10, 12, 27):
            pos = 3 * site
            tint = (255, 54, 184) if after[pos + 1] >= 128 else (255, 224, 58)
            expected[pos:pos + 3] = bytes((v + 3 * t) // 4 for v, t in zip(after[pos:pos + 3], tint))
        for overlay in (None, bytearray(after)):
            result = painting.preview_rgb_change(before, bytes(after), crop, overlay)
            self.assertEqual(result, dict(changed_sites=4, bounds_xyxy_exclusive=[13, 30, 20, 33]))
            if overlay is not None:
                self.assertEqual(overlay, expected)
