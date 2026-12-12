"""Read-only local publication of committed native surfaces."""
from dataclasses import dataclass, field, replace
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from math import isqrt
from mimetypes import guess_type
from pathlib import Path
import re
import shutil
from socket import SHUT_RDWR
from socketserver import ThreadingMixIn
import sys
from threading import Condition, Lock, Thread, current_thread
from time import perf_counter
from typing import Optional
from urllib.parse import unquote, urlsplit
from uuid import uuid4

from live_appearance import normalize_appearance
from native_surface import (MAX_INT, MAX_SITES, MAX_UHD_SITES, PREFIX, TILE, Snapshot,
                            SurfaceError, Update, apply, describe, encode, make_update, read_snapshot,
                            read_tile_update, wire_header)
from replay_ground import restored_ground
from texture_replay import f32le, height_halo


VIEWER_BUDGETS = json.loads((Path(__file__).resolve().parents[1] / "src/viewer-budgets.json").read_text())


def validate_live_view(canvas, crop, *, uhd=False):
    width, height = canvas["width"], canvas["height"]
    view = (0, 0, width, height) if crop is None else tuple(crop)
    if len(view) != 4 or any(type(value) is not int for value in view):
        raise ValueError("--live-crop needs four integer coordinates X Y W H")
    x, y, w, h = view
    if x < 0 or y < 0 or w <= 0 or h <= 0 or x + w > width or y + h > height:
        raise ValueError(f"--live-crop must lie inside the {width} × {height} native canvas")
    _, _, cw, ch = height_halo(view, width, height)
    transport_cap = MAX_UHD_SITES if uhd else MAX_SITES
    max_texels = MAX_UHD_SITES if uhd else VIEWER_BUDGETS["maxTexels"]
    max_vertices = MAX_UHD_SITES if uhd else VIEWER_BUDGETS["maxVertices"]
    budgets = [
        (cw * ch, transport_cap, "transport capture sites including the halo"),
        (cw * ch, max_texels, "viewer texture texels including the halo"),
    ]
    if not uhd:
        budgets.append(((w + 2) * (h + 2), max_vertices, "viewer vertices including the geometry border"))
    for size, limit, label in budgets:
        if size > limit:
            # Allow up to two halo sites or border vertices per axis.
            side = isqrt(min(transport_cap, max_texels, max_vertices)) - 2
            raise ValueError(
                f"Native live view {w} × {h} on a {width} × {height} canvas needs "
                f"{size:,} {label} (limit {limit:,}). "
                f"Try --live-crop {x} {y} {min(w, side)} {min(h, side)}."
            )
    return view


@dataclass(frozen=True)
class Publication:
    target: str
    snapshot: Snapshot
    uhd: bool
    base: Optional[str] = None
    patch: Optional[bytes] = None
    prepared_header: Optional[bytes] = None
    _full: Optional[bytes] = field(default=None, repr=False, compare=False)
    _lock: Lock = field(default_factory=Lock, init=False, repr=False, compare=False)

    def full(self):
        # Only this publication is locked, never the owner's engine or bridge.
        with self._lock:
            data = self._full
            if data is None:
                data = encode(replace(self.snapshot, ground=None, restored_ground=None), uhd=self.uhd)
                object.__setattr__(self, "_full", data)
            return data

    def select(self, after, prepared=False):
        if after == self.target:
            return None
        if after == self.base and self.patch is not None:
            return (self.patch,)
        full = self.full()
        if prepared and self.snapshot.ground is not None:
            # Send v2 as segments to avoid allocating another full-sized packet
            # per client. Ground and the cached payload are immutable.
            _, _, size = PREFIX.unpack_from(full)
            end = PREFIX.size + size
            return (self.prepared_header, memoryview(full)[end:],
                    self.snapshot.ground, self.snapshot.restored_ground or b"")
        return (full,)


def cursor(snapshot):
    return f"{snapshot.layout.epoch}.{snapshot.stamp.sequence}"


