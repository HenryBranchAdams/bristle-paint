"""BRSL frames transfer unlit sRGB and free-surface height from a committed canvas."""
from dataclasses import dataclass
import json
from math import isfinite
import re
import struct
import sys

from .engine import height_range
from .texture_replay import f32le, height_halo
from .replay_ground import restored_ground


PREFIX = struct.Struct("<4sII")
TILE = 32
MAX_AXIS = 16384
MAX_SITES = 4_194_304
MAX_UHD_SITES = 3840 * 2160
MAX_HEADER = 262_144
MAX_FRAME = PREFIX.size + MAX_HEADER + 15 * MAX_SITES
MAX_INT = (1 << 53) - 1
MAX_TILES = 16_384
TOKEN = re.compile(r"[A-Za-z0-9._:-]{1,128}")
DIGEST = re.compile(r"[0-9a-f]{64}")


class SurfaceError(ValueError):
    """Malformed frame or invalid publication metadata."""


class UnsupportedSurface(SurfaceError):
    """Unsupported version or unavailable physical calibration."""


class ResyncRequired(SurfaceError):
    """A fresh full snapshot is needed."""


@dataclass(frozen=True)
class Layout:
    engine: str
    kernel: str
    painting: str
    epoch: str
    canvas: tuple[int, int]
    view: tuple[int, int, int, int]
    pitch_um: float
    datum_um: float

    @property
    def capture(self):
        return height_halo(self.view, *self.canvas)


@dataclass(frozen=True)
class Stamp:
    sequence: int
    revision: int
    digest: str
    native_ms: float


@dataclass(frozen=True)
class Snapshot:
    """Store captured planes in row-major order, including the view's one-site halo.

    Heights are micrometers relative to the datum. Ground is already included in
    height. A restored ground is a display substrate for the same paint thickness.
    """

    layout: Layout
    stamp: Stamp
    rgb: bytes
    height: bytes
    ground: bytes | None = None
    restored_ground: bytes | None = None


@dataclass(frozen=True)
class Update:
    layout: Layout
    stamp: Stamp
    base: int
    tiles: tuple[tuple[int, bytes, bytes], ...]  # (index, RGB, height), in index order


def _require(condition, message):
    if not condition:
        raise SurfaceError(message)


def _uint(value, maximum=MAX_INT):
    return type(value) is int and 0 <= value <= maximum


def _finite(value):
    return type(value) in (int, float) and abs(value) <= 1.7976931348623157e308 and isfinite(value)


def _layout(layout, *, uhd=False):
    for token in (layout.engine, layout.kernel, layout.painting, layout.epoch):
        _require(isinstance(token, str) and TOKEN.fullmatch(token), "invalid identity")
    _require(type(layout.canvas) is tuple and len(layout.canvas) == 2
             and all(_uint(n, MAX_AXIS) and n for n in layout.canvas), "invalid canvas")
    _require(type(layout.view) is tuple and len(layout.view) == 4
             and all(_uint(n, MAX_AXIS) for n in layout.view), "invalid view")
    x, y, w, h = layout.view
    width, height = layout.canvas
    _require(w and h and x + w <= width and y + h <= height, "view outside canvas")
    _, _, cw, ch = layout.capture
    _require(cw * ch <= (MAX_UHD_SITES if uhd else MAX_SITES), "capture exceeds site limit")
    _require(_finite(layout.pitch_um) and layout.pitch_um > 0 and _finite(layout.datum_um),
             "invalid physical calibration")


def _stamp(stamp):
    _require(_uint(stamp.sequence) and _uint(stamp.revision), "invalid sequence or revision")
    _require(isinstance(stamp.digest, str) and DIGEST.fullmatch(stamp.digest), "invalid digest")
    _require(_finite(stamp.native_ms) and stamp.native_ms >= 0, "invalid native time")


def describe(engine, *, painting, epoch, sequence, revision, digest, crop=None, uhd=False):
    """Call on the live engine's owning thread at a serialized committed boundary."""
    from .engine import ENGINE_ID, NATIVE_ID

    ground = engine.config["canvas"].get("ground_map")
    if ground is None:
        raise UnsupportedSurface("native surface needs a physically mapped ground")
    layout = Layout(ENGINE_ID, NATIVE_ID, painting, epoch, (engine.width, engine.height),
                    tuple(engine.rectangle(crop)), 1000 * ground["mm_per_unit"] / engine.pixels_per_unit,
                    ground["datum_um"])
    _layout(layout, uhd=uhd)
    stamp = Stamp(sequence, revision, digest, 1000 * engine.stats()["time_seconds"])
    _stamp(stamp)
    return layout, stamp


