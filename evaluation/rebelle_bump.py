"""Decode the single-channel ZIP16 scanline EXR written by the registered Rebelle exports."""
import struct
import zlib

import numpy as np


MAX_HEADER = 64 * 1024
MAX_DIMENSION = 4096
BLOCK_ROWS = 16


def _header(data, size):
    if data[:8] != struct.pack("<II", 20000630, 2):
        raise ValueError("Expected a version-2 single-part scanline EXR")
    pos = 8
    limit = min(MAX_HEADER, len(data))

    def name():
        nonlocal pos
        # Version 2 without the long-names flag permits 31 bytes plus the terminator.
        end = data.find(b"\0", pos, min(pos + 32, limit))
        if end < 0:
            raise ValueError("Invalid or truncated EXR header name")
        value = data[pos:end]
        pos = end + 1
        return value

    width, height = size
    box = struct.pack("<4i", 0, 0, width - 1, height - 1)
    channels = tuple(b"Y\0" + struct.pack("<iB3xii", 1, linear, 1, 1) + b"\0" for linear in (0, 1))
    expected = {
        b"channels": (b"chlist", channels),
        b"compression": (b"compression", (b"\x03",)),
        b"dataWindow": (b"box2i", (box,)),
        b"displayWindow": (b"box2i", (box,)),
        b"lineOrder": (b"lineOrder", (b"\0",)),
        b"pixelAspectRatio": (b"float", (struct.pack("<f", 1),)),
        b"screenWindowCenter": (b"v2f", (struct.pack("<2f", 0, 0),)),
        b"screenWindowWidth": (b"float", (struct.pack("<f", 1),)),
    }
    seen = set()
    while key := name():
        kind = name()
        if not kind or key in seen or pos + 4 > limit:
            raise ValueError("Missing type, duplicate attribute or truncated EXR header")
        seen.add(key)
        count, = struct.unpack_from("<I", data, pos)
        pos += 4
        if count > limit - pos:
            raise ValueError("EXR attribute exceeds its header bounds")
        if key in expected:
            required_type, values = expected[key]
            if kind != required_type or data[pos:pos + count] not in values:
                raise ValueError(f"Unexpected EXR {key.decode()} type or value")
        pos += count
    if missing := expected.keys() - seen:
        raise ValueError(f"Missing EXR attribute {min(missing).decode()}")
    return pos


def _unzip(payload, expected):
    decoder = zlib.decompressobj()
    try:
        raw = decoder.decompress(payload, expected + 1)
    except zlib.error as error:
        raise ValueError("Invalid EXR ZIP stream") from error
    if len(raw) != expected or not decoder.eof or decoder.unused_data or decoder.unconsumed_tail:
        raise ValueError("EXR ZIP stream has invalid length or trailing data")
    # Reverse the byte predictor modulo 256, then interleave the two byte planes.
    delta = np.frombuffer(raw, dtype=np.uint8).copy()
    delta[1:] -= 128
    np.cumsum(delta, dtype=np.uint8, out=delta)
    interleaved = np.empty_like(delta)
    split = expected // 2
    interleaved[::2] = delta[:split]
    interleaved[1::2] = delta[split:]
    return interleaved


def decode_bump(data: bytes, size=(320, 260)) -> np.ndarray:
    """Return a finite float64 height plane in native pixel order and native value units.

    The registered export has unit pixel aspect, matching zero-origin data and display
    windows, and adjacent increasing-Y blocks. ZIP16 can store incompressible blocks raw.
    """
    if not isinstance(data, bytes):
        raise ValueError("EXR input must be bytes")
    if (not isinstance(size, (list, tuple)) or len(size) != 2
            or any(type(n) is not int or not 1 <= n <= MAX_DIMENSION for n in size)):
        raise ValueError(f"EXR width and height must be integers from 1 to {MAX_DIMENSION}")
    width, height = size
    pos = _header(data, size)
    blocks = (height + BLOCK_ROWS - 1) // BLOCK_ROWS
    if len(data) - pos < blocks * 8:
        raise ValueError("Truncated EXR block offset table")
    if len(data) - pos > blocks * 16 + width * height * 2:
        raise ValueError("EXR payload exceeds the maximum framed image size")
    offsets = struct.unpack_from(f"<{blocks}Q", data, pos)
    pos += blocks * 8
    field = np.empty((height, width), dtype=np.float64)
    for i, offset in enumerate(offsets):
        if offset != pos or len(data) - pos < 8:
            raise ValueError("Invalid or out-of-order EXR block offset")
        y, count = struct.unpack_from("<iI", data, pos)
        pos += 8
        if y != BLOCK_ROWS * i:
            raise ValueError("Unexpected EXR scanline order or position")
        rows = min(BLOCK_ROWS, height - y)
        expected = rows * width * 2
        if not 0 < count <= expected or count > len(data) - pos:
            raise ValueError("Invalid or truncated EXR block payload")
        payload = memoryview(data)[pos:pos + count]
        pos += count
        raw = payload if count == expected else _unzip(payload, expected)
        samples = np.frombuffer(raw, dtype="<f2").reshape(rows, width)
        if not np.isfinite(samples).all():
            raise ValueError("EXR height contains a non-finite value")
        field[y:y + rows] = samples
    if pos != len(data):
        raise ValueError("Trailing data after final EXR block")
    return field
