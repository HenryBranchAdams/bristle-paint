"""Measure native setup, painting and rendering on a fixed set of gestures.

Run python3 scripts/benchmark_paint.py [--case dense | study.json.gz | journal.sqlite].
The default detail case puts 240 fine strokes on a 1920 × 1080 oil panel.
The dense case crosses six wet Winton bands with six filbert strokes on
a 288 × 160 panel, reusing the paint on the brush for every second pass.
The output digests and engine ID make before/after runs comparable.
"""

import argparse
from hashlib import sha256
import json
from pathlib import Path
from statistics import median
import sys
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from bristle_paint.brush_path import smooth_centerline, timed_path
from bristle_paint.engine import ENGINE_ID, Engine, binding
from bristle_paint.painting import open_painting, studio_document


def oil_panel(**setup):
    doc = studio_document(setup)
    doc["canvas"]["pixels_per_unit"] = 1
    doc["canvas"]["ground_map"]["mm_per_unit"] = .05
    return doc


def detail_panel():
    doc = oil_panel(canvas=dict(width=1920, height=1080), brushes=dict(tip=2),
                    brush_heads=dict(tip="round-v3"))
    colors = ("#1b4332", "#f39e38", "#214484", "#918472")
    actions = []
    for i in range(240):
        x = 4 + int(i * 145.7) % 1908
        y = 4 + int(i * 84.3) % 1070
        if i % 3 != 2:
            actions.append(dict(op="load", brush="tip", color=colors[i % 4], amount=.73, tracer=i % 2))
        actions.append(dict(op="stroke", brush="tip", points=[
            [0, x, y, .09, 0], [26, x + 1.6, y + .6, .62, 0], [50, x + 4, y + 2, .05, 0]]))
    doc["actions"] = actions
    return doc


def dense_panel():
    doc = oil_panel(canvas=dict(width=288, height=160), palette="winton-v1",
                    brushes=dict(flat=40, tip=22), brush_heads=dict(flat="oil-flat-v4", tip="filbert-v1"))
    actions = doc["actions"]
    colors = (dict(blue=4, white=1), dict(blue=1, white=3), dict(white=4, yellow=1),
              dict(yellow=3, red=1), dict(red=3, umber=1), dict(blue=2, umber=1))
    # Sample the same smooth paths as Panel.stroke before starting the timer.
    for i, color in enumerate(colors):
        y = 15 + i * 26
        path = [(-8, y + 7), (84, y - 8), (187, y + 4), (296, y - 5)]
        if i % 2:
            path.reverse()
        points = timed_path(smooth_centerline(path), duration_ms=600,
                            pressure=[(0, .61), (.25, .89), (.8, .79), (1, .53)])
        actions.append(dict(op="load", brush="flat", color=color, amount=.94))
        actions.append(dict(op="stroke", brush="flat", points=points))
    for i in range(6):
        x = 14 + i * 42
        path = [(x, 150), (x + 14, 96), (x + 42, 62), (x + 52, 9)]
        points = timed_path(smooth_centerline(path), duration_ms=320,
                            pressure=[(0, .34), (.5, .8), (1, .02)], lean=.26)
        if i % 2 == 0:
            actions.append(dict(op="load", brush="tip", color=dict(white=3, yellow=1), amount=.35))
        actions.append(dict(op="stroke", brush="tip", points=points))
    return doc


def measure(doc):
    start = perf_counter()
    with Engine(doc) as engine:
        ready = perf_counter()
        for action in doc.get("actions", []):
            engine.apply(action)
        painted = perf_counter()
        rgb = engine.pixels()[2]
        rendered = perf_counter()
        # Read back material outside the timed region. A change in paint
        # distribution need not be visible under the current light.
        material = sha256(engine.pixels(albedo=True)[2])
        for plane in ("amount", "mobile", "bound"):
            material.update(engine.surface(plane))
        for brush in sorted(engine.brushes):
            material.update(engine.hair_states(brush))
    return (ready - start, painted - ready, rendered - painted), (sha256(rgb).hexdigest(), material.hexdigest())


def main():
    cases = {"detail": detail_panel, "dense": dense_panel}
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("source", nargs="?", type=Path)
    source.add_argument("--case", choices=cases, default="detail", help="built-in workload (default: detail)")
    parser.add_argument("--runs", type=int, default=3, help="timed runs after one warm-up")
    args = parser.parse_args()
    if args.runs < 1:
        parser.error("--runs must be positive")
    binding()
    doc = open_painting(args.source).document if args.source else cases[args.case]()
    _, reference = measure(doc)
    times = []
    for _ in range(args.runs):
        timing, result = measure(doc)
        if result != reference:
            raise RuntimeError("inconsistent paint or rendered pixels across repetitions")
        times.append(timing)
    labels = ("setup", "paint", "render")
    seconds = {key: round(median(values), 6) for key, values in zip(labels, zip(*times))}
    print(json.dumps(dict(engine=ENGINE_ID, source=str(args.source) if args.source else args.case,
                          actions=len(doc.get("actions", [])), runs=args.runs, median_seconds=seconds,
                          rgb_sha256=reference[0], material_sha256=reference[1]), indent=2))


if __name__ == "__main__":
    main()
