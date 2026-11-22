"""Run the issue 16 positive and incompatibility controls serially in a fresh root."""
import json
import os
from pathlib import Path
import sys
from unittest.mock import patch

import evaluate


def run(root):
    root.mkdir(parents=True)
    case = next(c for c in evaluate.REGISTRY["cases"] if c["id"] == "native-compact")
    outcomes = {}
    for label, delay, profile in (("reference", 0, "compact"), ("slow", 0.5, "compact"),
                                  ("quality", 0, "compact-settling")):
        with patch.dict(os.environ, BRISTLE_PERF_CONTROL_SLEEP_S=str(delay)), patch.dict(case, quality=profile):
            if evaluate.run(root / label, case["id"]):
                raise RuntimeError(f"{label} workload failed")
        if label == "reference":
            continue
        dest = root / f"compare-{label}"
        failed = evaluate.compare(root / "reference", root / label, dest)
        report = json.loads((dest / "comparison.json").read_bytes())
        status = report["cases"][0]["status"]
        if label == "slow":
            a, b = [report[k]["cases"][0]["metrics"] for k in ("baseline", "candidate")]
            delta = b["summary_s"]["warm_edit"]["median"] - a["summary_s"]["warm_edit"]["median"]
            if failed or status != "pass" or delta < delay / 2:
                raise ValueError(f"slowdown control missed: status={status}, median increase={delta}s")
            outcomes["slow"] = dict(injected_s=delay, detected_median_increase_s=delta)
        elif not failed or status != "incompatible_workload":
            raise ValueError("different quality profiles compared as equivalent")
        else:
            outcomes["quality"] = status
    evaluate.save(root / "controls.json", outcomes)


if __name__ == "__main__":
    run(Path(sys.argv[1]).resolve())
