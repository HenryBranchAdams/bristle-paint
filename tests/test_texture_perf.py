"""Check sparse surface updates and concurrent texture exports byte for byte."""
from contextlib import nullcontext
from dataclasses import replace
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from bristle_paint.native_surface import Layout, Snapshot, Stamp, Update, apply, decode, encode, make_update
from bristle_paint.painting import studio_document
from bristle_paint.texture_replay import write_replay


class SurfacePatches(unittest.TestCase):
    def test_changes_across_strips_and_clipped_halo(self):
        width, height = 513, 65
        layout = Layout("engine", "kernel", "test", "epoch", (width, height),
                        (1, 1, width - 2, height - 2), 50, 0)
        start = Snapshot(layout, Stamp(0, 0, "0" * 64, 0),
                         bytes(width * height * 3), bytes(width * height * 4))
        rgb, depth = bytearray(start.rgb), bytearray(start.height)
        # Cross a strip boundary in the first band. The second plane changes
        # an earlier tile and the single clipped halo site in the last band.
        rgb[255 * 3 + 2] = 1
        rgb[256 * 3] = 2
        struct.pack_into("<f", depth, 4 * (31 * width + 33), -0.0)
        struct.pack_into("<f", depth, len(depth) - 4, 3.25)
        end = replace(start, stamp=replace(start.stamp, sequence=1), rgb=bytes(rgb), height=bytes(depth))

        delta = make_update(start, end)
        self.assertIsInstance(delta, Update)
        self.assertEqual([index for index, _, _ in delta.tiles], [1, 7, 8, 50])
        self.assertEqual(apply(start, decode(encode(delta))), end)


class TextureExport(unittest.TestCase):
    def test_background_writer_preserves_bytes_and_propagates_failure(self):
        doc = studio_document(dict(canvas=dict(width=128, height=128), brushes=dict(tip=7)))
        doc["actions"] = [
            dict(op="load", brush="tip", color="#934833", amount=.6),
            dict(op="stroke", brush="tip", points=[[0, 18, 15, .3, 0], [60, 94, 66, .6, 0]]),
        ]
        with TemporaryDirectory() as folder:
            direct, threaded, failed = (Path(folder) / name for name in ("direct.zip", "threaded.zip", "failed.zip"))
            with patch("bristle_paint.texture_replay.ThreadPoolExecutor", return_value=nullcontext()) as pool:
                write_replay(doc, direct, None, 20, None, 0, {})
            pool.assert_called_once()
            write_replay(doc, threaded, None, 20, None, 0, {})
            self.assertEqual(direct.read_bytes(), threaded.read_bytes())

            with patch("bristle_paint.texture_replay.png", side_effect=OSError("encoding failed")):
                with self.assertRaisesRegex(OSError, "encoding failed"):
                    write_replay(doc, failed, None, 20, None, 0, {})
            self.assertFalse(failed.exists())
