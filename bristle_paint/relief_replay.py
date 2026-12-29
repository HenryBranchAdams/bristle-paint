"""Capture registered native paint fields and hand them to the optional FFrames renderer."""
from array import array
from collections.abc import Collection
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
import ctypes as ct
from functools import partial
from hashlib import sha256
import json
import math
from pathlib import Path
import shutil
import struct
import subprocess
import sys
from tempfile import SpooledTemporaryFile, TemporaryDirectory
from time import monotonic
from zipfile import BadZipFile, ZipFile
import zlib

from .engine import ENGINE_ID, HAIR_FIELDS, NATIVE_ID, Engine, default_surface_light, height_range, number
from .measurement import npy_header
from .native_surface import changed_region, paste
from .replay_ground import restored_ground
from .texture_replay import MAX_CROP_SITES, MAX_FRAMES, action_duration, f32le, height_halo, observe_actions


TILE = 160
ADAPTER = Path(__file__).resolve().parents[1] / "integrations" / "fframes"


def regions(width, height):
    for y in range(0, height - 1, TILE):
        for x in range(0, width - 1, TILE):
            right, bottom = min(width - 1, x + TILE), min(height - 1, y + TILE)
            left, top = max(0, x - 2), max(0, y - 2)
            yield dict(vertices=[x, y, right - x + 1, bottom - y + 1],
                       samples=[left, top, min(width, right + 3) - left, min(height, bottom + 3) - top])


def block(source, stride, offset, row_bytes, rows):
    if stride == row_bytes:
        return bytes(source[offset:offset + rows * stride])
    return b"".join(source[i:i + row_bytes] for i in range(offset, offset + rows * stride, stride))


def tile_compressor(codec):
    """One independent frame per tile, reusing the compressor between frames."""
    if codec == "zlib":
        return None
    if codec not in ("auto", "zstd-shuffle"):
        raise ValueError("unknown relief archive codec")
    if sys.version_info >= (3, 14):
        try:
            from compression import zstd
        except ImportError:
            pass
        else:
            compressor = zstd.ZstdCompressor(level=3)
            return partial(compressor.compress, mode=zstd.ZstdCompressor.FLUSH_FRAME)
    try:
        import zstandard
    except ImportError as exc:
        if codec == "auto":
            return None
        raise ValueError("zstd-shuffle needs Zstandard support: python -m pip install zstandard") from exc
    return zstandard.ZstdCompressor(level=3).compress


def _json_bytes(value):
    return json.dumps(value, separators=(",", ":")).encode("utf-8")


class _ManifestArray:
    """Spool each entry once. A long brush track can contain millions of hair samples."""
    def __init__(self, stream):
        self.stream = stream
        self.count = 0

    def __len__(self):
        return self.count

    def append(self, item):
        if self.count:
            self.stream.write(b",")
        self.stream.write(_json_bytes(item))
        self.count += 1

    def write_to(self, output):
        self.stream.seek(0)
        output.write(b"[")
        shutil.copyfileobj(self.stream, output)
        output.write(b"]")


def _write_manifest(path, manifest):
    with path.open("wb") as stream:
        stream.write(b"{")
        for i, (key, value) in enumerate(manifest.items()):
            if i:
                stream.write(b",")
            stream.write(_json_bytes(key) + b":")
            if isinstance(value, _ManifestArray):
                value.write_to(stream)
            else:
                stream.write(_json_bytes(value))
        stream.write(b"}\n")