class Server(ThreadingMixIn, HTTPServer):
    request_queue_size = 8
    client_limit = 4

    def __init__(self, port, bridge):
        self.bridge = bridge
        self.clients = set()
        self.client_lock = Lock()
        super().__init__(("127.0.0.1", port), Handler)

    def process_request(self, request, client_address):
        with self.client_lock:
            if len(self.clients) >= self.client_limit:
                self.shutdown_request(request)
                return
            self.clients.add(request)
        request.settimeout(2)
        try:
            super().process_request(request, client_address)
        except BaseException:
            with self.client_lock:
                self.clients.remove(request)
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            with self.client_lock:
                self.clients.remove(request)

    def handle_error(self, request, client_address):
        if not isinstance(sys.exc_info()[1], (BrokenPipeError, ConnectionResetError, TimeoutError)):
            super().handle_error(request, client_address)

    def server_close(self):
        with self.client_lock:
            for request in self.clients:
                try:
                    request.shutdown(SHUT_RDWR)
                except OSError:
                    pass
        super().server_close()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def do_GET(self):
        assert isinstance(self.server, Server)
        if self.headers.get("Host") != f"127.0.0.1:{self.server.server_port}":
            self.send_error(403)
            return
        url = urlsplit(self.path)
        bridge = self.server.bridge
        if url.path == "/surface":
            after = url.query.removeprefix("after=")
            if url.query and not re.fullmatch(r"after=[0-9a-f]{32}\.[0-9]{1,16}", url.query):
                self.send_error(400)
                return
            publication, error, appearance, appearance_version = bridge.current()
            if error or publication is None:
                self.send_error(503, "Surface unavailable")
                return
            try:
                data = publication.select(after, self.headers.get("Accept") == "application/vnd.bristle.surface.v2")
            except SurfaceError as exc:
                bridge.record("recovery-encode-error", reason=exc)
                self.send_error(503, "Surface unavailable")
                return
            length = 0 if data is None else sum(map(len, data))
            self.send_response(204 if data is None else 200)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Vary", "Accept")
            self.send_header("X-Bristle-Appearance", appearance)
            self.send_header("X-Bristle-Appearance-Version", appearance_version)
            if data is not None:
                self.send_header("Content-Type", "application/octet-stream")
                self.send_header("Content-Length", str(length))
            self.end_headers()
            if data is not None:
                start = perf_counter()
                for segment in data:
                    self.wfile.write(segment)
                bridge.record("delivery", bytes=length, ms=elapsed(start))
            return

        relative = unquote(url.path).lstrip("/") or "index.html"
        if "\x00" in relative:
            self.send_error(404)
            return
        path = (bridge.assets / relative).resolve()
        if not path.is_relative_to(bridge.assets) or not path.is_file():
            self.send_error(404)
            return
        with path.open("rb") as source:
            self.send_response(200)
            self.send_header("Content-Type", guess_type(path.name)[0] or "application/octet-stream")
            self.send_header("Content-Length", str(path.stat().st_size))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            shutil.copyfileobj(source, self.wfile)


def elapsed(start):
    return round((perf_counter() - start) * 1000, 3)


