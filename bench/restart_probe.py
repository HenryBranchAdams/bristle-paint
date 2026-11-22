"""Measure a disposable, same-build checkpoint for a committed journal prefix.

Run from a checkout with ``python bench/restart_probe.py --output /tmp/restart``.
Add ``--leveling`` for the malformed fixtures or ``--archive PATH`` for the
recorded Counterweight region. ``--compact`` uses indexed compressed blocks.
Use ``--score-existing CHECKPOINT`` or ``--score-journal DB --reference JSON``
to measure compression without saving a checkpoint. Checkpoints are scratch data.
"""
import argparse
import base64
from contextlib import closing, contextmanager
from copy import deepcopy
from ctypes import CFUNCTYPE, POINTER, c_int, c_ubyte, c_uint64, c_void_p
import gzip
from hashlib import sha256
from io import BufferedReader
import json
import os
from pathlib import Path
import platform
import resource
import sqlite3
import subprocess
import struct
import sys
from tempfile import NamedTemporaryFile, TemporaryDirectory
from time import perf_counter
from unittest.mock import patch

from counterweight import CROP, ROOT, document
from counterweight_journal import digest as journal_digest
import engine as runtime
from engine import Engine, atomic_write
from paint import Session, fork, new_session, revision_id
from restart_codec import BLOCK, HEADER, CompactReader, CompactWriter, engine_geometry, probe_geometry

HERE = Path(__file__).resolve().parent
IO = CFUNCTYPE(c_int, c_void_p, c_int)
MANIFEST_LIMIT = 1 << 16
MIB = 1 << 20
FORMAT = 2


@contextmanager
def native():
    with TemporaryDirectory(prefix="bristle-restart-native-") as folder:
        root = Path(folder)
        source = root / "bristle.cpp"
        source.write_text(runtime.SOURCE.read_text() + "\n" + (HERE / "restart_probe.cpp").read_text())
        for header in runtime.SOURCE.parent.glob("*.hpp"):
            (root / header.name).symlink_to(header)
        with (patch.object(runtime, "ROOT", root), patch.object(runtime, "SOURCE", source),
              patch.object(runtime, "_BINDING", None)):
            runtime.compile_native(root / "bin" / runtime.native_name())
            lib = runtime.binding()
            lib.bp_probe_restart.argtypes = (c_void_p, IO, c_int, POINTER(c_uint64))
            lib.bp_probe_restart.restype = c_int
            lib.bp_probe_curing_cells.argtypes = (c_void_p,)
            lib.bp_probe_curing_cells.restype = c_uint64
            yield


def native_stream(engine, stream, writing):
    failed = []
    sections = (c_uint64 * 5)()

    @IO
    def transfer(address, size):
        try:
            data = memoryview((c_ubyte * size).from_address(address)).cast("B")
            return stream.write(data) if writing else stream.readinto(data)
        except (OSError, EOFError, ValueError) as error:
            failed.append(error)
            return -1

    if not engine.lib.bp_probe_restart(engine.handle, transfer, writing, sections):
        raise ValueError("native checkpoint rejected") from (failed[0] if failed else None)
    return dict(zip(("active_window", "brushes", "curing_count", "curing_rows", "raw_bytes"), sections))


class BoundedWriter:
    def __init__(self, stream, maximum):
        self.stream = stream
        self.maximum = maximum
        self.size = 0
        self.digest = sha256()

    def write(self, data):
        if self.size + len(data) > self.maximum:
            raise OSError("checkpoint exceeds the compressed storage budget")
        written = self.stream.write(data)
        if written != len(data):
            raise OSError("incomplete checkpoint write")
        self.size += written
        self.digest.update(data)
        return written


