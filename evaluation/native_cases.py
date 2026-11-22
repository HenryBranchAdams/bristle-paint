"""Native verification workloads and their v1 receipt adapter."""
import hashlib
import json
import math
import os
import re
from pathlib import Path
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
VIEWER = ROOT / "integrations/web-viewer"


def save(path, value):
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")


def material(folder, limit_mg):
    sys.path.insert(0, str(ROOT / "bench"))
    from rework_trials import Engine, study

    prints = {}
    for mode in ("deep", "shallow", "set", "wiped", "absent"):
        doc, labels = study(1, mode, True)
        save(folder / f"{mode}.json", doc)
        with Engine(doc) as engine, (folder / f"{mode}.jsonl").open("w") as history:
            for revision, (action, label) in enumerate(zip(doc["actions"], labels, strict=True), 1):
                engine.apply(action)
                ledger = engine.weigh()
                print(json.dumps(dict(revision=revision, stage=label, ledger=ledger)), file=history)
                for field, residual in ledger["balance_error"].items():
                    assert abs(residual) < limit_mg, (
                        f"{mode} rev {revision} {label}: {field} residual {residual} mg, limit {limit_mg} mg")
            factor = engine.volume_unit_mm3 * engine.charge["donor_density_mg_per_mm3"]
            prints[mode] = [sum(engine.surface("tracer", [75*k, 0, 75, 75])) * factor for k in (1, 2)]
        save(folder / "receiver_mg.json", prints)
    for i in range(2):
        observed = {k: v[i] for k, v in prints.items()}
        assert observed["deep"] > observed["shallow"] > 0, f"receiver {i+1} expected deep > shallow > 0 mg: {observed}"
        for control in ("set", "wiped", "absent"):
            assert observed[control] == 0, f"receiver {i+1} {control}: expected 0 mg, observed {observed[control]}"


def score_reference(folder):
    source = ROOT / "outputs/paint-physics/evidence/scumble-reference/comparison.json"
    series = json.loads(source.read_bytes())["lead_white"]
    errors = []
    for band in series["bands"]:
        for depth in series["held_depth_um"]:
            index = series["depth_um"].index(depth)
            measured = band["measured"][index]
            predicted = band["predicted"][index]
            errors.append(dict(wavelength_nm=band["wavelength_nm"], depth_um=depth,
                               predicted=predicted, measured=measured, residual=predicted-measured))
    save(folder / "reference.json", dict(samples=errors, source=series["source"],
         rms_reflectance=math.sqrt(sum(row["residual"]**2 for row in errors)/len(errors)),
         depth_uncertainty_um=series["depth_uncertainty_um"],
         digitization_max_difference=series["digitization_max_difference"]))


def worker(name, folder):
    if name == "native-material":
        material(folder, float(sys.argv[3]))
    elif name == "native-archive":
        sys.path.insert(0, str(ROOT / "bench"))
        from regression import archived_image
        rows = {}
        for mark in ("loaded-pull", "dry-tail", "wet-crossing"):
            rows[mark] = archived_image(folder, ROOT / "outputs/flat-oil-color-texture",
                                        ROOT / "outputs/flat-oil-dip/agent/paint.py", mark)
            save(folder / "archived.json", rows)
            drift = rows[mark]["current_vs_archived_on_this_host"]
            assert drift["different_pixels"] == 0, f"{mark} current vs archived on this host: {drift}"
    elif name == "native-journal":
        sys.path.insert(0, str(ROOT / "bench"))
        from regression import recent_journals
        save(folder / "replay.json", recent_journals(folder, commits=("0f061e6",)))
    elif name == "native-browser":
        assets = folder / "assets"
        build = ["npm", "run", "build", "--", "--mode", "receipt", "--outDir", str(assets)]
        render = ["node", str(VIEWER / "live/browser-receipt.mjs"), str(assets), str(folder / "browser")]
        for cmd in (build, render):
            print(json.dumps(cmd), flush=True)
            subprocess.run(cmd, cwd=VIEWER, check=True, env={**os.environ, "PYTHON": sys.executable})
    elif name == "native-reference":
        score_reference(folder)
    elif name == "native-fields":
        sys.path.insert(0, str(VIEWER / "fixtures"))
        from generate import generate
        save(folder / "frames.json", generate(folder / "frames"))
    elif name == "native-wire":
        import unittest
        sys.path.insert(0, str(ROOT / "tests"))
        import test_native_surface as surface
        surface.FIXTURE = folder / "wire"
        suite = unittest.defaultTestLoader.loadTestsFromTestCase(surface.NativeSurface)
        if not unittest.TextTestRunner(verbosity=2, failfast=True).run(suite).wasSuccessful():
            sys.exit(1)
    else:
        raise ValueError(name)


