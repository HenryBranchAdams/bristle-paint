"""Measure a full exact restore with bounded, automatically reclaimed storage."""

from argparse import ArgumentParser
from contextlib import ExitStack, closing
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import resource
from shutil import disk_usage
import signal
import sqlite3
import sys
from tempfile import TemporaryFile, gettempdir
from time import perf_counter
from unittest.mock import patch

from counterweight_journal import digest as material_fingerprint
import engine as runtime
from engine import Engine, atomic_write
from measurement import paint_summary
import paint
from paint import Session
from restart_codec import CompactWriter, engine_geometry, probe_geometry
from restart_probe import BoundedWriter, digest, native, native_stream, open_raw, time_run


MIB = 1 << 20
KNOWN_SIZE = 1_093_531_874
CAP = KNOWN_SIZE + 16 * MIB
RESERVE = 256 * MIB


def interrupt(signum, _frame):
    raise KeyboardInterrupt(f"interrupted by signal {signum}")


class RawDigest:
    def __init__(self):
        self.hash = sha256()

    def write(self, data):
        self.hash.update(data)
        return len(data)


def read_only(path):
    connection = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, isolation_level=None)
    connection.row_factory = sqlite3.Row
    return connection


def source_session(path):
    db = read_only(path)
    try:
        with patch.object(paint, "connect", return_value=db):
            return Session(path)
    except BaseException:
        db.close()
        raise


def independent_edit(branch, revision):
    with closing(read_only(branch)) as database:
        return database.execute("SELECT rev,action,digest,stats FROM events WHERE rev=?", (revision,)).fetchone()


def memory_branch(path):
    db = sqlite3.connect(":memory:", isolation_level=None)
    db.row_factory = sqlite3.Row
    try:
        with closing(read_only(path)) as source:
            source.backup(db)
        with patch.object(paint, "connect", return_value=db):
            return Session(path.with_name("scratch-memory-branch.sqlite"))
    except BaseException:
        db.close()
        raise


def full_pixels(engine, crop=None):
    return sha256(engine.pixels(crop)[2]).hexdigest()


def verify_initial(session, expected):
    assert session.revision == expected["revision"]
    assert material_fingerprint(session, expected["roi"]) == expected["final"]
    assert full_pixels(session.engine) == expected["full"]["decoded_rgb_sha256"]


def restore(session, compressed, sidecar, root):
    assert session._engine is None and session.revision == 0 and session.digest == root
    anchor = None
    for row in session.pending_events():
        if row["rev"] == sidecar["revision"]:
            anchor = row["digest"]
    assert anchor == sidecar["revision_id"]
    assert digest(compressed) == sidecar["sha256"]
    compressed.seek(0)
    fresh = Engine(session.config)
    try:
        with open_raw(compressed, Path(".restore/checkpoint.bristle"), session.config["canvas"], sidecar["format"]) as stream:
            sections = native_stream(fresh, stream, False)
        assert sections == sidecar["format"]
        fresh.tracer_in_use = sidecar["tracer"]
    except BaseException:
        fresh.close()
        raise
    session._engine = fresh
    session.revision = sidecar["revision"]
    session.digest = anchor