def write_cache(session, file, max_bytes):
    checkpoint = dict(version=FORMAT, revision=session.revision, revision_id=session.digest,
                      root=revision_id(session.history_engine, runtime.encode(session.config)),
                      binary=digest_file(Path(session.engine.lib._name)), tracer=session.engine.tracer_in_use)
    with NamedTemporaryFile(dir=file.parent, prefix=".restart-", delete=False) as stream:
        stage = Path(stream.name)
        try:
            output = BoundedWriter(stream, max_bytes)
            if file.suffix == ".bristle":
                native = session.engine
                geometry = engine_geometry(native)
                indexed = CompactWriter(output, geometry)
                checkpoint["format"] = native_stream(native, indexed, True)
                indexed.finish()
                if geometry != probe_geometry(session.config["canvas"], checkpoint["format"]):
                    raise ValueError("native checkpoint layout changed")
            else:
                with gzip.GzipFile(filename="", fileobj=output, mode="wb", compresslevel=1, mtime=0) as zipped:
                    checkpoint["format"] = native_stream(session.engine, zipped, True)
            stream.flush()
            checkpoint.update(compressed_bytes=output.size, sha256=output.digest.hexdigest())
            os.replace(stage, file)
        finally:
            stage.unlink(missing_ok=True)
    atomic_write(file.with_suffix(".json"), (json.dumps(checkpoint, indent=2) + "\n").encode())
    return checkpoint


def open_raw(compressed, file, canvas, sections):
    if file.suffix == ".bristle":
        return BufferedReader(CompactReader(compressed, probe_geometry(canvas, sections)), buffer_size=1 << 18)
    return gzip.GzipFile(fileobj=compressed, mode="rb")


def read_cache(session, file, checkpoint):
    # Only use sidecars created by this probe. The checksum detects damage but
    # does not authenticate a file. A fresh engine stays private
    # until the complete cached payload has been accepted.
    if session.revision != 0 or session._engine is not None:
        raise ValueError("restore needs a fresh session")
    if checkpoint["version"] != FORMAT or type(checkpoint["tracer"]) is not bool:
        raise ValueError("invalid checkpoint manifest")
    if checkpoint["root"] != session.digest:
        raise ValueError("checkpoint uses another normalized configuration")
    revision = checkpoint["revision"]
    if type(revision) is not int or revision < 1:
        raise ValueError("invalid checkpoint revision")
    # Consume verified events even after the anchor. A checkpoint cannot hide
    # broken history immediately before or after it.
    anchor = None
    for row in session.pending_events():
        if row["rev"] == revision:
            anchor = row["digest"]
    if anchor is None or anchor != checkpoint["revision_id"]:
        raise ValueError("checkpoint prefix differs from the verified journal")
    lib = runtime.binding()
    if digest_file(Path(lib._name)) != checkpoint["binary"]:
        raise ValueError("checkpoint belongs to a different binary")
    canvas = session.config["canvas"]
    maximum = 600 * canvas["width"] * canvas["height"] + 4 * MIB
    with file.open("rb") as compressed:
        size = os.fstat(compressed.fileno()).st_size
        if size != checkpoint["compressed_bytes"] or size > maximum:
            raise ValueError("checkpoint size differs from the receipt")
        if digest(compressed) != checkpoint["sha256"]:
            raise ValueError("checkpoint checksum mismatch")
        compressed.seek(0)
        fresh = Engine(session.config)
        try:
            with open_raw(compressed, file, canvas, checkpoint["format"]) as stream:
                sections = native_stream(fresh, stream, False)
            if sections != checkpoint["format"]:
                raise ValueError("checkpoint sections differ from the receipt")
            fresh.tracer_in_use = checkpoint["tracer"]
        except BaseException:
            fresh.close()
            raise
    session._engine = fresh
    session.revision = revision
    session.digest = anchor


def cache_manifest(file):
    with file.with_suffix(".json").open("rb") as handle:
        data = handle.read(MANIFEST_LIMIT + 1)
    if len(data) > MANIFEST_LIMIT:
        raise ValueError("checkpoint manifest exceeds its byte budget")
    return json.loads(data)


def hydrate(session, file):
    try:
        read_cache(session, file, cache_manifest(file))
        return True
    except (OSError, ValueError, EOFError, TypeError, KeyError):
        return False


def fingerprint(e):
    def checksum(data):
        return sha256(data).hexdigest()
    fields = ("amount", "mobile", "bound", "tracer", "free_surface_um", "firm_surface_um", "buried", "buried_tracer")
    return dict(rgb=checksum(e.pixels()[2]), stats=e.stats(),
                planes={field: checksum(e.surface(field)) for field in fields},
                hairs={name: checksum(e.hair_states(name)) for name in e.brushes},
                curing=int(e.lib.bp_probe_curing_cells(e.handle)))


def state(action):
    if action["op"] != "stroke":
        return action
    return dict(action,preview=False)


