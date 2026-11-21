"""Measure the public fast-mode Counterweight journal, restart and fork."""

import argparse
from contextlib import closing
import hashlib
import json
from pathlib import Path
import platform
from statistics import median
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch

from counterweight import CROP, EVIDENCE, PASSAGE, ROOT, document, peak_mib, write_report
from engine import ENGINE_ID, NATIVE_ID
from paint import Session, fork, new_session


def digest(session, roi):
    names = ("amount", "mobile", "bound", "free_surface_um")
    paint = session.engine
    return dict(revision_id=session.digest,
                rgb_sha256=hashlib.sha256(paint.pixels(roi)[2]).hexdigest(),
                fields={key: hashlib.sha256(paint.surface(key, roi)).hexdigest() for key in names},
                all_stats=paint.stats())


def open_at_tail(path):
    begin = time.perf_counter()
    session = Session(path)
    try:
        session.sync()
    except BaseException:
        session.close()
        raise
    return session, time.perf_counter() - begin


def cached_times(path, home, crop, roi):
    view = dict(op="observe")
    direct = []
    with patch("paint.Engine", side_effect=AssertionError("cached preview reconstructed the native state")):
        for _ in range(7):
            begin = time.perf_counter()
            with closing(Session(path)) as reader:
                assert home == reader.handle(view)
            direct.append(time.perf_counter() - begin)
        with closing(Session(path)) as reader:
            assert crop == reader.handle(dict(view, crop=roi))
    cli = []
    for _ in range(3):
        begin = time.perf_counter()
        serve = subprocess.run([sys.executable, str(ROOT / "paint.py"), "serve", str(path)],
                               text=True, capture_output=True, input='{"op":"quit"}\n', check=True)
        cli.append(time.perf_counter() - begin)
        first_reply = json.loads(serve.stdout.splitlines()[0])
        assert all(first_reply[key] == value for key, value in home.items())
    return dict(revision=home["revision"], revision_id=home["revision_id"],
                image_sha256=hashlib.sha256(Path(home["image"]).read_bytes()).hexdigest(),
                seconds_cached=direct, seconds_cli=cli,
                median_cached_s=median(direct), median_cli_s=median(cli))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, help="Counterweight - Stroke Record.zip")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--cached-preview", action="store_true", help="measure cached opens after authoring")
    args = parser.parse_args()
    output = args.output or EVIDENCE / ("cached-reopen.json" if args.cached_preview else "journal.json")
    spec, actions, _, roi = document(args.archive, CROP)
    spec.pop("actions", None)
    prefix, end = PASSAGE[0] - 1, PASSAGE[1]
    report = dict(engine=ENGINE_ID, native=NATIVE_ID, platform=platform.platform(), crop=CROP, roi=roi)
    with tempfile.TemporaryDirectory(prefix="bristle-counterweight-journal-") as folder:
        stored = Path(folder) / "painting.sqlite"
        new_session(stored, spec)
        live = Session(stored)
        try:
            before, after = ({op: 0. for op in ("load", "stroke", "wait")} for _ in range(2))
            for i, action in enumerate(actions[:end]):
                request = dict(action, id=f"counterweight/{i + 1}", if_revision=i)
                if action["op"] == "stroke":
                    request["preview"] = False
                start = time.perf_counter()
                live.handle(request)
                group = before if i < prefix else after
                group[action["op"]] += time.perf_counter() - start
                if i + 1 == prefix:
                    at_branch = digest(live, roi)
                    print(f"Authored prefix through revision {prefix}", flush=True)
            report.update(authoring_prefix_s=before, authoring_passage_s=after, authoring_peak_mib=peak_mib())
            start = time.perf_counter()
            preview = live.handle(dict(op="observe", crop=roi, paint_summary=True))
            report["live_inspection_s"] = time.perf_counter() - start
            expected = digest(live, roi)
            assert preview["revision_id"] == expected["revision_id"]
            if args.cached_preview:
                full = live.handle(dict(op="observe"))
                crop = dict(preview)
                crop.pop("paint_summary")
            print(f"Authored through revision {end}", flush=True)
        finally:
            live.close()

        if args.cached_preview:
            report.update(cached_times(stored, full, crop, roi))
            write_report(output, report)
            return

        reopened, reopen_seconds = open_at_tail(stored)
        try:
            assert digest(reopened, roi) == expected
        finally:
            reopened.close()
        report.update(reopen_s=reopen_seconds, reopen_cumulative_peak_mib=peak_mib())
        print("Reopened and matched final pixels, fields and ledger", flush=True)

        branch = Path(folder) / "fork.sqlite"
        start = time.perf_counter()
        fork(stored, prefix, branch)
        report["fork_create_s"] = time.perf_counter() - start
        forked, fork_open = open_at_tail(branch)
        try:
            assert digest(forked, roi) == at_branch
            start = time.perf_counter()
            for i, action in enumerate(actions[prefix:end], start=prefix):
                request = dict(action, id=f"fork/{i + 1}", if_revision=i)
                if action["op"] == "stroke":
                    request["preview"] = False
                forked.handle(request)
            report["fork_passage_s"] = time.perf_counter() - start
            assert digest(forked, roi) == expected
        finally:
            forked.close()
        report.update(fork_open_s=fork_open, fork_cumulative_peak_mib=peak_mib(),
                      final=expected, branch=at_branch, identical=True)
    write_report(output, report)


if __name__ == "__main__":
    main()
