"""Six flat-brush experiments using the public headless engine and its measurement format."""
import argparse
import csv
import json
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "agent"))
from engine import Engine, NATIVE_ID, png
from paint import measure
from references import profile_metrics

MM_PER_UNIT = .2
ORIGIN_X, CENTER_Y = 50, 136


def read_study(name, scale=1, seed=2026):
    doc = json.loads((ROOT / "agent/studies" / (name + ".json")).read_text())
    doc["seed"] = seed
    doc["canvas"]["pixels_per_unit"] = scale
    for key in ("width", "height"):
        doc["canvas"][key] *= scale
    doc["brushes"] = {name: w * scale for name, w in doc["brushes"].items()}
    for action in doc["actions"]:
        for point in action.get("points", []):
            point[1] *= scale
            point[2] *= scale
    return doc


def plane(engine, name):
    return np.asarray(engine.surface(name)).reshape(engine.height, engine.width)


def total(arr, scale):
    return float(arr.sum(dtype=np.float64) / scale**2)


def slice_at(amount, along_mm, scale):
    # Cell values are area averages with centers at i + 0.5 in raster coordinates.
    x = (ORIGIN_X + along_mm / MM_PER_UNIT) * scale - .5
    j = int(np.floor(x))
    profile = (1 - (x - j)) * amount[:, j] + (x - j) * amount[:, j + 1]
    y = ((np.arange(len(profile)) + .5) / scale - CENTER_Y) * MM_PER_UNIT
    grid = np.arange(-300, 301) * .05
    return grid, np.interp(grid, y, profile)


def span_90(grid, line):
    edges = np.concatenate(([grid[0] - .025], grid + .025))
    cdf = np.concatenate(([0.], np.cumsum(line, dtype=np.float64)))
    if cdf[-1] <= 0:
        return None
    ends = np.interp((.05, .95), cdf / cdf[-1], edges)
    return float(ends[1] - ends[0])


def straight(scale, seed, rows):
    doc = read_study("straight-and-crossing", scale, seed)
    with Engine(doc) as engine:
        for action in doc["actions"][:2]:
            engine.apply(action)
        amount = plane(engine, "amount")
        volume = total(amount, scale)
        stats = engine.stats()
        assert np.isclose(volume, engine.canvas_amount(), rtol=1e-6)
        assert abs(volume - stats["on_paper"]) < 1e-4 * volume
        along = ((np.arange(engine.width) + .5) / scale - ORIGIN_X) * MM_PER_UNIT
        by_x = amount.sum(axis=0, dtype=np.float64)
        cdf = np.cumsum(by_x) / by_x.sum()
        positions = [np.interp(f, cdf, along) for f in (.5, .9)]
        sections = {}
        for at in (10, 75, 140):
            grid, trace = slice_at(amount, at, scale)
            inside = np.abs(grid) <= 5
            sections[at] = dict(**profile_metrics(grid[inside], trace[inside]),
                                center_90pct_volume_width_mm=span_90(grid, trace),
                                peak_depth=float(trace.max()))
            rows.extend((seed, scale, at, f"{x:.2f}", f"{y:.9g}") for x, y in zip(grid, trace))
        return dict(scale=scale, seed=seed, deposited_units=volume, supplied_units=stats["supplied"],
                    material_balance_error=stats["balance_error"], hairs=stats["brushes"]["flat"]["hairs"],
                    volume_at_50pct_mm=positions[0], volume_at_90pct_mm=positions[1],
                    volume_in_last_50mm_fraction=float(by_x[along >= 100].sum() / by_x.sum()),
                    sections=sections)


def kinematics(name, out):
    doc = read_study(name, 2)
    path = doc["actions"][1]["points"]
    records = []
    with Engine(doc) as engine:
        engine.apply(doc["actions"][0])
        def observe(ms):
            pressed, bridging, cx, cy, xmin, ymin, xmax, ymax = engine.contact("flat")
            x, y, pressure = (np.interp(ms, [p[0] for p in path], [p[k] for p in path]) for k in (1, 2, 3))
            factor = MM_PER_UNIT / 2
            records.append(dict(stroke_ms=ms, handle_x_mm=x * factor, handle_y_mm=y * factor,
                                pressure=pressure, pressed_tips=pressed, bridge_only_tips=bridging,
                                tip_width_y_mm=None if cy is None else (ymax - ymin) * factor,
                                center_x_mm=None if cx is None else cx * factor,
                                center_y_mm=None if cy is None else cy * factor,
                                offset_mm=None if cx is None else np.hypot(cx - x, cy - y) * factor))
        engine.apply(doc["actions"][1], observer=observe, interval_ms=20)
    with (out / (name + ".csv")).open("w", newline="") as file:
        w = csv.DictWriter(file, fieldnames=records[0].keys())
        w.writeheader()
        w.writerows(records)
    query = (0, 750, 1500, 2250, 3000) if name == "pressure-ramp" else (1200, 1300, 1750, 1850, 2200)
    return dict(samples=len(records), maximum_pressed_tips=max(r["pressed_tips"] for r in records),
                maximum_bridge_only_tips=max(r["bridge_only_tips"] for r in records),
                selected=[min(records, key=lambda r: abs(r["stroke_ms"]-t)) for t in query])