def make_case(archive, leveling):
    if archive:
        doc, actions, _, _ = document(archive, CROP)
        doc.pop("actions", None)
        return doc, actions, actions[-5:], "Counterweight crop"
    doc = json.loads((ROOT / "studies/artist-flat.json").read_text())
    actions = doc.pop("actions")
    # Keep layered aging and several brush stores active. Use a small crop to
    # keep the leveling and malformed-state tests inexpensive.
    if leveling:
        d = deepcopy(doc)
        ground = d["canvas"]["ground_map"]
        raw = base64.b64decode(ground["height_um_f32le"])
        width, height = 124, 112
        old_stride = 4 * ground["width"]
        stride = 4 * width
        start = 54 * old_stride + 60 * 4
        crop = b"".join(raw[row:row + stride] for row in range(start, start + height * old_stride, old_stride))
        ground.update(width=width, height=height, height_um_f32le=base64.b64encode(crop).decode())
        d["canvas"].update(width=width, height=height)
        d["leveling"] = dict(capillary_rate=.005, yield_threshold=.00001)
        d["brushes"] = {"flat": 22, "other": 17}

        def stroke(brush, points):
            return dict(op="stroke", brush=brush, points=points)

        actions = [
            dict(op="load", brush="flat", color="#214b9b", tracer=1., amount=.82),
            stroke("flat", [[0, 14, 20, .62, 35], [130, 71, 53, .6, 52], [270, 105, 75, 0., 47]]),
            dict(op="wait", seconds=.18),
            dict(op="load", brush="other", color="#a94127", amount=.71),
            stroke("other", [[0, 91, 21, .64, 103], [100, 65, 49, .74, 94], [290, 32, 84, 0., 70]]),
            dict(op="wait", seconds=.25),
        ]
        tail = [
            dict(op="wait", seconds=.137),
            stroke("flat", [[0, 20, 89, .4, 74], [110, 64, 52, .6, 114], [280, 104, 31, 0., 105]]),
            dict(op="wipe", brush="other", fraction=.5),
            stroke("other", [[0, 15, 35, .59, 51], [100, 69, 57, .61, 130], [340, 108, 72, 0., 115]]),
            dict(op="wait", seconds=.25),
        ]
        return d, actions, tail, "active leveling and two brush stores"
    doc.pop("leveling", None)
    tail = [dict(op="wait", seconds=.137)] + actions[-2:]
    return doc, actions, tail, "prepared oil crossing"


def time_run(fn):
    start = perf_counter()
    value = fn()
    return value, perf_counter() - start