class TileWriter:
    def __init__(self, stream, size, *, codec="zlib", frames=None, fields=None):
        self.compressor = tile_compressor(codec)
        self.codec = "zlib" if self.compressor is None else "zstd-shuffle"
        self.stream = stream
        self.width, self.height = size
        self.regions = list(regions(*size))
        self.frames = [] if frames is None else _ManifestArray(frames)
        self.fields = [] if fields is None else _ManifestArray(fields)
        self.previous = {}
        self.prefixes = {}
        self.strokes = 0
        self.has_roughness = False
        self.ids = {}
        self.low = math.inf
        self.high = -math.inf

    def pack(self, raw, rgb_bytes):
        if self.compressor is None:
            return zlib.compress(raw, 1)
        heights = raw[rgb_bytes:]
        return self.compressor(raw[:rgb_bytes] + b"".join(heights[i::4] for i in range(4)))

    def ground(self, heights):
        if len(heights) != self.width * self.height * 4:
            raise ValueError("prepared ground must cover the captured surface")
        packed = self.pack(heights, 0)
        field = dict(offset=self.stream.tell(), size=len(packed), sha256=sha256(heights).hexdigest())
        self.stream.write(packed)
        return field

    def store(self, color, depth, w, h):
        raw = color + depth
        digest = sha256(raw).hexdigest()
        key = (digest, w, h, bool(depth))
        if key not in self.ids:
            if depth:
                bounds = height_range(depth)
                if bounds is None:
                    raise ValueError("Bristle produced nonfinite surface heights")
                self.low = min(self.low, bounds[0])
                self.high = max(self.high, bounds[1])
            packed = self.pack(raw, len(color))
            self.ids[key] = len(self.fields)
            self.fields.append(dict(offset=self.stream.tell(), size=len(packed), sha256=digest))
            self.stream.write(packed)
        return self.ids[key]

    def tiles(self, pixels, changed, *, heights=None):
        # RGB and height travel together. The single-channel finish has its
        # own change rectangle because the whole film can age between poses.
        key, channels = ("roughness_tiles", 1) if heights is None else ("tiles", 3)
        tiles = []
        for index, region in enumerate(self.regions):
            x, y, w, h = region["samples"]
            if changed is not None:
                # Include the shared border and both extra samples used for normals.
                left, top, width, height = changed
                if x >= left + width or y >= top + height or x + w <= left or y + h <= top:
                    tiles.append(self.previous[key][index])
                    continue
            offset = y * self.width + x
            color = block(pixels, self.width * channels, offset * channels, w * channels, h)
            depth = b"" if heights is None else block(heights, self.width * 4, offset * 4, w * 4, h)
            tiles.append(self.store(color, depth, w, h))
        return tiles

    def plane_digest(self, key, pixels, channels, changed):
        # A brush patch leaves the rows above it intact. Retain the ordinary
        # row-major SHA-256 state at band boundaries, discarding any prefix
        # that includes a potentially changed row. Full reads reset the cache.
        prefixes = self.prefixes.setdefault(key, [])
        bands = changed[1] // TILE if changed else 0
        del prefixes[bands:]
        if not bands:
            return sha256(pixels).hexdigest()
        plane = memoryview(pixels)
        stride = self.width * channels * TILE
        digest = prefixes[-1].copy() if prefixes else sha256()
        for band in range(len(prefixes), bands):
            digest.update(plane[band * stride:(band + 1) * stride])
            prefixes.append(digest.copy())
        digest.update(plane[bands * stride:])
        return digest.hexdigest()

    def frame(self, rgb, heights, metadata, *, roughness=None, changed_only=False, changed=None, roughness_changed=None):
        previous = self.previous
        frame = previous.copy()
        # The fields persist between frames. A tool pose belongs to one instant.
        frame.pop("brush", None)
        frame.update(metadata)
        if changed is None or changed[2]:
            frame.update(albedo_sha256=self.plane_digest("rgb", rgb, 3, changed),
                         surface_sha256=self.plane_digest("height", heights, 4, changed))
            if any(frame[key] != previous.get(key) for key in ("albedo_sha256", "surface_sha256")):
                frame["tiles"] = self.tiles(memoryview(rgb), changed, heights=memoryview(heights))
        # Time alone can dull a ridge, even on the far side of the canvas.
        if roughness is not None and (roughness_changed is None or roughness_changed[2]):
            frame["roughness_sha256"] = self.plane_digest("roughness", roughness, 1, roughness_changed)
            if frame["roughness_sha256"] != previous.get("roughness_sha256"):
                frame["roughness_tiles"] = self.tiles(memoryview(roughness), roughness_changed)
        if not changed_only or any(frame.get(key) != previous.get(key) for key in ("tiles", "roughness_tiles")):
            if not self.frames:
                self.has_roughness = "roughness_tiles" in frame
            self.frames.append(frame)
            self.previous = frame
            self.strokes += frame["phase"] == "stroke-end"

    def manifest(self, **metadata):
        version = 1 if self.codec == "zlib" else 2
        header = dict(format=f"bristle-native-tile-replay/{version}")
        if self.has_roughness:
            header = dict(format="bristle-native-tile-replay/3", codec=self.codec)
        return dict(**header, canvas_wh=[self.width, self.height],
                    min_um=self.low, max_um=self.high, regions=self.regions, fields=self.fields,
                    frames=self.frames, strokes=self.strokes,
                    **metadata)


