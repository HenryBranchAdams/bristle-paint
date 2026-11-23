"""Run six wet-work recipes through public paint.py and retain their native evidence."""
import argparse
from io import BytesIO
import json
from pathlib import Path
import subprocess
import sys
from time import monotonic
from zipfile import ZipFile

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "bench"))
from brush_profiles import study
from porous_sponge import PROFILE

TARGET = [68, 90, 64, 44]
PRESERVE = [8, 12, 52, 28]
RECEIVERS = [[188, 77, 50, 60], [241, 77, 51, 60]]
SCALE = 4  # The fixture uses 2 material pixels per engine length unit.
FIELDS = ("appearance.png", "free_surface_um.npy", "amount.npy", "tracer.npy")


def save(path, value):
    path.write_text(json.dumps(value, indent=2) + "\n")


def cli(folder, label, *args, requests=()):
    argv = [sys.executable, str(ROOT / "paint.py"), *map(str, args)]
    save(folder / f"{label}.argv.json", argv)
    sent = "".join(json.dumps(request) + "\n" for request in requests)
    (folder / f"{label}.requests.jsonl").write_text(sent)
    start = monotonic()
    result = subprocess.run(argv, cwd=folder, text=True, input=sent,
                            capture_output=True, timeout=180)
    (folder / f"{label}.out").write_text(result.stdout)
    (folder / f"{label}.err").write_text(result.stderr)
    result.check_returncode()
    rows = [json.loads(line) for line in result.stdout.splitlines()]
    assert all(row.get("ok", True) for row in rows), rows
    return rows, monotonic() - start


def action(op, name, **details):
    field = "brush" if name == "flat" else "tool"
    return {"op": op, field: name, **details}


def pull(name, x0, x1, y, pressure, angle, lean=0):
    return action("stroke", name, points=[
        [0, x0 - 4, y, 0, angle, lean], [45, x0, y, pressure, angle, lean],
        [375, x1, y, pressure, angle, lean], [415, x1 + 4, y, 0, angle, lean],
    ])


def load(name, color, amount, tracer=0, **details):
    return action("load", name, color=color, amount=amount, tracer=tracer, **details)


def requests(start, actions):
    return [dict(step, id=f"recipe-{start + i + 1}", if_revision=start + i,
                 **({"preview": False} if step["op"] == "stroke" else {}))
            for i, step in enumerate(actions)]


def recipe_set():
    doc = study(width=320, height=220)
    doc["open_seconds"] = 12
    doc["tools"] = {
        "knife": {"kind": "knife", "width": 60, "depth": 40, "capacity": 1500},
        "pad": {"kind": "pad", "width": 44, "depth": 26, "capacity": 155,
                "pickup_allocation": "proportional"},
        "sponge": dict(PROFILE),
    }
    base = [
        load("knife", "#406e76", .85, 1),
        action("stroke", "knife", points=[[0, 38, 112, .82, 0], [460, 148, 112, .82, 0]]),
        action("wipe", "knife"),
    ]
    laid = pull("flat", 47, 137, 111, .70, 90)
    drag = pull("flat", 57, 139, 101, .54, 72)
    lift = pull("pad", 66, 128, 112, .73, 15, .06)
    flatten = pull("knife", 65, 125, 112, .89, 70, -.88)
    pickup = action("stroke", "sponge", points=[[0, 86, 112, .85, 0], [60, 86, 112, 0, 0]])
    scumble = pull("flat", 47, 144, 112, .25, 82)
    set_wait = {"op": "wait", "seconds": 150}
    return doc, {
        "lay-in": ([set_wait], [load("flat", "#cb945f", .72, tip_fraction=1), laid]),
        "wiped-drag": (base, [action("wipe", "flat"), drag]),
        "pickup": (base, [pickup]),
        "knife": (base, [flatten]),
        "pad": (base, [lift]),
        "pad-repaint": (base + [lift], [
            load("flat", "#9ba394", .24, tip_fraction=1),
            pull("flat", 74, 119, 112, .39, 24),
        ]),
        "pad-progressive": (base + [{"op": "wait", "seconds": 9}], [lift]),
        "pad-set": (base + [set_wait], [lift]),
        "scumble": (base + [set_wait], [
            load("flat", "#e8cfa1", .33, tip_fraction=1),
            action("wipe", "flat", fraction=.82), scumble,
        ]),
    }


def material(row):
    with ZipFile(row["measurement"]) as archive:
        raw = {field: archive.read(field) for field in FIELDS}
    arrays = {"rgb": np.asarray(Image.open(BytesIO(raw["appearance.png"])))}
    arrays.update({field[:-4]: np.load(BytesIO(data))
                   for field, data in raw.items() if field.endswith(".npy")})
    return raw, arrays


def region(a, rect):
    x, y, w, h = rect
    return a[y:y+h, x:x+w]


def volume(a):
    return float(a.sum(dtype=np.float64) / SCALE)


def ledger(stats, arrays):
    tools = stats["tools"]
    assert all(0 <= state["donor"] <= state["load"] <= state["capacity"] + 1e-7
               for state in tools.values()), tools
    assert abs(stats["balance_error"]) <= max(.001, stats["supplied"] * 1e-7), stats
    tag = stats.get("tracer", {})
    if tag:
        error = (tag["supplied"] - tag["wiped"] - sum(tag["on_brushes"].values())
                 - sum(tag["on_tools"].values()) - volume(arrays["tracer"]))
        assert abs(error) <= max(.001, tag["supplied"] * 1e-6), error
        return error
    return 0.


def state(row):
    return {k: v for k, v in row.items() if k != "checkpoint_status"}


