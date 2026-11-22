"""Generate and measure the mapped-ground wiping pad panel."""
import argparse
import json
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))
from engine import Engine, png
PAD = "pad"
RAKE = dict(azimuth_deg=220, elevation_deg=22, ambient=.4)
WINDOWS = dict(dab=(132, 36, 24, 14), ground=(270, 36, 55, 14),
               underlayer=(270, 109, 55, 12), set=(270, 182, 55, 14),
               receiver=(564, 177, 20, 26))


def paint(color, y, *, amount=0.68, tracer=0):
    return [
        dict(op="load", color=color, amount=amount, tracer=tracer, tip_fraction=1, coat_fraction=.15),
        dict(op="stroke", points=[
            [0, 48, y, 0, 90], [95, 85, y, .73, 90],
            [1030, 500, y, .73, 90], [1130, 546, y, 0, 90],
        ]),
        dict(op="wipe"),
    ]


def wipe_path(x0, x1, y, pressure=.9):
    return dict(op="stroke", tool=PAD, points=[
        [0, x0, y, pressure, 90],
        [540, x1, y, pressure, 90],
    ])


def clean():
    return dict(op="wipe", tool=PAD, fraction=1)


def panel():
    doc = json.loads((ROOT / "studies" / "artist-flat.json").read_text())
    # Keep the saved 50 µm ground and physical height calibration. Disable
    # capillary leveling so a matched before/after isolates tool contact.
    doc.pop("leveling")
    doc["open_seconds"] = 12
    doc["tools"] = {PAD: dict(kind="pad", width=38, depth=22, capacity=95)}
    actions = doc["actions"] = []
    marks = {}

    def add(name, *steps):
        actions.extend(steps)
        marks[name] = len(actions)

    add("lower", *paint("#244b67", 115), *paint("#95462b", 189), dict(op="wait", seconds=150))
    add("before", *paint("#913b29", 43, amount=.36, tracer=1),
        *paint("#d49c43", 115, amount=.39, tracer=1),
        *paint("#913b29", 255, tracer=1))
    add("dab", dict(op="stroke", tool=PAD, points=[[0, 144, 43, .32, 90]]))
    add("light_ground_wipe", clean(), wipe_path(244, 344, 43))
    add("wet_over_set", clean(), wipe_path(242, 342, 115, .98))
    add("set_control", clean(), wipe_path(242, 342, 189, .98))
    add("loaded", wipe_path(80, 440, 255, .98))
    add("loaded_receiver", dict(op="stroke", tool=PAD, points=[[0, 574, 190, .85, 90]]))
    add("cleaned", clean())
    add("clean_receiver", dict(op="stroke", tool=PAD, points=[[0, 574, 111, .85, 90]]))
    add("repaint", dict(op="load", color="#e7c27f", amount=.50),
        dict(op="stroke", points=[[0, 260, 115, .16, 90], [380, 331, 111, .42, 90]]))
    return doc, marks


def measure(doc, marks, directory):
    report = {}
    names = {revision: name for name, revision in marks.items()}
    with Engine(doc) as engine:
        for revision, action in enumerate(doc["actions"], 1):
            engine.apply(action)
            if revision not in names:
                continue
            name = names[revision]
            means = {}
            for window, crop in WINDOWS.items():
                height = engine.surface("free_surface_um", crop)
                means[window] = sum(height) / len(height)
            report[name] = dict(revision=revision, mean_free_surface_um=means, **engine.stats())
            (directory / f"{name}.png").write_bytes(png(engine.pixels()))
            if name in ("before", "wet_over_set", "repaint"):
                (directory / f"{name}-raking.png").write_bytes(png(engine.pixels(light=RAKE)))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--study-only", action="store_true")
    args = parser.parse_args()
    args.directory.mkdir(parents=True, exist_ok=True)
    doc, marks = panel()
    (args.directory / "study.json").write_text(json.dumps(doc) + "\n")
    (args.directory / "revisions.json").write_text(json.dumps(marks, indent=2) + "\n")
    if not args.study_only:
        report = measure(doc, marks, args.directory)
        (args.directory / "measurements.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
