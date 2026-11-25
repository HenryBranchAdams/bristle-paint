"""Run one bounded original-painting attempt with the existing CLI recorder and capture."""
import argparse
import base64
from collections import Counter
import json
import os
from pathlib import Path
import select
import shutil
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
AUTHORING = HERE.parents[1]
sys.path.insert(0, str(AUTHORING))
import pilot

EDIT = {"load", "wipe", "stroke", "wait"}
READ = {"observe", "context", "inventory", "weigh", "preview-stroke"}
ACTION_LIMIT = 270
READ_LIMIT = 22
WINDOW = 720

def initial_study():
    study = pilot.read(AUTHORING / "fixtures/blank.json")
    canvas = study["canvas"]
    canvas.update(width=420, height=320)
    canvas["ground_map"].update(
        width=420, height=320,
        height_um_f32le=base64.b64encode(bytes(420 * 320 * 4)).decode("ascii"),
    )
    study["brushes"] = {"broad": 96, "flat": 52, "mid": 28, "small": 14, "point": 8}
    return study

def stage(folder, brief, condition):
    artist = folder / "artist"
    artist.mkdir(parents=True)
    for name in ("inbox", "outbox"):
        (artist / name).mkdir()
    for source in (HERE / "send.py", HERE / "tools.txt"):
        shutil.copyfile(source, artist / source.name)
    shutil.copyfile(pilot.ROOT / "engine/brush_path.py", artist / "path_poses.py")
    (artist / "brief.txt").write_text(pilot.read(HERE / "briefs.json")[brief] + "\n")
    prompt = (HERE / "baseline.txt").read_text()
    if condition == "candidate":
        prompt += "\n" + (HERE / "treatment.txt").read_text()
    (artist / "prompt.txt").write_text(prompt)
    pilot.save(folder / "start.json", initial_study())
    return artist

def run(folder, brief, condition):
    artist = stage(folder, brief, condition)
    logs = folder / "calls"
    logs.mkdir()
    recorder = AUTHORING / "record.py"
    journal = artist / "painting.sqlite"
    started_at = time.monotonic()
    deadline = started_at + WINDOW
    counts = Counter()
    head = 0
    finished = False
    failure = None
    env = {**os.environ, "BRISTLE_LOG": str(logs), "BRISTLE_CLI": str(pilot.ROOT / "paint.py")}
    argv = [sys.executable, str(recorder), "serve", str(journal), "--study", str(folder / "start.json"), "--context"]
    try:
        with (folder / "recorder.err").open("wb") as err, subprocess.Popen(
            argv, cwd=artist, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=err,
        ) as proc:
            def response():
                remaining = max(0, deadline - time.monotonic())
                if not select.select([proc.stdout], [], [], remaining)[0]:
                    raise TimeoutError("author time limit")
                line = proc.stdout.readline()
                if not line:
                    raise RuntimeError("native recorder stopped")
                return json.loads(line)
            try:
                response()
                (artist / "ready").touch()
                while time.monotonic() < deadline and not finished:
                    for incoming in sorted((artist / "inbox").glob("*.json"), key=lambda p: p.stat().st_mtime_ns):
                        batch = pilot.read(incoming)
                        answers = []
                        if batch is None:
                            finished = True
                        elif not isinstance(batch, list):
                            answers.append({"ok": False, "error": "expected a JSON array"})
                        else:
                            for action in batch:
                                if time.monotonic() >= deadline:
                                    raise TimeoutError("author time limit")
                                if not isinstance(action, dict):
                                    answers.append({"ok": False, "error": "expected a request object"})
                                    continue
                                op = action.get("op")
                                if op not in EDIT | READ:
                                    answers.append({"ok": False, "error": "operation unavailable"})
                                    continue
                                category, limit = ("edits", ACTION_LIMIT) if op in EDIT else ("reads", READ_LIMIT)
                                if counts[category] >= limit:
                                    answers.append({"ok": False, "error": f"{category} budget exhausted"})
                                    counts["budget_rejections"] += 1
                                    continue
                                counts[category] += 1
                                if op in EDIT:
                                    action["id"] = f"edit-{counts[category]}"
                                    action["if_revision"] = head
                                    if op == "stroke":
                                        action["preview"] = False
                                proc.stdin.write((json.dumps(action) + "\n").encode())
                                proc.stdin.flush()
                                answer = response()
                                answer["operation"] = op
                                answers.append(answer)
                                if answer.get("ok") and op in EDIT:
                                    head = answer["revision"]
                                    counts[op] += 1
                                if not answer.get("ok"):
                                    counts["protocol_errors"] += 1
                        pilot.save(artist / "outbox" / incoming.name, answers)
                        incoming.unlink()
                        if finished:
                            break
                    time.sleep(0.1)
            finally:
                proc.stdin.close()
                try:
                    proc.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
    except (OSError, ValueError, RuntimeError) as exc:
        failure = str(exc)
    (artist / "closed").touch()
    row = {
        "attempt": folder.name, "brief": brief, "condition": condition,
        "author_closed": finished, "author_seconds": round(min(time.monotonic() - started_at, WINDOW), 2),
        "effort": dict(counts), "author_error": failure, "last_accepted_revision": head,
    }
    pilot.save(folder / "receipt.json", row)
    try:
        captured = pilot.capture(artist, folder, journal, "after")
        row["final_revision"] = captured["revision"]
        row["revision_id"] = captured["revision_id"]
        row["native_reopen_matches_export"] = True
        row["recorded_requests"] = pilot.requests(logs)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        row["capture_error"] = str(exc)
    pilot.save(folder / "receipt.json", row)

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("brief", choices=("rail", "breakwater"))
    p.add_argument("condition", choices=("baseline", "candidate"))
    args = p.parse_args()
    run(args.folder.resolve(), args.brief, args.condition)
