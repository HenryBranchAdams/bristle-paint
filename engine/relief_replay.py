"""Capture registered native paint fields and hand them to the optional FFrames renderer."""
from array import array
from collections import deque
from concurrent.futures import ThreadPoolExecutor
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

from archive_workers import compression_workers
from engine import ENGINE_ID, NATIVE_ID, Engine, number
from measurement import npy_header
from replay_ground import restored_ground
from texture_replay import MAX_CROP_SITES, MAX_FRAMES, action_duration, f32le, height_halo, observe_actions


TILE = 160
MAX_PENDING_TILES = 6
PARALLEL_TILE_MIN_SITES = 160_000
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
    def __init__(self, stream, size, pool=None):
        self.stream = stream
        self.pool = pool
        self.pending = deque()
        self.width, self.height = size
        self.regions = list(regions(*size))
        self.frames = []
        self.fields = []
        self.ids = {}
        self.low = math.inf
        self.high = -math.inf

    def ground(self, heights):
        if len(heights) != self.width * self.height * 4:
            raise ValueError("prepared ground must cover the captured surface")
        self.flush_fields()
        packed = zlib.compress(heights, 1)
        field = dict(offset=self.stream.tell(), size=len(packed), sha256=sha256(heights).hexdigest())
        self.stream.write(packed)
        return field

    def store_field(self, digest, packed):
        self.fields.append(dict(offset=self.stream.tell(), size=len(packed), sha256=digest))
        self.stream.write(packed)

    def flush_field(self):
        digest, result = self.pending.popleft()
        self.store_field(digest, result.result())

    def flush_fields(self):
        while self.pending:
            self.flush_field()

    def add_field(self, digest, raw):
        # Reserve IDs when a tile first appears. Offsets are assigned in that
        # same order even if later tiles compress sooner.
        self.ids[digest] = len(self.fields) + len(self.pending)
        if self.pool is not None:
            try:
                result = self.pool.submit(zlib.compress, raw, 1)
            except RuntimeError:
                self.flush_fields()
                self.pool = None
            else:
                self.pending.append((digest, result))
                if len(self.pending) >= MAX_PENDING_TILES:
                    self.flush_field()
                return
        self.store_field(digest, zlib.compress(raw, 1))

    def frame(self, rgb, heights, metadata, *, changed_only=False):
        albedo_hash = sha256(rgb).hexdigest()
        surface_hash = sha256(heights).hexdigest()
        if changed_only and (albedo_hash, surface_hash) == (
                self.frames[-1]["albedo_sha256"], self.frames[-1]["surface_sha256"]):
            return
        rgb, heights = memoryview(rgb), memoryview(heights)
        tiles = []
        for region in self.regions:
            x, y, w, h = region["samples"]
            offset = y * self.width + x
            color = block(rgb, self.width * 3, offset * 3, w * 3, h)
            depth = block(heights, self.width * 4, offset * 4, w * 4, h)
            raw = color + depth
            digest = sha256(raw).hexdigest()
            if digest not in self.ids:
                z = array("f")
                z.frombytes(depth)
                if sys.byteorder != "little":
                    z.byteswap()
                # No finite float32 tile can overflow a float64 sum. A NaN
                # or infinity anywhere in the tile makes the sum nonfinite.
                if not math.isfinite(sum(z)):
                    raise ValueError("Bristle produced nonfinite surface heights")
                self.low = min(self.low, min(z))
                self.high = max(self.high, max(z))
                self.add_field(digest, raw)
            tiles.append(self.ids[digest])
        self.frames.append(dict(metadata, tiles=tiles, albedo_sha256=albedo_hash, surface_sha256=surface_hash))

    def manifest(self, **metadata):
        return dict(format="bristle-native-tile-replay/1", canvas_wh=[self.width, self.height],
                    min_um=self.low, max_um=self.high, regions=self.regions, fields=self.fields,
                    frames=self.frames, strokes=sum(f["phase"] == "stroke-end" for f in self.frames),
                    **metadata)


