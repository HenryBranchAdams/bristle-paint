"""Extract a portable native evidence packet from a completed Cutbank pilot attempt."""
import argparse
import gzip
from io import BytesIO
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import numpy as np
from PIL import Image


ROOT = Path(__file__).resolve().parents[3]
SOURCE = ROOT / "outputs/paint-physics/evidence/cutbank-at-dusk/Cutbank-at-Dusk.json.gz"
FIELDS = ("free_surface_um", "amount", "tracer", "bound", "bound_tracer")
WORKING_ENVELOPE = [155, 150, 120, 50]


def region(a, crop):
    x, y, w, h = crop
    return a[y:y+h, x:x+w]


def packet(attempt, output):
    receipt = json.loads((attempt / "receipt.json").read_text())
    assert receipt["status"] == "complete" and receipt["task"] == "cutbank-pad", receipt
    task = json.loads((attempt / "artist/task.json").read_text())
    log = [json.loads(line) for line in (attempt / "driver.out").read_text().splitlines()]
    output.mkdir(parents=True)
    arrays = {}
    for phase, view in (("before", log[0]), ("after", log[-1])):
        with ZipFile(attempt / f"{phase}.zip") as source:
            albedo = source.read("appearance.png")
            (output / f"{phase}.png").write_bytes(albedo)
            arrays[phase] = {"rgb": np.asarray(Image.open(BytesIO(albedo)), dtype=np.int16)}
            arrays[phase].update({field: np.load(BytesIO(source.read(field + ".npy")))
                                  for field in FIELDS})
        for light in ("neutral", "rake"):
            (output / f"{phase}-{light}.png").write_bytes(Path(view[light]["image"]).read_bytes())
    a, b = arrays["before"], arrays["after"]
    deltas = {key: b[key] - a[key] for key in a}
    np.savez_compressed(output / "native-delta.npz", **deltas)
    for key, value in deltas.items():
        assert not region(value, task["preserve_xywh"]).any(), key
    # The veil is tagged. Its bound fraction can change as the stroke ages it.
    untagged_error = {total: float(np.max(np.abs(deltas[total] - deltas[tag])))
                      for total, tag in (("amount", "tracer"), ("bound", "bound_tracer"))}
    assert max(untagged_error.values()) < 1e-5, untagged_error
    for key, value in deltas.items():
        assert np.count_nonzero(value) == np.count_nonzero(region(value, WORKING_ENVELOPE)), key
    changed = np.any(deltas["rgb"] != 0, axis=2)
    ys, xs = np.nonzero(changed)
    crop = task["target_xywh"]
    scale = 16  # Cutbank's saved grid has four pixels per engine length unit.
    retained = log[1]["strokes"][0]["tool_stores"]["retained"]
    balance = {}
    for phase, view in (("before", log[0]), ("after", log[-1])):
        stats = view["neutral"]
        tag = stats["tracer"]
        tagged = float(arrays[phase]["tracer"].sum(dtype=np.float64) / scale)
        error = (tag["supplied"] - tag["wiped"] - tagged
                 - sum(tag["on_brushes"].values()) - sum(tag["on_tools"].values()))
        assert abs(error) <= max(.001, tag["supplied"] * 1e-6), error
        assert abs(stats["balance_error"]) <= max(.001, stats["supplied"] * 1e-7), stats
        balance[phase] = dict(paint_residual=stats["balance_error"], tagged_residual=error)
    canvas_change = deltas["tracer"].sum(dtype=np.float64) / scale
    assert abs(canvas_change + retained["change"]["donor"]) < .001
    assert deltas["amount"].mean() < 0 and region(changed, crop).any()
    report = dict(artistic_review="unreviewed", source_commit=receipt["commit"],
                  kernel=log[1]["kernel"], start_revision=task["revision"],
                  start_revision_id=task["revision_id"], end_revision_id=receipt["final_revision_id"],
                  target_xywh=crop, preserve_xywh=task["preserve_xywh"],
                  working_envelope_xywh=WORKING_ENVELOPE, max_untagged_change=untagged_error,
                  changed_rgb_cells=int(changed.sum()), changed_rgb_cells_in_target=int(region(changed, crop).sum()),
                  changed_rgb_bounds_xyxy=[int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())],
                  mean_target_thickness_change_um=float(region(deltas["amount"], crop).mean() * 40),
                  tagged_canvas_change=float(canvas_change), ledger=balance,
                  raking_light={"azimuth_deg": 318, "elevation_deg": 26, "ambient": .55},
                  tool_store=retained, transfer=log[1]["strokes"][0]["transfer"],
                  usage=receipt["usage"], pilot_checks=receipt["checks"])
    (output / "measurements.json").write_text(json.dumps(report, indent=2) + "\n")
    native = (attempt / receipt["final_journal"]).read_bytes()
    (output / "revised.sqlite.gz").write_bytes(gzip.compress(native, mtime=0))


