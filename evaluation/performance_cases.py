"""Serial native performance samples, using the public journal and benchmark phases."""
import hashlib
import json
import math
import os
import subprocess
from pathlib import Path
import shutil
import statistics
import re
import sys
from tempfile import TemporaryDirectory
import time

ROOT = Path(__file__).resolve().parents[1]
PHASES = ("warm_edit", "crop", "full", "reconstruct_crop", "save", "restore_crop", "render")
CROP = [12, 40, 110, 40]


def summary(values):
    center = statistics.median(values)
    return dict(n=len(values), median=center, mad=statistics.median(abs(x-center) for x in values),
                min=min(values), max=max(values))


def validate(metrics, case):
    repeats = metrics.get("repeats", [])
    if not isinstance(repeats, list) or len(repeats) != case["samples"] or len(repeats) < 2:
        raise ValueError("incomplete performance repeats")
    for row in repeats:
        if not isinstance(row, dict) or not isinstance(row.get("seconds"), dict):
            raise ValueError("invalid performance repeat")
        if not all(re.fullmatch(r"[0-9a-f]{64}", str(row.get(k))) for k in ("revision_id", "image_sha256")):
            raise ValueError("invalid performance output identity")
    for phase in PHASES:
        values = [row.get("seconds", {}).get(phase) for row in repeats]
        if not all(type(v) in (float, int) and math.isfinite(v) and v >= 0 for v in values):
            raise ValueError("invalid phase sample")
        if metrics.get("summary_s", {}).get(phase) != summary(values):
            raise ValueError("inconsistent phase summary")
    if len({(r["revision_id"], r["image_sha256"]) for r in repeats}) != 1:
        raise ValueError("non-repeatable performance output")


def comparison(old, new):
    if old["workload"] != new["workload"]:
        return "incompatible_workload", "different performance profile"
    a, b = old["metrics"], new["metrics"]
    if a["dependencies"] != b["dependencies"]:
        return "incompatible_environment", "native benchmark dependencies changed"
    if a["repeats"][0]["image_sha256"] != b["repeats"][0]["image_sha256"]:
        return "fail", "final native replay images differ"
    return "pass", "Median seconds (MAD): " + ", ".join(
        f"{p} {a['summary_s'][p]['median']:.4f} ({a['summary_s'][p]['mad']:.4f})"
        f" → {b['summary_s'][p]['median']:.4f} ({b['summary_s'][p]['mad']:.4f})" for p in PHASES)


def collect(case, folder, invoke):
    repeats = []
    for _ in range(case["samples"]):
        log = invoke("evaluation/performance_cases.py", json.dumps(case), folder)
        repeats.append(json.loads(log.read_bytes()))
    metrics = dict(repeats=repeats, summary_s={p:summary([r["seconds"][p] for r in repeats]) for p in PHASES},
                   timer="perf_counter, wall seconds", cache="prebuilt native library; OS caches uncontrolled",
                   warmup="fresh journal per repeat, sync before timed edits; no discarded repeats",
                   boundary="JSON-line write through reply; setup, startup, quit and equality checks excluded. "
                            "warm_edit includes all guarded actions; render starts after parsing, includes PNG write.",
                   rss="peak MiB, per named serve child; render covers entire separate sample driver lifetime")
    from importlib.metadata import version
    metrics["dependencies"] = {name:version(name) for name in ("numpy", "Pillow")}
    metrics["build_flags_requested"] = "-std=c++17 -O3 -fno-fast-math -ffp-contract=off -fPIC (engine.compile_native)"
    validate(metrics, case)
    return metrics


