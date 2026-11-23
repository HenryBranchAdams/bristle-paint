"""Lift the far end of a veil on the finished Cutbank journal and check its entrance."""

import argparse
from gzip import decompress
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import subprocess
import sys
from zipfile import ZipFile

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
ORIGINAL = "afe938864c01068415f2618e9eccb8c05f560ab49c537f18b8d8d372d0924fb4"
FIELDS = ("free_surface_um", "amount", "tracer", "bound", "bound_tracer")
POINTS = [
    [0, 218, 172, 0, 15, .06],
    [52, 222, 172, .46, 15, .06],
    [110, 235, 172, .53, 15, .06],
    [169, 245, 172, .39, 16, .12],
    [220, 253, 172, 0, 18, .24],
]


def paint(*args, requests=()):
    cmd = [sys.executable, str(ROOT / "paint.py"), *map(str, args)]
    result = subprocess.run(cmd, cwd=ROOT, input="".join(json.dumps(r) + "\n" for r in requests),
                            capture_output=True, text=True, check=True)
    replies = [json.loads(row) for row in result.stdout.splitlines()]
    if any(r.get("ok") is False for r in replies):
        raise ValueError([r for r in replies if not r.get("ok", True)])
    return replies


def view(row):
    with ZipFile(row["measurement"]) as pack:
        data = pack.read("appearance.png")
        planes = {k: np.load(BytesIO(pack.read(k + ".npy")), allow_pickle=False) for k in FIELDS}
        with Image.open(BytesIO(data)) as png:
            planes["rgb"] = np.asarray(png.convert("RGB"), dtype=np.int16)
        return data, planes


def crop(a, rect):
    x, y, w, h = rect
    return a[y:y + h, x:x + w]


def run(output):
    output.mkdir(parents=True)
    pilot = ROOT / "evaluation/authoring"
    source = ROOT / "outputs/paint-physics/evidence/cutbank-at-dusk/Cutbank-at-Dusk.json.gz"
    task = json.loads((pilot / "tasks/cutbank-pad.json").read_text())
    source_actions = json.loads(decompress(source.read_bytes()))["actions"]
    original, revised = (output / f"{name}.sqlite" for name in ("original", "revised"))
    paint("fork", pilot / "fixtures/cutbank-pad.sqlite", 42, original)
    tail = [dict(step, id=f"finish-{rev}", if_revision=rev - 1,
                 **({"preview": False} if step["op"] == "stroke" else {}))
            for rev, step in enumerate(source_actions[42:], 43)]
    before = paint("serve", original, "--context", requests=[*tail, {"op": "measure"}, {"op": "quit"}])[-2]
    if (before["revision"], before["revision_id"]) != (51, ORIGINAL):
        raise ValueError("finishing actions did not recover the saved original")
    paint("fork", original, 51, revised)
    edit = dict(op="stroke", tool="rag", id="thin-finished-edge", if_revision=51,
                if_revision_id=ORIGINAL, preview=False, points=POINTS)
    _, action, after, inventory, *_ = paint("serve", revised, "--context", requests=[
        edit, {"op": "measure"}, {"op": "inventory", "tool": "rag"}, {"op": "quit"},
    ])
    _, cold, cold_inventory, *_ = paint("serve", revised, "--context", requests=[
        {"op": "measure"}, {"op": "inventory", "tool": "rag"}, {"op": "quit"},
    ])
    if action["revision"] != 52 or after["revision_id"] != cold["revision_id"] or inventory != cold_inventory:
        raise ValueError("saved revision or retained pad diverged on reopen")
    a, first = view(before)
    b, next_ = view(after)
    _, repeated = view(cold)
    if any(not np.array_equal(next_[k], repeated[k]) for k in next_):
        raise ValueError("reopened material or color changed")
    diffs = {k: next_[k] - first[k] for k in first}
    protected = task["preserve_xywh"]
    target = task["target_xywh"]
    maxima = {k: float(np.abs(crop(v, protected)).max()) for k, v in diffs.items()}
    thinner = float(crop(diffs["free_surface_um"], target).mean())
    target_colors = int(np.count_nonzero(np.any(crop(diffs["rgb"], target), axis=2)))
    if any(maxima.values()) or not target_colors or thinner >= 0:
        raise ValueError("protected or targeted area failed its finishing check")
    tag = action["tracer"]
    retained_tag = tag["last_picked_up"] - tag["last_deposited"]
    scale = 16  # Saved Cutbank grid has four native samples per engine length unit.
    canvas_tag = float(diffs["tracer"].sum(dtype=np.float64) / scale)
    tracer_residual = canvas_tag + retained_tag
    if retained_tag <= 0 or abs(tracer_residual) >= .001:
        raise ValueError("native canvas and pad tracer accounting disagree")
    for name, data in (("before", a), ("after", b)):
        (output / f"{name}.png").write_bytes(data)
    report = dict(source_head=before["revision_id"], output_head=after["revision_id"], edit=edit,
                  protected_rect=protected, target_rect=target, protected_max=maxima,
                  target_mean_relief_change_um=thinner, target_rgb_cells=target_colors,
                  whole_rgb_cells=int(np.count_nonzero(np.any(diffs["rgb"], axis=2))),
                  tag_canvas_change_native=canvas_tag, tag_retained_on_pad_native=retained_tag,
                  tag_residual_native=tracer_residual, paint_ledger_residual_native=action["balance_error"],
                  before_sha256=sha256(a).hexdigest(), after_sha256=sha256(b).hexdigest(),
                  reopened_native_fields_identical=True, reopened_retained_pad_identical=True)
    (output / "result.json").write_text(json.dumps(report, indent=2) + "\n")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    print(json.dumps(run(parser.parse_args().output.resolve()), indent=2))