def finish(attempt, output):
    """Apply the original finishing actions to both histories through public serve."""
    task = json.loads((attempt / "artist/task.json").read_text())
    source = json.loads(gzip.decompress(SOURCE.read_bytes()))
    rev = task["revision"]
    original = json.loads((attempt / "before.json").read_text())
    assert original["actions"] == source["actions"][:rev]
    tail = [dict(action, id=f"cutbank-finish-{i}", if_revision=i - 1,
                 **({"preview": False} if action["op"] == "stroke" else {}))
            for i, action in enumerate(source["actions"][rev:], rev + 1)]
    requests = "".join(json.dumps(step) + "\n" for step in [*tail, {"op": "measure"}])
    proof = {}
    with TemporaryDirectory(dir=output) as tmp:
        for phase, journal in (("before", "painting.sqlite"), ("after", "edit/revised.sqlite")):
            dest = Path(tmp) / f"{phase}.sqlite"
            history = attempt / "artist" / journal
            shutil.copyfile(history, dest)
            result = subprocess.run([sys.executable, str(ROOT / "paint.py"), "serve", str(dest), "--context"],
                                    text=True, input=requests, capture_output=True, check=True, timeout=180)
            head, *edits, measured = map(json.loads, result.stdout.splitlines())
            assert head["revision"] == rev and len(edits) == len(tail)
            assert all(row["ok"] for row in edits) and measured["ok"]
            assert measured["revision"] == len(source["actions"])
            with ZipFile(measured["measurement"]) as z:
                png = z.read("appearance.png")
                (output / f"finished-{phase}.png").write_bytes(png)
                rgb = np.asarray(Image.open(BytesIO(png)))
                height = np.load(BytesIO(z.read("free_surface_um.npy")))
            proof[phase] = dict(rgb=rgb, height=height, revision_id=measured["revision_id"])
            if phase == "after":
                (output / "finished-revised.sqlite.gz").write_bytes(gzip.compress(dest.read_bytes(), mtime=0))
    a, b = proof["before"], proof["after"]
    rgb_delta = b["rgb"].astype(np.int16) - a["rgb"].astype(np.int16)
    height_delta = b["height"] - a["height"]
    changed = np.any(rgb_delta != 0, axis=2)
    target = task["target_xywh"]
    preserve = task["preserve_xywh"]
    assert region(changed, target).any() and region(height_delta, target).mean() < 0
    np.savez_compressed(output / "finished-delta.npz", rgb=rgb_delta, free_surface_um=height_delta)
    path = output / "measurements.json"
    report = json.loads(path.read_text())
    report["finished"] = dict(
        revision=len(source["actions"]), before_revision_id=a["revision_id"], after_revision_id=b["revision_id"],
        changed_rgb_cells=int(changed.sum()), rgb_cells_outside_envelope=int(
            changed.sum() - region(changed, WORKING_ENVELOPE).sum()),
        changed_rgb_cells_in_protected_crop=int(region(changed, preserve).sum()),
        max_rgb_change_in_protected_crop=int(np.abs(region(rgb_delta, preserve)).max()),
        max_surface_change_in_protected_crop_um=float(np.abs(region(height_delta, preserve)).max()),
        mean_target_surface_change_um=float(region(height_delta, target).mean()),
    )
    path.write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("attempt", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--finish", action="store_true", help="also apply the original finishing actions")
    args = parser.parse_args()
    packet(args.attempt.resolve(), args.output.resolve())
    if args.finish:
        finish(args.attempt.resolve(), args.output.resolve())