def execute(case, folder, result):
    import engine
    name = case["id"]
    result["input"] = "inputs.json"
    inputs = {p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest() for p in case["inputs"]}
    save(folder / "inputs.json", inputs)
    result["input_sha256"] = hashlib.sha256((folder / "inputs.json").read_bytes()).hexdigest()
    if name == "native-wire":
        (folder / "wire").mkdir()
        for path in case["inputs"]:
            if path.endswith(".brsl"):
                shutil.copy(ROOT / path, folder / "wire")
    binary = Path(engine.binding()._name)
    result.update(engine=engine.ENGINE_ID, kernel=engine.NATIVE_ID, library=str(binary),
                  library_sha256=hashlib.sha256(binary.read_bytes()).hexdigest())
    cwd = ROOT
    argv = case["command"]
    if name == "native-browser":
        browser = os.environ.get("CHROMIUM", "/usr/bin/chromium")
        if not shutil.which(browser) or not shutil.which("npm") or not (VIEWER / "node_modules/playwright-core").is_dir():
            result.update(status="capability_skip", reason="Browser receipt needs Chromium (set CHROMIUM), npm and viewer npm ci")
            return
    if argv[0] == "worker":
        argv = [sys.executable, str(Path(__file__).resolve()), name, str(folder)]
        if name == "native-material":
            argv.append(str(case["limits"]["mass_residual_mg"]))
    elif argv[0] == "python":
        argv = [sys.executable, *argv[1:]]
        if name == "native-regression":
            argv.extend(["--failure-evidence", str(folder / "regression")])
    elif argv[0] == "npm":
        cwd = VIEWER
        if not (cwd / "node_modules/tsx").is_dir():
            result.update(status="capability_skip", reason="Install the viewer dependencies with npm ci in integrations/web-viewer")
            return
    elif argv[0] == "cargo":
        cwd = ROOT / "integrations/fframes"
        driver = shutil.which("fframes-cargo") or shutil.which("cargo")
        if not driver:
            result.update(status="capability_skip", reason="FFrames adapter tests require cargo or fframes-cargo")
            return
        argv = [driver, *argv[1:]]
    if case.get("optional") and not shutil.which(argv[0]):
        result.update(status="capability_skip", reason=f"{argv[0]} unavailable")
        return
    result["commands"].append(argv)
    result["adapter_sha256"] = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    result["command_cwd"] = str(cwd)
    with (folder / "1.stdout").open("wb") as stdout, (folder / "1.stderr").open("wb") as stderr:
        env = dict(os.environ)
        env.pop("PYTHONOPTIMIZE", None)  # Legacy controls use Python assertions.
        proc = subprocess.run(argv, cwd=cwd, stdout=stdout, stderr=stderr, env=env, timeout=case.get("timeout_s", 180))
    result["metrics"]["exit_code"] = proc.returncode
    if proc.returncode:
        log = (folder / "1.stderr").read_text(errors="replace").splitlines()
        # unittest puts its summary after the actual assertion and subtest name.
        diagnostics = [line for line in log if line.startswith(("FAIL:", "ERROR:", "AssertionError", "FileNotFoundError"))]
        if not any(line.startswith(("FAIL:", "ERROR:")) for line in diagnostics) and "Traceback (most recent call last):" in log:
            diagnostics = log[-5:]
        if not diagnostics:
            out = (folder / "1.stdout").read_text(errors="replace").splitlines()
            diagnostics = [line for line in out if line.startswith(("not ok", "✖", "test result: FAILED"))]
        if name == "native-regression" and (folder / "1.stdout").stat().st_size:
            report = json.loads((folder / "1.stdout").read_bytes())
            for mark, measurement in report["images"].items():
                drift = measurement["current_vs_archived_on_this_host"]
                if drift["different_pixels"]:
                    diagnostics.append(f"{mark} current vs archived on this host: {drift}")
        detail = " | ".join(diagnostics or log[-3:])
        result.update(status="fail", reason=detail[:2000] or f"{name} exited {proc.returncode}. See 1.stdout")
    else:
        for filename in ("receiver_mg.json", "replay.json", "frames.json", "reference.json", "archived.json"):
            path = folder / filename
            if path.is_file():
                result["metrics"][path.stem] = json.loads(path.read_bytes())
        if name == "native-browser":
            receipt = json.loads((folder / "browser/receipt.json").read_bytes())
            result["metrics"]["finalSurface"] = receipt["finalSurface"]
        result["status"] = "pass"