class LiveSurface:
    def __init__(self, session, assets, port, crop=None, *, metrics=False, uhd=False):
        self.assets = assets.resolve()
        if not (self.assets / "index.html").is_file():
            raise ValueError("live viewer assets must contain index.html")
        self.uhd = uhd
        self.crop = validate_live_view(session.config["canvas"], crop, uhd=uhd)
        self.metrics = metrics
        self.condition = Condition()
        self.closed = False
        self.capture_error = False
        self.encode_error = False
        self.appearance = '{"preset":"soft-light"}'
        self.appearance_session = uuid4().hex
        self.appearance_version = 0
        self.pending = None
        self.latest = None
        self.owner_layout = None
        self.owner_ground = None
        self.owner_restored = None
        self.owner_stamp = None
        self.watched_engine = None
        self.tile_generation = 0
        self.previous = None
        self.owner_thread = current_thread()
        self.lease = session.writer_access(live=True)
        self.lease.__enter__()
        try:
            self.start(session, port)
        except BaseException:
            self.stop_watching()
            self.lease.__exit__(None, None, None)
            raise

    def start(self, session, port):
        with session.db:
            session.db.execute("BEGIN")
            start = perf_counter()
            session.sync()
            restore_ms = elapsed(start)
            start = perf_counter()
            initial = self.capture(session)
            extract_ms = elapsed(start)
        self.record("restore", revision=session.revision, ms=restore_ms)
        self.record("extract", revision=session.revision, ms=extract_ms)
        self.publish(initial)
        self.server = Server(port, self)
        self.encoder = Thread(target=self.encode_pending, name="bristle-surface-encoder")
        self.http = Thread(target=self.server.serve_forever, name="bristle-surface-http")
        self.encoder.start()
        self.http.start()

    @property
    def url(self):
        return f"http://127.0.0.1:{self.server.server_port}/"

    def record(self, stage, **values):
        if self.metrics:
            print(f"live-surface {stage} " + " ".join(f"{k}={v}" for k, v in values.items()),
                  file=sys.stderr, flush=True)

    def capture(self, session):
        if current_thread() is not self.owner_thread:
            raise RuntimeError("Only the live session owner can capture its native surface.")
        layout, stamp = self.owner_layout, self.owner_stamp
        exhausted = stamp is None or layout is None or stamp.sequence == MAX_INT
        epoch = uuid4().hex if exhausted else layout.epoch
        engine = session.engine
        layout_now, stamp_now = describe(engine, painting=session.identity, epoch=epoch,
                                         sequence=0 if exhausted else stamp.sequence + 1,
                                         revision=session.revision, digest=session.digest, crop=self.crop, uhd=self.uhd)
        replaced_engine = self.uhd and engine is not self.watched_engine
        if not exhausted and (replaced_engine or layout != layout_now or stamp_now.revision < stamp.revision
                              or stamp_now.native_ms < stamp.native_ms
                              or (stamp_now.revision == stamp.revision and stamp_now.digest != stamp.digest)):
            layout_now = replace(layout_now, epoch=uuid4().hex)
            stamp_now = replace(stamp_now, sequence=0)
        target = None
        refresh_ground = layout != layout_now
        if self.uhd:
            if replaced_engine:
                self.stop_watching()
                self.watched_engine = engine
            self.tile_generation, indices, ground_dirty = engine.consume_surface_tiles(
                layout_now.capture, TILE, self.tile_generation)
            refresh_ground |= ground_dirty
            # A coalesced capture can displace its unpublished base. Only read
            # tiles if the encoder has already installed that exact baseline.
            with self.condition:
                base = self.previous
            if indices is not None and base is not None and base.layout == layout_now and base.stamp == stamp:
                target = read_tile_update(engine, base, stamp_now, indices)
        if target is None:
            target = read_snapshot(engine, layout_now, stamp_now)
            if refresh_ground:
                self.owner_ground = f32le(engine.surface("ground_um", layout_now.capture))
                self.owner_restored = restored_ground(engine, layout_now.capture)
            target = replace(target, ground=self.owner_ground, restored_ground=self.owner_restored)
        self.owner_layout, self.owner_stamp = layout_now, stamp_now
        return target

    def stop_watching(self):
        if self.watched_engine is not None:
            self.watched_engine.stop_surface_tiles(self.tile_generation)
            self.watched_engine = None
            self.tile_generation = 0

    def committed(self, session):
        start = perf_counter()
        try:
            target = self.capture(session)
        except Exception:
            with self.condition:
                self.capture_error = True
                self.owner_stamp = None
                self.pending = None
            return
        with self.condition:
            if not self.closed:
                self.pending = target, elapsed(start)
                self.condition.notify()

    def publish(self, target):
        previous = self.previous
        start = perf_counter()
        if isinstance(target, Update):
            update = target
            target = apply(previous, update)
        else:
            update = make_update(previous, target)
        compare_ms = elapsed(start)
        start = perf_counter()
        # A patch only carries changed tiles. Validate their geometry and floats
        # in encode(); all other paint bytes match the already validated base.
        # Check total plane lengths here so trailing bytes cannot evade tiling.
        _, _, width, height = target.layout.capture
        sites = width * height
        if len(target.rgb) != 3 * sites or len(target.height) != 4 * sites:
            raise SurfaceError("invalid plane lengths")
        patch = encode(update, uhd=self.uhd) if isinstance(update, Update) else None
        publication = Publication(cursor(target), target, self.uhd,
                                  cursor(previous) if patch is not None else None, patch, wire_header(target))
        # When recovery is the only route to this revision, preserve eager
        # validation and keep startup/session error behavior unchanged.
        full_len = len(publication.full()) if patch is None else 0
        with self.condition:
            self.latest = publication
            self.previous = target
            self.encode_error = False
            if self.owner_stamp == target.stamp and self.owner_layout == target.layout:
                self.capture_error = False
        self.record("encode", revision=target.stamp.revision, compare_ms=compare_ms, ms=elapsed(start),
                    full_bytes=full_len, patch_bytes=len(patch) if patch is not None else 0)

    def encode_pending(self):
        while True:
            with self.condition:
                self.condition.wait_for(lambda: self.closed or self.pending is not None)
                if self.closed:
                    return
                assert self.pending is not None
                (target, extract_ms), self.pending = self.pending, None
            try:
                self.record("extract", revision=target.stamp.revision, ms=extract_ms,
                            mode="tiles" if isinstance(target, Update) else "full")
                self.publish(target)
            except Exception as exc:
                with self.condition:
                    self.encode_error = True
                self.record("encode-error", reason=exc)

    def set_appearance(self, appearance):
        normalized = normalize_appearance(appearance)
        header = json.dumps(normalized, ensure_ascii=True, allow_nan=False, separators=(",", ":"))
        with self.condition:
            if self.closed:
                raise ValueError("The live viewer has closed.")
            self.appearance = header
            self.appearance_version += 1
        return normalized

    def current(self):
        with self.condition:
            version = f"{self.appearance_session}.{self.appearance_version}"
            return self.latest, self.capture_error or self.encode_error, self.appearance, version

    def close(self):
        with self.condition:
            if self.closed:
                return
            self.closed = True
            self.pending = None
            self.condition.notify()
        try:
            self.server.shutdown()
            self.server.server_close()
            self.http.join()
            self.encoder.join()
            self.latest = self.previous = None
        finally:
            self.stop_watching()
            self.lease.__exit__(None, None, None)
