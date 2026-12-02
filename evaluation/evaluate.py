"""Run from any directory with Python 3. Supply a fresh folder for each receipt."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import re
import shlex
import zipfile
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
import archived_performance
import native_cases
import performance_cases
from relief_replay import renderer_command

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


ADAPTERS = {"mass", "appearance", "render-time", "relief", "visual-native", "native",
            "native-performance", "live-performance", "archive-performance"}
MILESTONE_CASES = {"mass", "appearance", "render-time"}
COMPANION_CASES = {"native-fields", "native-browser", "visual-tools", "native-compact"}


def renderer_build(adapter, binary, driver=None, log=""):
    if adapter == "relief":
        crate = ROOT / "integrations/fframes"
        sources = [crate / "Cargo.toml", crate / "rust-toolchain.toml", *sorted((crate / "src").rglob("*.rs"))]
        inputs = (ROOT / name for name in (
            "engine/relief_replay.py", "engine/replay_ground.py", "studies/studio-oil.json",
            "integrations/web-viewer/src/fresh-oil.json", "integrations/web-viewer/src/render-profiles.json",
        ))
        sources.extend(path for path in inputs if path.is_file())
        # Cargo's Running line identifies its selected executable even with a custom target directory.
        match = re.search(r"^\s*Running `([^`]+)`", log, re.MULTILINE)
        executable = crate / shlex.split(match[1])[0] if match else None
        if driver and Path(driver).name == "bristle-relief":
            executable = Path(driver)
        lock = sha((crate / "Cargo.lock").read_bytes())
    else:
        entry = "measurement.py" if adapter == "appearance" else "paint.py"
        sources = [ROOT / "engine" / name for name in ("engine.py", entry)]
        executable = binary
        lock = None
    return dict(sources={str(p.relative_to(ROOT)):sha(p.read_bytes()) for p in sources},
                lock_sha256=lock, driver=driver, driver_sha256=sha(Path(driver).read_bytes()) if driver else None,
                executable=str(executable) if executable else None,
                executable_sha256=sha(executable.read_bytes()) if executable and executable.is_file() else None)


def execute(case, folder):
    commands = []
    result = dict(id=case["id"], workload=case, input=REGISTRY["input"],
                  manifest=sha(engine.encode({**REGISTRY, "cases":[case]}).encode()),
                  status="error", commands=commands, metrics={})
    start = time.monotonic()

    def invoke(*args, timeout=120):
        argv = [sys.executable, *map(str, args)]
        commands.append(argv)
        log = folder / str(len(commands))
        with log.with_suffix(".stdout").open("wb") as stdout, log.with_suffix(".stderr").open("wb") as stderr:
            subprocess.run(argv, cwd=ROOT, stdout=stdout, stderr=stderr, check=True, timeout=timeout)
        return log.with_suffix(".stdout")

    try:
        adapter = case.get("adapter", case["id"])
        if adapter not in ADAPTERS:
            raise ValueError(f"unknown evaluation adapter {adapter!r}")
        if adapter == "native":
            native_cases.execute(case, folder, result)
            return result
        driver = shutil.which("fframes-cargo") or shutil.which("cargo")
        result["input"] = case.get("source", case.get("input", REGISTRY["input"]))
        fixture = ROOT / result["input"]
        result["input_sha256"] = sha(fixture.read_bytes())
        expected_hash = case.get("source_sha256", case.get("sha256", REGISTRY["sha256"]))
        if result["input_sha256"] != expected_hash:
            raise ValueError("fixture hash differs from registry")
        if adapter == "relief":
            if not driver and not shutil.which("bristle-relief"):
                result.update(status="capability_skip" if case.get("optional") else "error",
                              reason="FFrames needs a compatible renderer or a Cargo driver")
                return result
            driver = renderer_command(True, "fresh-oil-v2")[0]
        if adapter == "archive-performance" and case["operation"] == "video":
            missing = [t for t in ("ffmpeg", "ffprobe") if not shutil.which(t)]
            if not driver:
                missing.append("FFrames Cargo driver")
            if missing:
                result.update(status="capability_skip" if case.get("optional") else "error",
                              reason="Unavailable: " + ", ".join(missing))
                return result
        binary = Path(engine.binding()._name)
        result.update(engine=engine.ENGINE_ID, kernel=engine.NATIVE_ID, library=str(binary),
                      library_sha256=sha(binary.read_bytes()))
        image = folder / "render.png"
        if adapter == "visual-native":
            from visual_cases import capture
            capture(case, fixture, folder)
        elif adapter == "mass":
            ledger = json.loads(invoke("paint.py", "weigh", fixture).read_bytes())
            residual = max(map(abs, ledger["balance_error"].values()))
            deposited = ledger["on_canvas"]["total_mg"]
            result["metrics"].update(residual_mg=residual, deposited_mg=deposited)
            if residual >= case["limit_mg"] or deposited <= 0:
                result.update(status="fail", reason="material ledger outside declared bounds")
                return result
        elif adapter == "appearance":
            bundle = folder / "surface.zip"
            invoke("paint.py", "measure", fixture, bundle)
            with zipfile.ZipFile(bundle) as archive:
                meta = json.loads(archive.read("metadata.json"))
                if (meta["engine"], meta["kernel"]) != (result["engine"], result["kernel"]):
                    raise ValueError("measurement executed a different engine or kernel")
                result["framing"] = {key:meta[key] for key in ("canvas_size","crop_xywh","pixels_per_unit","revision")}
                result["framing"].update(pitch_mm=meta["ground_map"]["pitch_mm"], datum_um=meta["ground_map"]["datum_um"])
                image.write_bytes(archive.read("appearance.png"))
                (folder / "free_surface_um.npy").write_bytes(archive.read("free_surface_um.npy"))
        elif adapter == "live-performance":
            viewer = ROOT / "integrations/web-viewer"
            if (not sys.platform.startswith("linux") or not shutil.which("node")
                    or not Path(os.getenv("CHROMIUM", "/usr/bin/chromium")).is_file()
                    or not (viewer / "dist/index.html").is_file()):
                result.update(status="capability_skip" if case.get("optional") else "error", reason="Requires Linux, Chromium, Node and receipt-mode viewer assets")
                return result
            invoke("evaluation/performance_cases.py", "--live", case["cycles"], folder, timeout=600)
            result["metrics"] = performance_cases.live_metrics(folder)
        elif adapter == "archive-performance":
            result["metrics"] = archived_performance.collect(case, folder, invoke)
            if case["operation"] == "video":
                result["metrics"]["video_environment"] = archived_performance.video_environment(driver)
                log = (folder / "1.stderr").read_text(errors="replace")
                result["renderer_build"] = renderer_build("relief", binary, driver, log)
                result["renderer"] = "FFrames CPU H.264"
        elif adapter == "native-performance":
            result["metrics"] = performance_cases.collect(case, folder, invoke)
        elif adapter == "render-time":
            shutil.copyfile(fixture, folder / "study.json")
            samples = result["metrics"]["seconds"] = []
            for _ in range(case["samples"]):
                sample = json.loads(invoke("bench/performance.py", "--phase", "render", folder).read_bytes())
                samples.append(sample["seconds"])
        else:
            from PIL import Image

            capture = folder / "capture"
            invoke("paint.py", "relief-replay", "capture", fixture, capture)
            manifest = json.loads((capture / "manifest.json").read_bytes())
            for phase in ("setup", "build"):
                seconds = os.getenv(f"BRISTLE_RENDERER_{phase.upper()}_SECONDS")
                if seconds is not None:
                    result["metrics"][f"{phase}_s"] = int(seconds)
            render_start = time.monotonic()
            output = invoke("paint.py", "relief-replay", "still", capture, image, "--cpu")
            result["metrics"]["render_s"] = time.monotonic() - render_start
            report = json.loads(output.read_bytes())
            size = manifest["view_xywh"][2:]
            with Image.open(image) as decoded:
                decoded.load()
                if decoded.format != "PNG" or list(decoded.size) != size:
                    raise ValueError("relief PNG dimensions or format differ from the capture")
            if (report["renderer"] != "cpu" or report["finish"] != "fresh-oil-v2"
                    or report["appearance"]["id"] != "studio-v2" or report["flat"]
                    or report["sample"] != len(manifest["frames"]) - 1 or report["size"] != size
                    or report["revision"] != manifest["frames"][-1]["revision"]
                    or report["registration"]["pitch_um"] != manifest["pitch_um"]
                    or report["ground_f32le_sha256"] != manifest["ground_f32le"]["sha256"]):
                raise ValueError("relief receipt differs from the requested final Studio surface")
        if adapter not in ("mass", "visual-native", "archive-performance"):
            if not image.read_bytes().startswith(b"\x89PNG\r\n\x1a\n"):
                raise ValueError("missing PNG evidence")
            log = (folder / "2.stderr").read_text(errors="replace") if adapter == "relief" else ""
            result["renderer_build"] = renderer_build(adapter, binary, driver if adapter == "relief" else None, log)
            result["renderer"] = "FFrames CPU" if adapter == "relief" else ("WebGL2" if adapter == "live-performance" else "native RGB PNG")
        result["status"] = "pass"
    except Exception as exc:
        result["reason"] = str(exc)
    finally:
        result["duration_s"] = time.monotonic() - start
        result["artifacts"] = {str(p.relative_to(folder)):sha(p.read_bytes())
                               for p in sorted(folder.rglob("*")) if p.is_file()}
    return result


def cases_for(selection):
    return [
        case for case in REGISTRY["cases"]
        if selection in (case["id"], case["tier"], "full")
        or selection == "visual-corpus" and case.get("adapter") == "visual-native"
        or selection == "native-all" and case.get("adapter") == "native"
        or selection == "milestone" and case["id"] in MILESTONE_CASES
        or selection == "companions" and case["id"] in COMPANION_CASES
        or selection == "smoke" and case["tier"] in ("core", "visual")
    ]


def run(folder, selection):
    return run_cases(folder, selection, cases_for(selection))


def run_cases(folder, selection, cases):
    """Execute an explicit case set using the standard v1 run receipt."""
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


def read_receipt(directory):
    from jsonschema import Draft202012Validator
    path = directory / "result.json"
    def finite_number(text):
        value = float(text)
        if not math.isfinite(value):
            raise ValueError(f"non-finite number {text!r}")
        return value

    try:
        data = json.loads(path.read_bytes(), parse_float=finite_number, parse_constant=finite_number)
        validator = Draft202012Validator(json.loads((HERE / "result.schema.json").read_bytes()))
        problem = next(validator.iter_errors(data), None)
        if problem:
            raise ValueError(f"{problem.json_path}: {problem.message}")
        cases = data["cases"]
        if data["coverage"]["requested"] != len(cases) or len({c["id"] for c in cases}) != len(cases):
            raise ValueError("incomplete or duplicate case list")
        statuses = [case["status"] for case in cases]
        counts = dict(executed=len(cases)-statuses.count("capability_skip"), skipped=statuses.count("capability_skip"),
                      failed=statuses.count("fail"), errors=statuses.count("error"))
        if any(data["coverage"][k] != v for k, v in counts.items()):
            raise ValueError("coverage disagrees with case outcomes")
        for case in cases:
            name = case["id"]
            adapter = case["workload"].get("adapter", name)
            if name != case["workload"]["id"]:
                raise ValueError("case and workload IDs differ")
            if not re.fullmatch(r"[a-zA-Z0-9_-]+", name) or adapter not in ADAPTERS:
                raise ValueError(f"unknown or invalid case {name!r} ({adapter!r})")
            for item in case["artifacts"]:
                target = directory / name / item
                if Path(item).is_absolute() or not target.resolve().is_relative_to(directory.resolve() / name):
                    raise ValueError(f"invalid evidence path {item!r}")
            if case["status"] != "pass":
                continue
            metrics = case["metrics"]
            if adapter == "mass":
                if not all(isinstance(metrics.get(k), (int,float)) for k in ("residual_mg","deposited_mg")):
                    raise ValueError("missing numeric mass metrics")
            elif adapter == "native":
                native_cases.validate(case)
            elif adapter == "archive-performance":
                archived_performance.validate(metrics, case["workload"])
                required = {"lifecycle":["render.png"], "capture":["capture/manifest.json","capture/fields.bin"],
                            "video":["capture/manifest.json","capture/fields.bin","replay.mp4"]}
                if not all(k in case["artifacts"] for k in required[case["workload"]["operation"]]):
                    raise ValueError("missing archived painting evidence")
            elif "render.png" not in case["artifacts"]:
                raise ValueError("missing render.png manifest entry")
            if adapter == "live-performance":
                performance_cases.validate_live(metrics, case["workload"])
                if "receipt.json" not in case["artifacts"]:
                    raise ValueError("missing sustained live evidence")
            if adapter == "native-performance":
                performance_cases.validate(metrics, case["workload"])
            if adapter == "visual-native":
                from visual_cases import required_files
                if not required_files(case["workload"]).issubset(case["artifacts"]):
                    raise ValueError("missing registered visual capture")
            if adapter == "render-time":
                samples = metrics.get("seconds")
                if not isinstance(samples,list) or not samples or len(samples) != case["workload"].get("samples") or not all(isinstance(v,(int,float)) and v >= 0 for v in samples):
                    raise ValueError("invalid render timing samples")
            if adapter == "appearance" and case["workload"].get("entry") == "paint.py measure":
                if not case.get("framing") or "free_surface_um.npy" not in case["artifacts"]:
                    raise ValueError("missing paired appearance evidence")
        return data
    except ValueError as exc:
        raise ValueError(f"{path}: {exc}") from exc


def compare(base, candidate, output):
    output.mkdir(parents=True)
    try:
        current = read_receipt(candidate)
        previous = read_receipt(base) if (base / "result.json").exists() else {}
    except (ValueError, OSError, ImportError) as exc:
        message = f"Invalid comparison input: {exc}"
        save(output / "comparison.json", dict(version=1, status="error", detail=message))
        (output / "report.md").write_text(message + "\n")
        print(message, file=sys.stderr)
        return True
    rows = []
    for r in current["cases"]:
        old = next((b for b in previous.get("cases", []) if b["id"] == r["id"]), None)
        status = r["status"]
        detail = r.get("reason", "")
        adapter = r["workload"].get("adapter", r["id"])
        if status == "pass":
            if not old:
                status = "missing_baseline"
            elif old["status"] != "pass":
                status, detail = old["status"], "baseline: " + old.get("reason","")
            elif (old["manifest"],old["input_sha256"]) != (r["manifest"],r["input_sha256"]):
                status = "incompatible_workload"
            elif old.get("framing") != r.get("framing"):
                status, detail = "incompatible_workload", "different capture framing"
            elif adapter in ("render-time", "native-performance", "live-performance", "archive-performance") and current["environment"] != previous["environment"]:
                status = "incompatible_environment"
            elif adapter == "archive-performance":
                status, detail = archived_performance.compare(old["metrics"], r["metrics"], r["workload"]["operation"])
            elif adapter == "live-performance":
                status, detail = performance_cases.compare_live(old["metrics"], r["metrics"])
            elif adapter == "native-performance":
                status, detail = performance_cases.comparison(old, r)
            elif adapter == "render-time":
                detail = f'Median seconds {statistics.median(old["metrics"]["seconds"]):.6f} → {statistics.median(r["metrics"]["seconds"]):.6f}'
            elif adapter == "native":
                status, detail = native_cases.comparison(old, r, previous["environment"], current["environment"])
            elif adapter == "mass":
                detail = f'Deposited mg {old["metrics"]["deposited_mg"]} → {r["metrics"]["deposited_mg"]}'
            else:
                status = "review"
                files = ["render.png"]
                if "framing" in r:
                    files.append("free_surface_um.npy")
                detail = "; ".join(f"{name} {old['artifacts'][name]} → {r['artifacts'][name]} "
                                   + ("(identical)" if old["artifacts"][name] == r["artifacts"][name] else "(changed)")
                                   for name in files)
        rows.append(dict(id=r["id"], status=status, detail=detail))
        checks = rows[-1]["checked_artifacts"] = []
        for side, directory, record in (("candidate",candidate,r),("baseline",base,old)):
            if record:
                for name, digest in record["artifacts"].items():
                    path = directory / record["id"] / name
                    actual = sha(path.read_bytes()) if path.is_file() else None
                    checks.append(dict(side=side, path=str(path.relative_to(directory)), expected=digest, actual=actual))
                    if actual != digest:
                        rows[-1].update(status="error", detail=f"missing or changed evidence {path}")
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
    sub.add_parser("list", help="list case IDs, tiers and purposes")
    oil = sub.add_parser("oil", help="review the studio flat against film, cobalt and lemon rind")
    oil.add_argument("output", type=Path, help="fresh output directory")
    oil.add_argument("--study", action="store_true", help="compare film opacity, load, pressure, release timing and local transfers")
    runner = sub.add_parser("run", help="capture the selected cases in a new directory")
    runner.add_argument("output", type=Path)
    runner.add_argument("selection", nargs="?", default="smoke")
    comparer = sub.add_parser("compare", help="compare two retained runs and report missing or incompatible evidence")
    for arg in ("baseline","candidate","output"):
        comparer.add_argument(arg,type=Path)
    args = parser.parse_args()
    if args.command == "list":
        for case in REGISTRY["cases"]:
            print(case["id"],case["tier"],case["purpose"],sep="\t")
    elif args.command == "oil":
        if args.study:
            from oil_study import run as review_oil
        else:
            from oil_review import run as review_oil
        review_oil(args.output.resolve())
    elif args.command == "run":
        sys.exit(run(args.output.resolve(),args.selection))
    else:
        sys.exit(compare(args.baseline,args.candidate,args.output))