def comparison(old, current, baseline_env, candidate_env):
    if current["id"] == "native-fields":
        same_host = all(baseline_env.get(k) == candidate_env.get(k) for k in ("host", "arch", "platform"))
        differences = []
        for before, after in zip(old["metrics"]["frames"], current["metrics"]["frames"], strict=True):
            for key in ("rgb_sha256", "height_sha256"):
                if before[key] != after[key]:
                    differences.append(f"{after['frame']} rev {after['revision']} {key}: {before[key]} → {after[key]}")
        if differences:
            return ("fail" if same_host else "review"), " | ".join(differences)
        return "pass", "All five generated RGB and height pairs match exactly"
    if current["id"] == "native-reference":
        previous = old["metrics"]["reference"]["rms_reflectance"]
        observed = current["metrics"]["reference"]["rms_reflectance"]
        return "pass", f"Archived held-out reflectance RMS {previous:.6f} → {observed:.6f} (descriptive)"
    return "pass", current["workload"]["comparison"] + ": assertions passed in each run"


def validate(case):
    if not isinstance(case["workload"].get("comparison"), str):
        raise ValueError(f"{case['id']}: missing comparison policy")
    if case["artifacts"].get("inputs.json") != case["input_sha256"]:
        raise ValueError(f"{case['id']}: input manifest digest mismatch")
    required = {
        "native-archive": ("archived", "archived.json"),
        "native-material": ("receiver_mg", "receiver_mg.json"),
        "native-journal": ("replay", "replay.json"),
        "native-fields": ("frames", "frames.json"),
        "native-reference": ("reference", "reference.json"),
        "native-browser": ("finalSurface", "browser/receipt.json"),
    }
    if case["id"] in required:
        metric, artifact = required[case["id"]]
        if not case["metrics"].get(metric) or artifact not in case["artifacts"]:
            raise ValueError(f"{case['id']}: missing {metric} evidence")
    if case["id"] == "native-fields":
        frames = case["metrics"]["frames"]
        names = ("ground", "load", "brush", "knife", "pad")
        if not isinstance(frames, list) or len(frames) != len(names):
            raise ValueError("native-fields: incomplete frame sequence")
        for revision, (name, frame) in enumerate(zip(names, frames)):
            if (not isinstance(frame, dict) or frame.get("frame") != name or frame.get("revision") != revision
                    or f"frames/{name}.brsl" not in case["artifacts"]
                    or not all(isinstance(frame.get(k), str) and re.fullmatch("[0-9a-f]{64}", frame[k])
                               for k in ("rgb_sha256", "height_sha256"))):
                raise ValueError(f"native-fields: invalid {name} frame receipt")
    if case["id"] == "native-reference":
        score = case["metrics"]["reference"]
        if not isinstance(score, dict) or not isinstance(score.get("rms_reflectance"), (int, float)):
            raise ValueError("native-reference: missing reflectance RMS")
    if case["metrics"].get("exit_code") != 0 or not {"1.stdout", "1.stderr", "inputs.json"} <= case["artifacts"].keys():
        raise ValueError(f"{case['id']}: missing native execution evidence")


if __name__ == "__main__":
    worker(sys.argv[1], Path(sys.argv[2]))
