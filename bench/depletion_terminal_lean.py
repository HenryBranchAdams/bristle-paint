"""Test early and late edge lean at the same endpoint, path and pressure release."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

import numpy as np
from PIL import Image
from scipy.ndimage import label

import contact_audit as audit
from contact_delivery import gesture
from depletion_pressure_order import SAMPLINGS, instrument, oil_fast
from engine import Engine, NATIVE_ID, TRANSFER_KINDS
from lift_gesture_replay import receiver_actions
from material_grid import regrid
from pose_clock import read_path, sample
from second_pull import study
from shoreline_contact import image, read_study
from support_handoff import check_ledger
from wet_tile import ROOT

ARMS = {"straight": None, "early": (0., .35), "late": (.45, .80)}
LEAN = .75


def lift(action, canvas, width, arm, common_ramp):
    path, _, _ = read_path(action["points"], canvas)
    assert all(p[5] == 0 for p in path)
    times = [p[0] for p in path]
    xy = np.array(path)[:, 1:3]
    travel = np.r_[0., np.linalg.norm(np.diff(xy, axis=0), axis=1).cumsum()]
    assert np.all(np.diff(travel) > 0) and travel[-1] > width
    start = travel[-1] - width
    # All arms have the same authored split positions. Redundant knots may
    # still collapse in the renderer, so use refined movement as a check.
    fractions = np.array(sorted({0., 1., *(v for pair in ARMS.values() if pair for v in pair)}))
    knot_times = np.interp(start + fractions * width, travel, times)
    start_pressure = sample(path, times, knot_times[0])[3]
    points = []
    terminal = []
    for t in sorted(set(times) | set(knot_times)):
        pose = list(sample(path, times, t))
        if t >= knot_times[0]:
            u = np.clip((np.interp(t, times, travel) - start) / width, 0, 1)
            if common_ramp:
                pose[3] = float(start_pressure * (1 - u))
            if arm:
                pose[5] = float(LEAN * np.clip((u - arm[0]) / (arm[1] - arm[0]), 0, 1))
            terminal.append(pose[1:3])
        points.append(pose)
    return dict(action, points=points), knot_times[0], np.array(terminal)


def coordinates(x, y, path, width):
    """Project native samples onto the terminal polyline, excluding end caps."""
    best = np.full(np.broadcast_shapes(np.shape(x), np.shape(y)), np.inf)
    along, side, start = np.zeros_like(best), np.zeros_like(best), 0.
    for index, (a, b) in enumerate(zip(path[:-1], path[1:], strict=True)):
        dx, dy = b - a
        length = np.hypot(dx, dy)
        assert length > 1e-8
        ax, ay = x - a[0], y - a[1]
        raw = (ax * dx + ay * dy) / length
        t = np.clip(raw, 0, length)
        distance = (ax - t * dx / length)**2 + (ay - t * dy / length)**2
        use = distance < best
        best = np.where(use, distance, best)
        terminal_caps = ((index == 0) & (raw < 0)) | ((index == len(path)-2) & (raw > length))
        along = np.where(use, (start + np.where(terminal_caps, raw, t)) / width, along)
        side = np.where(use, (-ax * dy + ay * dx) / (length * width), side)
        start += length
    return along, side


def components(mask, valid, along, cell_area):
    """Count separate runs with physical span and area, at two adjacencies."""
    sizes = {}
    for name, structure in (("four", None), ("eight", np.ones((3, 3), dtype=int))):
        groups, count = label(mask, structure=structure)
        in_window = mask & valid
        ids = groups[in_window]
        low, high = np.full(count+1, np.inf), np.full(count+1, -np.inf)
        np.minimum.at(low, ids, along[in_window])
        np.maximum.at(high, ids, along[in_window])
        area = np.bincount(ids, minlength=count+1) * cell_area
        qualified = (high - low >= .15) & (area >= .01)
        sizes[name] = dict(qualifying=int(qualified.sum()), largest_area_mm2=float(area.max()),
                           largest_fraction=float(area.max()/area.sum()) if ids.size else 0.)
    return sizes


def footprint(gain, along, side, cell_area, valid):
    quarters = []
    for low in (0., .25, .50, .75):
        quarter = valid & (along >= low) & (along < low + .25)
        levels = {}
        for name, occupied in (("positive", gain > 0), ("1um", gain >= 1), ("5um", gain >= 5)):
            selected = quarter & occupied
            across = side[selected]
            levels[name] = dict(
                area_mm2=float(selected.sum() * cell_area),
                across_p05_p95_widths=np.quantile(across, (.05, .95)).tolist() if across.size else None,
            )
        quarters.append(levels)
    return dict(quarters=quarters, continuity={
        name: components(mask, valid, along, cell_area)
        for name, mask in (("positive", gain > 0), ("1um", gain >= 1), ("5um", gain >= 5))
    })


def measure(brush, action, start, path, width, crop, step):
    x, y, w, h = crop
    pitch = .2 / brush.pixels_per_unit
    old = np.asarray(brush.surface("amount", crop)).reshape(h, w)
    canvas = brush.config["canvas"]
    full = (0, 0, canvas["width"], canvas["height"])
    contact, transfers, direct = audit.collect(brush, action, full, step)
    stats = brush.stats()
    _, balance = check_ledger(brush)
    shape = (h, w)
    now = np.asarray(brush.surface("amount", crop)).reshape(shape)
    gain = (now - old) * brush.config["canvas"]["ground_map"]["paint_unit_um"]
    yy, xx = np.mgrid[y:y+h, x:x+w]
    along, side = coordinates(xx, yy, path, width)
    terminal = (along >= -1e-8) & (along < 1.) & (abs(side) <= .85)
    firm = contact[(contact["ms"] >= start) & (contact["bearing"] > 0) & (contact["supported"] > 0)]
    t_end = action["points"][-1][0]
    last = firm[firm["ms"] == firm["ms"].max()] if len(firm) else firm
    late = firm[firm["ms"] >= start + .75 * (t_end - start)]
    across = coordinates(late["x"], late["y"], path, width)[1]
    last_side = coordinates(last["x"], last["y"], path, width)[1]
    tail = transfers[transfers["ms"] >= start]
    deposit = tail[(tail["kind"] > 0) & (tail["volume"] > 0)]
    tip = transfers[transfers["kind"] == 1]
    np.testing.assert_allclose(tip["volume"].sum(), direct["volume"].sum(), atol=.002, rtol=0)
    final_rgb = image(brush, crop)
    return dict(
        width_mm=width*pitch, terminal_start_ms=start, terminal_path_px=path.tolist(), crop=crop,
        footprint=footprint(gain, along, side, pitch**2, terminal),
        bearing=dict(last_bearing_ms=float(last["ms"][0]) if len(last) else None,
                      last_bearing_ids=last["hair"].astype(int).tolist(),
                      last_bearing_across=float(np.mean(last_side)) if len(last) else None,
                      late_mean_bearing_across=float(np.mean(across)) if len(late) else None),
        terminal_routes=dict(zip(TRANSFER_KINDS,
                                 np.bincount(tail["kind"], weights=tail["volume"], minlength=len(TRANSFER_KINDS)).tolist())),
        terminal_deposit=float(deposit["volume"].sum()),
        terminal_weighted_deposit_ms=float(np.average(deposit["ms"], weights=deposit["volume"])) if len(deposit) else None,
        terminal_gain_native_units=float(gain[terminal].sum(dtype=float) / (
            brush.config["canvas"]["ground_map"]["paint_unit_um"] * brush.pixels_per_unit**2)),
        prior_paint_fraction=float(np.mean(old[terminal] > 0)),
        last_stroke=stats["last_stroke"], tracer=stats["tracer"],
        after_lift_brush=stats["brushes"]["flat"],
        after_lift_stores=brush.brush_inventory("flat")["stores"], balance_error=balance,
        crop_rgb_sha256=sha256(final_rgb).hexdigest(),
    ), final_rgb, gain


def layout(case):
    if case == "wet":
        doc = oil_fast(read_study(ROOT/"studies/artist-flat.json"))
        doc["actions"] = doc["actions"][:5] + receiver_actions(doc)
        return doc, 4, (176, 0, 160, 166)
    doc = oil_fast(study(.2 if case == "depleted" else .86)[0])
    actions = [gesture(a, .36 if case == "depleted" else .58) for a in doc["actions"][1:]]
    if case == "loaded":
        doc["actions"] = [doc["actions"][0], *actions[:3]]
        return doc, 1, (195, 0, 117, 106)
    next_print = dict(actions[-1], points=[[t, x+293, y, p, r] for t, x, y, p, r in actions[-1]["points"]])
    doc["actions"] = [doc["actions"][0], *actions, next_print]
    return doc, 3, (195, 195, 117, 110)


def digest(brush):
    return sha256(brush.pixels()[2]).hexdigest()


def run(case, output):
    base, index, crop = layout(case)
    results = {}
    for sampling, (ppu, step) in SAMPLINGS.items():
        scale = ppu // 4
        bounds = tuple(v * scale for v in crop)
        doc = regrid(base, ppu)
        width = doc["brushes"]["flat"]
        arms = {}
        rows, details = [], []
        for arm, timing in ARMS.items():
            actions = list(doc["actions"])
            actions[index], start, path = lift(actions[index], doc["canvas"], width, timing, case != "wet")
            with Engine(doc) as brush:
                for action in actions[:index]:
                    brush.apply(action)
                before = digest(brush)
                before_load = brush.stats()["brushes"]["flat"]["load"]
                row, rgb, gain = measure(brush, actions[index], start, path, width, bounds, step)
                after = digest(brush)
                whole = image(brush, (0, 0, doc["canvas"]["width"], doc["canvas"]["height"]))
                rows.append(Image.fromarray(whole).resize((doc["canvas"]["width"]//scale,
                                                           doc["canvas"]["height"]//scale), Image.Resampling.BOX))
                # Shared linear thickness scale, with black reserved for zero
                # or negative gain. Unlike RGB, it has no support-tone signal.
                thickness = Image.fromarray(np.uint8(np.clip(gain * 255 / 8, 0, 255))).convert("RGB")
                detail = Image.new("RGB", (bounds[2]*2, bounds[3]))
                detail.paste(Image.fromarray(rgb), (0, 0))
                detail.paste(thickness, (bounds[2], 0))
                details.append(detail)
                prints = []
                for action in actions[index+1:]:
                    brush.apply(action)
                    stats = brush.stats()
                    _, balance = check_ledger(brush)
                    prints.append(dict(stroke=stats["last_stroke"], tracer=stats["tracer"],
                                       retained=stats["brushes"]["flat"]["load"], balance_error=balance))
                final = digest(brush)
            arms[arm] = dict(**row, before_rgb=before, initial_load=before_load, after_lift_rgb=after,
                             final_rgb=final, prints=prints, action=actions[index])
            if sampling == "50um":
                source = output/f"{case}-{arm}.json"
                source.write_text(json.dumps(dict(doc, actions=actions), separators=(",", ":"))+"\n")
            print(case, sampling, arm, round(row["terminal_deposit"], 3), flush=True)
        straight = np.array(arms["straight"]["action"]["points"])
        for arm in ("early", "late"):
            edited = np.array(arms[arm]["action"]["points"])
            np.testing.assert_array_equal(edited[:, :5], straight[:, :5])
            assert edited[-1, 5] == LEAN
        assert len({arm["before_rgb"] for arm in arms.values()}) == 1
        assert len({arm["initial_load"] for arm in arms.values()}) == 1
        for kind, panels in (("detail", details), ("overview", rows)):
            if kind == "overview" and sampling != "50um":
                continue
            w, h = panels[0].size
            plate = Image.new("RGB", (w, h*len(panels)))
            for i, panel in enumerate(panels):
                plate.paste(panel, (0, i*h))
            plate.save(output/f"{case}-{sampling}-{kind}.png")
        results[sampling] = arms
    return results


def main(output):
    output.mkdir(parents=True, exist_ok=True)
    with instrument():
        results = {case: run(case, output) for case in ("depleted", "loaded", "wet")}
    for case, result in results.items():
        for arm, row in result["50um"].items():
            source = output/f"{case}-{arm}.json"
            lift_revision = len(json.loads(source.read_text())["actions"]) - 2
            for revision, expected in ((None, "final_rgb"), (lift_revision, "after_lift_rgb")):
                suffix = "final" if revision is None else "lift"
                replay = source.with_name(f"{source.stem}-{suffix}.png")
                args = [] if revision is None else ["--at", str(revision)]
                subprocess.run([sys.executable, str(ROOT/"paint.py"), "render", str(source), str(replay), *args],
                               check=True, stdout=subprocess.DEVNULL)
                with Image.open(replay) as rgb:
                    assert sha256(rgb.convert("RGB").tobytes()).hexdigest() == row[expected], (case, arm, revision)
            row["public_render_matches_lift_and_receivers"] = True
    (output/"report.json").write_text(json.dumps(dict(kernel=NATIVE_ID, cases=results), indent=2, allow_nan=False)+"\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    main(parser.parse_args().output.resolve())
