"""Generate matched-load flat-brush studies and measure the native material fields."""

import argparse
from base64 import b64encode
import ctypes as ct
import json
from math import cos, pi
from pathlib import Path
import struct
import sys

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))
from engine import BRUSH_PROFILES, ENGINE_ID, NATIVE_ID, Engine

WIDTH = 40
PROFILES = ("default", *BRUSH_PROFILES)
RAKE = dict(azimuth_deg=315, elevation_deg=23, ambient=.57)


def study(width=320, height=260, paper="#ded2b9"):
    nx, ny = width // 10, height // 10
    samples = [7 * cos(x * pi / 3) * cos(y * pi / 4) for y in range(ny) for x in range(nx)]
    ground = dict(sample_id="Brush profile synthetic prepared-canvas proxy",
                  width=nx, height=ny, pitch_mm=[1, 1], mm_per_unit=.2, datum_um=0,
                  full_indent_um=500, paint_unit_um=40,
                  height_um_f32le=b64encode(struct.pack(f"<{nx * ny}f", *samples)).decode())
    return dict(format="bristle-paint/2", seed=2026, open_seconds=8,
                canvas=dict(width=width, height=height, pixels_per_unit=2, paper=paper,
                            support="primed_canvas", ground_map=ground),
                brushes=dict(flat=WIDTH, bank=36),
                charge_calibration=dict(base_density_mg_per_mm3=1.2),
                wet_rework=dict(full_contact_depth=.75, pickup_layers="workable",
                                drying_clock="deposition", contact_boundary="lift_off"))


def load(color, units, tracer=0, brush="flat"):
    # At 0.2 mm/unit and 40 µm/unit, 1.2 mg/mm³ gives 0.00192 mg/native unit.
    return dict(op="load", brush=brush, color=color, mass_mg=.00192 * units,
                tip_fraction=1, tracer=tracer)


def stroke(*points, brush="flat"):
    return dict(op="stroke", brush=brush, points=[list(point) for point in points])


def pull(x0, y, x1, p):
    return stroke((0, x0, y, p, 90), (390, x1, y, p, 90), (418, x1 + 3, y, 0, 90))


def wipe(brush="flat"):
    return dict(op="wipe", brush=brush)


def panel(profile):
    doc = study()
    if profile != "default":
        doc["brush_profiles"] = {"flat": profile}
    actions = {
        "load-pressure": load("#425d62", 130),
        "pressure": stroke((0, 22, 31, .25, 90), (155, 84, 31, .25, 90),
                           (175, 93, 31, .52, 90), (320, 161, 31, .52, 90),
                           (340, 170, 31, .79, 90), (520, 257, 31, .79, 90),
                           (555, 271, 31, 0, 90)),
        "discard-pressure": wipe(),
    }
    for kind, y in (("fresh", 108), ("set", 208)):
        actions["load-bank-" + kind] = load("#276292", 270, 1, "bank")
        actions["bank-" + kind] = stroke((0, 102, y-36, .79, 0), (270, 102, y+35, .79, 0),
                                          (300, 102, y+39, 0, 0), brush="bank")
        actions["discard-bank-" + kind] = wipe("bank")
        if kind == "set":
            actions["set-wait"] = dict(op="wait", seconds=105)
        actions["load-cross-" + kind] = load("#bd6042", 130)
        actions["cross-" + kind] = pull(22, y, 184, .76)
        actions["first-print-" + kind] = pull(215, y-22, 282, .49)
        actions["second-print-" + kind] = pull(215, y+22, 282, .49)
        actions["discard-cross-" + kind] = wipe()
    doc["actions"] = list(actions.values())
    return doc, list(actions)


def reversal(profile, lifted):
    doc = study()
    if profile != "default":
        doc["brush_profiles"] = {"flat": profile}
    press = 0 if lifted else .65
    doc["actions"] = [
        load("#276292", 130, 1),
        stroke((0, 123, 113, .12, 90), (55, 127, 113, .72, 90),
               (200, 133, 113, .72, 90), (240, 133, 113, press, 90),
               (278, 133, 113, press, 90), (294, 133, 113, .65, 90),
               (460, 123, 113, .65, 90), (510, 119, 113, 0, 90)),
        pull(170, 90, 253, .43), pull(170, 140, 253, .43), wipe(),
    ]
    return doc


