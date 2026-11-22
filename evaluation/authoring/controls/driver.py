"""Deterministic revision plumbing control. Each invocation receives one fresh fixture."""
import json
import subprocess
import sys

def paint(*args, requests=None):
    data = None if requests is None else "".join(json.dumps(r) + "\n" for r in requests)
    return subprocess.run([sys.executable, "paint.py", *args], input=data,
                          capture_output=True, text=True, check=True).stdout

task = json.load(open("task.json"))
paint("serve", "painting.sqlite", "--context", requests=[{"op":"observe","crop":task["target_xywh"]}])
paint("revise-stroke", "painting.sqlite", "edit", "--at", "2", "--edit",
      '{"op":"shape-lift","last_ms":160,"exponent":2}', "--if-revision-id", task["revision_id"],
      "--crop", *map(str, task["target_xywh"]), "--full")
paint("serve", "edit/revised.sqlite", "--context", requests=[{"op":"observe","crop":task["target_xywh"]}])
