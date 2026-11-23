"""Compare four ferrule orientations on the same native curved highlight."""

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


CROP = (119, 65, 215, 132)
CENTERLINE = [(144, 166), (151, 150), (162, 136), (176, 121), (192, 110), (211, 101),
              (230, 97), (251, 98), (269, 106), (285, 118), (300, 136), (309, 153)]
RAKING = dict(azimuth_deg=245, elevation_deg=24, ambient=0.53)
THRESHOLD = 0.02


def study_actions():
    undercoat = [
        dict(op="load", brush="wide", color="#497361", amount=0.93, tip_fraction=0.92,
             coat_fraction=0.25),
        dict(op="stroke", brush="wide", points=timed_path(
            CENTERLINE, duration_ms=650, pressure=[(0, 0.2), (0.12, 0.72), (0.83, 0.7), (1, 0.24)],
        )),
        dict(op="wait", seconds=10),
        dict(op="load", brush="fine", color="#e4d6a7", amount=0.78, range=[0.15, 0.76],
             feather=0.07, tip_fraction=0.94, coat_fraction=0.18, tracer=1),
    ]
    cases = (
        ("following", "Broad face follows", {}),
        ("fixed", "Absolute angle 90°", dict(ferrule_deg=90)),
        ("negative", "Following offset −60°", dict(ferrule_offset_deg=-60)),
        ("positive", "Following offset +60°", dict(ferrule_offset_deg=60)),
    )
    for key, label, pose in cases:
        points = timed_path(CENTERLINE, duration_ms=500,
                            pressure=[(0, 0), (0.14, 0.34), (0.64, 0.34), (0.91, 0.13), (1, 0)],
                            lean=0.2, **pose)
        yield key, label, undercoat + [dict(op="stroke", brush="fine", points=points)]


def run(output):
    prepare("laundromat", output / "prepared")
    blank = json.loads((output / "prepared" / "blank.json").read_bytes())
    blank["canvas"]["paper"] = "#435049"
    sheet = Image.new("RGB", (912, 308), "#282527")
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.load_default(13)
    results = {}
    for i, (key, label, actions) in enumerate(study_actions()):
        document = dict(blank, actions=actions)
        write_json(output / f"{key}.json", document)
        x = 12 + 224 * i
        draw.text((x, 10), label, font=font, fill="#e9dfda")
        with Engine(document) as engine:
            for action in actions:
                engine.apply(action)
            for y, opts in ((32, dict(albedo=True)), (173, dict(light=RAKING))):
                w, h, rgb = engine.pixels(CROP, **opts)
                sheet.paste(Image.frombytes("RGB", (w, h), rgb), (x, y))
            tracer = np.asarray(engine.surface("tracer", CROP), dtype=np.float64)
            results[key] = {
                "sites_above_tracer_threshold": int(np.count_nonzero(tracer > THRESHOLD)),
                "tracer_volume_in_native_units": float(tracer.sum() / engine.pixels_per_unit**2),
            }
    sheet.save(output / "following-contact.png")
    write_json(output / "measurements.json", {
        "crop_xywh": CROP, "tracer_density_threshold": THRESHOLD, "arms": results,
    })


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    run(parser.parse_args().output)
