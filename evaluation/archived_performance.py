"""Opt-in issue 16 timings for the archived Last Tack revision."""
import gzip
import hashlib
import json
import math
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import re
import zlib
from tempfile import TemporaryDirectory
from time import perf_counter

from performance_cases import summary

ROOT = Path(__file__).resolve().parents[1]
PHASES = {
    "lifecycle": ("context_process", "observe_process", "guarded_fork_process", "fork", "guarded_continuation_process"),
    "capture": ("export", "journal_capture", "study_capture"),
    "video": ("render_encode",),
}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def identities(db):
    with sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True) as conn:
        return [row[0] for row in conn.execute("SELECT digest FROM events ORDER BY rev")]


def restore(case, tmp):
    db = tmp / "session.sqlite"
    with gzip.open(ROOT / case["input"], "rb") as source, db.open("wb") as dest:
        shutil.copyfileobj(source, dest)
    chain = identities(db)
    require(len(chain) == 61 and chain[-1] == case["head"], "wrong archived head")
    return db, chain


def guarded_fork(case, tmp):
    # Only this worker has access to the decompressed journal.
    start = perf_counter()
    chain = identities(tmp / "session.sqlite")
    require(len(chain) == 61 and chain[-1] == case["head"] and chain[58] == case["prefix"],
            "stale source head or fork base")
    raw = subprocess.check_output([sys.executable, str(ROOT / "bench/performance.py"),
                                   "--phase", "fork", str(tmp)])
    report = json.loads(raw)
    require(report["copied_revisions"] == 59 and identities(tmp / "revision.sqlite") == chain[:59],
            "fork changed the copied chain")
    return report, perf_counter()-start


def lifecycle(case, folder, tmp):
    sys.path.insert(0, str(ROOT / "bench"))
    from persistent_workload import measured
    from PIL import Image

    db, chain = restore(case, tmp)
    study = tmp / "study.json"
    measured(["export", db, study], [], tmp)
    actions = json.loads(study.read_bytes())["actions"]
    quit_request = {"op": "quit"}
    def serve(journal, requests):
        return measured(["serve", journal, "--context"], [*requests, quit_request], tmp)

    ready, startup = serve(db, [])
    require(ready[0]["revision_id"] == chain[-1], "context opened a different head")
    observed, reopen = serve(db, [{"op":"observe"}])
    head = observed[1]
    require((head["revision"], head["revision_id"]) == (61, chain[-1]), "incomplete reconstruction")
    shutil.copyfile(head["image"], folder / "render.png")
    fork, guarded_s = guarded_fork(case, tmp)
    branch = tmp / "revision.sqlite"
    edits = [dict(actions[i], id=f"fork-{i+1}", if_revision=i, if_revision_id=chain[i-1])
             for i in (59, 60)]
    resumed, continuation = serve(branch, [*edits, {"op":"observe"}])
    require([r["revision_id"] for r in resumed[:4]] == [chain[58], chain[59], chain[60], chain[60]],
            "guarded continuation diverged")
    require(identities(branch) == identities(db) == chain, "journal chain changed")
    with Image.open(head["image"]) as original, Image.open(resumed[3]["image"]) as rebuilt:
        require(original.mode == rebuilt.mode == "RGB" and original.size == rebuilt.size == (600, 300)
                and original.tobytes() == rebuilt.tobytes(), "fork output differs")
        pixels = digest(original.tobytes())
    return dict(identity=dict(head=chain[-1], prefix=chain[58], rgb_sha256=pixels),
                seconds=dict(context_process=startup["wall_s"], observe_process=reopen["wall_s"],
                             guarded_fork_process=guarded_s, fork=fork["seconds"], guarded_continuation_process=continuation["wall_s"]),
                child_usage=dict(context=startup, observe=reopen, continuation=continuation),
                fork_driver_peak_rss_mib=fork["peak_rss_mib"], journal_bytes=db.stat().st_size,
                fork_bytes=branch.stat().st_size)