def experiment(database, known_branch, receipt, output, temp, capacity, backing):
    if output.resolve() in {path.resolve() for path in (database, known_branch, receipt)}:
        raise ValueError("use a separate destination for the benchmark receipt")
    expected = json.loads(receipt.read_text())
    assert (expected["engine"], expected["native"]) == (runtime.ENGINE_ID, runtime.NATIVE_ID)
    begin = perf_counter()
    report = dict(engine=runtime.ENGINE_ID, kernel=runtime.NATIVE_ID, canvas=expected["canvas"],
                  checkpoint_limit_bytes=capacity, disk_reserve_bytes=RESERVE, initial_free_bytes=disk_usage(temp).free)
    next_edit = independent_edit(known_branch, expected["revision"] + 1)
    assert next_edit["digest"] == expected["edited_detail"]["revision_id"]
    print(f"Disk initially free {report['initial_free_bytes']:,} B, full checkpoint capped at {capacity:,} B.", flush=True)

    with native(), ExitStack() as checking:
        with closing(source_session(database)) as live:
            root = live.digest
            start = perf_counter()
            for row in live.pending_events():
                live.engine.apply(json.loads(row["action"]))
                live.revision, live.digest = row["rev"], row["digest"]
                if live.revision % 50 == 0:
                    print(f"Replayed {live.revision} of {expected['revision']} in {perf_counter() - start:.1f} s", flush=True)
            report["replay_seconds"] = perf_counter() - start
            verify_initial(live, expected)
            available = disk_usage(temp).free
            report["free_before_save_bytes"] = available
            disk_is_safe = available >= capacity + RESERVE
            if backing == "disk" and not disk_is_safe:
                raise OSError("available disk cannot cover the checkpoint budget and temporary reserve")
            disk_backed = backing != "memory" and disk_is_safe
            if disk_backed:
                stream = checking.enter_context(TemporaryFile(mode="w+b", dir=temp))
            else:
                stream = checking.enter_context(BytesIO())
            report["backing"] = "unlinked_disk_file" if disk_backed else "memory"
            print(f"Replayed exact painting. Encoding to {report['backing']} with {available:,} B disk free.", flush=True)
            geometry = engine_geometry(live.engine)
            bounded = BoundedWriter(stream, capacity)
            writer = CompactWriter(bounded, geometry)
            sections, report["compact_encode_seconds"] = time_run(lambda: native_stream(live.engine, writer, True))
            raw_report = writer.finish()
            assert geometry == probe_geometry(live.config["canvas"], sections)
            assert bounded.size == stream.tell()
            if disk_backed:
                stream.flush()
                assert os.fstat(stream.fileno()).st_nlink == 0
                _, report["disk_fsync_seconds"] = time_run(lambda: os.fsync(stream.fileno()))
            report.update(raw_report, compact_bytes=bounded.size, compressed_sha256=bounded.digest.hexdigest())
            sidecar = dict(revision=live.revision, revision_id=live.digest, format=sections,
                           sha256=report["compressed_sha256"], tracer=live.engine.tracer_in_use)
            stream.seek(0)

        # The authoring engine is destroyed before allocating the destination.
        with closing(memory_branch(database)) as resumed:
            _, report["verified_full_restore_seconds"] = time_run(lambda: restore(resumed, stream, sidecar, root))
            stream.close()
            print(f"Restored full canvas in {report['verified_full_restore_seconds']:.3f} s. Verifying native state and edit.", flush=True)
            verify_initial(resumed, expected)
            reserialized = RawDigest()
            regenerated, report["native_verification_seconds"] = time_run(lambda: native_stream(resumed.engine, reserialized, True))
            assert regenerated == sections
            assert reserialized.hash.hexdigest() == report["exact_native_sha256"]
            changing = json.loads(next_edit["action"])
            changing.update(id="full-restart/repeat-glint", if_revision=resumed.revision,
                            if_revision_id=resumed.digest, preview=False)
            reply, report["first_guarded_edit_seconds"] = time_run(lambda: resumed.handle(changing))
            assert reply["revision"] == next_edit["rev"] and reply["revision_id"] == next_edit["digest"]
            assert resumed.engine.stats() == json.loads(next_edit["stats"])
            roi = expected["roi"]
            edit_rgb = full_pixels(resumed.engine, roi)
            assert edit_rgb == expected["edited_detail"]["decoded_rgb_sha256"]
            summary = paint_summary(resumed.engine, roi)
            assert summary == expected["edited_detail"]["paint_summary"]
            report.update(verified_revision=sidecar["revision"], verified_revision_id=sidecar["revision_id"],
                          full_decoded_rgb_sha256=expected["full"]["decoded_rgb_sha256"],
                          edit_revision=reply["revision"], edit_revision_id=reply["revision_id"],
                          edit_crop_rgb_sha256=edit_rgb, edit_crop_material=summary, exact_native_state=True)
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    report.update(total_seconds=perf_counter() - begin, peak_rss_bytes=peak if sys.platform == "darwin" else peak * 1024,
                  free_after_cleanup_bytes=disk_usage(temp).free, scratch_checkpoint_retained=False)
    encoded = json.dumps(report, indent=2) + "\n"
    atomic_write(output, encoded.encode())
    print(encoded, end="", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    parser.add_argument("existing_edit", type=Path)
    parser.add_argument("receipt", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--temp", type=Path, default=Path(gettempdir()))
    parser.add_argument("--max-checkpoint-bytes", type=int, default=CAP)
    parser.add_argument("--backing", choices=("auto", "memory", "disk"), default="auto")
    args = parser.parse_args()
    if args.max_checkpoint_bytes < 1:
        parser.error("--max-checkpoint-bytes must be positive")
    signal.signal(signal.SIGTERM, interrupt)
    experiment(args.database, args.existing_edit, args.receipt, args.output, args.temp,
               args.max_checkpoint_bytes, args.backing)
