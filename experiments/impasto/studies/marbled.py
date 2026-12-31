import json, sys, statistics
from pathlib import Path
from random import Random
from math import dist

d = Path("work/impasto/trial")
d.mkdir(parents=True, exist_ok=True)
f = json.loads((d / "m66-journal.json").read_bytes())
r = Random(19951)
actions = f["actions"]
counts = {}
for i, a in enumerate(actions):
    if a["op"] != "stroke":
        continue
    brush = a["brush"]
    w, head = f["setup"]["brushes"][brush]
    k = a["points"]
    length = sum(dist(x, y) for x, y in zip(k, k[1:]))
    cols = a.get("color")
    if not cols or a.get("body", 0) < 103:
        continue
    if i < 900:
        continue
    if brush.startswith("tube") or brush.startswith("level"):
        continue
    load = a["body"]
    if head in ("hog", "filbert", "round", "blade"):
        p = load / 300
        v = max(0.25, min(1.58, r.triangular(0.34, 1.69, 0.82) * (0.73 + 0.31 * p)))
        if w < 9 or p > 0.58:
            a["tack"] = v
    if head in ("hog", "filbert", "round", "blade", "scumble"):
        if len(cols) > 1:
            if head == "blade" and length / w > 12:
                continue
            if r.random() < (0.49 if head != "scumble" else 0.36):
                a["folds"] = r.choice([1, 1, 2, 2, 3])
        elif isinstance(cols[0], dict) and len(cols[0]) > 1:
            if r.random() < (0.67 if w < 11 else 0.47):
                a["folds"] = r.choice([1, 2, 2, 3, 3, 4])
    for label in ("tack", "folds"):
        if a.get(label) is not None:
            counts[label] = counts.get(label, 0) + 1
if __name__ == "__main__":
    out = d / (sys.argv[1] + "-journal.json")
    out.write_text(json.dumps(f, separators=(",", ":")))
    print(counts, flush=True)
