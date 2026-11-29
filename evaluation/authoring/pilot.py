"""Opt-in local trials. Run with --help for the two entry points."""
import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import io
import json
import math
import os
from pathlib import Path
import secrets
import sqlite3
from contextlib import closing
import shutil
import hashlib
import signal
import subprocess
import sys
import time
import zipfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import evaluate as shared
from paint import replay_input

ROOT = shared.ROOT
DIMS = ["material credibility", "mark and edge control", "form", "composition", "intended style"]


def read(p):
    return json.loads(p.read_bytes())


def digest(p):
    with p.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def files(root):
    return {str(p.relative_to(root)): digest(p) for p in sorted(root.rglob("*")) if p.is_file()}


def save(path, data):
    temp = path.with_suffix(".tmp")
    shared.save(temp, data)
    temp.replace(path)


def requests(logs, observed=None):
    count = errors = inspections = 0
    for call in logs.iterdir():
        argv = read(call / "argv.json")
        if argv[:1] == ["serve"]:
            lines = (call / "stdin").read_bytes().splitlines()
            count += len(lines)
            for line, answer in zip(lines, (call / "stdout").read_bytes().splitlines()[1:]):
                result = json.loads(answer)
                errors += not result.get("ok")
                if result.get("ok") and json.loads(line).get("op") == "observe":
                    inspections += 1
                    if observed is not None:
                        observed.add(result["revision_id"])
        else:
            count += 1
        errors += not (call / "exit.json").exists() or read(call / "exit.json") != 0
    return dict(author_requests=count, protocol_or_command_errors=errors, inspections=inspections)


def capture(work, folder, journal, name):
    """Compare an independent exported replay to the reopened native session."""
    def invoke(label, *args, data=None):
        argv = [sys.executable, str(ROOT / "paint.py"), *map(str, args)]
        prefix = folder / f"{name}-{label}"
        save(prefix.with_suffix(".argv.json"), argv)
        with prefix.with_suffix(".out").open("wb") as out, prefix.with_suffix(".err").open("wb") as err:
            subprocess.run(argv, cwd=work, input=data, stdout=out, stderr=err, timeout=180, check=True)
        return prefix.with_suffix(".out")

    session = invoke("reopen", "serve", journal, "--context", data=b'{"op":"measure"}\n')
    head, measured = map(json.loads, session.read_bytes().splitlines())
    if not measured["ok"] or measured["revision_id"] != head["revision_id"]:
        raise ValueError("native reopen measurement failed")
    export = folder / (name + ".json")
    bundle = folder / (name + ".zip")
    invoke("export", "export", journal, export)
    invoke("measure", "measure", export, bundle)
    saved_document, saved_history = replay_input(work / journal, True, 0, None)
    exported_document, exported_history = replay_input(export, False, 0, None)
    if (saved_history["end_revision_id"] != head["revision_id"]
            or shared.engine.encode(saved_document) != shared.engine.encode(exported_document)):
        raise ValueError("exported history differs from reopened journal")
    with zipfile.ZipFile(bundle) as replay, zipfile.ZipFile(measured["measurement"]) as native:
        for field in ["amount.npy", "appearance.png", "free_surface_um.npy"]:
            if replay.read(field) != native.read(field):
                raise ValueError(f"reopen and exported replay differ in {field}")
        meta = json.loads(replay.read("metadata.json"))
        if meta["revision_id"] != exported_history["end_revision_id"]:
            raise ValueError("measured replay differs from exported history")
        if meta["revision"] != head["revision"] or meta["kernel"] != shared.engine.NATIVE_ID:
            raise ValueError("capture revision or kernel mismatch")
    return head


def region(array, xywh):
    x, y, w, h = xywh
    return array[y:y+h, x:x+w]


