"""Compare ways to paint a shallow curved edge on the authoring trial ground."""

import argparse
import json
from math import cos, pi, sin
from pathlib import Path
import sys

from PIL import Image, ImageDraw, ImageFont

from craft_trials import ROOT, prepare, write_json
from path_poses import timed_path

sys.path.insert(0, str(ROOT / "engine"))
from engine import Engine


CROP = (135, 111, 210, 78)
RAKING = dict(azimuth_deg=240, elevation_deg=45, ambient=0.28)


def charge(brush, color, amount):
    return dict(op="load", brush=brush, color=color, amount=amount,
                tip_fraction=0.88, coat_fraction=0.22)


def stroke(brush, points):
    return dict(op="stroke", brush=brush, points=points)


def arc(rx, ry, start, end, samples, pressure, duration, angle=None):
    phases = [start + (end - start) * i / (samples - 1) for i in range(samples)]
    centerline = [(239 + rx * cos(phase), 150 - ry * sin(phase)) for phase in phases]
    profile = [(0, 0), (0.16, pressure), (0.78, pressure), (1, 0)]
    return timed_path(centerline, duration_ms=duration, pressure=profile, ferrule_deg=angle)


def studies():
    base = [
        charge("fine", "#775a3d", 0.9),
        stroke("fine", arc(69, 24, 0.2, pi - 0.2, 30, 0.53, 560)),
        charge("flat", "#553d30", 0.96),
        stroke("flat", [[0, 174, 148, 0, 90], [85, 188, 149, 0.65, 84],
                        [431, 289, 151, 0.65, 96], [520, 302, 150, 0, 85]]),
    ]
    start, end = pi + 0.4, 2 * pi - 0.37
    loaded = [charge("fine", "#bd9561", 0.78)]
    lifted = loaded.copy()
    for j in range(3):
        a = start + (end - start) * j / 3
        b = start + (end - start) * (j + 1) / 3
        lifted.append(stroke("fine", arc(68, 23.5, a, b, 13, 0.38, 650 / 3)))
    variants = [
        ("fixed", "Fixed ferrule", loaded + [
            stroke("fine", arc(68, 23.5, start, end, 37, 0.38, 650, 90)),
        ]),
        ("following", "Ferrule follows the curve", loaded + [
            stroke("fine", arc(68, 23.5, start, end, 37, 0.38, 650)),
        ]),
        ("lifts", "Separate lifts, one charge", lifted),
        ("quiet", "Muted turn + narrow light", [
            charge("fine", "#785a42", 0.83),
            stroke("fine", arc(68, 23.5, pi + 0.23, 2 * pi - 0.27, 37, 0.33, 720)),
            charge("fine", "#b1885a", 0.38),
            stroke("fine", arc(68, 23.5, pi + 0.80, pi + 1.59, 15, 0.18, 290, 162)),
        ]),
    ]
    return [(key, label, base + actions) for key, label, actions in variants]


def run(output):
    prepare("laundromat", output / "prepared")
    blank = json.loads((output / "prepared" / "blank.json").read_bytes())
    blank["canvas"]["paper"] = "#292329"
    panel = Image.new("RGB", (900, 196), "#231f21")
    draw = ImageDraw.Draw(panel)
    font = ImageFont.load_default(13)
    for i, (key, label, actions) in enumerate(studies()):
        document = dict(blank, actions=actions)
        write_json(output / f"{key}.json", document)
        x = 11 + 222 * i
        with Engine(document) as engine:
            for action in actions:
                engine.apply(action)
            for y, opts in ((24, dict(albedo=True)), (108, dict(light=RAKING))):
                w, h, rgb = engine.pixels(CROP, **opts)
                panel.paste(Image.frombytes("RGB", (w, h), rgb), (x, y))
        draw.text((x, 4), label, font=font, fill="#dbd0c0")
    panel.save(output / "shallow-rims.png")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    run(parser.parse_args().output)
