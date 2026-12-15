"""Capture registered native paint fields and hand them to the optional FFrames renderer."""
from array import array
from collections.abc import Collection
from contextlib import nullcontext
from hashlib import sha256
import json
import math
from pathlib import Path
import shutil
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import monotonic
from zipfile import BadZipFile, ZipFile
import zlib

from .engine import ENGINE_ID, NATIVE_ID, Engine, default_surface_light, height_range, number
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
    return b"".join(source[i:i + row_bytes] for i in range(offset, offset + rows * stride, stride))


class TileWriter:
    def __init__(self, stream, size, *, codec="zlib"):
        if codec not in ("zlib", "zstd-shuffle"):
            raise ValueError("unknown relief archive codec")
        self.codec = codec
        self.compressor = None
        if codec == "zstd-shuffle":
            try:
                import zstandard
            except ImportError as exc:
                raise ValueError("zstd-shuffle needs the optional zstandard package: python -m pip install zstandard") from exc
            self.compressor = zstandard.ZstdCompressor(level=3)
        self.stream = stream
        self.width, self.height = size
        self.regions = list(regions(*size))
        self.frames = []
        self.fields = []
        self.ids = {}
        self.low = math.inf
        self.high = -math.inf

    def pack(self, raw, rgb_bytes):
        if self.compressor is None:
            return zlib.compress(raw, 1)
        heights = raw[rgb_bytes:]
        return self.compressor.compress(raw[:rgb_bytes] + b"".join(heights[i::4] for i in range(4)))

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

    def paint_tiles(self, rgb, heights, changed):
        tiles = []
        for index, region in enumerate(self.regions):
            x, y, w, h = region["samples"]
            if changed is not None:
                # Include the shared border and both extra samples used for normals.
                left, top, width, height = changed
                if x >= left + width or y >= top + height or x + w <= left or y + h <= top:
                    tiles.append(self.frames[-1]["tiles"][index])
                    continue
            offset = y * self.width + x
            color = block(rgb, self.width * 3, offset * 3, w * 3, h)
            depth = block(heights, self.width * 4, offset * 4, w * 4, h)
            tiles.append(self.store(color, depth, w, h))
        return tiles

    def frame(self, rgb, heights, metadata, *, roughness=None, changed_only=False, changed=None):
        previous = self.frames[-1] if self.frames else {}
        frame = dict(previous, **metadata)
        if changed is None or changed[2]:
            frame.update(albedo_sha256=sha256(rgb).hexdigest(), surface_sha256=sha256(heights).hexdigest())
            if any(frame[key] != previous.get(key) for key in ("albedo_sha256", "surface_sha256")):
                frame["tiles"] = self.paint_tiles(memoryview(rgb), memoryview(heights), changed)
        # Time alone can dull a ridge, even on the far side of the canvas.
        if roughness is not None:
            frame["roughness_sha256"] = sha256(roughness).hexdigest()
            if frame["roughness_sha256"] != previous.get("roughness_sha256"):
                plane = memoryview(roughness)
                frame["roughness_tiles"] = [
                    self.store(block(plane, self.width, y*self.width+x, w, h), b"", w, h)
                    for x, y, w, h in (reg["samples"] for reg in self.regions)]
        if not changed_only or any(frame.get(key) != previous.get(key) for key in ("tiles", "roughness_tiles")):
            self.frames.append(frame)

    def manifest(self, **metadata):
        version = 1 if self.codec == "zlib" else 2
        header = dict(format=f"bristle-native-tile-replay/{version}")
        if "roughness_tiles" in self.frames[0]:
            header = dict(format="bristle-native-tile-replay/3", codec=self.codec)
        return dict(**header, canvas_wh=[self.width, self.height],
                    min_um=self.low, max_um=self.high, regions=self.regions, fields=self.fields,
                    frames=self.frames, strokes=sum(f["phase"] == "stroke-end" for f in self.frames),
                    **metadata)