def evidence(folder, task, candidate, np, Image):
    review = folder / "review" / secrets.token_hex(8)
    review.mkdir(parents=True)
    packet = dict(version=1, assignment=review.name, brief=task["brief"], rubric=task["rubric"],
                  success_checks=task["success_checks"], dimensions=DIMS, judgments=[], status="awaiting human review",
                  permitted_responses=["dimension judgment with evidence", "tie", "unable to judge"])
    values = {}
    for phase in (["before", "after"] if task["kind"] == "revision" else ["after"]):
        with zipfile.ZipFile(folder / (phase + ".zip")) as z:
            for src, suffix in [("appearance.png", "png"), ("free_surface_um.npy", "npy")]:
                (review / (phase + "." + suffix)).write_bytes(z.read(src))
            values[phase] = (np.asarray(Image.open(io.BytesIO(z.read("appearance.png")))),
                             np.load(io.BytesIO(z.read("free_surface_um.npy"))),
                             np.load(io.BytesIO(z.read("amount.npy"))))
    packet["assets"] = files(review)
    save(review / "assignment.json", packet)
    checks = {"paint_present": bool(values["after"][2].max() > 0)}
    if task["kind"] == "revision":
        original = read(folder / "before.json")
        revised = read(folder / "after.json")
        checks["single_stroke_edit"] = (
            original.keys() == revised.keys() and
            all(original[k] == revised[k] for k in original if k != "actions") and
            len(original["actions"]) == len(revised["actions"]) == task["revision"] and
            original["actions"][:-1] == revised["actions"][:-1] and
            revised["actions"][-1]["op"] == "stroke" and original["actions"][-1] != revised["actions"][-1])
        before, after = values["before"], values["after"]
        for index, field in enumerate(["rgb", "height"]):
            checks["preserved_" + field] = np.array_equal(region(before[index], task["preserve_xywh"]),
                                                          region(after[index], task["preserve_xywh"]))
        heights = [float(region(v[1], task["target_xywh"]).mean()) for v in (before, after)]
        candidate["target_mean_surface_um"] = heights
        checks["tail_lowered"] = heights[1] < heights[0]
    return review.name, checks


def common_result(folder, row):
    """The shared v1 envelope describes the workflow dimension only."""
    pins = row["pins"]
    changes = shared.git("diff", "--binary", "HEAD")
    untracked = shared.git("ls-files", "--others", "--exclude-standard", "-z").split(b"\0")
    extra = {os.fsdecode(p): digest(ROOT / os.fsdecode(p)) for p in untracked if p}
    status = {"complete":"pass", "failed":"fail", "error":"error"}[row["status"]]
    commands = [row["setup_command"]] if "setup_command" in row else []
    commands.extend(read(p) for p in sorted((folder/"calls").glob("*/argv.json")))
    commands.extend(read(p) for p in sorted(folder.glob("*.argv.json")))
    case = dict(id=row["task"], workload={"id":row["task"],"entry":"authoring/pilot.py run"},
                input=row["fixture"], input_sha256=pins["fixture_sha256"],
                manifest=pins["task_sha256"], engine=shared.engine.ENGINE_ID, kernel=shared.engine.NATIVE_ID,
                library_sha256=pins["library_sha256"], status=status, commands=commands,
                duration_s=row["usage"].get("wall_seconds",0), metrics=row["usage"], artifacts=row["artifacts"].copy())
    if status != "pass":
        case["reason"] = row.get("reason", ", ".join(k for k,v in row.get("checks",{}).items() if not v))
    save(folder/"result.json", dict(version=1, selection="authoring", started=row["started"], commit=row["commit"],
         dirty=bool(changes or extra), patch_sha256=shared.sha(changes), untracked=extra,
         harness_sha256=pins["harness_sha256"], environment=row["environment"], cases=[case],
         coverage=dict(requested=1, executed=1, skipped=0, failed=int(status=="fail"), errors=int(status=="error"))))


def collect_usage(work, row):
    if (work / "usage.json").exists():
        meter = read(work / "usage.json")
        for name in ("tokens","cost_usd"):
            value = meter.get(name)
            if value is not None and (type(value) not in (float,int) or not math.isfinite(value) or value < 0):
                raise ValueError("invalid measured usage")
            row["usage"][name] = value


