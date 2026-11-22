"""Time a local checkpoint and the first guarded edit of the full Counterweight journal."""

import argparse
from contextlib import closing, contextmanager
import json
import os
from pathlib import Path
import platform
import shutil
import signal
import sqlite3
import subprocess
import sys
from time import perf_counter
from zipfile import ZipFile

from regression import decode_engine_png, digest, ENGINE_ID, NATIVE_ID, ROOT


@contextmanager
def live(journal, tag, budget):
    log = journal.parent / f"{tag}.time"
    command = [sys.executable, str(ROOT / "paint.py"), "serve", str(journal),
               "--context", "--checkpoint-mib", str(budget)]
    with log.open("w") as errors, subprocess.Popen(command, text=True, stdin=subprocess.PIPE,
                                                    stdout=subprocess.PIPE, stderr=errors) as child:
        def read():
            line = child.stdout.readline()
            if not line:
                raise RuntimeError(f"{tag} ended early. See {log}")
            reply = json.loads(line)
            if not reply.get("ok"):
                raise RuntimeError(reply)
            return reply

        def send(message):
            start = perf_counter()
            child.stdin.write(json.dumps(message) + "\n")
            child.stdin.flush()
            return read(), perf_counter() - start

        try:
            yield read(), send
            send(dict(op="quit"))
        except BaseException:
            try:
                os.kill(child.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
            raise
        finally:
            child.stdin.close()
            _, status, usage = os.wait4(child.pid, 0)
            child.returncode = os.waitstatus_to_exitcode(status)
            peak = usage.ru_maxrss / (1 << (20 if sys.platform == "darwin" else 10))
            errors.write(f"{peak} peak RSS MiB\n")
        if child.returncode:
            raise RuntimeError(f"{tag} failed. See {log}")


def image_id(reply):
    return digest(decode_engine_png(Path(reply["image"]).read_bytes())[2])


def material_id(reply):
    with ZipFile(reply["measurement"]) as data:
        return {name: digest(data.read(name))
                for name in data.namelist() if name != "metadata.json"}


def peak_mib(log):
    for line in log.read_text().splitlines():
        if line.endswith("peak RSS MiB"):
            return float(line.split()[0])
    raise ValueError(f"peak memory missing from {log}")


def run(source, edited, reference, output, cap, reuse=False):
    output.mkdir(parents=True, exist_ok=reuse)
    original = json.loads(reference.read_text())
    checkout = output / "painting.sqlite"
    if not reuse:
        shutil.copyfile(source, checkout)
    before, crop = original["revision"], original["roi"]
    edit_revision = original["edited_action"]
    assert edit_revision == before + 1
    with closing(sqlite3.connect(edited.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        request, body, stats, chain = db.execute(
            "SELECT request,action,stats,digest FROM events WHERE rev=?", (edit_revision,)).fetchone()
    guard = {"if_revision": before, "if_revision_id": original["final"]["revision_id"]}
    edit = dict(json.loads(body), id=request, preview=False, **guard)
    observation = dict(op="observe", crop=crop, paint_summary=True)
    material_request = dict(op="measure", crop=crop)
    with live(checkout, "save", cap) as (ready, send):
        assert ready["revision"] == before and ready["revision_id"] == guard["if_revision_id"]
        print(f"Loading {before} saved actions at native resolution.", flush=True)
        initial, reconstruct = send(observation)
        print(f"Loaded in {reconstruct:.2f} s. Writing the bounded checkpoint.", flush=True)
        saved, save_time = send(dict(op="checkpoint"))
        assert saved["revision"] == before and saved["bytes"] <= cap * (1 << 20)
        expected_checkpoint = {"status": "restored", "revision": before} if reuse else {"status": "missing"}
        assert initial["checkpoint_status"] == expected_checkpoint
        initial.pop("checkpoint_status")
        whole, full_inspection = send(dict(op="observe"))
        assert image_id(whole) == original["full"]["decoded_rgb_sha256"]
        assert image_id(initial) == original["final"]["rgb_sha256"]
        assert all(initial[key] == value for key, value in original["final"]["all_stats"].items())
        before_material = material_id(send(material_request)[0])

    # Force the restored process to generate new native previews and material.
    views = checkout.with_name(checkout.name + ".images")
    views.rename(output / "live-views")
    with live(checkout, "restore", cap) as (ready, send):
        restored, restore_time = send(observation)
        assert restored.pop("checkpoint_status") == {"status": "restored", "revision": before}
        assert ready["revision_id"] == restored["revision_id"] == saved["revision_id"]
        assert image_id(restored) == image_id(initial)
        assert restored["paint_summary"] == initial["paint_summary"]
        assert material_id(send(material_request)[0]) == before_material
        assert image_id(send(dict(op="observe"))[0]) == image_id(whole)

    with live(checkout, "first-edit", cap) as (ready, send):
        assert ready["revision"] == before
        received, first_edit = send(edit)
        assert received.pop("checkpoint_status") == {"status": "restored", "revision": before}
        assert received["revision_id"] == chain
        assert all(received[key] == value for key, value in json.loads(stats).items())
        view, live_inspection = send(observation)
        assert image_id(view) == original["edited_detail"]["decoded_rgb_sha256"]
        assert view["paint_summary"] == original["edited_detail"]["paint_summary"]

    report = dict(
        engine=ENGINE_ID, kernel=NATIVE_ID, platform=platform.platform(), prefix=before,
        canvas=original["full"]["size"], edited_revision=edit_revision, revision_id=chain,
        cap_mib=cap, disk_bytes=saved["bytes"], initial_material_operation_seconds=reconstruct,
        ran_initial_material_operation_from_checkpoint=reuse,
        save_seconds=save_time, restore_and_native_crop_seconds=restore_time,
        first_edit_seconds=first_edit, live_full_inspection_seconds=full_inspection,
        live_crop_inspection_seconds=live_inspection,
        peak_rss_mib={key: peak_mib(output / f"{key}.time") for key in ("save", "restore", "first-edit")},
        exact_full_rgb=True, exact_native_crop=True, exact_fields=before_material, exact_guarded_edit=True,
    )
    (output / "receipt.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("edited", type=Path)
    parser.add_argument("reference", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--checkpoint-mib", type=int, default=2048)
    parser.add_argument("--reuse-cache", action="store_true", help="use an existing prepared copy and its local checkpoint")
    args = parser.parse_args()
    run(args.source, args.edited, args.reference, args.output, args.checkpoint_mib, args.reuse_cache)