def write_archive(destination, size, record, *, codec="zlib"):
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(f"destination already exists: {destination}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=destination.parent, prefix=".relief-capture-") as temp:
        folder = Path(temp) / "capture"
        folder.mkdir()
        # Final bounds precede the arrays in the wire format. Keep the previous
        # frame for delta encoding and spill longer recordings beside the take.
        with ((folder / "fields.bin").open("wb") as stream,
              SpooledTemporaryFile(max_size=2**20, dir=temp) as frames,
              SpooledTemporaryFile(max_size=2**20, dir=temp) as fields):
            writer = TileWriter(stream, size, codec=codec, frames=frames, fields=fields)
            manifest = writer.manifest(**record(writer))
            _write_manifest(folder / "manifest.json", manifest)
        folder.rename(destination)
    return dict(capture=str(destination.resolve()), samples=len(writer.frames), strokes=manifest["strokes"],
                view_xywh=manifest["view_xywh"], pitch_um=manifest["pitch_um"], **manifest["source"]["history"])


def light_direction(lamp):
    if lamp is None:
        return None
    if not isinstance(lamp, dict):
        raise ValueError("a recorded light must give its azimuth and elevation")
    # Native paint permits a horizontal lamp. The shadow map needs at least one degree.
    return [number(lamp.get("azimuth_deg"), "azimuth", -360, 360),
            max(1, number(lamp.get("elevation_deg"), "elevation", 0, 90))]


def observed_brush(brush, name, origin, contacts=None):
    """Keep the original colour bundles plus individual, stable contact guides."""
    pose = brush.brush_pose(name, origin)
    states = brush.hair_states(name)
    stride = len(HAIR_FIELDS)
    count = len(states) // stride
    tips = pose["tips"]
    ox, oy = origin
    # Clean mops and the blend model move a continuous patch. In those
    # cases the engine's stored individual positions do not describe this
    # stroke. Check the centroids against the active pose before using them.
    for i, (_, x, y, *_) in enumerate(tips):
        a = i * count // len(tips)
        b = (i + 1) * count // len(tips)
        if b == a:
            return pose
        for k, mean in ((2, x + ox), (3, y + oy)):
            total = sum(states[a * stride + k:b * stride:stride])
            if abs(total / (b - a) - mean) > .025:
                return pose
    # Pick by ferrule order, never by momentary pressure. A lifting hair
    # must keep its identity. Bound the recording cost for very wide tools.
    # At one bundle per filament the native sampler reports each tip's
    # actual colour and fill, including surface paint it has picked up.
    # Narrow brushes already have one such sample per hair in the pose.
    paint = None
    if count > len(tips):
        paint = (ct.c_float * (6 + 8 * count))()
        if brush.lib.bp_brush_pose(brush.handle, brush.brushes[name], paint, count) != count:
            raise ValueError("could not sample paint on individual hairs")
    hairs, coats = [], []
    samples = min(count, 96)
    for i in range(samples):
        ordinal = (2 * i + 1) * count // (2 * samples)
        j = ordinal * stride
        u, v, x, y, contact, radius = states[j:j + 6]
        if contacts is not None:
            contact = contacts[ordinal]
        hairs.append([round(u, 5), round(v, 5), round(x - ox, 4), round(y - oy, 4),
                      int(contact), round(radius, 5)])
        if paint is None:
            coats.append(tips[ordinal][4:])
        else:
            k = 6 + 8 * ordinal + 4
            load, red, green, blue = paint[k:k + 4]
            coats.append([round(load, 5), int(red), int(green), int(blue)])
    pose["hairs"] = hairs
    pose["hair_paint"] = coats
    return pose


def _roughness_region(previous, current, width, changed):
    """Reuse untouched tiles only if aging left every byte outside the brush patch intact."""
    if previous is None or current is None:
        return None
    if previous == current:
        return (0, 0, 0, 0)
    x, y, w, h = changed
    if not w or w * h == len(current):
        return None
    # Each gap spans the end of one row and the beginning of the next.
    # startswith tests the view in place without copying whole scanlines.
    plane = memoryview(current)
    start = 0
    for row in range(y * width + x, (y + h) * width + x, width):
        if not previous.startswith(plane[start:row], start):
            return None
        start = row + w
    return changed if previous.startswith(plane[start:], start) else None


def capture(document, history, destination, crop, interval, *, current=None, resume=None, codec="zlib", detail=(),
            record_brush=False, brush_samples=0):
    number(interval, "capture interval in ms", .1, 3600000)
    after, end = history["start_revision"], history["end_revision"]
    previous = after
    for start, stop, step in detail:
        number(start, "detail start (ordered, non-overlapping passages)", previous, end - 1, True)
        previous = number(stop, "detail end", start + 1, end, True)
        number(step, "detail interval in ms", .1, 3600000)
    if current is not None and (after != end or resume is not None):
        raise ValueError("a live relief capture needs a single committed revision")
    borrowed, first = resume if resume is not None else (current, 0)
    with (Engine(document) if borrowed is None else nullcontext(borrowed)) as brush:
        ground = brush.config["canvas"].get("ground_map")
        if ground is None:
            raise ValueError("relief replay needs a mapped support with physical height and pitch")
        rect = brush.rectangle(crop)
        if min(rect[2:]) < 2:
            raise ValueError("relief replay needs at least two native samples on each axis")
        canvas = [brush.width, brush.height]
        halo = height_halo(rect, *canvas)
        view = [rect[0] - halo[0], rect[1] - halo[1], *rect[2:]]
        actions = document.get("actions", []) if current is None else []
        timed = [(action, action_duration(action)) for action in actions[after:]]

        def record(writer):
            prepared_ground = writer.ground(f32le(brush.surface("ground_um", halo)))
            restored = restored_ground(brush, halo)
            display = {"restored_ground_f32le": writer.ground(restored)} if restored is not None else {}
            began = last_report = monotonic()
            print(f"Capturing {rect[2]} × {rect[3]} native sites from revision {after} through {end}.",
                  file=sys.stderr, flush=True)

            def report(revision, *, done=False):
                nonlocal last_report
                now = monotonic()
                if done or now - last_report >= 10:
                    print(f"Revision {revision}/{end}, {len(writer.frames)} samples, "
                          f"{writer.stream.tell() / 2**20:.1f} MiB packed in {now - began:.1f}s.",
                          file=sys.stderr, flush=True)
                    last_report = now

            for revision, action in enumerate(actions[first:after], first + 1):
                brush.apply(action)
                report(revision)
            start_ms = 1000 * brush.stats()["time_seconds"]

            generation = 0
            ox, oy, width, height = halo
            rgb, heights = bytearray(), bytearray()
            roughness = rough_at = None
            pending = None

            def before_lift(action):
                name = action.get("brush", brush.default_brush)
                states = brush.hair_states(name)
                return {"contacts": states[HAIR_FIELDS.index("contact")::len(HAIR_FIELDS)]}

            def sample(revision, time_ms, local_ms, phase, *, changed_only=False, contacts=None):
                nonlocal generation, rgb, heights, roughness, rough_at, pending
                # A live still borrows the owner's engine. Leave its subscription alone.
                changed = (0, 0, width, height)
                if timed:
                    generation, changed = changed_region(brush, halo, generation)
                x, y, w, h = changed
                patch = (ox + x, oy + y, w, h)
                full = w == width and h == height
                if w:
                    color = brush.pixels(patch, albedo=True)[2]
                    depth = f32le(brush.surface("free_surface_um", patch))
                # Several poses can share the same float exposure after a
                # long wait. Between clock ticks only touched sites can dull.
                now = brush.observation_time()
                refresh = roughness is None or now is None or now != rough_at or full
                if refresh:
                    finish = brush.oil_roughness(halo)
                    finish_changed = _roughness_region(roughness, finish, width, changed)
                else:
                    finish = brush.oil_roughness(patch) if w else None
                    finish_changed = changed
                metadata = dict(revision=revision, phase=phase, native_ms=round(time_ms, 9), local_ms=round(local_ms, 9))
                if record_brush and phase in ("stroke-start", "stroke", "stroke-end"):
                    action = actions[revision - 1]
                    if "tool" not in action:
                        name = action.get("brush", brush.default_brush)
                        metadata["brush"] = observed_brush(brush, name, (ox, oy), contacts)
                        # Even a dry touchdown that has yet to move paint is visible.
                        changed_only = False
                # The writer hashes and packs the previous sample while we paint
                # and read this patch. Wait before modifying any shared plane.
                if pending is not None:
                    pending.result()
                if full:
                    rgb, heights = bytearray(color), bytearray(depth)
                elif w:
                    paste(rgb, width, changed, 3, color)
                    paste(heights, width, changed, 4, depth)
                if refresh:
                    roughness, rough_at = finish, now
                elif w:
                    paste(roughness, width, changed, 1, finish)
                report(revision)
                write = partial(writer.frame, rgb, heights, metadata, roughness=roughness,
                                changed_only=changed_only, changed=changed,
                                roughness_changed=finish_changed)
                if worker is None:
                    write()
                else:
                    pending = worker.submit(write)

            # A single in-flight write preserves archive order without queuing
            # copies of full canvases. Keep small crops and single snapshots synchronous.
            parallel = bool(timed) and width * height >= 256 * 256
            with ThreadPoolExecutor(max_workers=1) if parallel else nullcontext() as worker:
                observe_actions(brush, timed, after, interval, sample, detail=detail, brush_samples=brush_samples,
                                before_lift=before_lift if record_brush else None)
                if pending is not None:
                    pending.result()
            report(end, done=True)
            return dict(source=dict(engine=ENGINE_ID, kernel=NATIVE_ID, history=history), source_canvas_wh=canvas,
                        capture_xywh=list(halo), view_xywh=view, revision=history["end_revision"],
                        light_direction=light_direction(brush.current_light()), ground_f32le=prepared_ground, **display,
                        datum_um=ground["datum_um"], pitch_um=1000 * ground["mm_per_unit"] / brush.pixels_per_unit,
                        start_time_ms=start_ms, interval_ms=interval, **({"detail": detail} if detail else {}),
                        **({"brush_track": True, "brush_samples": brush_samples} if record_brush else {}))

        return write_archive(destination, halo[2:], record, codec=codec)


def read_entry(archive, name, limit):
    if archive.getinfo(name).file_size > limit:
        raise ValueError(f"oversized texture replay entry: {name}")
    return archive.read(name)


def read_native_png(data, width, height):
    # The Bristle encoder writes one RGB8 IDAT with unfiltered scanlines.
    signature = b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR" + struct.pack(">2I5B", width, height, 8, 2, 0, 0, 0)
    if len(data) < 57 or not data.startswith(signature) or data[37:41] != b"IDAT":
        raise ValueError("invalid Bristle replay albedo PNG")
    size = int.from_bytes(data[33:37], "big")
    if len(data) != 57 + size or data[-12:-4] != b"\0\0\0\0IEND":
        raise ValueError("invalid Bristle replay albedo chunks")
    stride = 1 + 3 * width
    decoder = zlib.decompressobj()
    raw = decoder.decompress(data[41:41 + size], stride * height + 1)
    if not decoder.eof or decoder.unused_data or len(raw) != stride * height or any(raw[::stride]):
        raise ValueError("invalid Bristle replay scanlines")
    return b"".join(raw[i + 1:i + stride] for i in range(0, len(raw), stride))


def import_numbered(read, destination):
    """Prepare a bounded texture replay or the original forge close-up."""
    manifest = json.loads(read("manifest.json", 2**20))
    format_id = manifest["format"]
    if format_id not in ("bristle-texture-replay/1", "bristle-native-amount-replay/1"):
        raise ValueError(f"unsupported numbered replay format: {format_id}")
    from_amount = format_id == "bristle-native-amount-replay/1"
    scale = number(manifest["paint_depth_um_per_unit"], "display scale", 1e-9, 1e7) if from_amount else None
    depth_field = "amount.npy" if from_amount else "free_surface_um.npy"
    pitch = number(manifest["pitch_um"], "pitch in µm", 1e-9, 1e9)
    datum = number(manifest["height_datum_um"], "datum in µm", -1e7, 1e7)
    cw, ch = (number(v, "canvas size", 2, 4096, True) for v in manifest["canvas_wh"])
    x, y, w, h = (number(v, "crop coordinate", 0, 4096, True) for v in manifest["crop_xywh"])
    halo = height_halo((x, y, w, h), cw, ch)
    frames = manifest["frames"]
    if (x + w > cw or y + h > ch or w < 2 or h < 2 or w * h > MAX_CROP_SITES
            or list(halo) != manifest["height_xywh"] or not 1 <= len(frames) <= MAX_FRAMES):
        raise ValueError("invalid native dimensions or sample count in texture replay")
    sx, sy, sw, sh = halo
    left, top = x - sx, y - sy
    header = npy_header("<f4", (sh, sw))
    descriptor = header[10:].strip()
    # NumPy's writer includes a trailing comma where Bristle's writer omits it.
    numpy_descriptor = descriptor[:-1] + b", }"
    height_size = len(header) + sw * sh * 4

    def native_plane(data):
        if (len(data) != height_size or not data.startswith(header[:10])
                or data[10:len(header)].strip() not in (descriptor, numpy_descriptor)):
            raise ValueError("invalid native height plane in texture replay")
        return data[len(header):]

    def record(writer):
        ground = {}
        if not from_amount:
            try:
                original_ground = read("ground_um.npy", height_size)
            except (FileNotFoundError, KeyError):
                pass
            else:
                measured = native_plane(original_ground)
                ground["ground_f32le"] = writer.ground(measured)
                if "restored_ground_sha256" in manifest:
                    restored = native_plane(read("restored_ground_um.npy", height_size))
                    if sha256(restored).hexdigest() != manifest["restored_ground_sha256"]:
                        raise ValueError("restored ground failed its native field check")
                    ground["restored_ground_f32le"] = writer.ground(restored)
        for frame in frames:
            base = frame["folder"]
            color = read_native_png(read(base + "/albedo.png", (w * 3 + 1) * h * 2 + 1024), w, h)
            depth = native_plane(read(base + "/" + depth_field, height_size))
            if (sha256(depth).hexdigest() != frame["height_f32le_sha256"]
                    or sha256(color).hexdigest() != frame["albedo_rgb_sha256"]):
                raise ValueError(f"texture replay failed its native field check: {base}")
            if scale is not None:
                amounts = array("f")
                amounts.frombytes(depth)
                if sys.byteorder != "little":
                    amounts.byteswap()
                depth = f32le(array("f", (amount * scale for amount in amounts)))
            # Heights include neighboring cells. Extend edge RGB into that hidden area.
            rows = []
            for start in range(0, len(color), w * 3):
                row = color[start:start + w * 3]
                rows.append(row[:3] * left + row + row[-3:] * (sw - w - left))
            rgb = rows[0] * top + b"".join(rows) + rows[-1] * (sh - h - top)
            writer.frame(rgb, depth, dict(revision=frame["revision"], phase=frame["phase"],
                                          native_ms=frame["time_ms"], local_ms=frame["local_ms"]))
        source = dict(engine=manifest["engine"], kernel=manifest["kernel"], history=manifest["history"],
                      format=format_id)
        if scale is not None:
            source.update(display_calibration=manifest["scale_provenance"], paint_depth_um_per_unit=scale)
        return dict(source=source, source_canvas_wh=[cw, ch], capture_xywh=list(halo), view_xywh=[left, top, w, h],
                    light_direction=None if from_amount else light_direction(manifest.get("light")),
                    pitch_um=pitch, datum_um=datum, revision=manifest["history"].get("end_revision", frames[-1]["revision"]),
                    start_time_ms=manifest["start_time_ms"], interval_ms=manifest["interval_ms"], **ground)

    return write_archive(destination, (sw, sh), record)


def prepare_source(source, scratch):
    if source.is_dir() and (source / "fields.bin").is_file():
        return source
    imported = scratch / "capture"
    if source.is_dir():
        def read(name, limit):
            path = (source / name).resolve()
            if not path.is_relative_to(source) or path.stat().st_size > limit:
                raise ValueError(f"invalid texture replay entry: {name}")
            with path.open("rb") as stream:
                return stream.read(limit + 1)

        import_numbered(read, imported)
    else:
        try:
            with ZipFile(source) as archive:
                import_numbered(lambda name, limit: read_entry(archive, name, limit), imported)
        except (BadZipFile, zlib.error) as exc:
            raise ValueError(f"invalid texture replay ZIP: {exc}") from exc
    return imported


def add_cli(sub):
    command = sub.add_parser("relief-replay", help="capture native paint fields and render them in FFrames")
    operations = command.add_subparsers(dest="relief_op", required=True)
    record = operations.add_parser("capture", help="capture a replayable study or journal at native resolution")
    record.add_argument("source", type=Path, help="study JSON, gzipped study JSON, or SQLite journal")
    record.add_argument("output", type=Path, help="new directory for the paired native fields")
    record.add_argument("--journal", action="store_true", help="require a SQLite journal")
    record.add_argument("--after", type=int, default=0, help="open on the state after this revision")
    record.add_argument("--at", type=int, help="capture through this revision")
    record.add_argument("--crop", type=int, nargs=4, metavar=("X", "Y", "W", "H"), help="capture this native rectangle")
    record.add_argument("--codec", choices=("zlib", "zstd-shuffle"), default="zlib",
                        help="archive codec (default: zlib; zstd-shuffle uses compression.zstd or zstandard)")
    record.add_argument("--record-brush", action="store_true",
                        help="record brush motion, contact and paint on up to 96 hairs for the 3D artist view")
    record.add_argument("--every-ms", type=float,
                        help="motion interval in ms (default 100, or up to 12 with --record-brush for short accents)")
    record.add_argument("--detail", nargs=3, action="append", default=[], metavar=("AFTER", "AT", "MS"),
                        help="sample only this passage more finely, e.g. --detail 80 88 6. Repeat in journal order.")
    board = operations.add_parser("board", help="browse unlit thumbnails labeled by journal revision")
    board.add_argument("source", type=Path)
    board.add_argument("output", type=Path, help="new PNG contact sheet")
    board.add_argument("--count", type=int, default=16, help="maximum thumbnails, from 2 to 64")
    board.add_argument("--after", type=int)
    board.add_argument("--at", type=int)
    board.add_argument("--crop", type=int, nargs=4, metavar=("X", "Y", "W", "H"))
    board.set_defaults(cpu=True)
    edit = operations.add_parser("edit", help="plan or export a film from a JSON list of shots",
        description='Example shot list: [{"after":80,"at":88,"seconds":3,"hold":1},'
                    '{"after":88,"at":88,"seconds":2,"light_to":[240,28]}]. '
                    'Seconds include the hold. Short shots skip endings to fit. '
                    'The opening crop sets the film shape. Optional fields: name, crop, crop_to, '
                    'tilt, tilt_to, camera_azimuth, light, light_to, move_last, softbox, groove_shadows, '
                    'artist_view, left_handed, motion_blur.')
    edit.add_argument("source", type=Path)
    edit.add_argument("shots", type=Path, help="path to the JSON list")
    edit.add_argument("output", type=Path, nargs="?", help="new MP4 (omit to check timing without rendering)")
    edit.add_argument("--shot", type=int, help="preview one shot by number, starting at 1")
    edit.add_argument("--long-edge", type=int, help="output long edge in pixels")
    edit.add_argument("--cpu", action="store_true", help="use the software 3D renderer")
    video = operations.add_parser("render", help="render a saved native replay to MP4")
    for film in (edit, video):
        film.add_argument("--fps", type=int, default=60)
        film.add_argument("--cues", action="store_true",
                          help="include the first video frame and duration of each displayed sample in the JSON")
    for render in (video, operations.add_parser("still", help="render a saved native replay to PNG")):
        render.add_argument("source", type=Path,
                            help="native capture, or a journal or study (.json, .json.gz) with --artist-view")
        render.add_argument("output", type=Path)
        render.add_argument("--crop", type=int, nargs=4, metavar=("X", "Y", "W", "H"),
                            help="detail relative to the captured view")
        render.add_argument("--long-edge", type=int, help="output long edge in pixels (default: native dimensions)")
        render.add_argument("--light", type=float, nargs=2, metavar=("AZIMUTH", "ELEVATION"),
                            help="override the captured lamp direction in degrees")
        render.add_argument("--softbox", action="store_true",
                            help="show a broad reflection that follows the studio light")
        render.add_argument("--groove-shadows", action="store_true",
                            help="reduce indirect light between raised paint ridges")
        render.add_argument("--finish", choices=("profile", "fresh-oil-v1", "fresh-oil-v2"),
                            help="fresh oil on subdued canvas by default, or a historical finish")
        render.add_argument("--profile",
                            help="use fixed studio lighting and the named profile’s material unless a finish is specified")
        render.add_argument("--tilt", type=float, help="camera angle away from top-down in degrees")
        render.add_argument("--camera-azimuth", type=float, help="direction of camera tilt in degrees")
        render.add_argument("--cpu", action="store_true", help="use the software 3D renderer")
        render.add_argument("--artist-view", action="store_true",
                            help="paint on an easel with the recorded brush (use --record-brush for saved captures)")
        render.add_argument("--left-handed", action="store_true",
                            help="hold the brush on the left in artist view, keeping the marks in place")
        render.add_argument("--flat", action="store_true", help="use the same paint color and light at zero relief")
        if render is video:
            render.add_argument("--motion-blur", action="store_true",
                                help="sample fast brush lifts during each exposure in artist view")
            render.add_argument("--speed", type=float, help="native time multiplier (default 5×, artist view 1×)")
            render.add_argument("--hold", type=float, default=1, help="seconds to hold the last state (default: 1)")
            render.add_argument("--timing", choices=("painting", "native"), default="painting",
                                help="painting fits motion to the frame rate, keeps every stroke ending "
                                     "and limits unsampled waits to one frame. "
                                     "Native shows every sample and keeps the drying clock")
            start = render.add_mutually_exclusive_group()
            start.add_argument("--from-sample", type=int, help="first zero-based sample")
            start.add_argument("--after", type=int, help="open on the paint state at this journal revision")
            end = render.add_mutually_exclusive_group()
            end.add_argument("--to-sample", type=int, help="last zero-based sample, inclusive")
            end.add_argument("--at", type=int, help="finish on the paint state at this journal revision")
            render.add_argument("--crop-to", type=int, nargs=4, metavar=("X", "Y", "W", "H"),
                                help="pan and zoom to this detail, keeping the starting aspect ratio")
            render.add_argument("--tilt-to", type=float, help="ease the camera tilt to this angle")
            render.add_argument("--light-to", type=float, nargs=2, metavar=("AZIMUTH", "ELEVATION"),
                                help="ease the key light to this direction")
            render.add_argument("--move-last", type=float, metavar="SECONDS",
                                help="ease the camera and light over only the final seconds")
        else:
            state = render.add_mutually_exclusive_group()
            state.add_argument("--sample", type=int, help="zero-based sample (default: final state)")
            state.add_argument("--at", type=int, help="paint state at the end of this journal revision")
            render.add_argument("--output-profile", choices=("legacy-v1", "srgb-still-v1", "native-grid-v1"),
                                default="srgb-still-v1",
                                help="tag a relit sRGB still (default), preserve the legacy PNG, or write the unlit grid")


def renderer_command(cpu: bool, finish: str, *, features: Collection[str] = ()):
    """Return the command and its working directory. Only Cargo needs the pinned checkout."""
    required = set(features)
    if finish != "profile":
        required.add("fresh-oil-ground-v2" if finish == "fresh-oil-v2" else "fresh-oil-restoration-v1")
    installed = shutil.which("bristle-relief")
    if installed:
        probe = subprocess.run([installed, "--protocol-version"], input="", capture_output=True, text=True)
        if probe.returncode == 0 and probe.stdout.strip() == "bristle-relief-cli/2":
            if not required:
                return [installed], None
            supported = subprocess.run([installed, "--replay-features"], input="", capture_output=True, text=True)
            if supported.returncode == 0 and required.issubset(supported.stdout.splitlines()):
                return [installed], None
    cargo = shutil.which("fframes-cargo") or shutil.which("cargo")
    if cargo and (ADAPTER / "Cargo.toml").is_file():
        features = ["--no-default-features"] if cpu else []
        return [cargo, "run", "--locked", "--release", "--bin", "bristle-relief", *features, "--"], ADAPTER
    reason = "Rebuild the installed bristle-relief" if installed else "Install bristle-relief on PATH"
    raise RuntimeError(f"{reason}. From a Bristle checkout, run cargo install --path integrations/fframes --locked")


def render(args, *, record=None):
    options = dict(vars(args))
    options.pop("op")
    source = args.source.resolve()
    if not source.exists():
        raise ValueError(f"native replay source does not exist: {source}")
    parent = None
    if args.output is not None:
        if args.output.exists() or args.output.is_symlink():
            raise FileExistsError(f"destination already exists: {args.output}")
        parent = args.output.resolve().parent
        parent.mkdir(parents=True, exist_ok=True)
        options["output"] = str(args.output.resolve())

    features = set()
    finish = "profile"
    if options.get("relief_op") in ("board", "edit"):
        features.add("directed-cuts-v1")
        if args.relief_op == "edit":
            options["shots"] = str(args.shots.resolve(strict=True))
            options["studio_light"] = light_direction(default_surface_light())
            shots = json.loads(args.shots.read_bytes())
            # Shot schemas reject unknown keys even when their value is false.
            if isinstance(shots, list):
                keys = {key for shot in shots if isinstance(shot, dict) for key in shot}
                if "artist_view" in keys or "left_handed" in keys:
                    features.add("artist-studio-v2")
                if "motion_blur" in keys:
                    features.add("brush-motion-blur-v1")
    else:
        artist = options.get("artist_view")
        if options.get("left_handed") and not artist:
            raise ValueError("--left-handed needs --artist-view")
        if options.get("motion_blur"):
            if not artist:
                raise ValueError("--motion-blur needs --artist-view")
            features.add("brush-motion-blur-v1")
        if artist and (args.flat or args.profile == "neutral-v1"):
            raise ValueError("artist view needs a lit, raised painting")
        # Older renderers require both numbers. Artist shots and one-off
        # exports share the renderer's defaults for each shoulder.
        if not artist:
            if options.get("tilt") is None:
                options["tilt"] = 0
            if options.get("camera_azimuth") is None:
                options["camera_azimuth"] = 55
        if "speed" in options and args.speed is None:
            options["speed"] = 1 if artist else 5
        finish = options["finish"] = args.finish or ("profile" if args.profile else "fresh-oil-v2")
        if args.profile is None and finish != "profile":
            options["studio_light"] = light_direction(default_surface_light())
            features.add("studio-softbox-v1" if args.softbox else "studio-meter-v1")
        elif args.softbox:
            raise ValueError("--softbox needs the studio light. Omit --profile and --finish profile")
    if options.get("groove_shadows"):
        features.add("groove-shadows-v1")
    if options.get("artist_view"):
        features.add("artist-studio-v2")
    if options.get("timing") == "painting":
        features.add("painting-timing-v3")
    if options.get("crop_to") is not None:
        features.add("camera-travel-v1")
    if options.get("cues"):
        features.add("frame-cues-v1")
    with TemporaryDirectory(dir=parent, prefix=".bristle-relief-") as temp:
        if record is None:
            archive = prepare_source(source, Path(temp))
        else:
            # A one-off export uses the same recording path as a reusable take.
            # Crops stay in the camera so that the easel and margins survive.
            archive = Path(temp) / "capture"
            if any(options.get(key) is not None for key in ("sample", "from_sample", "to_sample")):
                raise ValueError("sample numbers require a saved capture. Select journal revisions instead")
            if args.relief_op == "still":
                after = None
                interval = 3600000
            else:
                after = options.get("after") or 0
                fps = number(args.fps, "fps", 1, 240, True)
                speed = options["speed"]
                if not math.isfinite(speed) or speed <= 0:
                    raise ValueError("speed must be finite and positive")
                interval = max(.1, min(12, 750 * speed / fps))
            record(source, archive, after, args.at, None, interval, record_brush=True, codec="auto",
                   brush_samples=12 if options.get("timing") == "painting" else 0)
        # Only the binary opens and validates the full manifest. Bound the probe
        # to a small prefix, with fallback to its own format rejection.
        with (archive / "manifest.json").open("rb") as manifest:
            prefix = manifest.read(256)
        if b"bristle-native-tile-replay/2" in prefix or b"zstd-shuffle" in prefix:
            features.add("zstd-shuffle-v1")
        if b"bristle-native-tile-replay/3" in prefix:
            features.add("oil-roughness-v1")
        driver, cwd = renderer_command(args.cpu, finish, features=features)
        options["source"] = str(archive)
        run = subprocess.run([*driver, temp], cwd=cwd, input=json.dumps(options), text=True)
        if run.returncode:
            raise RuntimeError(f"FFrames exited with status {run.returncode}")
