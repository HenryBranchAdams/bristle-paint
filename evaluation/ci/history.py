"""Prepare append-only Git baseline proposals. The PR review authorizes selection."""
import argparse
import json
import re
import shutil
import statistics
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import evaluate as ev

HISTORY = Path(__file__).with_name("history")
INDEX = "index.json"


def load(root):
    return json.loads((root / INDEX).read_bytes())


def selected(root, name=None):
    index = load(root)
    name = name or index["selected"]
    record = next(r for r in index["records"] if r["id"] == name)
    directory = root / name
    if ev.sha((directory / "result.json").read_bytes()) != record["receipt_sha256"]:
        raise ValueError(f"baseline receipt changed: {name}")
    return directory


def propose(run, name, rationale, profile, changes, root=HISTORY):
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", name) or not all(
        text.strip() for text in (rationale, profile, changes)
    ):
        raise ValueError("supply a baseline ID, quality profile, change description and rationale")
    index = load(root)
    dest = root / name
    if dest.exists() or any(r["id"] == name for r in index["records"]):
        raise ValueError("baseline ID already used")
    receipt = ev.read_receipt(run)
    if receipt["dirty"] or any(c["status"] != "pass" for c in receipt["cases"]):
        raise ValueError("promotion requires a clean complete passing run")
    if receipt["selection"] != "milestone" or {c["id"] for c in receipt["cases"]} != {
        c["id"] for c in ev.REGISTRY["cases"] if c["tier"] != "extended"
    }:
        raise ValueError("baseline must cover the complete milestone")
    # Build a fresh record from the verified manifest, excluding unrelated files.
    with tempfile.TemporaryDirectory(dir=root) as temp:
        staged = Path(temp) / name
        staged.mkdir()
        shutil.copyfile(run / "result.json", staged / "result.json")
        size = (staged / "result.json").stat().st_size
        for case in receipt["cases"]:
            for item, digest in case["artifacts"].items():
                source = run / case["id"] / item
                size += source.stat().st_size
                if size > 4 * 1024**2 or ev.sha(source.read_bytes()) != digest:
                    raise ValueError(f"oversize or invalid evidence: {source}")
                target = staged / case["id"] / item
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, target)
        index["records"].append(dict(id=name, supersedes=index["selected"], profile=profile,
                                     changes=changes, rationale=rationale, commit=receipt["commit"],
                                     schema=receipt["version"], receipt_sha256=ev.sha((staged / "result.json").read_bytes())))
        index["selected"] = name
        updated = Path(temp) / INDEX
        ev.save(updated, index)
        staged.rename(dest)
        updated.replace(root / INDEX)


def report(root):
    groups = {}
    for record in load(root)["records"]:
        receipt = ev.read_receipt(selected(root, record["id"]))
        for case in receipt["cases"]:
            samples = case["metrics"].get("seconds")
            if samples:
                key = (record["profile"], case["manifest"], json.dumps(receipt["environment"], sort_keys=True))
                groups.setdefault(key, []).append((record["id"], samples))
    for (profile, manifest, env), rows in groups.items():
        print(f"\n{profile} / {manifest} / {env}")
        for name, samples in rows:
            print(f"  {name}: median {statistics.median(samples):.6f} s, n={len(samples)}, "
                  f"range {min(samples):.6f}–{max(samples):.6f} s")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("report")
    promote = sub.add_parser("propose")
    promote.add_argument("run", type=Path)
    for arg in ("name", "rationale", "profile", "changes"):
        promote.add_argument("--" + arg, required=True)
    args = parser.parse_args()
    if args.command == "report":
        report(HISTORY)
    else:
        propose(args.run, args.name, args.rationale, args.profile, args.changes)
