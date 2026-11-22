"""Check that the red control reached the material invariant with its ledger intact."""
import json
from pathlib import Path
import sys

from history import ev


def verify(out):
    receipt = ev.read_receipt(out / "candidate")
    case, = receipt["cases"]
    if (case["id"], case["status"], case["workload"]["limit_mg"]) != ("mass", "fail", 0):
        raise ValueError("expected the zero-bound material failure")
    ledger = out / "candidate/mass/1.stdout"
    if ev.sha(ledger.read_bytes()) != case["artifacts"]["1.stdout"]:
        raise ValueError("raw mass ledger mismatch")
    if json.loads(ledger.read_bytes())["on_canvas"]["total_mg"] <= 0:
        raise ValueError("expected deposited paint")
    print("Verified the failed v1 receipt and its raw native mass ledger.")


if __name__ == "__main__":
    verify(Path(sys.argv[1]))