def run(archive, level, output, max_bytes, *, compact=False):
    output.mkdir(parents=True, exist_ok=True)
    doc, prefix, tail, name = make_case(archive, level)
    doc["canvas"]["ground_map"]["tip_transfer"] = "local_relief"
    doc["wet_rework"]["pressure_solver"] = "fast"
    database = output/"authored.sqlite"
    new_session(database,doc)
    compiler = subprocess.check_output([os.environ.get("CXX") or "c++", "--version"], text=True).splitlines()[0]
    report = dict(case=name, canvas=[doc["canvas"]["width"], doc["canvas"]["height"]], actions=len(prefix),
                  kernel=runtime.NATIVE_ID, platform=platform.platform(), compiler=compiler)
    file = output / ("checkpoint.bristle" if compact else "checkpoint.gz")
    if compact:
        report["codec"] = "indexed byte shuffle"
    with closing(Session(database)) as authored:
        def replay():
            for i, action in enumerate(prefix, 1):
                authored.handle(dict(state(action),id=f"prefix/{i}"))
                if i%100==0:
                    print(f"Replayed revision {i}",flush=True)
        _, report["original_authoring_seconds"] = time_run(replay)
        before = fingerprint(authored.engine)
        checkpoint, report["compressed_save_seconds"] = time_run(lambda: write_cache(authored, file, max_bytes))
        if level:
            limited = output / ("test-over-budget" + file.suffix)
            try:
                write_cache(authored, limited, max_bytes=1024)
            except (OSError, ValueError):
                assert not limited.exists() and not limited.with_suffix(".json").exists()
                report["budget_rejection_leaves_no_sidecar"] = True
            else:
                raise AssertionError("over-budget checkpoint was written")
        report.update(raw_bytes=checkpoint["format"]["raw_bytes"],compressed_bytes=checkpoint["compressed_bytes"],
                      prefix_digest=authored.digest,curing_cells=before["curing"])
        ref = []
        for i, action in enumerate(tail,len(prefix)+1):
            authored.handle(dict(state(action),id=f"tail/{i}",if_revision=i-1,if_revision_id=authored.digest))
            ref.append(fingerprint(authored.engine))
        final_digest = authored.digest

    branch_db = output/"branch.sqlite"
    fork(database,len(prefix),branch_db)
    with closing(Session(branch_db)) as restarted:
        restored, report["checkpoint_restore_seconds"] = time_run(lambda: hydrate(restarted,file))
        assert restored
        assert fingerprint(restarted.engine) == before
        for i, (action, expected) in enumerate(zip(tail,ref,strict=True),len(prefix)+1):
            reply=restarted.handle(dict(state(action),id=f"tail/{i}",if_revision=i-1,if_revision_id=restarted.digest))
            assert reply["revision"]==i
            assert fingerprint(restarted.engine)==expected, (i,action["op"])
        assert restarted.digest == final_digest
        report.update(verified_edits=len(ref),final_digest=final_digest)

    # The same cache is a prefix of the longer journal after those writes.
    with closing(Session(branch_db)) as resumed:
        assert hydrate(resumed, file)
        _, report["saved_suffix_replay_seconds"] = time_run(resumed.sync)
        assert resumed.digest == final_digest and fingerprint(resumed.engine) == ref[-1]
        report["verified_existing_suffix"] = len(ref)

    if not archive:
        with closing(Session(database)) as cold:
            _, report["cold_full_journal_replay_seconds"] = time_run(cold.sync)
            assert fingerprint(cold.engine) == ref[-1]
        if level:
            malformed = damaged_compact if compact else damaged_cache
            report["malformed_payloads_rejected"] = malformed(branch_db, file, checkpoint)
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    report["benchmark_peak_rss_bytes"] = peak if sys.platform == "darwin" else peak * 1024
    write_report(output, report)


def write_report(output, report):
    output.mkdir(parents=True, exist_ok=True)
    result = json.dumps(report, indent=2) + "\n"
    atomic_write(output / "receipt.json", result.encode())
    print(result, end="", flush=True)


class CountOnly:
    def __init__(self):
        self.size = 0

    def write(self, data):
        self.size += len(data)


def score_existing(file, output):
    checkpoint = cache_manifest(file)
    sections = checkpoint["format"]
    if file.suffix != ".gz":
        raise ValueError("score-existing expects the gzip checkpoint from the original probe")
    output_sink = CountOnly()
    start = perf_counter()
    with file.open("rb") as compressed:
        if os.fstat(compressed.fileno()).st_size != checkpoint["compressed_bytes"] or digest(compressed) != checkpoint["sha256"]:
            raise ValueError("checkpoint checksum mismatch")
        compressed.seek(0)
        with gzip.GzipFile(fileobj=compressed, mode="rb") as source:
            header = source.read(36)
            if len(header) != 36:
                raise ValueError("truncated native checkpoint header")
            magic, version, width, height, *_ = struct.unpack("=9I", header)
            if magic != 0x42525354 or version != FORMAT or not 0 < width <= 4096 or not 0 < height <= 4096:
                raise ValueError("invalid native checkpoint header")
            geometry = probe_geometry(dict(width=width, height=height), sections)
            scorer = CompactWriter(output_sink, geometry, verify=True)
            scorer.write(memoryview(header))
            for data in iter(lambda: source.read(1 << 18), b""):
                scorer.write(memoryview(data))
    write_report(output, dict(canvas=[width, height], curing_cells=geometry[2],
                              reversible_stream_seconds=perf_counter() - start, checkpoint_file_bytes=0,
                              indexed_zlib_bytes=output_sink.size, **scorer.finish()))