def write_archive(destination, size, record, *, parallel=True):
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(f"destination already exists: {destination}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=destination.parent, prefix=".relief-capture-") as temp:
        folder = Path(temp) / "capture"
        folder.mkdir()
        workers = compression_workers() if parallel and math.prod(size) >= PARALLEL_TILE_MIN_SITES else 1
        with (folder / "fields.bin").open("wb") as stream, (
                ThreadPoolExecutor(max_workers=workers) if workers > 1 else nullcontext()) as pool:
            writer = TileWriter(stream, size, pool)
            metadata = record(writer)
            writer.flush_fields()
            manifest = writer.manifest(**metadata)
        (folder / "manifest.json").write_text(json.dumps(manifest, separators=(",", ":")) + "\n", encoding="utf-8")
        folder.rename(destination)
    return dict(capture=str(destination.resolve()), samples=len(writer.frames), strokes=manifest["strokes"],
                view_xywh=manifest["view_xywh"], pitch_um=manifest["pitch_um"], **manifest["source"]["history"])


def capture(document, history, destination, crop, interval, *, current=None):
    number(interval, "capture interval in ms", .1, 3600000)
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
        after = history["start_revision"]
        actions = document["actions"] if current is None else []
        timed = [(action, action_duration(action)) for action in actions[after:]]

        def record(writer):
            end = history["end_revision"]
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
            read_fields = brush.relief_fields(halo) if current is None else None
            previous_stroke = None

            def sample(revision, time_ms, local_ms, phase, *, changed_only=False):
                nonlocal previous_stroke
                if read_fields is None:
                    rgb = brush.pixels(halo, albedo=True)[2]
                    heights = f32le(brush.surface("free_surface_um", halo))
                else:
                    # Waits and other tools can change surface state away from a brush tip.
                    brush_stroke = (revision > after and phase.startswith("stroke")
                                    and "tool" not in actions[revision - 1])
                    rgb, heights = read_fields(not brush_stroke or revision != previous_stroke)
                    previous_stroke = revision if brush_stroke else None
                writer.frame(rgb, heights, dict(revision=revision, phase=phase,
                                               native_ms=round(time_ms, 9), local_ms=round(local_ms, 9)),
                             changed_only=changed_only)
                report(revision)

            observe_actions(brush, timed, after, interval, sample)
            writer.flush_fields()
            report(end, done=True)
            return dict(source=dict(engine=ENGINE_ID, kernel=NATIVE_ID, history=history), source_canvas_wh=canvas,
                        capture_xywh=list(halo), view_xywh=view, revision=history["end_revision"],
                        ground_f32le=prepared_ground, **display,
                        datum_um=ground["datum_um"], pitch_um=1000 * ground["mm_per_unit"] / brush.pixels_per_unit,
                        start_time_ms=start_ms, interval_ms=interval)

        return write_archive(destination, halo[2:], record, parallel=bool(timed))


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
    record.add_argument("source", type=Path, help="study JSON, gzipped study JSON, or SQLite journal with --journal")
    record.add_argument("output", type=Path, help="new directory for the paired native fields")
    record.add_argument("--journal", action="store_true")
    record.add_argument("--after", type=int, default=0, help="open on the state after this revision")
    record.add_argument("--at", type=int, help="capture through this revision")
    record.add_argument("--crop", type=int, nargs=4, metavar=("X", "Y", "W", "H"), help="capture this native rectangle")
    record.add_argument("--every-ms", type=float, default=100, help="native motion sampling interval (default: 100 ms)")
    for name, extension in (("render", "MP4"), ("still", "PNG")):
        render = operations.add_parser(name, help=f"render a saved native replay to {extension}")
        render.add_argument("source", type=Path)
        render.add_argument("output", type=Path)
        render.add_argument("--crop", type=int, nargs=4, metavar=("X", "Y", "W", "H"),
                            help="detail relative to the captured view")
        render.add_argument("--long-edge", type=int, help="output long edge in pixels (default: native dimensions)")
        render.add_argument("--light", type=float, nargs=2, metavar=("AZIMUTH", "ELEVATION"),
                            help="override the appearance profile’s key direction in degrees")
        render.add_argument("--finish", choices=("profile", "fresh-oil-v1", "fresh-oil-v2"),
                            help="fresh oil on subdued canvas by default, or a historical finish")
        render.add_argument("--profile",
                            help="lighting profile (default: studio-v2); a named profile alone replays its original material")
        render.add_argument("--tilt", type=float, default=0, help="camera angle away from top-down in degrees")
        render.add_argument("--camera-azimuth", type=float, default=55, help="direction of camera tilt in degrees")
        render.add_argument("--cpu", action="store_true", help="use the software 3D renderer")
        render.add_argument("--flat", action="store_true", help="use the same paint color and light at zero relief")
        if name == "render":
            render.add_argument("--fps", type=int, default=60)
            render.add_argument("--speed", type=float, default=5, help="native time multiplier (default: 5×)")
            render.add_argument("--hold", type=float, default=1, help="seconds to hold the last state (default: 1)")
            render.add_argument("--timing", choices=("painting", "native"), default="painting",
                                help="painting holds unsampled waits for up to 0.25 s of screen time; "
                                     "native plays the recorded clock at the chosen speed")
            start = render.add_mutually_exclusive_group()
            start.add_argument("--from-sample", type=int, help="first zero-based sample")
            start.add_argument("--after", type=int, help="open on the paint state at this journal revision")
            end = render.add_mutually_exclusive_group()
            end.add_argument("--to-sample", type=int, help="last zero-based sample, inclusive")
            end.add_argument("--at", type=int, help="finish on the paint state at this journal revision")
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


def renderer_command(cpu, finish):
    wrapper = shutil.which("fframes-cargo")
    if wrapper:
        return [wrapper, "run", "--locked", "--release", "--"]
    installed = shutil.which("bristle-relief")
    if installed:
        probe = subprocess.run([installed, "--protocol-version"], input="", capture_output=True, text=True)
        if probe.returncode == 0 and probe.stdout.strip() == "bristle-relief-cli/2":
            if finish == "profile":
                return [installed]
            features = subprocess.run([installed, "--replay-features"], input="", capture_output=True, text=True)
            feature = "fresh-oil-ground-v2" if finish == "fresh-oil-v2" else "fresh-oil-restoration-v1"
            if features.returncode == 0 and feature in features.stdout.splitlines():
                return [installed]
    cargo = shutil.which("cargo")
    if cargo:
        features = ["--no-default-features"] if cpu else []
        return [cargo, "run", "--locked", "--release", *features, "--"]
    reason = "Rebuild the installed bristle-relief" if installed else "Install bristle-relief or the FFrames build tools"
    raise RuntimeError(f"{reason} as described in integrations/fframes/README.md")


def render(args):
    options = dict(vars(args))
    options.pop("op")
    options["output"] = str(args.output.resolve())
    source = args.source.resolve()
    if not source.exists():
        raise ValueError(f"native replay source does not exist: {source}")
    if args.output.exists() or args.output.is_symlink():
        raise FileExistsError(f"destination already exists: {args.output}")

    options["finish"] = args.finish or ("profile" if args.profile else "fresh-oil-v2")
    driver = renderer_command(args.cpu, options["finish"])
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=args.output.parent.resolve(), prefix=".bristle-relief-") as temp:
        options["source"] = str(prepare_source(source, Path(temp)))
        run = subprocess.run([*driver, temp], cwd=ADAPTER, input=json.dumps(options), text=True)
        if run.returncode:
            raise RuntimeError(f"FFrames exited with status {run.returncode}")
