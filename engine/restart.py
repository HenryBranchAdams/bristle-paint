"""Stream paint state at action boundaries and verify local disk checkpoints."""

from collections import deque
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager, suppress
import ctypes as ct
import gzip
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import stat
import tempfile
import zlib


MIB = 1 << 20
DISK_RESERVE = 256 * MIB
HEADER_BYTES = 4096
MAGIC = b"BRISTLE CHECKPOINT 1\n"
CHUNK = 1 * MIB
TRANSFER = ct.CFUNCTYPE(ct.c_int, ct.c_void_p, ct.c_int)


def native_stream(engine, stream, writing):
    checkpoint = engine.lib.bp_checkpoint
    checkpoint.argtypes = (ct.c_void_p, TRANSFER, ct.c_int, ct.POINTER(ct.c_uint64))
    checkpoint.restype = ct.c_int
    failures = []

    @TRANSFER
    def exchange(address, size):
        try:
            buffer = memoryview((ct.c_ubyte * size).from_address(address)).cast("B")
            return stream.write(buffer) if writing else stream.readinto(buffer)
        except (OSError, EOFError, ValueError, zlib.error) as error:
            failures.append(error)
            return -1

    if not checkpoint(engine.handle, exchange, int(writing), None):
        if failures:
            raise failures[0]
        raise ValueError("invalid native checkpoint")


def capture_paint_state(engine, stream):
    """Write native state and return the tracer reporting flag to save with it."""
    native_stream(engine, stream, writing=True)
    return engine.tracer_in_use


def restore_paint_state(engine, stream, tracer_in_use):
    """Read captured state into a compatible engine and restore tracer reporting."""
    native_stream(engine, stream, writing=False)
    engine.tracer_in_use = tracer_in_use


class BudgetedPayload:
    def __init__(self, stream, limit):
        self.stream = stream
        self.limit = limit
        self.size = 0
        self.digest = sha256()

    def write(self, data):
        if self.size + len(data) > self.limit:
            raise OSError("checkpoint exceeds the disk budget")
        if self.stream.write(data) != len(data):
            raise OSError("incomplete checkpoint write")
        self.size += len(data)
        self.digest.update(data)
        return len(data)

    def flush(self):
        self.stream.flush()


class GzipMembers:
    """Compress independent gzip members and write them in native stream order."""

    def __init__(self, destination, pool, workers):
        self.destination = destination
        self.pool = pool
        self.pending = deque()
        self.max_pending = 2 * workers
        self.buffer = bytearray()

    def write_pending(self):
        try:
            packed = self.pending.popleft().result()
        except RuntimeError as error:
            raise OSError("checkpoint compression worker failed") from error
        self.destination.write(packed)

    def submit(self):
        try:
            member = self.pool.submit(gzip.compress, bytes(self.buffer), compresslevel=1, mtime=0)
        except RuntimeError as error:
            raise OSError("could not start a checkpoint compression worker") from error
        self.pending.append(member)
        self.buffer.clear()
        if len(self.pending) >= self.max_pending:
            self.write_pending()

    def write(self, data):
        self.buffer.extend(data)
        if len(self.buffer) >= CHUNK:
            self.submit()
        return len(data)

    def finish(self):
        if not self.pending:
            self.destination.write(gzip.compress(self.buffer, compresslevel=1, mtime=0))
            return
        if self.buffer:
            self.submit()
        while self.pending:
            self.write_pending()


@contextmanager
def gzip_checkpoint(payload):
    cpu_count = getattr(os, "process_cpu_count", os.cpu_count)() or 1
    if hasattr(os, "sched_getaffinity"):
        with suppress(OSError):
            cpu_count = min(cpu_count, len(os.sched_getaffinity(0)))
    workers = min(3, cpu_count)
    if workers < 2:
        with gzip.GzipFile(filename="", fileobj=payload, mode="wb", compresslevel=1, mtime=0) as stream:
            yield stream
        return
    with ThreadPoolExecutor(max_workers=workers) as pool:
        stream = GzipMembers(payload, pool, workers)
        yield stream
        stream.finish()


