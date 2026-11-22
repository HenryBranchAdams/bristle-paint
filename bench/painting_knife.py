"""Generate and measure the native painting-knife panel from the repository root."""
import argparse
from base64 import b64encode
from hashlib import sha256
import json
from math import cos, pi
from pathlib import Path
import shutil
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))

from engine import ENGINE_ID, NATIVE_ID, Engine, png


SIZE = (160, 150)
RAKE = dict(azimuth_deg=315, elevation_deg=23, ambient=.57)


def load(color, tracer=0):
    return dict(op="load", tool="knife", color=color, amount=.85, tracer=tracer)


def wipe():
    return dict(op="wipe", tool="knife", fraction=1)


def stroke(*points):
    return dict(op="stroke", tool="knife", points=[list(point) for point in points])


def pull(x0, y, x1, force=.84, lean=0, duration=320):
    return stroke((0, x0, y, force, 90, lean), (duration, x1, y, force, 90, lean))


def panel():
    # Low-amplitude ridges cross the upper-right lane. Everywhere else the
    # ground is flat, including the paired fresh and set coupons.
    samples = [
        18 * cos(x * pi / 6) * cos(y * pi / 8) if x >= 4 and y < 5 else 0
        for y in range(15) for x in range(16)
    ]
    ground = dict(sample_id="Synthetic knife panel, corrugated swatch and smooth coupons",
                  width=16, height=15, pitch_mm=[1, 1], mm_per_unit=.2, datum_um=0,
                  full_indent_um=500, paint_unit_um=40,
                  height_um_f32le=b64encode(struct.pack("<240f", *samples)).decode())
    doc = dict(format="bristle-paint/2", seed=2026, open_seconds=4,
               canvas=dict(width=SIZE[0], height=SIZE[1], pixels_per_unit=2,
                           support="primed_canvas", paper="#e8dbca", ground_map=ground),
               brushes=dict(flat=24), tools=dict(knife=dict(kind="knife", width=24, depth=14, capacity=150)),
               wet_rework=dict(full_contact_depth=.75, pickup_layers="workable", drying_clock="deposition",
                               contact_boundary="lift_off"))
    actions = [
        ("load-set-control", load("#467477")), ("set-control-bed", pull(88, 122, 140)),
        ("clean-before-undercoat", wipe()), ("load-undercoat", load("#294a69", 1)),
        ("undercoat", pull(18, 94, 69)), ("clean-before-set", wipe()),
        ("set", dict(op="wait", seconds=52)),
        ("load-face", load("#bf7356")), ("face", pull(18, 21, 64)), ("clean-face", wipe()),
        ("load-light-edge", load("#bf7356")), ("light-edge", pull(96, 21, 142, .42, .72)),
        ("clean-light-edge", wipe()),
        ("load-crossing-blue", load("#317b91", 1)), ("crossing-blue", pull(18, 57, 52)),
        ("clean-crossing-blue", wipe()), ("load-crossing-red", load("#bb6147")),
        ("crossing-red", pull(54, 57, 82)), ("clean-before-crossing", wipe()),
        ("crossing", pull(14, 57, 85, .98, .95)),
        ("carry", pull(101, 57, 141, .8)), ("discard-carry", wipe()),
        ("load-fresh-upper", load("#deaa65")), ("fresh-upper", pull(18, 94, 69)),
        ("clean-before-scrape", wipe()), ("scrape", pull(69, 94, 18, .99, -.99, 520)),
        ("clean-scrape", wipe()), ("set-control", pull(140, 122, 88, .99, -.99, 520)),
    ]
    doc["actions"] = [action for _, action in actions]
    return doc, [label for label, _ in actions]


def return_control(lifted, *, straight=False):
    doc, _ = panel()
    # Hold the outward face for both controls, then turn the edge into the
    # same painted track. Keep the charge and the same action in both cases.
    path = [(0, 30, 84, .86, 90, 0), (130, 42, 84, .86, 90, 0),
            (156, 42, 84, 0 if lifted else .86, 90, -.93),
            (188, 42, 84, 0 if lifted else .86, 90, -.93),
            (216, 42, 84, .95, 90, -.93), (346, 54 if straight else 30, 84, .95, 90, -.93)]
    doc["actions"] = [load("#396b87", 1), stroke(*path), pull(84, 84, 122), wipe()]
    return doc


def crop_summary(engine, crop):
    free = engine.surface("free_surface_um", crop)
    ground = engine.surface("ground_um", crop)
    tracer = engine.surface("tracer", crop)
    paint = [z - base for z, base in zip(free, ground, strict=True)]
    return dict(painted_pixels=sum(z > 1 for z in paint), mean_paint_um=sum(paint) / len(paint),
                peak_paint_um=max(paint), donor=sum(tracer) / engine.pixels_per_unit**2)


