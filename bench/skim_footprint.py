"""Separate transverse skim footprint from local delivery on a depleted flat."""

import argparse
from copy import deepcopy
import ctypes as ct
import hashlib
import json

import numpy as np
from PIL import Image, ImageDraw

from contact_delivery import CASES, extend_body, gesture, start
from dwell_delivery import OUT as DWELL, intervention
from engine import TRANSFER_KINDS
from flick_loading import stocks
from live_squeeze import EVENT
from oil_sheet_reference import color_chroma, metrics, sample_phase, strip
from relief_displacement import kernel
from second_pull import image_at, study
from support_handoff import check_ledger
from wet_tile import Engine, NATIVE_ID, ROOT, save
from wipe_delivery import frame, inventory

OUT = ROOT / "outputs/paint-physics/evidence/skim-footprint"
NARROWING = .65
HOOKS = [
    ("struct Engine {", "struct Engine {\n    float skim_footprint_narrowing=0.f, skim_dose_gain=1.f;"),
    ("        float tip_across = radius * (1.f - .67f * stripe);", """        float original_across = radius * (1.f - .67f * stripe);
        float light_contact = ease((.50f - pressure) / .32f) * (1.f - peel);
        float change = skim_footprint_narrowing * light_contact;
        float tip_across = original_across * (1.f - change);"""),
    ("tip_across * (ux * ferrule_y - uy * ferrule_x)",
     "original_across * (ux * ferrule_y - uy * ferrule_x)"),
    ("        EllipticFootprint tip_area, pickup_area, sheet_area, flank_area;", """        EllipticFootprint tip_area, pickup_area, sheet_area, flank_area, original_area;
        if (integrate_footprint && change != 0 && stripe == 0)
            original_area = EllipticFootprint::oriented(tip_along, original_across, ux, uy, half_dx, half_dy);"""),
    ("pickup_shape = stripe == 0 && !separate_pickup ? shape : pickup_norm *",
     """float unchanged_shape = shape;
                    if (change != 0 && stripe == 0) {
                        float across = (ux * ry - uy * rx) / original_across;
                        unchanged_shape = (integrate_footprint ? original_area.mean<false>(rx, ry, pitch)
                                              : std::max(0.f, 1.f - dx * dx - across * across)) * pickup_norm;
                    }
                    pickup_shape = stripe == 0 && !separate_pickup ? unchanged_shape : pickup_norm *"""),
    ("                if (skim > 0) {\n                    // At light pressure", """                if (change > 0 && skim_dose_gain != 1.f)
                    demand *= 1.f + light_contact * (skim_dose_gain - 1.f);
                if (skim > 0) {
                    // At light pressure"""),
]
ABI = """
extern "C" void skim_footprint_trial(Engine *e, float narrowing, float gain) {
    e->skim_footprint_narrowing=narrowing;
    e->skim_dose_gain=gain;
}
"""
FINE_MOVEMENT = [
    ("std::ceil(sweep / .72)", "std::ceil(sweep / .36)"),
    ("std::ceil(travel / .78f)", "std::ceil(travel / .39f)"),
]


def first_dose(doc, command, wipe, target, gain):
    with Engine(doc) as brush:
        brush.lib.skim_footprint_trial(brush.handle, NARROWING, gain)
        start(brush, doc["actions"][0], wipe, target)
        brush.apply(command)
        return brush.stats()["last_stroke"]["deposited"]


def matched_gain(doc, command, wipe, target, expected):
    def close(amount):
        return abs(amount - expected) <= .001 * expected

    raw = first_dose(doc, command, wipe, target, 1.)
    if close(raw):
        return 1.
    low, high = 0., 16.
    if not first_dose(doc, command, wipe, target, low) <= expected <= first_dose(doc, command, wipe, target, high):
        return None
    for _ in range(17):
        gain = (low + high) / 2.
        actual = first_dose(doc, command, wipe, target, gain)
        if close(actual):
            return gain
        if actual < expected:
            low = gain
        else:
            high = gain
    return None


def observe(brush, action, extent):
    tape = []
    brush.apply(action, transfer_sink=lambda block: tape.append(bytes(block)))
    events = np.frombuffer(b"".join(tape), EVENT)
    receipt = brush.stats()
    last = receipt["last_stroke"]
    changed = events["kind"] > 0
    tracer = receipt["tracer"]
    np.testing.assert_allclose([events["volume"][changed].sum(), events["donor"][changed].sum()],
                               [last["deposited"], tracer["last_deposited"]], atol=.002, rtol=0)
    _, balance = check_ledger(brush)
    knots = action["points"]
    phases = np.searchsorted([knots[1][0] + 1e-6, knots[-2][0] + 1e-6], events["ms"])
    totals = {}
    for i, phase in enumerate(("entry", "body", "lift")):
        selected = phases == i
        totals[phase] = dict(zip(TRANSFER_KINDS, np.bincount(events["kind"][selected],
                             weights=events["volume"][selected], minlength=len(TRANSFER_KINDS)).tolist()))
    rect = (0, 0, extent, 100)
    rgb = image_at(brush, rect).copy()
    depth = np.asarray(brush.surface("amount", rect)).reshape(100, extent)
    depth = depth * brush.config["canvas"]["ground_map"]["paint_unit_um"]
    return dict(gross=last["deposited"], displaced=last["displaced_volume"], balance=balance,
                routes_by_phase=totals, rgb_sha256=hashlib.sha256(rgb).hexdigest()), rgb, depth


