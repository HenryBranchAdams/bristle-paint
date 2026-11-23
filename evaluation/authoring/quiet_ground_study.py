"""Compare the same quiet painted field over two ground colors and after wet joins."""

import argparse
import json
from pathlib import Path
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from craft_trials import ROOT, prepare, write_json
from path_poses import timed_path

sys.path.insert(0, str(ROOT / "engine"))
from engine import Engine


CROP = (117, 92, 225, 127)
RAKE = dict(azimuth_deg=245, elevation_deg=24, ambient=0.53)


def paint_field():
    profile = [(0, 0), (0.14, 0.64), (0.80, 0.62), (1, 0)]
    shades = ("#465262", "#434e5c", "#434d59", "#485461", "#43505d")
    actions = []
    for i, color in enumerate(shades):
        x = 148 + i * 38
        path = [(x-8, 58), (x-9, 95), (x-4, 148), (x+5, 204), (x+2, 249)]
        actions.extend([
            dict(op="load", brush="wide", color=color, amount=0.89, tip_fraction=0.9,
                 coat_fraction=0.22, mode="replace"),
            dict(op="stroke", brush="wide",
                 points=timed_path(path, duration_ms=790, pressure=profile)),
        ])
    return actions


def wet_joins():
    actions = []
    profile = [(0, 0), (0.15, 0.32), (0.73, 0.30), (1, 0)]
    for x, y in ((163, 7), (203, -4), (239, 3), (277, 6)):
        path = [(x-12, 78+y), (x-6, 114+y), (x+1, 158+y), (x+11, 207+y), (x+16, 235+y)]
        actions.extend([
            dict(op="wipe", brush="soft"),
            dict(op="stroke", brush="soft",
                 points=timed_path(path, duration_ms=465, pressure=profile, lean=0.17)),
        ])
    return actions


def run(output):
    prepared = output / "prepared"
    prepare("laundromat", prepared)
    blank = json.loads((prepared / "blank.json").read_bytes())
    base = paint_field()
    cases = (
        ("light", "Light ground", "#f1e9d9", base),
        ("tone", "Toned ground", "#485562", base),
        ("wet", "Toned ground with wet joins", "#485562", base + wet_joins()),
    )
    panel = Image.new("RGB", (711, 293), "#252129")
    draw = ImageDraw.Draw(panel)
    font = ImageFont.load_default(13)
    heights, contrast = [], {}
    for i, (key, label, tone, actions) in enumerate(cases):
        study = dict(blank, canvas=dict(blank["canvas"], paper=tone), actions=actions)
        write_json(output / f"{key}.json", study)
        with Engine(study) as engine:
            for action in actions:
                engine.apply(action)
            x = 10 + i * 235
            draw.text((x, 8), label, fill="#e5ded4", font=font)
            for y, options in ((26, dict(albedo=True)), (159, dict(light=RAKE))):
                w, h, rgb = engine.pixels(CROP, **options)
                panel.paste(Image.frombytes("RGB", (w, h), rgb), (x, y))
            heights.append(np.asarray(engine.surface("free_surface_um", CROP)))
            w, h, rgb = engine.pixels(CROP, albedo=True)
            albedo = np.frombuffer(rgb, np.uint8).reshape(h, w, 3)
            display_value = albedo[10:-10, 20:-20].mean(axis=-1)
            contrast[key] = float(np.abs(np.diff(display_value, axis=1)).mean())
    panel.save(output / "quiet-fields.png")
    write_json(output / "receipt.json", {
        "crop_xywh": CROP,
        "mean_absolute_adjacent_x_step_average_rgb_on_inset_crop": contrast,
        "native_height_exact_when_only_ground_color_changes": np.array_equal(heights[0], heights[1]),
        "sites_with_height_change_after_wet_joins": int(np.count_nonzero(heights[1] != heights[2])),
    })


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    run(parser.parse_args().output)
