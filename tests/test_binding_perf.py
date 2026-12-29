"""Check that faster native readback and journal preparation preserve exact data."""
import random
import struct
import unittest
import zlib

from bristle_paint.engine import Engine, default_surface_light, png
from test_brush_heads import coupon, dab


class BindingParity(unittest.TestCase):
    def test_lit_crop_matches_relighting_without_mutating_supplied_albedo(self):
        crop = (11, 12, 47, 43)
        lamp = default_surface_light()
        with Engine(coupon()) as engine:
            for action in dab("stamp", 42, 35, 90):
                engine.apply(action)
            pigment = engine.pixels(crop, albedo=True)[2]
            external = bytearray(pigment)
            lit = engine.pixels(crop, light=lamp)[2]
            self.assertNotEqual(lit, pigment)
            self.assertEqual(lit, engine.illuminate(external, lamp, crop))
            self.assertEqual(external, pigment)

    def test_pose_compaction_respects_wrap_and_lean(self):
        with Engine(coupon(scale=1)) as engine:
            path = [[0, 0, 2, .5, 350], [5, 3, 4, .5, 0], [10, 6, 6, .5, 10]]
            self.assertEqual(len(engine.stroke_poses(path, False)), 2)
            path[1][4] = 180
            self.assertEqual(len(engine.stroke_poses(path, False)), 3)
            path[1][4] = 0
            path[1].append(.01)
            poses = engine.stroke_poses(path, False)
            self.assertEqual(len(poses), 3)
            self.assertEqual(poses[1].lean, .01)

    def test_png_strips_keep_one_exact_stream_and_checksum(self):
        # Odd sizes exercise the final partial strip. Noise forces multiple
        # compressed blocks and a checksum spanning their boundaries.
        width, height = 257, 395
        stride = 3 * width
        raw = random.Random(7).randbytes(height * stride)
        rows = b"".join(b"\0" + raw[i:i + stride] for i in range(0, len(raw), stride))

        def chunk(name, data):
            return struct.pack(">I", len(data)) + name + data + struct.pack(">I", zlib.crc32(name + data))

        header = struct.pack(">2I5B", width, height, 8, 2, 0, 0, 0)
        expected = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header)
                    + chunk(b"IDAT", zlib.compress(rows, 4)) + chunk(b"IEND", b""))
        self.assertEqual(png((width, height, bytearray(raw))), expected)
