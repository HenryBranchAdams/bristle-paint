"""Revise the final part of Cutbank's pad lift, then inspect the same crop."""
import json
import subprocess
import sys
from pathlib import Path


def paint(*args, requests=()):
    data = "".join(json.dumps(request) + "\n" for request in requests)
    result = subprocess.run([sys.executable, "paint.py", *args], input=data,
                            capture_output=True, text=True, check=True)
    return [json.loads(line) for line in result.stdout.splitlines()]


task = json.loads(Path("task.json").read_text())
crop = task["target_xywh"]


def inspect(journal):
    _, neutral, rake = paint(
        "serve", journal, "--context", requests=[
            {"op": "observe", "crop": crop, "paint_summary": True},
            {"op": "observe", "crop": crop,
             "light": {"azimuth_deg": 318, "elevation_deg": 26, "ambient": .55}},
        ])
    assert neutral["ok"] and rake["ok"]
    print(json.dumps({"neutral": neutral, "rake": rake}), flush=True)


inspect("painting.sqlite")
# Preserve the entrance and extend the lower-pressure drag along the veil.
edit = {"op": "stroke", "points": [
    [0, 98, 175, 0, 20, .1], [65, 117, 175, .65, 15, .08],
    [153, 154, 174, .81, 10, .05], [247, 190, 173, .69, 12, .18],
    [321, 225, 173, .49, 12, .18], [378, 248, 173, 0, 25, .32],
]}
result, = paint("revise-stroke", "painting.sqlite", "edit", "--at", str(task["revision"]),
                "--edit", json.dumps(edit), "--if-revision-id", task["revision_id"],
                "--crop", *map(str, crop), "--full")
print(json.dumps(result), flush=True)
inspect("edit/revised.sqlite")
