"""Use the preceding release's independent fixtures with the current public engine."""
import argparse
import json
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "agent"))
import engine
sys.path.insert(0, str(ROOT.parent / "flat-oil-engine/bench"))
import agent_replay
import native_transfer


def save(out, name, data):
    (out / (name + ".json")).write_text(json.dumps(data, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("group", choices=("landings", "lift", "replay"))
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=True)
    assert native_transfer.Engine is engine.Engine
    if args.group == "landings":
        save(out, "two-landings", native_transfer.landings())
    elif args.group == "lift":
        save(out, "filmed-lifts", native_transfer.filmed(out))
    else:
        agent_replay.ROOT = agent_replay.verify.ROOT = ROOT
        with tempfile.TemporaryDirectory() as d:
            tmp = Path(d)
            forks = agent_replay.public_checks(tmp, out)
            agent_replay.crossing_waits(tmp, out)
            legacy = agent_replay.verify.check(tmp, ROOT.parent / "pickup-film/agent")
        save(out, "agent-replay", dict(kernel=engine.NATIVE_ID, fork=forks, legacy=legacy))
