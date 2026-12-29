"""Check packed byte order independently of the native decoder."""
from io import BytesIO
from struct import Struct
import unittest

from bristle_paint.engine import Engine
from bristle_paint.painting import studio_document
from bristle_paint.restart import capture_paint_state, restore_paint_state

HEADER = Struct("=III8I")
SECTION = Struct("=IQ")


class PackedCheckpoint(unittest.TestCase):
    def test_full_and_partial_columns_match_the_direct_paint_records(self):
        # 255 cells give a 128-cell block and a 127-cell tail. Each spectral
        # record has 31 floats, so its last four bytes also form a partial tile.
        doc = studio_document(dict(canvas=dict(width=17, height=15), brushes=dict(flat=4),
                                   palette="winton-v1", coat_extinction="finite-oil-v1"))
        with Engine(doc) as source:
            source.apply(dict(op="load", brush="flat", color={"yellow": 1}, tracer=1))
            source.apply(dict(op="stroke", brush="flat", points=[[0, 1, 2, .5, 0], [50, 16, 13, .8, 0]]))
            source.apply(dict(op="wait", seconds=86400))
            direct, columns = BytesIO(), BytesIO()
            tracer = capture_paint_state(source, direct)
            capture_paint_state(source, columns, packed=True)
        plain, packed = direct.getvalue(), columns.getvalue()
        _, _, _, w, h, _, _, _, cell_size, _, _ = HEADER.unpack_from(plain)
        kind, size = SECTION.unpack_from(plain, HEADER.size)
        self.assertEqual(kind, 1)
        end = HEADER.size + SECTION.size + size
        start = end - w * h * (cell_size + 31 * 4)
        for stride in (cell_size, 31 * 4):
            for i in range(0, w * h, 128):
                stop = start + min(128, w * h - i) * stride
                expected = b"".join(plain[start+j:stop:stride] for j in range(stride))
                self.assertEqual(packed[start:stop], expected)
                start = stop
        with Engine(doc) as restored:
            restore_paint_state(restored, BytesIO(packed), tracer)
            replay = BytesIO()
            capture_paint_state(restored, replay)
            self.assertEqual(plain, replay.getvalue())
