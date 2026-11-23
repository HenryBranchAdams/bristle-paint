"""Prepare and serve a matched authoring trial with a fixed observation light."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from craft_trials import prepare, write_json


ROOT = Path(__file__).resolve().parents[2]
SHEET = ROOT / "reference/swatch-sheet/swatch-sheet.png"
SWATCHES = SHEET.with_name("swatches.json")
MAX_EDITS = 420
BRIEF = (
    "Paint an original small oil of a worn brass key and a short piece of blue thread "
    "on folded unbleached linen at the edge of a dark table. Late side light crosses "
    "the setting. Make it feel quiet and recently used. Choose your viewpoint, "
    "arrangement, palette, and way of handling the paint."
)
ARMS = {"alder": "standard", "willow": "relief"}
EDITS = {"load", "wipe", "stroke", "wait"}
READS = {"observe", "context", "capabilities", "inventory", "weigh"}


def sha(path):
    return sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def make_trial(folder):
    with TemporaryDirectory() as scratch:
        template = Path(scratch) / "fixed-blank"
        prepare("laundromat", template)
        doc = read(template / "blank.json")
    doc["seed"] = 83174
    doc["tools"].update(
        detail_knife=dict(kind="knife", width=12, depth=5, capacity=27),
        detail_pad=dict(kind="pad", width=15, depth=8, capacity=24, pickup_allocation="proportional"),
    )
    folder.mkdir(parents=True)
    blank = folder / "blank.json"
    write_json(blank, doc)
    write_json(folder / "brief.json", dict(
        brief=BRIEF, max_edit_actions=MAX_EDITS, authoring_minutes_target=12,
        blank_sha256=sha(blank), swatch_sheet_sha256=sha(SHEET), swatch_actions_sha256=sha(SWATCHES),
        relief_light=read(SWATCHES)["raking_light"],
    ))
    for label, mode in ARMS.items():
        arm = folder / label
        arm.mkdir()
        write_json(arm / "assigned-view.json", {"view": mode})


def trial_request(message, light, revision):
    if not isinstance(message, dict):
        raise ValueError("send a JSON object")
    op = message.get("op")
    if op == "quit":
        return {"op": "quit"}
    if op in EDITS and revision >= MAX_EDITS:
        raise ValueError("the trial's saved edit budget has been reached")
    if op == "stroke":
        request = dict(message, preview=False)
        request.pop("view_divisor", None)
        return request
    if op == "observe":
        request = dict(message)
        request.pop("light", None)
        if light is not None:
            request["light"] = light
        return request
    if op in READS or op in EDITS:
        return message
    raise ValueError("use observe, context, capabilities, inventory, weigh, load, wipe, stroke, wait or quit")


def serve(arm):
    blank = arm.parent / "blank.json"
    brief = read(arm.parent / "brief.json")
    mode = read(arm / "assigned-view.json")["view"]
    if mode not in ARMS.values():
        raise ValueError("invalid preview assignment")
    actual = (sha(blank), sha(SHEET), sha(SWATCHES))
    expected = (brief["blank_sha256"], brief["swatch_sheet_sha256"], brief["swatch_actions_sha256"])
    if actual != expected:
        raise ValueError("the common blank or swatch sheet changed")
    light = brief["relief_light"] if mode == "relief" else None
    command = [sys.executable, str(ROOT / "paint.py"), "serve", str(arm / "painting.sqlite"),
               "--study", str(blank), "--context"]

    def emit(response):
        print(json.dumps(response, separators=(",", ":")), flush=True)

    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as proc, (
        arm / "requests.jsonl"
    ).open("a", encoding="utf-8") as log:

        def receive():
            line = proc.stdout.readline()
            if not line:
                raise RuntimeError("the native session exited")
            return json.loads(line)

        def record(**entry):
            print(json.dumps(entry, separators=(",", ":")), file=log, flush=True)

        try:
            ready = receive()
            revision = ready["revision"]
            record(event="open", revision=revision, revision_id=ready["revision_id"],
                   engine=ready["history_engine"], kernel=ready["kernel"], view=mode)
            emit(ready)
            for line in sys.stdin:
                try:
                    request = trial_request(json.loads(line), light, revision)
                except (ValueError, TypeError) as error:
                    emit({"ok": False, "error": str(error)})
                    continue
                proc.stdin.write(json.dumps(request) + "\n")
                proc.stdin.flush()
                response = receive()
                if response.get("ok"):
                    revision = response.get("revision", revision)
                    event = dict(event=request["op"], revision=revision, revision_id=response.get("revision_id"))
                    if "image" in response:
                        if request["op"] != "observe":
                            raise RuntimeError("only explicit observations can return trial previews")
                        event.update(crop=request.get("crop"), view_divisor=request.get("view_divisor", 1),
                                     light=request.get("light"), png_sha256=sha(Path(response["image"])))
                    if request["op"] in EDITS and not response.get("repeated"):
                        event["action"] = {key: value for key, value in request.items()
                                           if key not in ("id", "if_revision", "if_revision_id", "preview")}
                    record(**event)
                emit(response)
                if request["op"] == "quit":
                    break
        finally:
            proc.stdin.close()
    if proc.returncode:
        raise RuntimeError(f"native session exited with status {proc.returncode}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="operation", required=True)
    for operation in ("prepare", "serve"):
        sub.add_parser(operation).add_argument("directory", type=Path)
    args = parser.parse_args()
    (make_trial if args.operation == "prepare" else serve)(args.directory.resolve())