def write_archive(destination, size, record, *, codec="zlib"):
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(f"destination already exists: {destination}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=destination.parent, prefix=".relief-capture-") as temp:
        folder = Path(temp) / "capture"
        folder.mkdir()
        with (folder / "fields.bin").open("wb") as stream:
            writer = TileWriter(stream, size, codec=codec)
            manifest = writer.manifest(**record(writer))
        (folder / "manifest.json").write_text(json.dumps(manifest, separators=(",", ":")) + "\n", encoding="utf-8")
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


def capture(document, history, destination, crop, interval, *, current=None, codec="zlib", detail=()):
    number(interval, "capture interval in ms", .1, 3600000)
    after, end = history["start_revision"], history["end_revision"]
    previous = after
    for start, stop, step in detail:
        number(start, "detail start (ordered, non-overlapping passages)", previous, end - 1, True)
        previous = number(stop, "detail end", start + 1, end, True)
        number(step, "detail interval in ms", .1, 3600000)
    if current is not None and history["start_revision"] != history["end_revision"]:
        raise ValueError("a live relief capture needs a single committed revision")
    with (Engine(document) if current is None else nullcontext(current)) as brush:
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

            for revision, action in enumerate(actions[:after], 1):
                brush.apply(action)
                report(revision)
            start_ms = 1000 * brush.stats()["time_seconds"]

            generation = 0
            ox, oy, width, height = halo
            rgb, heights = bytearray(), bytearray()

            def sample(revision, time_ms, local_ms, phase, *, changed_only=False):
                nonlocal generation, rgb, heights
                # A live still borrows the owner's engine. Leave its subscription alone.
                changed = (0, 0, width, height)
                if timed:
                    generation, changed = changed_region(brush, halo, generation)
                x, y, w, h = changed
                if w == width and h == height:
                    rgb = bytearray(brush.pixels(halo, albedo=True)[2])
                    heights = bytearray(f32le(brush.surface("free_surface_um", halo)))
                elif w:
                    patch = (ox + x, oy + y, w, h)
                    paste(rgb, width, changed, 3, brush.pixels(patch, albedo=True)[2])
                    paste(heights, width, changed, 4, f32le(brush.surface("free_surface_um", patch)))
                metadata = dict(revision=revision, phase=phase, native_ms=round(time_ms, 9), local_ms=round(local_ms, 9))
                writer.frame(rgb, heights, metadata, roughness=brush.oil_roughness(halo),
                             changed_only=changed_only, changed=changed)
                report(revision)

            observe_actions(brush, timed, after, interval, sample, detail=detail)
            report(end, done=True)
            return dict(source=dict(engine=ENGINE_ID, kernel=NATIVE_ID, history=history), source_canvas_wh=canvas,
                        capture_xywh=list(halo), view_xywh=view, revision=history["end_revision"],
                        light_direction=light_direction(brush.current_light()), ground_f32le=prepared_ground, **display,
                        datum_um=ground["datum_um"], pitch_um=1000 * ground["mm_per_unit"] / brush.pixels_per_unit,
                        start_time_ms=start_ms, interval_ms=interval, **({"detail": detail} if detail else {}))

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
                        help="archive codec (default: zlib; zstd-shuffle requires optional zstandard)")
    record.add_argument("--every-ms", type=float, default=100, help="native motion sampling interval (default: 100 ms)")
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
                    'tilt, tilt_to, camera_azimuth, light, light_to, move_last, softbox, groove_shadows.')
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
        render.add_argument("source", type=Path)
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
        render.add_argument("--tilt", type=float, default=0, help="camera angle away from top-down in degrees")
        render.add_argument("--camera-azimuth", type=float, default=55, help="direction of camera tilt in degrees")
        render.add_argument("--cpu", action="store_true", help="use the software 3D renderer")
        render.add_argument("--flat", action="store_true", help="use the same paint color and light at zero relief")
        if render is video:
            render.add_argument("--speed", type=float, default=5, help="native time multiplier (default: 5×)")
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


def render(args):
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
    else:
        finish = options["finish"] = args.finish or ("profile" if args.profile else "fresh-oil-v2")
        if args.profile is None and finish != "profile":
            options["studio_light"] = light_direction(default_surface_light())
            features.add("studio-softbox-v1" if args.softbox else "studio-meter-v1")
        elif args.softbox:
            raise ValueError("--softbox needs the studio light. Omit --profile and --finish profile")
    if options.get("groove_shadows"):
        features.add("groove-shadows-v1")
    if options.get("timing") == "painting":
        features.add("painting-timing-v3")
    if options.get("crop_to") is not None:
        features.add("camera-travel-v1")
    if options.get("cues"):
        features.add("frame-cues-v1")
    with TemporaryDirectory(dir=parent, prefix=".bristle-relief-") as temp:
        archive = prepare_source(source, Path(temp))
        # Only the binary opens and validates the full manifest. Bound the probe
        # to a small prefix, with fallback to its own format rejection.
        with (archive / "manifest.json").open("rb") as manifest:
            prefix = manifest.read(256)
        if b"bristle-native-tile-replay/2" in prefix:
            features.add("zstd-shuffle-v1")
        if b"bristle-native-tile-replay/3" in prefix:
            features.add("oil-roughness-v1")
        driver, cwd = renderer_command(args.cpu, finish, features=features)
        options["source"] = str(archive)
        run = subprocess.run([*driver, temp], cwd=cwd, input=json.dumps(options), text=True)
        if run.returncode:
            raise RuntimeError(f"FFrames exited with status {run.returncode}")