def extract(engine, *, include_ground=False, **metadata):
    layout, stamp = describe(engine, **metadata)
    return read_snapshot(engine, layout, stamp, include_ground=include_ground)


def read_snapshot(engine, layout, stamp, *, include_ground=False):
    capture = layout.capture
    return Snapshot(layout, stamp, engine.pixels(capture, albedo=True)[2],
                    f32le(engine.surface("free_surface_um", capture)),
                    f32le(engine.surface("ground_um", capture)) if include_ground else None,
                    restored_ground(engine, capture) if include_ground else None)


def _grid(layout):
    _, _, w, h = layout.capture
    return (w + TILE - 1) // TILE, (h + TILE - 1) // TILE


def _region(layout, index):
    """Capture-local rectangle, including clipped edge tiles."""
    cols, rows = _grid(layout)
    _require(_uint(index, cols * rows - 1), "tile outside capture")
    _, _, w, h = layout.capture
    x, y = (index % cols) * TILE, (index // cols) * TILE
    return x, y, min(TILE, w - x), min(TILE, h - y)


def _tile(data, width, region, channels):
    x, y, w, h = region
    start = (y * width + x) * channels
    stride, size = width * channels, w * channels
    return b"".join(data[i:i + size] for i in range(start, start + h * stride, stride))


def changed_region(engine, capture, generation):
    """Cover the marked tiles with one read per plane, relative to the capture."""
    token, indices, _ = engine.consume_surface_tiles(capture, TILE, generation)
    width, height = capture[2:]
    if indices is None:
        return token, (0, 0, width, height)
    if not indices:
        return token, (0, 0, 0, 0)
    cols = (width + TILE - 1) // TILE
    left = min(i % cols for i in indices) * TILE
    right = min(width, (1 + max(i % cols for i in indices)) * TILE)
    top = indices[0] // cols * TILE
    bottom = min(height, (1 + indices[-1] // cols) * TILE)
    return token, (left, top, right - left, bottom - top)


def paste(dest, width, region, channels, data):
    x, y, w, h = region
    start = (y * width + x) * channels
    stride, size = width * channels, w * channels
    if not w or not h:
        return
    buffer = memoryview(dest)
    if width == w:
        buffer[start:start + h * stride] = data
        return
    for offset in range(0, h * size, size):
        buffer[start:start + size] = data[offset:offset + size]
        start += stride


def read_tile_update(engine, base, stamp, indices):
    """Read proven candidates and omit tiles whose subscribed bytes did not change."""
    layout = base.layout
    cols, rows = _grid(layout)
    # Each candidate needs two native reads and can materialize 7 KiB.
    # Bound both per-tile call overhead and the fraction of a small crop.
    if cols * rows > MAX_TILES or len(indices) > min(128, cols * rows // 4):
        return None
    ox, oy, width, _ = layout.capture
    changed = []
    for index in indices:
        x, y, w, h = region = _region(layout, index)
        native = (ox + x, oy + y, w, h)
        rgb = engine.pixels(native, albedo=True)[2]
        height = f32le(engine.surface("free_surface_um", native))
        if rgb != _tile(base.rgb, width, region, 3) or height != _tile(base.height, width, region, 4):
            changed.append((index, rgb, height))
    return Update(layout, stamp, base.stamp.sequence, tuple(changed))


def _mark_columns(old, new, start, end, tile_bytes, dirty):
    # Check eight tiles together so a thin diagonal needs only a few
    # comparisons per changed scanline, even on wide canvases.
    strip = 8 * tile_bytes
    for left in range(start, end, strip):
        right = min(left + strip, end)
        if old.startswith(new[left:right], left):
            continue
        for offset in range(left, right, tile_bytes):
            col = (offset - start) // tile_bytes
            if col not in dirty and not old.startswith(new[offset:min(offset + tile_bytes, right)], offset):
                dirty.add(col)


def _changed_tiles(base, target, width, height, cols):
    # Compare bands and scanlines against views without copying. A tile
    # is dirty as soon as either plane differs, including any halo site.
    planes = ((base.rgb, memoryview(target.rgb), 3), (base.height, memoryview(target.height), 4))
    indices = []
    for row, y in enumerate(range(0, height, TILE)):
        dirty = set()
        for old, new, n in planes:
            stride = width * n
            start, end = y * stride, min(height, y + TILE) * stride
            if old.startswith(new[start:end], start):
                continue
            for pos in range(start, end, stride):
                if len(dirty) == cols:
                    break
                if not old.startswith(new[pos:pos + stride], pos):
                    _mark_columns(old, new, pos, pos + stride, n * TILE, dirty)
        indices.extend(row * cols + col for col in sorted(dirty))
    return indices


def make_update(base, target):
    """Return a delta from a known base, or the target full snapshot."""
    if base is None or base.layout.epoch != target.layout.epoch:
        return target
    _successor(base, target)
    _require(target.stamp.sequence > base.stamp.sequence, "target must advance sequence")
    if base.ground != target.ground or base.restored_ground != target.restored_ground:
        return target
    if base.rgb == target.rgb and base.height == target.height:
        return Update(target.layout, target.stamp, base.stamp.sequence, ())
    _, _, width, height = target.layout.capture
    cols, rows = _grid(target.layout)
    if cols * rows > MAX_TILES:
        return target
    indices = _changed_tiles(base, target, width, height, cols)
    # If all tiles changed a patch adds a tile list to the full payload.
    # A restored ground also changes the full snapshot header size.
    if len(indices) == rows * cols and target.restored_ground is None:
        return target
    changed = []
    size = 0
    for index in indices:
        region = _region(target.layout, index)
        rgb, depth = _tile(target.rgb, width, region, 3), _tile(target.height, width, region, 4)
        changed.append((index, rgb, depth))
        size += len(rgb) + len(depth)
    delta = Update(target.layout, target.stamp, base.stamp.sequence, tuple(changed))
    if size + len(_header(delta)) >= 7 * width * height + len(_header(target)):
        return target
    return delta


def _successor(current, incoming):
    a, b = current.stamp, incoming.stamp
    if incoming.layout != current.layout:
        raise ResyncRequired("layout changed without a new epoch")
    if (b.revision < a.revision or b.native_ms < a.native_ms
            or (b.revision == a.revision and b.digest != a.digest)):
        raise ResyncRequired("inconsistent committed history")


def apply(current, frame, *, replace_epoch=False):
    """Apply a validated frame. Enable epoch replacement after selecting a new stream."""
    if current is not None and current.layout.epoch == frame.layout.epoch:
        if frame.stamp.sequence <= current.stamp.sequence:
            return current
        _successor(current, frame)
    elif current is not None and (not isinstance(frame, Snapshot) or not replace_epoch):
        raise ResyncRequired("unexpected surface epoch")
    if isinstance(frame, Snapshot):
        return frame
    if current is None or frame.base != current.stamp.sequence:
        raise ResyncRequired("missing exact base sequence")
    if not frame.tiles:
        return Snapshot(frame.layout, frame.stamp, current.rgb, current.height, current.ground, current.restored_ground)
    width = current.layout.capture[2]
    fields = bytearray(current.rgb), bytearray(current.height)
    for index, rgb, depth in frame.tiles:
        region = _region(frame.layout, index)
        for n, dest, source in zip((3, 4), fields, (rgb, depth)):
            paste(dest, width, region, n, source)
    return Snapshot(frame.layout, frame.stamp, bytes(fields[0]), bytes(fields[1]), current.ground, current.restored_ground)


def _header(frame):
    l, s = frame.layout, frame.stamp
    meta = dict(source=[l.engine, l.kernel, l.painting, l.epoch], canvas=l.canvas, view=l.view,
                pitch_um=l.pitch_um, datum_um=l.datum_um,
                target=[s.sequence, s.revision, s.digest, s.native_ms], phase="committed")
    if isinstance(frame, Update):
        meta.update(base=frame.base, tiles=[index for index, _, _ in frame.tiles])
    elif frame.restored_ground is not None:
        meta["restored_ground"] = True
    return json.dumps(meta, separators=(",", ":"), allow_nan=False).encode("ascii")


def _blocks(layout, stamp, base, indices, *, uhd=False):
    _layout(layout, uhd=uhd)
    _stamp(stamp)
    if indices is None:
        _, _, w, h = layout.capture
        return [w * h]
    _require(_uint(base) and base < stamp.sequence, "invalid base sequence")
    _require(type(indices) is list and len(indices) <= MAX_TILES, "invalid tile list")
    counts = []
    previous = -1
    for index in indices:
        _, _, w, h = _region(layout, index)
        _require(index > previous, "tiles must be unique and ordered")
        counts.append(w * h)
        previous = index
    return counts


def wire_header(frame):
    header = _header(frame)
    _require(len(header) <= MAX_HEADER, "oversized metadata")
    prepared = isinstance(frame, Snapshot) and frame.ground is not None
    return PREFIX.pack(b"BRSL", 2 if prepared else 1, len(header)) + header


def _height(data):
    # Decoding validates a view before copying. Only finiteness is needed,
    # so skip two passes for extrema on the portable path.
    if isinstance(data, memoryview) and sys.byteorder == "little":
        _require(all(map(isfinite, data.cast("f"))), "nonfinite height")
    else:
        _require(height_range(data) is not None, "nonfinite height")


def encode(frame, *, uhd=False):
    """Encode one full snapshot or update, validating both planes."""
    if isinstance(frame, Snapshot):
        counts = _blocks(frame.layout, frame.stamp, None, None, uhd=uhd)
        blocks = [(frame.rgb, frame.height)]
    else:
        counts = _blocks(frame.layout, frame.stamp, frame.base, [i for i, _, _ in frame.tiles], uhd=uhd)
        blocks = [(rgb, depth) for _, rgb, depth in frame.tiles]
    for count, (rgb, depth) in zip(counts, blocks, strict=True):
        _require(type(rgb) is bytes and type(depth) is bytes and
                 len(rgb) == 3 * count and len(depth) == 4 * count, "invalid plane lengths")
        _height(depth)
    ground = frame.ground if isinstance(frame, Snapshot) else None
    restored = frame.restored_ground if isinstance(frame, Snapshot) else None
    _require(restored is None or ground is not None, "restoration needs a prepared ground")
    for plane in (ground, restored):
        if plane is not None:
            _require(type(plane) is bytes and len(plane) == 4 * counts[0], "invalid ground length")
            _height(plane)
    return b"".join((wire_header(frame),
                     *(field for pair in blocks for field in pair), ground or b"", restored or b""))


def _object(pairs):
    result = dict(pairs)
    _require(len(result) == len(pairs), "duplicate metadata key")
    return result


def _json_integer(token):
    # Keep signed zero valid in physical fields while rejecting it in unsigned fields.
    return -0.0 if token == "-0" else int(token)


def decode(data, *, uhd=False):
    """Validate one complete frame before copying any plane data."""
    max_frame = PREFIX.size + MAX_HEADER + 15 * MAX_UHD_SITES if uhd else MAX_FRAME
    _require(PREFIX.size <= len(data) <= max_frame, "invalid frame length")
    magic, version, length = PREFIX.unpack_from(data)
    _require(magic == b"BRSL", "invalid surface magic")
    if version not in (1, 2):
        raise UnsupportedSurface("unsupported surface version")
    offset = PREFIX.size + length
    _require(0 < length <= MAX_HEADER and offset <= len(data), "invalid metadata length")
    try:
        meta = json.loads(bytes(data[PREFIX.size:offset]).decode("ascii"),
                          object_pairs_hook=_object, parse_int=_json_integer)
        required = {"source", "canvas", "view", "pitch_um", "datum_um", "target", "phase"}
        if version == 2 and "restored_ground" in meta:
            _require(meta["restored_ground"] is True, "invalid restored ground")
            required.add("restored_ground")
        _require(type(meta) is dict and set(meta) in (required, required | {"base", "tiles"}),
                 "invalid metadata keys")
        if meta["phase"] != "committed":
            raise UnsupportedSurface("unsupported observation phase")
        _require(all(type(meta[k]) is list for k in ("source", "canvas", "view", "target")),
                 "invalid metadata arrays")
        layout = Layout(*meta["source"], tuple(meta["canvas"]), tuple(meta["view"]),
                        meta["pitch_um"], meta["datum_um"])
        stamp = Stamp(*meta["target"])
    except SurfaceError:
        raise
    except (ValueError, TypeError, RecursionError) as exc:
        raise SurfaceError("invalid metadata") from exc
    indices = meta.get("tiles")
    _require("tiles" not in meta or type(indices) is list, "invalid tile list")
    counts = _blocks(layout, stamp, meta.get("base"), indices, uhd=uhd)
    _require(version == 1 or indices is None, "prepared ground requires a snapshot")
    channels = 7 if version == 1 else (15 if "restored_ground" in meta else 11)
    _require(offset + channels * sum(counts) == len(data), "invalid payload length")
    view = memoryview(data)
    planes = []
    for count in counts:
        split, end = offset + 3 * count, offset + 7 * count
        _height(view[split:end])
        planes.append((view[offset:split], view[split:end]))
        offset = end
    if indices is None:
        ground = restored = None
        if version == 2:
            _height(view[offset:])
            end = offset + counts[0] * 4
            ground = bytes(view[offset:end])
            if "restored_ground" in meta:
                restored = bytes(view[end:])
        return Snapshot(layout, stamp, *map(bytes, planes[0]), ground, restored)
    return Update(layout, stamp, meta["base"],
                  tuple((i, bytes(rgb), bytes(depth)) for i, (rgb, depth) in zip(indices, planes)))
