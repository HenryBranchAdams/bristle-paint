"""Run from any directory with Python 3. Supply a fresh folder for each receipt."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import statistics
import subprocess
import sys
import time
from datetime import datetime, timezone

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "engine"))
import engine

REGISTRY = json.loads((HERE / "registry.json").read_bytes())


def sha(data):
    return hashlib.sha256(data).hexdigest()


def save(path, data):
    path.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n")


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def environment():
    compiler = shutil.which(os.environ.get("CXX", "c++"))
    return dict(host=platform.node(), platform=platform.platform(), arch=platform.machine(),
                python=sys.version, executable=sys.executable, cpu=next((line.partition(":")[2].strip() for line in Path("/proc/cpuinfo").read_text().splitlines() if line.startswith("model name")), platform.machine()) if Path("/proc/cpuinfo").exists() else platform.machine(),
                compiler_available=subprocess.check_output([compiler, "--version"], text=True).splitlines()[0]
                if compiler else None, backend="CPU", threads=os.getenv("OMP_NUM_THREADS"))


def execute(case, folder):
    commands = []
    result = dict(id=case["id"], workload=case, input=REGISTRY["input"],
                  manifest=sha(engine.encode({**REGISTRY, "cases":[case]}).encode()),
                  status="error", commands=commands, metrics={})
    start = time.monotonic()

    def invoke(*args):
        argv = [sys.executable, *map(str, args)]
        commands.append(argv)
        log = folder / str(len(commands))
        with log.with_suffix(".stdout").open("wb") as stdout, log.with_suffix(".stderr").open("wb") as stderr:
            subprocess.run(argv, cwd=ROOT, stdout=stdout, stderr=stderr, check=True, timeout=120)
        return log.with_suffix(".stdout")

    try:
        fixture = ROOT / REGISTRY["input"]
        result["input_sha256"] = sha(fixture.read_bytes())
        if result["input_sha256"] != REGISTRY["sha256"]:
            raise ValueError("fixture hash differs from registry")
        if case["id"] == "relief" and not any(shutil.which(k) for k in ("fframes-cargo", "cargo")):
            result.update(status="capability_skip", reason="FFrames requires a Cargo driver")
            return result
        binary = Path(engine.binding()._name)
        result.update(engine=engine.ENGINE_ID, kernel=engine.NATIVE_ID, library=str(binary),
                      library_sha256=sha(binary.read_bytes()))
        image = folder / "render.png"
        if case["id"] == "mass":
            ledger = json.loads(invoke("paint.py", "weigh", fixture).read_bytes())
            residual = max(map(abs, ledger["balance_error"].values()))
            deposited = ledger["on_canvas"]["total_mg"]
            result["metrics"].update(residual_mg=residual, deposited_mg=deposited)
            if residual >= case["limit_mg"] or deposited <= 0:
                result.update(status="fail", reason="material ledger outside declared bounds")
                return result
        elif case["id"] == "appearance":
            invoke("paint.py", "render", fixture, image)
        elif case["id"] == "render-time":
            shutil.copyfile(fixture, folder / "study.json")
            samples = result["metrics"]["seconds"] = []
            for _ in range(case["samples"]):
                sample = json.loads(invoke("bench/performance.py", "--phase", "render", folder).read_bytes())
                samples.append(sample["seconds"])
        else:
            capture = folder / "capture"
            invoke("paint.py", "relief-replay", "capture", fixture, capture)
            invoke("paint.py", "relief-replay", "still", capture, image, "--cpu")
        if case["id"] != "mass":
            if not image.read_bytes().startswith(b"\x89PNG\r\n\x1a\n"):
                raise ValueError("missing PNG evidence")
            result["renderer_source_sha256"] = sha((ROOT / "engine/paint.py").read_bytes())
            result["renderer"] = "FFrames CPU" if case["id"] == "relief" else "native RGB PNG"
        result["status"] = "pass"
    except Exception as exc:
        result["reason"] = str(exc)
    finally:
        result["duration_s"] = time.monotonic() - start
        result["artifacts"] = {str(p.relative_to(folder)):sha(p.read_bytes())
                               for p in sorted(folder.rglob("*")) if p.is_file()}
    return result


def run(folder, selection):
    cases = [c for c in REGISTRY["cases"] if selection in (c["id"], c["tier"], "full")
             or selection == "milestone" and c["tier"] != "extended"
             or selection == "smoke" and c["tier"] in ("core", "visual")]
    if not cases:
        raise SystemExit("unknown case or suite")
    changes = git("diff", "--binary", "HEAD")
    untracked = git("ls-files", "--others", "--exclude-standard", "-z").split(b"\0")
    files = {os.fsdecode(p):sha((ROOT / os.fsdecode(p)).read_bytes()) for p in untracked if p}
    receipt = dict(version=1, started=datetime.now(timezone.utc).isoformat(), commit=git("rev-parse","HEAD").decode().strip(),
                   dirty=bool(changes or files), patch_sha256=sha(changes), untracked=files,
                   selection=selection, harness_sha256=sha(Path(__file__).read_bytes()), environment=environment(), cases=[])
    folder.mkdir(parents=True)
    for case in cases:
        dest = folder / case["id"]
        dest.mkdir()
        receipt["cases"].append(execute(case, dest))
        statuses = [r["status"] for r in receipt["cases"]]
        receipt["coverage"] = dict(requested=len(cases), executed=len(statuses)-statuses.count("capability_skip"),
                                   skipped=statuses.count("capability_skip"), failed=statuses.count("fail"), errors=statuses.count("error"))
        save(folder / "result.json", receipt)
    lines = [f'{r["id"]}: {r["status"]} {r.get("reason","")}' for r in receipt["cases"]]
    (folder / "report.md").write_text("\n".join("- " + line for line in lines) + "\n")
    print("\n".join(lines))
    return any(r["status"] in ("error","fail") for r in receipt["cases"])


def compare(base, candidate, output):
    current = json.loads((candidate / "result.json").read_bytes())
    previous = json.loads((base / "result.json").read_bytes()) if (base / "result.json").exists() else {}
    rows = []
    for r in current["cases"]:
        old = next((b for b in previous.get("cases", []) if b["id"] == r["id"]), None)
        status = r["status"]
        detail = r.get("reason", "")
        if status == "pass":
            if not old:
                status = "missing_baseline"
            elif old["status"] != "pass":
                status, detail = old["status"], "baseline: " + old.get("reason","")
            elif (old["manifest"],old["input_sha256"]) != (r["manifest"],r["input_sha256"]):
                status = "incompatible_workload"
            elif r["id"] == "render-time" and current["environment"] != previous["environment"]:
                status = "incompatible_environment"
            elif r["id"] == "render-time":
                detail = f'Median seconds {statistics.median(old["metrics"]["seconds"]):.6f} → {statistics.median(r["metrics"]["seconds"]):.6f}'
            elif r["id"] == "mass":
                detail = f'Deposited mg {old["metrics"]["deposited_mg"]} → {r["metrics"]["deposited_mg"]}'
            else:
                status = "review"
                detail = "Inspect matched PNGs"
        rows.append(dict(id=r["id"], status=status, detail=detail))
        for directory, record in ((candidate,r),(base,old)):
            if record:
                for name, digest in record["artifacts"].items():
                    path = directory / record["id"] / name
                    if not path.is_file() or sha(path.read_bytes()) != digest:
                        rows[-1].update(status="error", detail=f"missing or changed evidence {path}")
                        break
    output.mkdir(parents=True)
    save(output / "comparison.json", dict(version=1, baseline=previous, candidate=current, cases=rows))
    lines = [f'# {previous.get("commit","Missing baseline")} → {current["commit"]}', ""]
    for row in rows:
        name = row["id"]
        links = []
        for label, folder in (("baseline",base),("candidate",candidate)):
            evidence = folder / name / "render.png"
            if evidence.is_file():
                links.append(f'[{label} PNG](<{os.path.relpath(evidence,output)}>)')
        lines.append(f'- {name}: **{row["status"]}** {row["detail"]} {" · ".join(links)}')
    (output / "report.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))
    return any(r["status"] in ("fail","error","missing_baseline","incompatible_workload","incompatible_environment") for r in rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("list")
    runner = sub.add_parser("run")
    runner.add_argument("output", type=Path)
    runner.add_argument("selection", nargs="?", default="smoke")
    comparer = sub.add_parser("compare")
    for arg in ("baseline","candidate","output"):
        comparer.add_argument(arg,type=Path)
    args = parser.parse_args()
    if args.command == "list":
        for case in REGISTRY["cases"]:
            print(case["id"],case["tier"],case["purpose"],sep="\t")
    elif args.command == "run":
        sys.exit(run(args.output.resolve(),args.selection))
    else:
        sys.exit(compare(args.baseline,args.candidate,args.output))