def ledger(engine):
    weighed = engine.weigh()
    def volumes(entry):
        unit = weighed["unit_volume_mm3"] * weighed["base_density_mg_per_mm3"]
        return dict(total=entry["total_mg"]/unit, tagged=entry["donor_mg"]/unit)
    states = {name: volumes(weighed[key]) for name, key in
              (("supplied", "supplied"), ("canvas", "on_canvas"), ("discarded", "wiped"),
               ("residual", "balance_error"))}
    states["retained"] = {name: volumes(entry) for name, entry in weighed["brushes"].items()}
    for component, error in states["residual"].items():
        assert abs(error) <= max(.001, 1e-6 * states["supplied"][component]), states
    return states


def image(engine, relief=False):
    width, height, rgb = engine.pixels(albedo=not relief, light=RAKE if relief else None)
    return Image.frombytes("RGB", (width, height), rgb)


def capacity(engine):
    state = (ct.c_double * 20)()
    engine.lib.bp_stats(engine.handle, engine.brushes["flat"], state)
    return dict(hairs=int(state[6]), internal=state[1])


def run_panel(doc, labels):
    report = {}
    with Engine(doc) as engine:
        for label, action in zip(labels, doc["actions"], strict=True):
            engine.apply(action)
            stats = engine.stats()
            report[label] = dict(ledger=ledger(engine), transfer=stats["last_stroke"],
                                 tagged_pickup=stats.get("tracer", {}).get("last_picked_up", 0),
                                 tagged_deposition=stats.get("tracer", {}).get("last_deposited", 0))
            if label.startswith("load-"):
                stores = engine.brush_inventory(action["brush"])["stores"]
                report[label]["accessible_tip"] = stores["tip"]["native_volume"]
            if label == "pressure":
                film = np.array(engine.surface("free_surface_um")) - np.array(engine.surface("ground_um"))
                amount = np.array(engine.surface("amount"))
                np.testing.assert_allclose(film, amount * 40, rtol=1e-6, atol=1e-5)
                coverage = (film.reshape(engine.height, engine.width) > 2)
                report[label]["sections"] = [dict(
                    painted_fraction=float(coverage[7:56, x:x+26].mean()),
                    mean_projected_width_px=float(coverage[7:56, x:x+26].sum(axis=0).mean()),
                    mean_crossings=float(np.count_nonzero(np.diff(coverage[7:56, x:x+26], axis=0)) / 26))
                    for x in (39, 117, 201)]
        return dict(capacity=capacity(engine), stages=report), image(engine), image(engine, True)


def run_return(doc):
    stages = []
    with Engine(doc) as engine:
        for action in doc["actions"]:
            engine.apply(action)
            tracer = engine.stats()["tracer"]
            stages.append(dict(ledger=ledger(engine), picked=tracer["last_picked_up"],
                               deposited=tracer["last_deposited"]))
        return stages, image(engine).crop((93, 65, 267, 165))


def sheet(columns, path):
    width, height = columns[0][1].size
    plate = Image.new("RGB", (len(columns) * (width + 8) + 8, height + 34), "#f3eee4")
    draw = ImageDraw.Draw(plate)
    for i, (label, panel_image) in enumerate(columns):
        x = 8 + i * (width + 8)
        draw.text((x, 7), label, fill="#332d27")
        plate.paste(panel_image, (x, 26))
    plate.save(path)


def run(out):
    out.mkdir(parents=True, exist_ok=True)
    report = dict(engine=ENGINE_ID, kernel=NATIVE_ID, profiles={})
    color, relief, returns = [], [], []
    for profile in PROFILES:
        doc, labels = panel(profile)
        (out / (profile + ".json")).write_text(json.dumps(doc, indent=2) + "\n")
        row, rgb, raking = run_panel(doc, labels)
        color.append((profile, rgb))
        relief.append((profile, raking))
        for lifted in (False, True):
            kind = "lifted" if lifted else "pressed"
            row[kind], rgb = run_return(reversal(profile, lifted))
            returns.append((profile + " " + kind, rgb))
        report["profiles"][profile] = row
    sheet(color, out / "panel-color.png")
    sheet(relief, out / "panel-relief.png")
    sheet(returns, out / "return-color.png")
    (out / "measurements.json").write_text(json.dumps(report, indent=2) + "\n")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    run(parser.parse_args().out)