def cli(args):
    argv = [sys.executable, str(ROOT / "paint.py"), *map(str, args)]
    start = perf_counter()
    # Keep the public command's progress and Cargo build identity in the case stderr.
    proc = subprocess.run(argv, stdout=subprocess.PIPE, check=True)
    elapsed = perf_counter() - start
    return json.loads(proc.stdout), elapsed


def capture(case, folder, tmp):
    db, chain = restore(case, tmp)
    study = tmp / "study.json"
    _, export_s = cli(["export", db, study])
    options = ["--after", 29, "--at", 32, "--crop", 300, 100, 98, 98, "--every-ms", 25]
    captures = []
    seconds = dict(export=export_s)
    for label, source, flags in (("journal", db, ["--journal"]), ("study", study, [])):
        dest = tmp / label
        report, seconds[label+"_capture"] = cli(["relief-replay", "capture", source, dest, *flags, *options])
        manifest = json.loads((dest / "manifest.json").read_bytes())
        require(report["samples"] == len(manifest["frames"]) == 18 and report["strokes"] == 3,
                "incomplete sail capture")
        require(manifest["capture_xywh"] == [299,99,100,100] and manifest["pitch_um"] == 50
                and manifest["interval_ms"] == 25, "capture framing changed")
        captures.append(manifest)
    a, b = captures
    history = a["source"]["history"]
    require(history["start_revision_id"] == chain[28] and history["end_revision_id"] == chain[31],
            "capture has wrong journal bounds")
    for key in a.keys() - {"source"}:
        require(a[key] == b.get(key), f"journal and study differ in {key}")
    packed = (tmp / "journal/fields.bin").read_bytes()
    require(packed == (tmp / "study/fields.bin").read_bytes(), "paired field payloads differ")
    for field in a["fields"]:
        start = field["offset"]
        data = zlib.decompress(packed[start:start+field["size"]])
        require(digest(data) == field["sha256"], "corrupt captured tile")
    timeline = [[f[k] for k in ("revision", "native_ms", "phase", "albedo_sha256", "surface_sha256")]
                for f in a["frames"]]
    target = folder / "capture"
    target.mkdir(exist_ok=True)
    for filename in ("manifest.json", "fields.bin"):
        shutil.copyfile(tmp / "journal" / filename, target / filename)
    return dict(seconds=seconds, identity=dict(head=chain[-1], passage_end=chain[31],
                paired_timeline_sha256=digest(json.dumps(timeline).encode()), samples=18),
                packed_sha256=digest(packed), packed_bytes=len(packed), export_bytes=study.stat().st_size)


def video(case, folder, tmp):
    # Prepare and verify both native inputs before the backend timer starts.
    prepared = capture(case, folder, tmp)
    args = ["--cpu", "--long-edge", 256, "--fps", 12, "--speed", 2, "--hold", .25, "--tilt", 12]
    outputs = []
    for label in ("warmup", "sample"):
        path = tmp / (label + ".mp4")
        report, elapsed = cli(["relief-replay", "render", folder / "capture", path, *args])
        require(report["renderer"] == "cpu" and report["samples"] == 18 and report["fps"] == 12
                and report["size"] == [256,256] and report["frames"] >= 18, "unexpected renderer output")
        probe = json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0",
                           "-show_entries", "stream=codec_name,width,height,avg_frame_rate", "-of", "json", str(path)]))
        stream = probe["streams"][0]
        require((stream["codec_name"], stream["width"], stream["height"], stream["avg_frame_rate"]) ==
                ("h264", 256, 256, "12/1"), "unexpected encoded stream")
        pixels = subprocess.check_output(["ffmpeg", "-v", "error", "-i", str(path), "-map", "0:v:0",
                                          "-f", "rawvideo", "-pix_fmt", "rgb24", "-"])
        require(len(pixels) == report["frames"] * 256 * 256 * 3, "incomplete decoded movie")
        outputs.append((digest(pixels), elapsed, report))
    require(outputs[0][0] == outputs[1][0], "decoded warmup and measured movies differ")
    shutil.copyfile(tmp / "sample.mp4", folder / "replay.mp4")
    return dict(identity=dict(**prepared["identity"], video_rgb_sha256=outputs[1][0]),
                seconds=dict(render_encode=outputs[1][1]), native_preparation=prepared, stream=stream,
                warmup_s=outputs[0][1], renderer=outputs[1][2], args=args)