def carry(folder, journal, picked, checkpoint, base):
    donor = picked["tracer"]["on_tools"]["sponge"]
    assert donor > 0 and checkpoint["ok"], (picked, checkpoint)
    cli(folder, "cold-fork", "fork", journal, picked["revision"], "cold.sqlite")
    prints = [action("stroke", "sponge", points=[[0, x, 108, .84, 20], [60, x, 108, 0, 20]])
              for x in (213, 266)]
    rev = picked["revision"]
    mark_requests = [{"op": "inventory", "tool": "sponge"}, *requests(rev, prints),
                     {"op": "measure"}]
    resumed, resumed_s = cli(folder, "resumed", "serve", journal, "--context",
                             "--checkpoint-mib", 32, requests=mark_requests)
    cold, cold_s = cli(folder, "cold", "serve", "cold.sqlite", "--context", requests=mark_requests)
    assert resumed[1]["checkpoint_status"]["status"] == "restored", resumed[1]
    assert resumed[1]["donor"] == donor
    assert [state(r) for r in resumed[1:-1]] == [state(r) for r in cold[1:-1]]
    raw, arrays = material(resumed[-1])
    assert raw == material(cold[-1])[0]
    assert all(volume(region(base["tracer"], crop)) == 0 for crop in RECEIVERS)
    received = [volume(region(arrays["tracer"], crop)) for crop in RECEIVERS]
    transfers = [r["tracer"]["last_deposited"] - r["tracer"]["last_picked_up"]
                 for r in resumed[2:4]]
    assert all(v > 0 and abs(v - t) < .001 for v, t in zip(received, transfers, strict=True))
    donor_residual = ledger(resumed[-2], arrays)

    clean, _ = cli(folder, "cleaned", "serve", journal, "--context", requests=[
        *requests(rev + 2, [action("wipe", "sponge")]), {"op": "measure"},
        *requests(rev + 3, [dict(prints[-1], points=[[0, 266, 181, .84, 20], [60, 266, 181, 0, 20]])]),
        {"op": "measure"},
    ])
    wiped, cleaned_mark = clean[1], clean[3]
    retained = resumed[-2]["tools"]["sponge"]
    assert wiped["tools"]["sponge"]["load"] == 0
    assert abs(wiped["wiped"] - resumed[-2]["wiped"] - retained["load"]) < .001
    assert abs(wiped["tracer"]["wiped"] - resumed[-2]["tracer"]["wiped"] - retained["donor"]) < .001
    assert raw == material(clean[2])[0] == material(clean[4])[0]
    assert cleaned_mark["last_stroke"]["deposited"] == 0
    return dict(donor_before_prints=donor, receiver_donor=received, donor_residual=donor_residual,
                retained_before_wipe=retained, resumed_seconds=resumed_s, cold_seconds=cold_s)


def run(output):
    output.mkdir(parents=True)
    doc, recipes = recipe_set()
    summary = {}
    for name, (start, steps) in recipes.items():
        folder = output / name
        folder.mkdir()
        save(folder / "start.json", dict(doc, actions=start))
        journal = "painting.sqlite"
        marks = requests(len(start), steps)
        before, after = {"op": "measure"}, {"op": "measure"}
        options = ["--checkpoint-mib", 32] if name == "pickup" else []
        checkpoint = [{"op": "checkpoint"}] if name == "pickup" else []
        rows, seconds = cli(folder, "recipe", "serve", journal, "--context", "--study", "start.json",
                            *options, requests=[before, *marks, after, *checkpoint])
        start_raw, a = material(rows[1])
        end_raw, b = material(rows[-1 - len(checkpoint)])
        assert all(np.array_equal(region(a[k], PRESERVE), region(b[k], PRESERVE)) for k in a), name
        last = rows[1 + len(steps)]
        changed = np.any(a["rgb"] != b["rgb"], axis=2)
        target = region(b["amount"] - a["amount"], TARGET)
        peak = [float(np.quantile(region(state["amount"], TARGET), .95) * 40)
                for state in (a, b)]
        row = dict(start_revision=len(start), start_revision_id=rows[0]["revision_id"], revision_id=last["revision_id"],
                   target=TARGET, preserve=PRESERVE, changed_rgb_cells=int(changed.sum()),
                   target_amount_change=volume(target), target_p95_thickness_um=peak,
                   transfer=last["last_stroke"], tools=last["tools"], tracer=last.get("tracer"),
                   tagged_residual=ledger(last, b), seconds=seconds)
        if name == "pickup":
            row["carry"] = carry(folder, journal, last, rows[-1], b)
        if name == "pad-set":
            assert start_raw == end_raw and last["last_stroke"]["picked_up"] == 0, row
        else:
            assert region(changed, TARGET).any(), row
        summary[name] = row
    save(output / "summary.json", summary)
    assert summary["lay-in"]["target_amount_change"] > 0
    assert summary["wiped-drag"]["tracer"]["last_picked_up"] > 0
    assert summary["knife"]["transfer"]["displaced_volume"] > 0 and summary["knife"]["target_amount_change"] < 0
    assert summary["knife"]["target_p95_thickness_um"][1] < summary["knife"]["target_p95_thickness_um"][0]
    assert summary["pad-repaint"]["target_amount_change"] > 0
    fresh, older = [summary[key] for key in ("pad", "pad-progressive")]
    assert fresh["target_amount_change"] < older["target_amount_change"] < 0
    assert fresh["tools"]["pad"]["load"] > older["tools"]["pad"]["load"] > 0
    assert 0 < summary["scumble"]["transfer"]["deposited"] < .25 * summary["lay-in"]["transfer"]["deposited"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    run(parser.parse_args().output.resolve())