def run(doc, action, prints, wipe, target, pressure, narrowing, gain, extent):
    with Engine(doc) as brush:
        brush.lib.skim_footprint_trial(brush.handle, narrowing, gain)
        start(brush, doc["actions"][0], wipe, target)
        initial = inventory(frame(brush), slice(None))
        result, rgb, depth = observe(brush, action, extent)
        stops = [inventory(frame(brush), slice(None))]
        followup = []
        for command in prints:
            brush.apply(gesture(command, pressure))
            _, balance = check_ledger(brush)
            followup.append(dict(deposit=brush.stats()["last_stroke"]["deposited"], balance=balance))
            stops.append(inventory(frame(brush), slice(None)))
        return dict(initial=initial, stores_after=stops, followup=followup, **result), rgb, depth


def summarize(record, rgb, depth, span, width, scale):
    band, _ = strip(color_chroma(rgb, 2), span, [50, 50], width)
    record["color"] = metrics(band, span, width, scale)
    for name, values in record["color"].items():
        left, right = values["x"]
        heights = depth[14:86, left:right]
        values.update(bare=float((heights == 0).mean()), above_5_um=float((heights >= 5.).mean()),
                      depth_p99_um=float(np.percentile(heights, 99)))


def plate(pictures, extent, target):
    figure = Image.new("RGB", (extent, 3 * 156), "#faf8f4")
    draw = ImageDraw.Draw(figure)
    for index, (wipe, _) in enumerate(CASES):
        stock, trial = (Image.fromarray(pictures[(wipe, arm)][0]) for arm in ("stock", "matched"))
        top = index * 156
        draw.text((3, top + 2), f"{wipe}   Stock (top) and narrower skim at matched dose (bottom)", fill="black")
        for j, mark in enumerate((stock, trial)):
            y = top + 17 + 67 * j
            figure.paste(mark.crop((0, 17, extent, 83)), (0, y))
    figure.save(target)


def main(fine):
    baseline = json.loads((DWELL / "comparison.json").read_text())
    previous = json.loads((OUT / "comparison.json").read_text()) if fine else None
    assert baseline["kernel"] == NATIVE_ID and (not fine or previous["kernel"] == NATIVE_ID)
    OUT.mkdir(parents=True, exist_ok=True)
    rows = []
    with kernel(ABI, [*HOOKS, *(FINE_MOVEMENT if fine else [])]) as lib:
        lib.skim_footprint_trial.argtypes = (ct.c_void_p, ct.c_float, ct.c_float)
        lib.skim_footprint_trial.restype = None
        for support in ("prepared", "smooth"):
            doc, _ = study(.86, support)
            prints = deepcopy(doc["actions"][2:4])
            extend_body(doc)
            stroke = doc["actions"][1]
            span = [round(stroke["points"][i][1]) for i in (0, -1)]
            extent = span[-1] + 26
            with Engine(doc) as brush:
                brush.apply(dict(doc["actions"][0], amount=.2))
                target = stocks(brush).sum()
            measurements = {}
            for wipe, pressure in CASES:
                action, *_ = intervention(stroke, pressure, "unchanged")
                settings = [("stock", 0., 1.), ("narrowed", NARROWING, 1.)]
                for arm, narrowing, gain in settings:
                    measurement = run(doc, action, prints, wipe, target, pressure, narrowing, gain, extent)
                    measurements[(wipe, arm)] = measurement
                gross = measurements[(wipe, "stock")][0]["gross"]
                if fine:
                    gain = next(r["dose_gain"] for r in previous["rows"] if (r["support"], r["wipe"], r["arm"])
                                == (support, wipe, "matched"))
                else:
                    expected = next(r for r in baseline["rows"] if (r["support"], r["wipe"], r["intervention"])
                                    == (support, wipe, "unchanged"))
                    assert gross == expected["gross"], (support, wipe, gross, expected["gross"])
                    gain = matched_gain(doc, action, wipe, target, gross)
                assert gain is not None, (support, wipe, "dose bracket failed")
                matched = measurements[(wipe, "narrowed")] if gain == 1. else run(
                    doc, action, prints, wipe, target, pressure, NARROWING, gain, extent)
                measurements[(wipe, "matched")] = (dict(matched[0], dose_gain=gain), *matched[1:])
            width = doc["brushes"]["flat"]
            loaded = measurements[("Loaded", "stock")][1]
            band, _ = strip(color_chroma(loaded, 2), span, [50, 50], width)
            scale = float(np.quantile(sample_phase(band, span, "body")[0], .95))
            for (wipe, arm), (row, rgb, depth) in measurements.items():
                summarize(row, rgb, depth, span, width, scale)
                rows.append(dict(dose_gain=1., support=support, wipe=wipe, arm=arm) | row)
            if not fine:
                pictures = {key: (item[1], item[2]) for key, item in measurements.items()}
                plate(pictures, extent, OUT / f"{support}.png")
            print(support, "fine" if fine else "standard", flush=True)
    save(OUT / ("fine.json" if fine else "comparison.json"),
         dict(kernel=NATIVE_ID, transverse_narrowing=NARROWING, material_pitch_um=50, fine_movement=fine, rows=rows))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fine", action="store_true", help="halve the movement and stamp steps with the original gains")
    main(parser.parse_args().fine)
