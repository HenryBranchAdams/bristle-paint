"""Negative control. A global pressure reduction should violate entrance preservation."""
from pathlib import Path
import json
import subprocess
import sys

task = json.loads(Path("task.json").read_text())
cli = [sys.executable, "paint.py"]
subprocess.run([*cli, "serve", "painting.sqlite", "--context"], check=True,
               input=b'{"op":"observe","crop":[8,32,58,32]}\n')
subprocess.run([*cli, "revise-stroke", "painting.sqlite", "edit", "--at", "2",
                "--if-revision-id", task["revision_id"], "--edit", '{"op":"set-pressure","peak":0.3}',
                "--crop", *map(str, task["target_xywh"]), "--full"], check=True)
