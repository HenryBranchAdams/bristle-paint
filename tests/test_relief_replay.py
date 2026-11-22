"""Check native tile registration and journal replay with the public command."""
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile
import zlib


ROOT = Path(__file__).resolve().parents[1]


def cli(*args, check=True, commands=None):
    return subprocess.run([sys.executable, str(ROOT / "paint.py"), *map(str, args)],
                          check=check, input=commands, text=True, capture_output=True)


def fields(stream, manifest, frame):
    width, height = manifest["canvas_wh"]
    rgb, depth = bytearray(width * height * 3), bytearray(width * height * 4)
    for region, index in zip(manifest["regions"], frame["tiles"], strict=True):
        field = manifest["fields"][index]
        stream.seek(field["offset"])
        data = zlib.decompress(stream.read(field["size"]))
        assert sha256(data).hexdigest() == field["sha256"]
        x, y, w, h = region["vertices"]
        sx, sy, sw, sh = region["samples"]
        for row in range(y, y + h):
            dst = row * width + x
            src = (row - sy) * sw + x - sx
            rgb[dst * 3:(dst + w) * 3] = data[src * 3:(src + w) * 3]
            depth[dst * 4:(dst + w) * 4] = data[sw * sh * 3 + src * 4:sw * sh * 3 + (src + w) * 4]
    return rgb, depth


class ReliefReplay(unittest.TestCase):
    def test_crossing_registered_through_every_native_sample(self):
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            document = json.loads((ROOT / "studies" / "artist-flat.json").read_text())
            document["actions"].extend([dict(op="wait", seconds=.25),
                                        dict(op="stroke", points=[[0, 215, 123, .62, 42]])])
            study = folder / "crossing.json"
            study.write_text(json.dumps(document))
            journal = folder / "crossing.sqlite"
            cli("serve", journal, "--study", study, commands='{"op":"quit"}\n')
            journal_bytes = journal.read_bytes()

            # The region has a surrounding halo and crosses tile edges on both axes.
            options = ["--after", 2, "--crop", 67, 41, 482, 208, "--every-ms", 65]
            bundle, capture, from_journal = (folder / name for name in ("control.zip", "native", "journal"))
            cli("texture-replay", study, bundle, *options)
            cli("relief-replay", "capture", study, capture, *options)
            cli("relief-replay", "capture", journal, from_journal, "--journal", *options)
            for name in ("manifest.json", "fields.bin"):
                self.assertEqual((capture / name).read_bytes(), (from_journal / name).read_bytes())
            self.assertEqual(journal.read_bytes(), journal_bytes)

            manifest = json.loads((capture / "manifest.json").read_bytes())
            self.assertEqual(manifest["canvas_wh"], [484, 210])
            self.assertEqual(manifest["view_xywh"], [1, 1, 482, 208])
            frames = manifest["frames"]
            self.assertGreater(len(manifest["regions"]), 4)
            self.assertEqual([f["revision"] for f in frames if f["phase"] == "stroke-end"], [5, 6, 7, 8, 10])
            self.assertEqual(frames[-1]["native_ms"], frames[-2]["native_ms"])
            self.assertEqual(frames[-2]["phase"], "wait-end")

            with ZipFile(bundle) as reference, (capture / "fields.bin").open("rb") as stream:
                expected = json.loads(reference.read("manifest.json"))
                self.assertEqual(manifest["source"]["history"], expected["history"])
                self.assertEqual(len(frames), len(expected["frames"]))
                _, _, w, h = manifest["view_xywh"]
                stride = manifest["canvas_wh"][0] * 3
                for frame, control in zip(frames, expected["frames"], strict=True):
                    self.assertEqual((frame["revision"], frame["native_ms"], frame["phase"]),
                                     (control["revision"], control["time_ms"], control["phase"]))
                    rgb, depth = fields(stream, manifest, frame)
                    self.assertEqual(sha256(rgb).hexdigest(), frame["albedo_sha256"])
                    cropped = b"".join(rgb[row * stride + 3:row * stride + 3 + w * 3] for row in range(1, h + 1))
                    self.assertEqual(sha256(cropped).hexdigest(), control["albedo_rgb_sha256"])
                    self.assertEqual(sha256(depth).hexdigest(), control["height_f32le_sha256"])

            with sqlite3.connect(journal) as db:
                db.execute("UPDATE events SET digest=? WHERE rev=5", ("0" * 64,))
            invalid = folder / "invalid"
            bad = cli("relief-replay", "capture", journal, invalid, "--journal", *options, check=False)
            self.assertNotEqual(bad.returncode, 0)
            self.assertIn("stored gesture history failed", bad.stderr)
            self.assertFalse(invalid.exists())


if __name__ == "__main__":
    unittest.main()
