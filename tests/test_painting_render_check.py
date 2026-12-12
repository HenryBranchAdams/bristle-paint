from array import array
from contextlib import closing
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from PIL import Image
from png import Writer

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))
from fixtures.oil import studio_study
from painting import Session, new_session


class PaintingRenderCheck(unittest.TestCase):
    def test_packed_grayscale_transparency_uses_the_stored_sample_value(self):
        with TemporaryDirectory() as directory:
            journal = Path(directory) / "gray.sqlite"
            submitted = Path(directory) / "gray.png"
            ground = dict(sample_id="flat", width=1, height=1, pitch_mm=[32, 32], mm_per_unit=1,
                          datum_um=0, full_indent_um=10, paint_unit_um=10, height_um_f32le="AAAAAA==")
            new_session(journal, {"format": "bristle-paint/2", "canvas": {
                "width": 32, "height": 32, "paper": "#555555", "ground_map": ground}, "actions": []})
            command = [sys.executable, ROOT / "scripts/check_painting_render.py", journal, submitted]
            for depth, gray in ((2, 1), (4, 5)):
                for key in (0, gray):
                    with self.subTest(depth=depth, transparency_key=key):
                        writer = Writer(32, 32, greyscale=True, bitdepth=depth, transparent=key)
                        with submitted.open("wb") as output:
                            writer.write(output, [[gray] * 32] * 32)
                        result = subprocess.run(command, capture_output=True, text=True)
                        self.assertEqual(result.returncode, int(key == gray), result.stderr)
                        if key == gray:
                            self.assertIn("differs from the default native view", result.stderr)

    def test_16bit_rgb_and_alpha_must_match_at_full_precision(self):
        with TemporaryDirectory() as directory:
            journal = Path(directory) / "journal.sqlite"
            submitted = Path(directory) / "export.png"
            new_session(journal, studio_study())
            with closing(Session(journal)) as session:
                native = Path(session.handle({"op": "observe"})["image"])
            with Image.open(native) as image:
                width, height = image.size
                rgba = image.convert("RGBA").tobytes()
            writer = Writer(width, height, greyscale=False, alpha=True, bitdepth=16)
            command = [sys.executable, ROOT / "scripts/check_painting_render.py", journal, submitted]
            stride = 4 * width
            rows = [array("H", (value * 257 for value in rgba[start:start + stride]))
                    for start in range(0, len(rgba), stride)]
            for channel, mask in ((0, 0), (3, 0xff), (0, 1)):
                with self.subTest(channel=channel, mask=mask):
                    rows[0][channel] ^= mask
                    with submitted.open("wb") as output:
                        writer.write(output, rows)
                    rows[0][channel] ^= mask
                    result = subprocess.run(command, capture_output=True, text=True)
                    self.assertEqual(result.returncode, int(mask != 0), result.stderr)
                    if mask:
                        self.assertIn("differs from the default native view", result.stderr)

    def test_reencoded_native_view_passes_and_altered_export_fails(self):
        with TemporaryDirectory() as directory:
            journal = Path(directory) / "journal.sqlite"
            submitted = Path(directory) / "painting.png"
            new_session(journal, studio_study())
            with closing(Session(journal)) as session:
                native = Path(session.handle({"op": "observe"})["image"])
            with Image.open(native) as source:
                image = source.convert("RGBA")
            command = [sys.executable, ROOT / "scripts/check_painting_render.py", journal, submitted]
            image.save(submitted, compress_level=0)
            subprocess.run(command, capture_output=True, check=True)
            r, g, b, a = image.getpixel((0, 0))
            image.putpixel((0, 0), (255 - r, g, b, a))
            image.save(submitted)
            # Poison the warm preview too. Only replaying the journal catches the mismatch.
            native.write_bytes(submitted.read_bytes())
            result = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(result.returncode, 1, result.stderr)
            self.assertIn("differs from the default native view", result.stderr)


if __name__ == "__main__":
    unittest.main()
