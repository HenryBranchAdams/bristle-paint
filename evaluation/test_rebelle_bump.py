import struct
import unittest
import zlib

import numpy as np

from rebelle_bump import decode_bump


def attribute(name, kind, value):
    return name + b"\0" + kind + b"\0" + struct.pack("<I", len(value)) + value


def packet(values, *, zip_blocks=(), attributes=(), omit=(), payloads=None):
    height, width = values.shape
    box = struct.pack("<4i", 0, 0, width - 1, height - 1)
    attrs = {
        b"channels": (b"chlist", b"Y\0" + struct.pack("<i4xii", 1, 1, 1) + b"\0"),
        b"compression": (b"compression", b"\3"),
        b"dataWindow": (b"box2i", box),
        b"displayWindow": (b"box2i", box),
        b"lineOrder": (b"lineOrder", b"\0"),
        b"pixelAspectRatio": (b"float", struct.pack("<f", 1)),
        b"screenWindowCenter": (b"v2f", struct.pack("<2f", 0, 0)),
        b"screenWindowWidth": (b"float", struct.pack("<f", 1)),
        b"capDate": (b"string", b"native fixture"),
    }
    attrs.update(attributes)
    header = (struct.pack("<II", 20000630, 2)
              + b"".join(attribute(key, *v) for key, v in attrs.items() if key not in omit) + b"\0")
    chunks = []
    for i, y in enumerate(range(0, height, 16)):
        raw = values[y:y + 16].astype("<f2").tobytes()
        if payloads is not None:
            raw = payloads[i]
        elif i in zip_blocks:
            shuffled = raw[::2] + raw[1::2]
            predicted = shuffled[:1] + bytes((b - a + 128) % 256 for a, b in zip(shuffled, shuffled[1:]))
            packed = zlib.compress(predicted)
            assert len(packed) < len(raw), "choose a compressible fixture"
            raw = packed
        chunks.append(struct.pack("<iI", y, len(raw)) + raw)
    pos = len(header) + 8 * len(chunks)
    offsets = []
    for chunk in chunks:
        offsets.append(pos)
        pos += len(chunk)
    table = b"".join(struct.pack("<Q", offset) for offset in offsets)
    return header + table + b"".join(chunks), len(header), offsets