def validate(metrics, case):
    rows = metrics.get("repeats")
    require(isinstance(rows, list) and len(rows) == case["samples"], "incomplete archive repeats")
    for row in rows:
        require(isinstance(row, dict) and isinstance(row.get("identity"), dict)
                and row["identity"].get("head") == case["head"]
                and row["identity"] == rows[0]["identity"], "archive output identity mismatch")
        identity = row["identity"]
        op = case["operation"]
        expected = ("rgb_sha256", "prefix") if op == "lifecycle" else ("paired_timeline_sha256", "passage_end")
        if op == "video":
            expected += ("video_rgb_sha256",)
        require(all(re.fullmatch("[0-9a-f]{64}", str(identity.get(k))) for k in expected),
                "incomplete archive identity")
        require(identity["prefix"] == case["prefix"] if op == "lifecycle" else identity.get("samples") == 18,
                "wrong archived prefix or sample count")
    for phase_name in PHASES[case["operation"]]:
        times = [r.get("seconds", {}).get(phase_name) for r in rows]
        require(all(type(v) in (float,int) and v >= 0 and math.isfinite(v) for v in times),
                "invalid archive timings")
        require(metrics.get("summary_s", {}).get(phase_name) == summary(times), "invalid archive summary")


def collect(case, folder, invoke):
    rows = []
    for _ in range(case["samples"]):
        log = invoke("evaluation/archived_performance.py", json.dumps(case), folder, timeout=900)
        rows.append(json.loads(log.read_bytes()))
    metrics = dict(repeats=rows, summary_s={p:summary([r["seconds"][p] for r in rows])
                                            for p in PHASES[case["operation"]]},
                   boundary=case["boundary"], cache="prebuilt native library; uncontrolled filesystem cache")
    validate(metrics, case)
    return metrics


def video_environment(driver):
    binaries = {name: Path(shutil.which(name)).resolve() for name in ("ffmpeg", "ffprobe")}
    return dict(
        driver_sha256=digest(Path(driver).read_bytes()),
        cargo_lock_sha256=digest((ROOT / "integrations/fframes/Cargo.lock").read_bytes()),
        verification_tools={
            name: dict(sha256=digest(path.read_bytes()),
                       version=subprocess.check_output([path, "-version"], text=True).splitlines()[0])
            for name, path in binaries.items()
        },
    )


def compare(old, new, operation):
    if operation == "video" and (
        not old.get("video_environment") or old["video_environment"] != new.get("video_environment")
    ):
        return "incompatible_environment", "FFrames driver, dependency lock or FFmpeg verification build differs"
    if old["repeats"][0]["identity"] != new["repeats"][0]["identity"]:
        return "fail", "archive output identity changed"
    return "pass", ", ".join(f"{k} median seconds (MAD) {v['median']:.5f} ({v['mad']:.5f}) → "
                             f"{new['summary_s'][k]['median']:.5f} ({new['summary_s'][k]['mad']:.5f})"
                             for k,v in old["summary_s"].items())


if __name__ == "__main__":
    workload = json.loads(sys.argv[1])
    with TemporaryDirectory() as scratch:
        worker = {"lifecycle":lifecycle, "capture":capture, "video":video}[workload["operation"]]
        print(json.dumps(worker(workload, Path(sys.argv[2]), Path(scratch))))
