"""Collect a v1 run and a portable baseline comparison in a fresh directory."""
import argparse
import json
import shutil
import statistics
from collections import Counter
from importlib import metadata
from pathlib import Path

from history import HISTORY, ev, selected

SELECTIONS = {"smoke": "smoke", "advisory": "milestone", "companions": "companions", "full": "full",
              "failure-drill": "mass"}
INCOMPARABLE = {"missing_baseline", "incompatible_workload", "incompatible_environment"}


def package_versions():
    lines = ["", "Installed Python distribution metadata (not an import check):"]
    for name in ("numpy", "Pillow", "jsonschema"):
        try:
            value = f"`{metadata.version(name)}`"
        except metadata.PackageNotFoundError:
            value = "not installed"
        except Exception as exc:
            # Informational evidence must not introduce a dependency gate.
            value = f"unavailable ({type(exc).__name__}: {exc})"
        lines.append(f"- {name}: {value}")
    lines += ["", "The candidate receipt records this process's interpreter in "
              "`candidate/result.json`: `environment.python` and `environment.executable` "
              "(available after receipt creation)."]
    return lines


def collect(tier, out, baseline=None):
    out = out.resolve()
    out.mkdir(parents=True)
    summary = out / "summary.md"
    lines = [f"# Evaluation · {tier}", "", f"Reproduce: `python3 evaluation/ci/lane.py {tier} NEW_DIR`"]
    lines += package_versions()
    summary.write_text("\n".join(lines + ["", "Started; awaiting completed receipts.\n"]))
    candidate = out / "candidate"
    try:
        if tier == "failure-drill":
            # Isolated manual control. Give the changed invariant its own manifest.
            mass = next(c for c in ev.REGISTRY["cases"] if c["id"] == "mass")
            original = mass["limit_mg"]
            mass["limit_mg"] = 0
        ref = selected(HISTORY, baseline)
        shutil.copytree(ref, out / "baseline")
        failed = ev.run(candidate, SELECTIONS[tier])
        receipt = ev.read_receipt(candidate)
        comparison = out / "comparison"
        ev.compare(out / "baseline", candidate, comparison)
        data = json.loads((comparison / "comparison.json").read_bytes())
        if "cases" not in data:
            raise ValueError(data["detail"])
        rows = data["cases"]
        statuses = Counter(c["status"] for c in receipt["cases"])
        ids = {c["id"] for c in receipt["cases"]}
        omitted = [c["id"] for c in ev.REGISTRY["cases"] if c["id"] not in ids]
        lines += ["", f"Candidate `{receipt['commit']}` vs saved {ref.name} "
                  f"(`{data['baseline']['commit']}`).",
                  f"Pass {statuses['pass']} · fail {statuses['fail']} · error {statuses['error']} · "
                  f"optional unavailable {statuses['capability_skip']} · incomparable "
                  f"{sum(row['status'] in INCOMPARABLE for row in rows)}.",
                  "Unselected registry cases: " + (", ".join(omitted) or "none"), "",
                  "Open the downloaded evidence at [comparison/report.md](comparison/report.md) "
                  "for paired renders. Full raw inputs are in baseline/ and candidate/.", ""]
        for row, case in zip(rows, receipt["cases"], strict=True):
            name = row["id"]
            lines.append(f"- [{name}](candidate/{name}/): **{row['status']}** {row['detail']}")
            samples = case["metrics"].get("seconds")
            if samples:
                lines.append(f"  Candidate n={len(samples)}, median {statistics.median(samples):.6f} s, "
                             f"range {min(samples):.6f}–{max(samples):.6f} s; shared-host diagnostic.")
            for phase, measured in case["metrics"].get("summary_s", {}).items():
                lines.append(f"  - {phase} · n={measured['n']}, median {measured['median']:.6f} s, "
                             f"MAD {measured['mad']:.6f} s; shared-host diagnostic.")
            for window in case["metrics"].get("windows", []):
                admitted = window["admission_ms"]
                lines.append(f"  - Live window {window['cycle']} · revision {window['revision']}, "
                             f"n={admitted['n']}, median {admitted['median']:.2f} ms, "
                             f"MAD {admitted['mad']:.2f} ms{' (warm-up)' if window['warmup'] else ''}.")
            if row["status"] in {"fail", "error"}:
                failed = True
            if case["status"] == "capability_skip" and not case["workload"].get("optional"):
                failed = True
        return failed
    except Exception as exc:
        lines.append(f"\n**Incomplete/error** {exc}")
        raise
    finally:
        if tier == "failure-drill":
            mass["limit_mg"] = original
        summary.write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tier", choices=SELECTIONS)
    parser.add_argument("out", type=Path)
    parser.add_argument("--baseline", help="Select a retained record by ID")
    args = parser.parse_args()
    raise SystemExit(collect(args.tier, args.out, args.baseline))
