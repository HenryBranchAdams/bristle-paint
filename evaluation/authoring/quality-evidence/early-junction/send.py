"""Submit one ordered JSON request batch to the attempt's recorder."""
import json
from pathlib import Path
import sys
import time
import uuid

root = Path(__file__).resolve().parent
batch = None if sys.argv[1:] == ["--done"] else json.loads(Path(sys.argv[1]).read_text())
stem = uuid.uuid4().hex
incoming = root / "inbox" / f"{stem}.json"
reply = root / "outbox" / f"{stem}.json"
temporary = incoming.with_suffix(".tmp")
temporary.write_text(json.dumps(batch))
temporary.rename(incoming)
while not reply.exists():
    if (root / "closed").exists():
        sys.exit("Author window closed.")
    time.sleep(0.15)
answers = json.loads(reply.read_text())
for item in answers:
    if item.get("ok") and "image" not in item and item.get("operation") in {"load", "wipe", "wait", "stroke"}:
        continue
    print(json.dumps(item))
print(f"{sum(bool(x.get('ok')) for x in answers)}/{len(answers)} accepted")
