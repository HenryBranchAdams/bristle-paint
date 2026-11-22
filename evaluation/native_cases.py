"""Native verification workloads and their v1 receipt adapter."""
import hashlib
import json
import math
import os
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
        if not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful():
            sys.exit(1)
    else:
        raise ValueError(name)


def execute(case, folder, result):
    import engine
    name = case["id"]
    inputs = {p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest() for p in case["inputs"]}
    save(folder / "inputs.json", inputs)
    result.update(input="inputs.json", input_sha256=hashlib.sha256((folder / "inputs.json").read_bytes()).hexdigest())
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
    if argv[0] == "worker":
        argv = [sys.executable, str(Path(__file__).resolve()), name, str(folder)]
        if name == "native-material":
            argv.append(str(case["limits"]["mass_residual_mg"]))
    elif argv[0] == "python":
        argv = [sys.executable, *argv[1:]]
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
        result["status"] = "pass"


def comparison(old, current):
    if current["id"] == "native-reference":
        previous = old["metrics"]["reference"]["rms_reflectance"]
        observed = current["metrics"]["reference"]["rms_reflectance"]
        return f"Archived held-out reflectance RMS {previous:.6f} → {observed:.6f} (descriptive)"
    return current["workload"]["comparison"] + ": assertions passed in each run"


def validate(case):
    required = {
        "native-archive": ("archived", "archived.json"),
        "native-material": ("receiver_mg", "receiver_mg.json"),
        "native-journal": ("replay", "replay.json"),
        "native-fields": ("frames", "frames.json"),
        "native-reference": ("reference", "reference.json"),
    }
    if case["id"] in required:
        metric, artifact = required[case["id"]]
        if not case["metrics"].get(metric) or artifact not in case["artifacts"]:
            raise ValueError(f"{case['id']}: missing {metric} evidence")
    if case["metrics"].get("exit_code") != 0 or not {"1.stdout", "1.stderr", "inputs.json"} <= case["artifacts"].keys():
        raise ValueError(f"{case['id']}: missing native execution evidence")


if __name__ == "__main__":
    worker(sys.argv[1], Path(sys.argv[2]))