def save_checkpoint(path, engine, *, budget, binary, identity, root, revision, revision_id):
    capacity = min(budget, shutil.disk_usage(path.parent).free - DISK_RESERVE)
    if capacity <= HEADER_BYTES:
        raise OSError("checkpoint needs free space above the disk reserve")
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".bristle-checkpoint-", delete=False) as stream:
        staged = Path(stream.name)
        try:
            stream.seek(HEADER_BYTES)
            payload = BudgetedPayload(stream, capacity - HEADER_BYTES)
            with gzip_checkpoint(payload) as compressed:
                tracer_in_use = capture_paint_state(engine, compressed)
            metadata = dict(revision=revision, revision_id=revision_id, root=root, identity=identity,
                            binary=binary, tracer=tracer_in_use,
                            size=payload.size, sha256=payload.digest.hexdigest())
            header = MAGIC + json.dumps(metadata, separators=(",", ":"), ensure_ascii=True).encode("ascii")
            if len(header) > HEADER_BYTES:
                raise ValueError("checkpoint header is too large")
            stream.seek(0)
            stream.write(header.ljust(HEADER_BYTES, b" "))
            stream.flush()
            os.fsync(stream.fileno())
            os.replace(staged, path)
        finally:
            with suppress(FileNotFoundError):
                staged.unlink()
    return dict(checkpoint=str(path), bytes=HEADER_BYTES + payload.size, revision=revision, revision_id=revision_id)


def read_metadata(stream, *, budget, identity, root):
    file = os.fstat(stream.fileno())
    if (not stat.S_ISREG(file.st_mode) or file.st_uid != os.getuid() or file.st_mode & 0o077):
        raise ValueError("checkpoint cache must be a private, local, regular file")
    if not HEADER_BYTES < file.st_size <= budget:
        raise ValueError("checkpoint exceeds the read budget or has an invalid size")
    header = stream.read(HEADER_BYTES)
    if len(header) != HEADER_BYTES or not header.startswith(MAGIC):
        raise ValueError("invalid checkpoint header")
    metadata = json.loads(header[len(MAGIC):])
    if (not isinstance(metadata, dict) or type(metadata.get("revision")) is not int or
            metadata["revision"] < 1 or type(metadata.get("tracer")) is not bool or
            metadata.get("identity") != identity or metadata.get("root") != root):
        raise ValueError("checkpoint metadata does not match the journal")
    if type(metadata.get("size")) is not int or metadata["size"] != file.st_size - HEADER_BYTES:
        raise ValueError("checkpoint payload has an invalid size")
    return metadata


def verify_payload(stream, metadata):
    digest = sha256()
    remaining = metadata["size"]
    while remaining:
        data = stream.read(min(remaining, CHUNK))
        if not data:
            raise ValueError("checkpoint payload was truncated")
        digest.update(data)
        remaining -= len(data)
    if stream.read(1) or digest.hexdigest() != metadata.get("sha256"):
        raise ValueError("checkpoint payload checksum differs")
    stream.seek(HEADER_BYTES)


def restore_checkpoint(path, *, budget, identity, root, events, create_engine, binary_identity):
    # This cache holds native memory records. Only local engine-created sidecars
    # are opened. The journal is checked in its entirety before installing state.
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        metadata = read_metadata(stream, budget=budget, identity=identity, root=root)
        revision = metadata["revision"]
        anchor = None
        for row in events:
            if row["rev"] == revision:
                anchor = row["digest"]
        if anchor is None or anchor != metadata.get("revision_id"):
            raise ValueError("checkpoint does not match a verified journal revision")
        binary = binary_identity()
        if binary is None or binary != metadata.get("binary"):
            raise ValueError("checkpoint was written by a different local binary")
        verify_payload(stream, metadata)
        engine = create_engine()
        try:
            with gzip.GzipFile(fileobj=stream, mode="rb") as compressed:
                restore_paint_state(engine, compressed, metadata["tracer"])
        except BaseException:
            engine.close()
            raise
    return engine, revision, anchor