class RebelleBump(unittest.TestCase):
    def setUp(self):
        self.size = (13, 19)
        self.values = np.repeat(np.arange(19)[:, None] * .25 - 3.5, 13, axis=1).astype("<f2")

    def test_raw_zip_and_short_final_block(self):
        for compressed in ((), (0,), (1,), (0, 1)):
            with self.subTest(compressed=compressed):
                data, _, _ = packet(self.values, zip_blocks=compressed)
                decoded = decode_bump(data, self.size)
                self.assertEqual(decoded.dtype, np.float64)
                np.testing.assert_array_equal(decoded, self.values)

    def test_default_frame_signed_half_extremes_and_linear_channel(self):
        values = np.zeros((260, 320), dtype="<f2")
        values[0, :5] = [-65504, -0., 2**-24, .25, 65504]
        attrs = {b"channels": (b"chlist", b"Y\0" + struct.pack("<iB3xii", 1, 1, 1, 1) + b"\0")}
        data, _, _ = packet(values, zip_blocks=range(17), attributes=attrs)
        self.assertEqual(decode_bump(data).tobytes(), values.astype(np.float64).tobytes())

    def test_rejects_unregistered_framing_or_channel_layout(self):
        box = struct.pack("<4i", 1, 0, 13, 18)
        variants = [
            {b"dataWindow": (b"box2i", box)}, {b"displayWindow": (b"box2i", box)},
            {b"dataWindow": (b"box2f", struct.pack("<4i", 0, 0, 12, 18))},
            {b"lineOrder": (b"lineOrder", b"\1")}, {b"compression": (b"compression", b"\2")},
            {b"pixelAspectRatio": (b"float", struct.pack("<f", .5))},
            {b"screenWindowCenter": (b"v2f", struct.pack("<2f", 0, 1))},
        ]
        for channel in (b"Z\0" + struct.pack("<i4xii", 1, 1, 1), b"Y\0" + struct.pack("<i4xii", 2, 1, 1),
                        b"Y\0" + struct.pack("<i4xii", 1, 1, 2), b"Y\0" + struct.pack("<i4xii", 1, 1, 1) * 2):
            variants.append({b"channels": (b"chlist", channel + b"\0")})
        for attrs in variants:
            with self.subTest(attrs=attrs), self.assertRaisesRegex(ValueError, "Unexpected EXR"):
                decode_bump(packet(self.values, attributes=attrs)[0], self.size)
        with self.assertRaisesRegex(ValueError, "Missing EXR attribute"):
            decode_bump(packet(self.values, omit=[b"compression"])[0], self.size)
        with self.assertRaisesRegex(ValueError, "dataWindow"):
            decode_bump(packet(self.values)[0], (19, 13))

    def test_validates_header_and_size_before_allocating(self):
        data, table, _ = packet(self.values)
        for bad in (data[:3], data[:4] + struct.pack("<I", 0x1002) + data[8:],
                    data[:8] + b"N" * 32 + data[8:],
                    data[:table - 1] + attribute(b"channels", b"chlist", b"") + data[table - 1:],
                    data[:8] + b"attr\0type\0" + struct.pack("<I", 10000000) + data[8:]):
            with self.subTest(prefix=bad[:15]), self.assertRaises(ValueError):
                decode_bump(bad, self.size)
        for size in ((0, 10), (5000, 2), (True, 20), (12.5, 19), (320,), None):
            with self.subTest(size=size), self.assertRaisesRegex(ValueError, "width and height"):
                decode_bump(data, size)

    def test_truncated_and_misordered_chunks(self):
        data, table, (first, last) = packet(self.values, zip_blocks=(0, 1))
        for pos in (8, table - 1, first - 1, first + 7, last, len(data) - 1):
            with self.subTest(pos=pos), self.assertRaises(ValueError):
                decode_bump(data[:pos], self.size)
        for pos, fmt, value in [(table, "<Q", table), (table, "<Q", last),
                                (table + 8, "<Q", first), (table + 8, "<Q", last + 1),
                                (first, "<i", 16), (last, "<i", 0), (last, "<i", -16),
                                (first + 4, "<I", 0), (first + 4, "<I", 1000000)]:
            bad = bytearray(data)
            struct.pack_into(fmt, bad, pos, value)
            with self.subTest(pos=pos, value=value), self.assertRaises(ValueError):
                decode_bump(bytes(bad), self.size)
        with self.assertRaisesRegex(ValueError, "Trailing"):
            decode_bump(data + b"\0", self.size)

    def test_requires_one_complete_zip_stream_with_exact_bounded_output(self):
        values = self.values[:16]
        expected = values.nbytes
        good = zlib.compress(bytes(expected))
        for packed in (zlib.compress(bytes(expected - 1)), zlib.compress(bytes(expected + 1)),
                       good[:-1], good + b"x", good * 2, b"not zlib"):
            image, _, _ = packet(values, payloads=[packed])
            with self.subTest(length=len(packed)), self.assertRaisesRegex(ValueError, "ZIP"):
                decode_bump(image, (13, 16))

    def test_rejects_nonfinite_raw_and_compressed_heights(self):
        for number in (float("nan"), float("inf"), -float("inf")):
            values = self.values.copy()
            values[3, 9] = number
            for compressed in ((), (0,)):
                with self.subTest(value=number, compressed=compressed), self.assertRaisesRegex(ValueError, "non-finite"):
                    decode_bump(packet(values, zip_blocks=compressed)[0], self.size)


if __name__ == "__main__":
    unittest.main()