def score_journal(database, reference, output):
    expected = json.loads(reference.read_text())
    if (expected["engine"], expected["native"]) != (runtime.ENGINE_ID, runtime.NATIVE_ID):
        raise ValueError("reference belongs to another engine build")
    report = dict(engine=runtime.ENGINE_ID, kernel=runtime.NATIVE_ID, journal=database.name, canvas=expected["canvas"])
    with closing(Session(database)) as live:
        start = perf_counter()
        for row in live.pending_events():
            live.engine.apply(json.loads(row["action"]))
            live.revision, live.digest = row["rev"], row["digest"]
            if live.revision % 50 == 0:
                print(f"Replayed {live.revision} of {expected['revision']} in {perf_counter() - start:.1f} s", flush=True)
        report["replay_seconds"] = perf_counter() - start
        assert live.revision == expected["revision"] and journal_digest(live, expected["roi"]) == expected["final"]
        rgb = sha256(live.engine.pixels()[2]).hexdigest()
        assert rgb == expected["full"]["decoded_rgb_sha256"]
        output_sink = CountOnly()
        geometry = engine_geometry(live.engine)
        scorer = CompactWriter(output_sink, geometry, verify=True)
        sections, elapsed = time_run(lambda: native_stream(live.engine, scorer, True))
        assert geometry == probe_geometry(live.config["canvas"], sections)
        report.update(status="verified", revision=live.revision, revision_id=live.digest, decoded_rgb_sha256=rgb,
                      curing_cells=geometry[2], native_sections=sections, reversible_stream_seconds=elapsed,
                      checkpoint_file_bytes=0, indexed_zlib_bytes=output_sink.size, **scorer.finish())
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    report["peak_rss_bytes"] = peak if sys.platform == "darwin" else peak * 1024
    write_report(output, report)


def damaged_cache(database, file, checkpoint):
    # Exercise the actual decoder with valid gzip plus a recomputed checksum.
    # This explicit fixture is bounded and the only path that reads all bytes.
    assert checkpoint["format"]["raw_bytes"] < (8 << 20)
    with gzip.open(file,"rb") as stream:
        valid = stream.read(8 << 20)
    with closing(Session(database)) as fresh:
        w = fresh.config["canvas"]["width"]
        n = w * fresh.config["canvas"]["height"]
    bounds = checkpoint["format"]
    def replace(data,pos,fmt,value):
        patch = struct.pack("="+fmt,value)
        return data[:pos]+patch+data[pos+len(patch):]
    damage = {
        "magic": replace(valid,0,"I",0),
        "width": replace(valid,8,"I",w+1),
        "ridge_window": replace(valid,bounds["active_window"],"i",-2),
        "brush_size": replace(valid,bounds["brushes"],"I",0xffffffff),
        "curing_count": replace(valid,bounds["curing_count"],"Q",n+1),
        "curing_index": replace(valid,bounds["curing_rows"],"Q",n),
        "truncated": valid[:-1],
        "trailing_bytes": valid+b"extra",
    }
    # Derive the native row width from the probe layout.
    count = struct.unpack_from("=Q",valid,bounds["curing_count"])[0]
    row = (bounds["raw_bytes"] - bounds["curing_rows"])//count
    assert count > 1 and row > 8
    damage["curing_duplicate"] = replace(valid,bounds["curing_rows"]+row,"Q",
        struct.unpack_from("=Q",valid,bounds["curing_rows"])[0])
    bad = file.with_name("test-damaged.gz")
    out = []
    try:
        for name, payload in damage.items():
            with gzip.open(bad,"wb",compresslevel=1) as stream:
                stream.write(payload)
            manifest = dict(checkpoint, compressed_bytes=bad.stat().st_size, sha256=digest_file(bad))
            bad.with_suffix(".json").write_text(json.dumps(manifest))
            with closing(Session(database)) as fresh:
                assert not hydrate(fresh,bad), name
                assert fresh._engine is None and fresh.revision == 0
                out.append(name)
        bad.write_bytes(file.read_bytes())
        manifest_damage = {
            "checksum": {"sha256": "0" * 64},
            "prefix": {"revision_id": "0" * 64},
            "configuration": {"root": "0" * 64},
            "binary": {"binary": "0" * 64},
            "version": {"version": 0},
            "revision": {"revision": True},
            "tracer": {"tracer": "enabled"},
            "oversized_manifest": {"extra": "0" * MANIFEST_LIMIT},
        }
        for name, change in manifest_damage.items():
            bad.with_suffix(".json").write_text(json.dumps(dict(checkpoint, **change)))
            with closing(Session(database)) as fresh:
                assert not hydrate(fresh,bad), name
                assert fresh._engine is None and fresh.revision == 0
                out.append(name)
        # A failed cache attempt followed by ordinary replay stays exact.
        bad.with_suffix(".json").write_text(json.dumps(dict(checkpoint,sha256="0"*64)))
        with closing(Session(database)) as fallback, closing(Session(database)) as cold:
            assert not hydrate(fallback,bad)
            fallback.sync()
            cold.sync()
            assert fingerprint(fallback.engine) == fingerprint(cold.engine)
            out.append("exact_replay_after_rejection")
        # Neither the cached prefix nor a suffix can bypass a damaged journal.
        for revision in (1, checkpoint["revision"] + 1):
            malformed_database = file.with_name("test-damaged.sqlite")
            try:
                with closing(sqlite3.connect(database)) as source, closing(sqlite3.connect(malformed_database)) as dest:
                    source.backup(dest)
                    dest.execute("UPDATE events SET digest=? WHERE rev=?", ("0" * 64, revision))
                    dest.commit()
                with closing(Session(malformed_database)) as fresh:
                    assert not hydrate(fresh, file)
                    assert fresh._engine is None and fresh.revision == 0
            finally:
                malformed_database.unlink(missing_ok=True)
        out.append("journal_prefix_and_suffix_corruption")
    finally:
        bad.unlink(missing_ok=True)
        bad.with_suffix(".json").unlink(missing_ok=True)
    return out