def run(args):
    # Require the capture dependencies before starting an artist's clock.
    import numpy as np
    from PIL import Image

    folder = args.cohort.resolve() / secrets.token_hex(10)
    folder.mkdir(parents=True)
    started = datetime.now(timezone.utc).isoformat()
    row = dict(version=1, attempt=folder.name, started=started, status="partial", usage={
        "tokens": None, "cost_usd": None}, artistic_result="unreviewed")
    receipt = folder / "receipt.json"
    save(receipt, row)
    print(folder, flush=True)
    work = folder / "artist"
    logs = folder / "calls"
    work.mkdir()
    logs.mkdir()
    try:
        task_path = HERE / "tasks" / (args.task + ".json")
        task, config = read(task_path), read(args.config)
        agent = {k: config[k] for k in ("provenance","model","provider","version","sampling","utility_seed")}
        if agent["provenance"] not in ("scripted-control","fresh-authoring","manual-control"):
            raise ValueError("unknown provenance")
        row.update(agent=agent, config_sha256=digest(args.config), prompt_sha256=shared.sha(config["prompt"].encode()),
                   orchestration_sha256=digest(args.driver), environment=shared.environment())
        fixture = HERE / "fixtures" / task["fixture"]
        if digest(fixture) != task["fixture_sha256"]:
            raise ValueError("fixture hash mismatch")
        # Pin executed sources independently of commits touching only trial evidence.
        binary = Path(shared.engine.binding()._name)
        pins = dict(task_sha256=digest(task_path), fixture_sha256=digest(fixture),
                    guide_sha256=digest(ROOT / "Agent-guide.md"), library_sha256=digest(binary),
                    engine_tree=shared.git("rev-parse","HEAD:engine").decode().strip(),
                    cli_sha256=digest(ROOT / "paint.py"), harness_sha256=digest(Path(__file__)),
                    recorder_sha256=digest(HERE / "record.py"), budget=task["budget"])
        if shared.git("diff","HEAD","--","engine","paint.py"):
            raise ValueError("pin the engine edits in a commit before running")
        row.update(pins=pins, task=task["id"], fixture=fixture.name, commit=shared.git("rev-parse","HEAD").decode().strip(),
                   engine_commit=shared.git("log","-1","--format=%H","--","engine","paint.py").decode().strip(),
                   renderer_commit=shared.git("log","-1","--format=%H","--","engine/measurement.py","engine/engine.py","engine/src").decode().strip())
        shutil.copyfile(task_path, work / "task.json")
        shutil.copyfile(ROOT / "Agent-guide.md", work / "Agent-guide.md")
        shutil.copyfile(HERE / "record.py", work / "paint.py")
        shutil.copyfile(args.driver, work / "driver.py")
        shutil.copyfile(args.config, folder / "config.json")
        (work / "prompt.txt").write_text(config["prompt"])
        shutil.copyfile(fixture, work / fixture.name)
        row["inputs"] = files(work)
        save(receipt, row)
        def setup(*argv):
            with (folder / "setup.out").open("wb") as out, (folder / "setup.err").open("wb") as err:
                command = [sys.executable, str(ROOT / "paint.py"), *map(str, argv)]
                row["setup_command"] = command
                subprocess.run(command, cwd=work, input=b"", stdout=out, stderr=err, check=True, timeout=180)
        if task["kind"] == "revision":
            head = capture(work, folder, fixture.name, "before")
            if head["revision_id"] != task["revision_id"]:
                raise ValueError("unexpected source revision")
            setup("fork", fixture.name, task["revision"], "painting.sqlite")
        else:
            setup("serve", "painting.sqlite", "--study", fixture.name, "--context")
        row["initial_journal_sha256"] = digest(work / "painting.sqlite")
        save(receipt, row)
        start = time.monotonic()
        with (folder / "driver.out").open("wb") as out, (folder / "driver.err").open("wb") as err:
            proc = subprocess.Popen([sys.executable, "driver.py"], cwd=work, stdout=out, stderr=err,
                                    start_new_session=True, env={**os.environ, "BRISTLE_LOG":str(logs),
                                    "BRISTLE_CLI":str(ROOT / "paint.py")})
            try:
                row["driver_exit"] = proc.wait(timeout=task["budget"]["wall_seconds"])
            finally:
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                proc.wait()
                row["usage"]["wall_seconds"] = time.monotonic() - start
        observed = set()
        row["usage"].update(requests(logs, observed))
        collect_usage(work, row)
        final = (work / config["journal"]).resolve()
        if not final.is_relative_to(work) or not final.is_file():
            raise ValueError("declared final journal missing")
        head = capture(work, folder, final, "after")
        row["final_journal"] = str(final.relative_to(folder))
        row["final_revision_id"] = head["revision_id"]
        assignment, checks = evidence(folder, task, row, np, Image)
        u = row["usage"]
        if task["kind"] == "original":
            exported = read(folder / "after.json")
            blank = read(fixture)
            checks["same_blank_support"] = all(exported.get(k) == v for k, v in blank.items() if k != "actions")
            with closing(sqlite3.connect(final.as_uri() + "?mode=ro", uri=True)) as db:
                strokes = [(rev, digest_id, json.loads(stats)["last_stroke"])
                           for rev, digest_id, action, stats in db.execute("SELECT rev,digest,action,stats FROM events ORDER BY rev")
                           if json.loads(action)["op"] == "stroke"]
            checks["inspected_block_in"] = any(d in observed for _, d, _ in strokes[:-1])
            row["pickup_stroke_revisions"] = [rev for rev, _, stats in strokes if stats["picked_up"] > 0]
            checks["wet_pickup_recorded"] = bool(row["pickup_stroke_revisions"])
        else:
            checks["inspected_source_and_revision"] = {task["revision_id"], head["revision_id"]} <= observed
        checks.update(driver_completed=row["driver_exit"] == 0,
                      inspected=u["inspections"] > 0, inputs_intact=all(digest(work/k)==v for k,v in row["inputs"].items()),
                      within_wall=u["wall_seconds"] <= task["budget"]["wall_seconds"],
                      within_requests=u["author_requests"] <= task["budget"]["author_requests"],
                      no_reported_cost_overrun=u["cost_usd"] in (0,None))
        row.update(assignment=assignment, checks=checks,
                   status="complete" if all(checks.values()) else "failed")
    except (Exception, KeyboardInterrupt) as exc:
        row.update(status="error", reason=f"{type(exc).__name__}: {exc}")
    finally:
        try:
            row["usage"].update(requests(logs))
            collect_usage(work, row)
        except (OSError, ValueError) as exc:
            row["log_error"] = str(exc)
        row["artifacts"] = {k:v for k,v in files(folder).items() if k!="receipt.json"}
        if "pins" in row:
            common_result(folder, row)
            row["artifacts"]["result.json"] = digest(folder / "result.json")
        notes = [f"# {row.get('task', args.task)}", "", f"Workflow outcome: {row['status']}",
                 f"Artistic review: {row['artistic_result']}", "", row.get("reason","")]
        notes.extend(f"- {name}: {value}" for name, value in row.get("checks",{}).items())
        (folder / "report.md").write_text("\n".join(notes) + "\n")
        row["artifacts"]["report.md"] = digest(folder / "report.md")
        save(receipt, row)
        (folder / "seal.sha256").write_text(digest(receipt) + "\n")
    print(row["status"], row.get("reason",""))
    return row["status"] != "complete"


