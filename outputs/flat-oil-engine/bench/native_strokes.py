"""Run the original A–F gestures through the live engine and keep measured profiles."""
import argparse
import csv
import json
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "agent"))
from engine import Engine, NATIVE_ID, png

REFERENCE = ROOT.parent / "paint-physics"
sys.path.insert(0, str(REFERENCE / "bench"))
from coupons import MM_PER_UNIT, ORIGIN_X, plane, read_study, slice_at, span_90

SETTINGS = json.loads((ROOT / "agent/studies/ridge-crossing.json").read_text())["leveling"]


def operating_study(name, scale, mode):
    doc = read_study(name, scale)
    if mode != "legacy":
        doc["leveling"] = dict(SETTINGS)
        if mode == "arrested":
            doc["leveling"]["yield_threshold"] = 1e9
    doc["actions"][0]["tracer"] = 1
    return doc


def ledger(e, amount=None):
    area = e.pixels_per_unit**-2
    stats = e.stats()
    paint = e.canvas_amount() if amount is None else amount.sum(dtype=float) * area
    tracer = plane(e, "tracer").sum(dtype=float) * area
    t = stats["tracer"]
    paint_closure = stats["supplied"] - stats["wiped"] - paint - sum(b["load"] for b in stats["brushes"].values())
    tag_closure = t["supplied"] - t["wiped"] - tracer - sum(t["on_brushes"].values())
    assert abs(paint_closure) < max(.002, 2e-6 * stats["supplied"])
    assert abs(tag_closure) < max(.002, 2e-6 * t["supplied"])
    return dict(canvas_units=float(paint), donor_units=float(tracer), paint_balance_error=float(paint_closure),
                tracer_balance_error=float(tag_closure), brush_units=stats["brushes"], tracer=t,
                time_seconds=stats["time_seconds"], native_flow=stats.get("leveling"),
                last_stroke=stats["last_stroke"])


def snapshot(e, out, label, rows, mode, scale):
    amount = plane(e, "amount")
    result = ledger(e, amount)
    result["occupied_cells"] = int(np.count_nonzero(amount))
    result["peak_depth"] = float(amount.max())
    y, values = slice_at(amount, 12, scale)  # x = 110 material units, through the wiped brush.
    result["section_peak_depth"] = float(values.max())
    result["section_90pct_width_mm"] = span_90(y, values)
    mass_x = np.sum(amount, axis=0, dtype=float) / scale**2
    path_mm = ((np.arange(len(mass_x)) + .5) / scale - ORIGIN_X) * MM_PER_UNIT
    result["x_at_50_and_90pct_mass_mm"] = np.interp((.5, .9), np.cumsum(mass_x) / mass_x.sum(), path_mm).tolist()
    result["mass_fraction_in_last_50mm"] = float(mass_x[path_mm >= 100].sum() / mass_x.sum())
    rows.extend((mode, scale, label, offset, value) for offset, value in zip(y, values))
    if scale == 1 and mode in ("legacy", "flow") and label in ("straight_release", "cross_release", "straight_60", "cross_60"):
        (out / f"{mode}-{label}.png").write_bytes(png(e.pixels()))
    return result


def kinematics(name, scale):
    doc = operating_study(name, scale, "flow")
    trace = []
    with Engine(doc) as e:
        for a in doc["actions"]:
            def capture(ms):
                pressing, bridges, cx, cy, xmin, ymin, xmax, ymax = e.contact(a.get("brush", "flat"))
                trace.append((ms, pressing, bridges, cx, cy, xmin, ymin, xmax, ymax))
            e.apply(a, observer=capture, interval_ms=20) if a["op"] == "stroke" else e.apply(a)
        return dict(ledger=ledger(e), trace=trace)


def run(out, scale, mode):
    out.mkdir(parents=True, exist_ok=True)
    doc = operating_study("straight-and-crossing", scale, mode)
    actions = doc["actions"]
    rows, checkpoints = [], {}
    with Engine(doc) as e:
        for a in actions[:2]:
            e.apply(a)
        checkpoints["straight_release"] = snapshot(e, out, "straight_release", rows, mode, scale)
        before = plane(e, "amount")
        for a in actions[2:]:
            e.apply(a)
        checkpoints["cross_release"] = snapshot(e, out, "cross_release", rows, mode, scale)
        released = plane(e, "amount")
        bound = plane(e, "bound")
        bound_tag = plane(e, "bound_tracer")
        checkpoints["cross_release"]["printed_on_initially_bare_units"] = float(released[before == 0].sum(dtype=float) / scale**2)
        last = 0
        for seconds in (10, 60, 600):
            e.apply(dict(op="wait", seconds=seconds-last))
            last = seconds
            name = f"cross_{seconds}"
            checkpoints[name] = snapshot(e, out, name, rows, mode, scale)
            current = plane(e, "amount")
            changed = abs(current-released)
            checkpoints[name].update(changed_amount_cells=int((changed > 1e-6).sum()),
                                     max_change_since_release=float(changed.max()),
                                     new_wet_cells=int(np.count_nonzero(current[released == 0])),
                                     bound_exact=bool(np.array_equal(plane(e, "bound"), bound)),
                                     bound_tracer_exact=bool(np.array_equal(plane(e, "bound_tracer"), bound_tag)))
            assert checkpoints[name]["new_wet_cells"] == 0 and checkpoints[name]["bound_exact"] and checkpoints[name]["bound_tracer_exact"]
            assert abs(checkpoints[name]["canvas_units"] - checkpoints["cross_release"]["canvas_units"]) < max(.001, checkpoints[name]["canvas_units"] * 2e-6)
            assert (checkpoints[name]["changed_amount_cells"] > 0) == (mode == "flow")
    if scale == 1:
        with Engine(doc) as e:
            for a in actions[:2]:
                e.apply(a)
            e.apply(dict(op="wait", seconds=60))
            checkpoints["straight_60"] = snapshot(e, out, "straight_60", rows, mode, scale)
    with (out / f"sections-{mode}-{scale}x.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(("mode", "pixels_per_unit", "checkpoint", "offset_mm", "paint_per_area"))
        w.writerows(rows)
    result = dict(kernel=NATIVE_ID, mode=mode, scale=scale, settings=doc.get("leveling"), checkpoints=checkpoints)
    if scale == 1 and mode == "flow":
        result["pressure_ramp"] = kinematics("pressure-ramp", 1)
        result["turn_and_reversal"] = kinematics("turn-and-reversal", 1)
    (out / f"native-{mode}-{scale}x.json").write_text(json.dumps(result, indent=2, allow_nan=False)+"\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("output", type=Path)
    p.add_argument("--scale", type=int, choices=(1, 2, 4), default=1)
    p.add_argument("--mode", choices=("legacy", "arrested", "flow"), default="flow")
    a = p.parse_args()
    run(a.output, a.scale, a.mode)
