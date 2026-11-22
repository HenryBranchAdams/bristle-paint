"""Indexed compression of the exact-build restart probe's native stream."""

from hashlib import sha256
from io import RawIOBase
from struct import Struct
import zlib

import numpy as np


RECORDS = 2048
CELL_START, CELL_BYTES = 372, 168
HAIR_BYTES, BRUSH_BYTES, CURING_BYTES = 312, 16, 264
MAGIC = b"BRSTZIP1"
HEADER = Struct("<8sIQQQ")
BLOCK = Struct("<II")


def probe_geometry(canvas, sections):
    """Validate the same-build layout before trusting its record counts."""
    cells = canvas["width"] * canvas["height"]
    brush_end = sections["curing_rows"]
    brush_bytes = brush_end - sections["brushes"]
    cured, tail = divmod(sections["raw_bytes"] - brush_end, CURING_BYTES)
    if (sections["active_window"] != 36 or sections["brushes"] != CELL_START + cells * CELL_BYTES or
        brush_end != sections["curing_count"] + 8 or not 8 <= brush_bytes <= 4 << 20 or
        tail or not 0 <= cured <= cells):
        raise ValueError("checkpoint does not match the measured native layout")
    return cells, brush_bytes, cured


def engine_geometry(engine):
    return (engine.config["canvas"]["width"] * engine.config["canvas"]["height"],
            8 + sum(BRUSH_BYTES + HAIR_BYTES * brush["hairs"] for brush in engine.stats()["brushes"].values()),
            engine.lib.bp_probe_curing_cells(engine.handle))


def blocks(cells, brush_bytes, cured):
    for width, count in ((1, CELL_START), (CELL_BYTES, cells), (1, brush_bytes), (CURING_BYTES, cured)):
        for start in range(0, count, RECORDS):
            yield width, min(count - start, RECORDS)


def exact_read(stream, count):
    data = stream.read(count)
    if len(data) != count:
        raise ValueError("truncated compact checkpoint")
    return data


def decode_block(data, width, records):
    expected = width * records
    deflate = zlib.decompressobj()
    try:
        packed = deflate.decompress(data, expected + 1)
    except zlib.error as error:
        raise ValueError("invalid compressed checkpoint block") from error
    if len(packed) != expected or not deflate.eof or deflate.unused_data or deflate.unconsumed_tail:
        raise ValueError("invalid unpacked checkpoint block length")
    return np.frombuffer(packed, np.uint8).reshape(width, records).T.tobytes() if width > 1 else packed


class CompactWriter:
    def __init__(self, destination, geometry, *, verify=False):
        self.destination = destination
        self.blocks = iter(blocks(*geometry))
        self.pending = bytearray()
        self.block = next(self.blocks)
        self.decoded = sha256() if verify else None
        self.raw = sha256()
        self.direct = zlib.compressobj(level=1, wbits=31) if verify else None
        self.shuffled = zlib.compressobj(level=1, wbits=31) if verify else None
        self.direct_bytes = self.shuffled_bytes = 0
        self.raw_bytes = 0
        destination.write(HEADER.pack(MAGIC, 1, *geometry))

    def write(self, data):
        total = len(data)
        self.raw.update(data)
        self.raw_bytes += total
        if self.direct is not None:
            self.direct_bytes += len(self.direct.compress(data))
        while data:
            if self.block is None:
                raise ValueError("checkpoint grew beyond its declared native layout")
            width, records = self.block
            count = min(width * records - len(self.pending), len(data))
            self.pending.extend(data[:count])
            data = data[count:]
            if len(self.pending) == width * records:
                self._write_block(width, records)
        return total

    def _write_block(self, width, records):
        if width > 1:
            transformed = np.frombuffer(self.pending, np.uint8).reshape(records, width).T.tobytes()
        else:
            transformed = self.pending
        compressed = zlib.compress(transformed, level=1)
        self.destination.write(BLOCK.pack(width * records, len(compressed)))
        self.destination.write(compressed)
        if self.decoded is not None:
            self.shuffled_bytes += len(self.shuffled.compress(transformed))
            decoded = decode_block(compressed, width, records)
            if decoded != self.pending:
                raise ValueError("checkpoint compression changed native bytes")
            self.decoded.update(decoded)
        self.pending.clear()
        self.block = next(self.blocks, None)

    def finish(self):
        if self.block is not None or self.pending:
            raise ValueError("checkpoint ended before its declared native layout")
        report = dict(raw_native_bytes=self.raw_bytes, exact_native_sha256=self.raw.hexdigest())
        if self.decoded is not None:
            if self.decoded.digest() != self.raw.digest():
                raise ValueError("checkpoint compression changed the native stream")
            report.update(direct_gzip_bytes=self.direct_bytes + len(self.direct.flush()),
                          shuffled_gzip_bytes=self.shuffled_bytes + len(self.shuffled.flush()))
        return report


class CompactReader(RawIOBase):
    def __init__(self, source, geometry):
        self.source = source
        magic, version, *stored = HEADER.unpack(exact_read(source, HEADER.size))
        if magic != MAGIC or version != 1 or tuple(stored) != tuple(geometry):
            raise ValueError("invalid compact checkpoint header")
        self.blocks = blocks(*geometry)
        self.pending = memoryview(b"")
        self.done = False

    def readable(self):
        return True

    def _next(self):
        shape = next(self.blocks, None)
        if shape is None:
            if self.source.read(1):
                raise ValueError("trailing compact checkpoint bytes")
            self.done = True
            return
        width, records = shape
        expected = width * records
        size, packed_size = BLOCK.unpack(exact_read(self.source, BLOCK.size))
        if size != expected or not 0 < packed_size <= expected + 2048:
            raise ValueError("invalid compact checkpoint block length")
        compressed = exact_read(self.source, packed_size)
        self.pending = memoryview(decode_block(compressed, width, records))

    def readinto(self, target):
        view = memoryview(target).cast("B")
        written = 0
        while view and not self.done:
            if not self.pending:
                self._next()
            length = min(len(view), len(self.pending))
            view[:length] = self.pending[:length]
            self.pending = self.pending[length:]
            view = view[length:]
            written += length
        return written