def summarize(cohort):
    groups = defaultdict(list)
    pins = set()
    for attempt in sorted(cohort.iterdir()):
        if not attempt.is_dir():
            continue
        path = attempt / "receipt.json"
        seal = attempt / "seal.sha256"
        if seal.exists() and (not path.exists() or digest(path) != seal.read_text().strip()):
            raise ValueError(f"receipt changed: {attempt.name}")
        row = read(path) if path.exists() else {}
        if not seal.exists():
            row["status"] = "partial"
        for name, expected in row.get("artifacts", {}).items():
            if not (attempt/name).is_file() or digest(attempt/name) != expected:
                raise ValueError(f"evidence changed: {attempt.name}/{name}")
        pins.add(json.dumps(row.get("pins"), sort_keys=True))
        group = [row.get(k) for k in ("agent","prompt_sha256","orchestration_sha256","config_sha256")]
        groups[json.dumps(group,sort_keys=True)].append((attempt.name,row["status"]))
    if not groups:
        raise ValueError("empty cohort")
    result = []
    for agent, attempts in groups.items():
        counts = Counter(status for _,status in attempts)
        n = len(attempts)
        p = counts["complete"]/n
        z = 1.96
        center = (p+z*z/(2*n))/(1+z*z/n)
        half = z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))/(1+z*z/n)
        result.append(dict(configuration=json.loads(agent), attempts=attempts, counts=dict(counts),
                           n=n, completion_rate=p, wilson_95=[max(0,center-half),min(1,center+half)]))
    return dict(pin_compatible=len(pins)==1 and "null" not in pins, groups=result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    r = sub.add_parser("run")
    r.add_argument("cohort",type=Path)
    r.add_argument("task",choices=[p.stem for p in (HERE/"tasks").glob("*.json")])
    r.add_argument("config",type=Path)
    r.add_argument("driver",type=Path)
    s = sub.add_parser("summary")
    s.add_argument("cohort",type=Path)
    args = parser.parse_args()
    if args.command == "run":
        sys.exit(run(args))
    summary = summarize(args.cohort)
    print(json.dumps(summary,indent=2))
    sys.exit(not summary["pin_compatible"])
