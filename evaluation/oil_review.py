"""Replay the studio flat on two filmed endings, the third cobalt pull and a lemon rind."""
import json
from pathlib import Path
import sys

import numpy as np
from PIL import Image, ImageDraw
from native_cases import save

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "bench"))
import oil_lift
from engine import Engine, ENGINE_ID
from paint import oil_starter
from lift_transfers import trace_lift


VISIBILITY_THRESHOLD = .12


def coverage(signal, mask):
    # One unit is the photographed body-to-ground color difference.
    return float(np.mean(signal[mask] > VISIBILITY_THRESHOLD))


def journal(name):
    with (ROOT / "paintings" / name / "gestures.jsonl").open() as stream:
        for line in stream:
            action = json.loads(line)
            action.pop("id", None)
            action.pop("preview", None)
            yield action


def thickness(brush, rect):
    _, _, w, h = rect
    unit = brush.config["canvas"]["ground_map"]["paint_unit_um"]
    return np.array(brush.surface("amount", rect), dtype=float).reshape(h, w) * unit


def photograph(brush, rect, **options):
    width, height, data = brush.pixels(rect, **options)
    return Image.frombytes("RGB", (width, height), data)


def cobalt():
    # Measure the added film, even if a previous pull overlaps this lane.
    lane = (0, 208, 600, 92)
    actions = list(journal("one-brushload"))
    if actions[-1]["op"] != "stroke":
        raise ValueError("the cobalt fixture must end with its third pull")
    with Engine(oil_starter()) as brush:
        for action in actions[:-1]:
            brush.apply(action)
        before = thickness(brush, lane)
        start = brush.canvas_amount()
        brush.apply(actions[-1])
        added = thickness(brush, lane) - before
        return photograph(brush, lane, albedo=True), dict(
            approach_um=float(added[:, 330:390].mean()), patch_um=float(added[:, 390:450].mean()),
            third_pull_mm3=(brush.canvas_amount() - start) * brush.volume_unit_mm3,
            left_on_brush_mm3=brush.brush_inventory("flat")["total"]["volume_mm3"])


def lemon():
    rind = (211, 105, 52, 26)
    with Engine(oil_starter()) as brush:
        for action in journal("lemon-in-blue"):
            brush.apply(action)
        lamp = dict(azimuth_deg=215, elevation_deg=32, ambient=.5)
        image = photograph(brush, (99, 52, 399, 175), light=lamp)
        def luminance(azimuth):
            rgb = photograph(brush, rind, light=dict(lamp, azimuth_deg=azimuth))
            return np.asarray(rgb) @ [.2126, .7152, .0722]
        rms = float(np.sqrt(np.mean((luminance(215) - luminance(35))**2)))
        return image, dict(rind_median_um=float(np.median(thickness(brush, rind))),
                           opposite_light_rms_srgb=rms)


def run(output, *, trace_transfers=False):
    output.mkdir(parents=True, exist_ok=False)
    marks = list(oil_lift.registered_flicks())
    metrics = dict(engine=ENGINE_ID, flicks={})
    board = Image.new("RGB", (868, 524), "#faf8f1")
    draw = ImageDraw.Draw(board)
    ink = "#272b26"

    def caption(x, y, text, size=16):
        draw.text((x,y), text, font_size=size, fill=ink)

    caption(18, 12, "The studio oil flat", 26)
    caption(18, 59, "Filmed oil")
    caption(230, 59, "Current brush")
    caption(447, 59, "Lemon in Blue  /  rind and cloth")
    baseline = {}
    for row, flick in enumerate(marks[:2]):
        baseline[flick.number] = trace_lift(flick, VISIBILITY_THRESHOLD) if trace_transfers else flick.replay()
        rgb, change, _, _ = baseline[flick.number]
        mask = flick.areas["terminal"]
        seen = coverage(flick.observed, mask)
        native = coverage(flick.contrast(change), mask)
        metrics["flicks"][flick.number] = dict(observed_terminal_coverage=seen, native_terminal_coverage=native)
        y = 88 + row*210
        board.paste(flick.photo, (18, y))
        board.paste(Image.fromarray(rgb), (230, y))
        caption(18, y+173, f"Mark {flick.number}   {seen:.1%} covered")
        caption(230, y+173, f"{native:.1%} covered")
    print("Replaying the cobalt pulls and the 74-stroke lemon …", flush=True)
    blue, metrics["cobalt"] = cobalt()
    fruit, metrics["lemon"] = lemon()
    board.paste(fruit, (447, 88))
    caption(447, 278, f"Median rind thickness   {metrics['lemon']['rind_median_um']:.0f} microns")
    caption(447, 335, "Third cobalt pull  /  one starting load")
    blue.thumbnail((399, 90))
    board.paste(blue, (447, 370))
    c = metrics["cobalt"]
    caption(447, 452, f"Approach   {c['approach_um']:.2f} microns      Late patch   {c['patch_um']:.2f} microns")
    caption(18, 498, "Coverage measures visible paint in the last third of each filmed lift.", 14)
    board.save(output / "oil-review.png")
    save(output / "oil-review.json", metrics)
    print(output / "oil-review.png", flush=True)
    return marks, baseline