def measured(engine, crop):
    stats = engine.stats()
    tracer = stats["tracer"]
    donor_error = (tracer["supplied"] - tracer["wiped"]
                   - engine.lib.bp_canvas_donor(engine.handle)
                   - sum(tracer["on_brushes"].values()) - sum(tracer["on_tools"].values()))
    return dict(**crop_summary(engine, crop), stats=stats, donor_error=donor_error)


def run(out):
    out.mkdir(parents=True, exist_ok=True)
    doc, labels = panel()
    (out / "panel.json").write_text(json.dumps(doc, indent=2) + "\n")
    checkpoints = {
        "set": (24, 87, 39, 14),
        "face": (12, 8, 64, 27),
        "light-edge": (88, 8, 64, 27),
        "crossing-red": (9, 43, 82, 28),
        "crossing": (9, 43, 82, 28),
        "carry": (93, 43, 57, 28),
        "fresh-upper": (24, 87, 39, 14),
        "scrape": (24, 87, 39, 14),
        "clean-scrape": (84, 105, 65, 34),
        "set-control": (84, 105, 65, 34),
    }
    rows = {}
    comparison = {}
    crossing_before = None
    with Engine(doc) as eng:
        for label, action in zip(labels, doc["actions"], strict=True):
            eng.apply(action)
            if label in checkpoints:
                crop = checkpoints[label]
                rgb = eng.pixels(crop, albedo=True)[2]
                rows[label] = dict(**measured(eng, crop),
                                   rgb_sha256=sha256(rgb).hexdigest(),
                                   height_sha256=sha256(eng.surface("free_surface_um", crop).tobytes()).hexdigest())
                if label == "crossing-red":
                    crossing_before = eng.surface("free_surface_um", crop)
                if label == "crossing":
                    crossing_after = eng.surface("free_surface_um", crop)
                    gains = [b - a for a, b in zip(crossing_before, crossing_after, strict=True)]
                    rows[label]["ridge_gain_um"] = max(gains)
                    rows[label]["ridge_pixels_over_quarter_um"] = sum(gain > .25 for gain in gains)
                if label in ("set", "fresh-upper", "scrape"):
                    comparison[label] = rgb
        albedo = eng.pixels(albedo=True)
        (out / "panel.png").write_bytes(png(albedo))
        (out / "panel-rake.png").write_bytes(png(eng.pixels(light=RAKE)))
    for label in ("fresh-upper", "scrape"):
        rows[label]["rgb_distance_from_set_undercoat"] = sum(
            abs(a - b) for a, b in zip(comparison["set"], comparison[label], strict=True)
        )
    for name in ("pressed", "lifted", "straight"):
        doc = return_control(name == "lifted", straight=name == "straight")
        (out / (name + ".json")).write_text(json.dumps(doc, indent=2) + "\n")
        with Engine(doc) as eng:
            eng.apply(doc["actions"][0])
            eng.apply(doc["actions"][1])
            rows[name] = measured(eng, (18, 68, 38, 33))
            eng.apply(doc["actions"][2])
            rows[name]["receiver"] = crop_summary(eng, (76, 68, 54, 33))
    data = dict(engine=ENGINE_ID, kernel=NATIVE_ID, rows=rows)
    (out / "measurements.json").write_text(json.dumps(data, indent=2) + "\n")


def refine(out):
    # Change only the movement subdivision, with an isolated kernel identity.
    # This keeps the same material pitch, pose times and contact coefficients.
    source = "std::ceil(sweep/.72)"
    with TemporaryDirectory(prefix="bristle-knife-refinement-") as path:
        trial = Path(path)
        shutil.copytree(ROOT / "engine", trial / "engine", ignore=shutil.ignore_patterns("bin", "__pycache__"))
        script = trial / "bench" / Path(__file__).name
        script.parent.mkdir()
        shutil.copyfile(__file__, script)
        sampler = trial / "engine" / "src" / "wet_tool_engine.inc"
        content = sampler.read_text()
        if content.count(source) != 1:
            raise RuntimeError("could not locate the knife movement step")
        sampler.write_text(content.replace(source, "std::ceil(sweep/.36)"))
        subprocess.run([sys.executable, str(script), str(out.resolve())], check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--refine", action="store_true", help="halve the movement step in an isolated build")
    args = parser.parse_args()
    (refine if args.refine else run)(args.output)
