from contextlib import closing
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))
from fixtures.oil import studio_study
from paint import Session, new_session


class PaintingRenderCheck(unittest.TestCase):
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