def damaged_compact(database, file, checkpoint):
    assert checkpoint["compressed_bytes"] < 8 * MIB
    valid = file.read_bytes()
    bad = file.with_name("test-damaged.bristle")
    manifest = bad.with_suffix(".json")
    block = HEADER.size
    damage = {
        "magic": b"?" + valid[1:],
        "version": valid[:8] + struct.pack("<I", 2) + valid[12:],
        "cell_count": valid[:12] + b"\x00" * 8 + valid[20:],
        "compressed_length": valid[:block + 4] + struct.pack("<I", 0xffffffff) + valid[block + BLOCK.size:],
        "decoded_length": valid[:block] + struct.pack("<I", 0xffffffff) + valid[block + 4:],
        "truncation": valid[:-1],
        "trailing_payload": valid + b"?",
        "zlib_payload": valid[:block + BLOCK.size] + b"?" + valid[block + BLOCK.size + 1:],
    }
    try:
        for name, data in damage.items():
            bad.write_bytes(data)
            manifest.write_text(json.dumps(dict(checkpoint, compressed_bytes=len(data), sha256=sha256(data).hexdigest())))
            with closing(Session(database)) as fresh:
                assert not hydrate(fresh, bad), name
                assert fresh._engine is None and fresh.revision == 0
    finally:
        bad.unlink(missing_ok=True)
        manifest.unlink(missing_ok=True)
    return list(damage)


def digest_file(path):
    with path.open("rb") as handle:
        return digest(handle)


def digest(handle):
    checksum = sha256()
    for chunk in iter(lambda: handle.read(MIB), b""):
        checksum.update(chunk)
    return checksum.hexdigest()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    case = parser.add_mutually_exclusive_group()
    case.add_argument("--archive", type=Path)
    case.add_argument("--leveling", action="store_true")
    case.add_argument("--score-existing", type=Path)
    case.add_argument("--score-journal", type=Path)
    parser.add_argument("--reference", type=Path, help="verification receipt for --score-journal")
    parser.add_argument("--compact", action="store_true", help="store indexed checkpoint blocks in the small-case run")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--max-checkpoint-mib", type=int, default=256)
    args = parser.parse_args()
    if args.max_checkpoint_mib < 1:
        parser.error("--max-checkpoint-mib must be positive")
    if (args.score_journal is None) != (args.reference is None):
        parser.error("--score-journal and --reference must be used together")
    if args.compact and (args.score_existing or args.score_journal):
        parser.error("score-only operations already include the compact codec")
    if args.score_existing:
        score_existing(args.score_existing, args.output)
    else:
        with native():
            if args.score_journal:
                score_journal(args.score_journal, args.reference, args.output)
            else:
                run(args.archive, args.leveling, args.output, args.max_checkpoint_mib * MIB, compact=args.compact)