def crossing(out):
    doc = read_study("straight-and-crossing", 2)
    results, volumes = {}, {}
    for label, color, load, wait in (("fresh_blue", "#2847a4", 1, 0), ("fresh_red", "#ad382b", 1, 0),
                                     ("aged", "#2847a4", 1, 720), ("blank", "#2847a4", 0, 0)):
        with Engine(doc) as engine:
            source = dict(doc["actions"][0], color=color, amount=load)
            for action in (source, *doc["actions"][1:3], {"op": "wait", "seconds": wait}):
                engine.apply(action)
            before = plane(engine, "amount")
            before_img = np.frombuffer(engine.pixels()[2], np.uint8).reshape(engine.height, engine.width, 3)
            engine.apply(doc["actions"][3])
            after = plane(engine, "amount")
            after_img = np.frombuffer(engine.pixels()[2], np.uint8).reshape(before_img.shape)
            stats = engine.stats()
            empty = before == 0
            results[label] = dict(picked_up_units=stats["last_stroke"]["picked_up"],
                                  redeposited_units=stats["last_stroke"]["deposited"],
                                  printed_on_initially_bare_units=total(after[empty], 2),
                                  inventory_change_units=total(after - before, 2),
                                  changed_bare_cells=int(np.any(before_img[empty] != after_img[empty], axis=1).sum()),
                                  balance_error=stats["balance_error"])
            assert abs(total(after, 2) - stats["on_paper"]) < max(.001, stats["on_paper"] * 1e-4)
            volumes[label] = after
            if label == "fresh_blue":
                (out / "wet-crossing.png").write_bytes(png(engine.pixels()))
    assert np.array_equal(volumes["fresh_blue"], volumes["fresh_red"])
    assert results["fresh_blue"]["printed_on_initially_bare_units"] > 0
    assert results["aged"]["picked_up_units"] == results["blank"]["picked_up_units"] == 0
    results["recolor_same_amount_every_cell"] = True
    return results


def rest():
    doc = read_study("straight-and-crossing", 2)
    with Engine(doc) as engine:
        for a in doc["actions"][:2]:
            engine.apply(a)
        amount, image = plane(engine, "amount"), engine.pixels()[2]
        result = {}
        previous = 0
        for delay in (0, 60, 600):
            engine.apply(dict(op="wait", seconds=delay - previous))
            previous = delay
            mobile = plane(engine, "mobile")
            assert np.min(mobile) >= 0 and np.all(mobile <= amount + 2e-6)
            result[delay] = dict(mobile_units=total(mobile, 2),
                                 changed_amount_cells=int(np.count_nonzero(plane(engine, "amount") != amount)),
                                 rgb_identical=engine.pixels()[2] == image)
        assert all(row["changed_amount_cells"] == 0 and row["rgb_identical"] for row in result.values())
        assert result[0]["mobile_units"] > result[60]["mobile_units"] > result[600]["mobile_units"]
    return result


def main(out):
    out.mkdir(parents=True, exist_ok=True)
    rows, sweeps = [], []
    for seed, scale in ((2026, 1), (2026, 2), (2026, 4), (2027, 4), (2028, 4)):
        sweeps.append(straight(scale, seed, rows))
    with (out / "engine-profiles.csv").open("w", newline="") as file:
        w = csv.writer(file)
        w.writerow(("seed", "pixels_per_unit", "along_stroke_mm", "cross_stroke_mm", "amount_per_area"))
        w.writerows(rows)
    doc = read_study("straight-and-crossing", 2)
    measure(doc, out / "straight-material.zip", through=2, trace_ms=50)
    results = dict(kernel=NATIVE_ID, mm_per_material_unit=MM_PER_UNIT, straight_and_depletion=sweeps,
                   pressure=kinematics("pressure-ramp", out), turn=kinematics("turn-and-reversal", out),
                   wet_crossing=crossing(out), undisturbed=rest())
    (out / "engine-results.json").write_text(json.dumps(results, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    main(parser.parse_args().output)