def sample(case, dest, folder):
    sys.path[:0] = [str(ROOT / "engine"), str(ROOT / "bench")]
    import paint
    from checkpoint_workflow import live, peak_mib
    from performance import phase
    from persistent_workload import handling, measured

    fixture = ROOT / case["input"]
    if hashlib.sha256(fixture.read_bytes()).hexdigest() != case["sha256"]:
        raise ValueError("performance fixture hash mismatch")
    study = json.loads(fixture.read_bytes())
    journal = folder / "session.sqlite"
    if case["quality"] in ("oil-fast", "settling-flow"):
        option = "--oil-fast" if case["quality"] == "oil-fast" else "--oil"
        measured(["serve", journal, option], [{"op":"quit"}], folder)
        actions = handling(study)
        measured(["export", journal, folder / "blank.json"], [], folder)
        study = json.loads((folder / "blank.json").read_bytes())
    elif case["quality"] in ("compact", "compact-settling"):
        actions = study["actions"]
        if case["quality"] == "compact-settling":
            study["leveling"] = dict(capillary_rate=.003, yield_threshold=0)
        actions = [*actions, dict(op="wait", seconds=.1)]
        paint.new_session(journal, dict(study, actions=[]))
    else:
        raise ValueError("unknown quality profile")
    study["actions"] = actions
    (folder / "study.json").write_text(json.dumps(study))
    seconds = {}
    action_times = []
    delay = float(os.environ.get("BRISTLE_PERF_CONTROL_SLEEP_S", "0"))
    with live(journal, "edit", 256) as (_, send):
        send(dict(op="observe", crop=CROP))
        start = time.perf_counter()
        for rev, action in enumerate(actions):
            request = dict(action, id=f"edit-{rev}", if_revision=rev)
            if action["op"] == "stroke":
                request.update(preview=case["preview"], view_divisor=4)
            reply, elapsed = send(request)
            if reply["revision"] != rev + 1:
                raise ValueError("unexpected edit revision")
            action_times.append(elapsed)
        if delay:
            time.sleep(delay)
        seconds["warm_edit"] = time.perf_counter() - start
        crop, seconds["crop"] = send(dict(op="observe", crop=CROP))
        full, seconds["full"] = send(dict(op="observe"))
        image_hash = hashlib.sha256(Path(full["image"]).read_bytes()).hexdigest()
        crop_hash = hashlib.sha256(Path(crop["image"]).read_bytes()).hexdigest()
    for tag in ("reconstruct_crop", "restore_crop"):
        shutil.rmtree(journal.with_name(journal.name + ".images"))
        with live(journal, tag, 256) as (_, send):
            reply, seconds[tag] = send(dict(op="observe", crop=CROP))
            expected = "missing" if tag == "reconstruct_crop" else "restored"
            if (reply["checkpoint_status"]["status"] != expected or reply["revision_id"] != full["revision_id"]
                    or hashlib.sha256(Path(reply["image"]).read_bytes()).hexdigest() != crop_hash):
                raise ValueError("checkpoint/reconstruction differs from warm revision")
            if tag == "reconstruct_crop":
                saved, seconds["save"] = send(dict(op="checkpoint"))
    replay = phase("render", folder)
    if replay["pixel_file_sha256"] != image_hash:
        raise ValueError("native render differs from journal observation")
    shutil.copyfile(folder / "render.png", dest / "render.png")
    seconds["render"] = replay["seconds"]
    canvas = study["canvas"]
    return dict(control_sleep_s=delay, seconds=seconds, action_s=action_times, actions=len(actions), revision_id=full["revision_id"],
                image_sha256=image_hash, crop_sha256=crop_hash, crop=CROP, preview_divisor=4,
                grid=[canvas["width"], canvas["height"]], pitch_mm=canvas["ground_map"]["mm_per_unit"]/canvas["pixels_per_unit"],
                journal_bytes=journal.stat().st_size, checkpoint_bytes=saved["bytes"],
                replay_study_sha256=hashlib.sha256((folder / "study.json").read_bytes()).hexdigest(),
                peak_rss_mib={**{tag:peak_mib(folder / f"{tag}.time") for tag in ("edit", "reconstruct_crop", "restore_crop")},
                              "render_driver":replay["peak_rss_mib"]})


def live_metrics(folder):
    raw = json.loads((folder / "receipt.json").read_bytes())
    if raw["nativeSurface"] != raw["finalSurface"]:
        raise ValueError("recovered browser surface differs from the native head")
    windows = raw["windows"]
    for w in windows:
        w["admission_ms"] = summary([r["ms"] for r in w["commitToAdmission"]])
    shutil.copyfile(folder / "final-overview.png", folder / "render.png")
    if not any(w["unseenRevisions"] for w in windows):
        raise ValueError("consumer did not skip any display revisions")
    viewer = ROOT / "integrations/web-viewer"
    return dict(windows=windows, final=raw["finalSurface"], browser=raw["browser"], display=raw["display"],
                lock_sha256=hashlib.sha256((viewer / "package-lock.json").read_bytes()).hexdigest(),
                assets={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted((viewer/"dist").rglob("*")) if p.is_file()},
                boundary=raw["boundary"], resources="native process current RSS KiB; Three.js renderer object counts; GPU memory unmeasured")


if __name__ == "__main__":
    if sys.argv[1] == "--live":
        viewer = ROOT / "integrations/web-viewer"
        subprocess.run(["node", viewer / "live/browser-receipt.mjs", viewer / "dist", sys.argv[3], sys.argv[2]],
                       env={**os.environ, "PYTHON":sys.executable}, check=True)
        sys.exit(0)
    with TemporaryDirectory() as scratch:
        print(json.dumps(sample(json.loads(sys.argv[1]), Path(sys.argv[2]), Path(scratch))))
