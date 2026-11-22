"""Paint a tidal sill and isolate a single matched blade gesture."""
import argparse
import json
from pathlib import Path

from blade_profiles import Engine, RAKE, balance, document, load, png, stroke, wipe


def flat(brush, color, path, amount=.94):
    return [
        dict(op="load", brush=brush, color=color, amount=amount),
        dict(op="stroke", brush=brush, points=[
            [i * 170, x, y, pressure, angle] for i, (x, y, pressure, angle) in enumerate(path)]),
        dict(op="wipe", brush=brush),
    ]


def block_in(profile):
    doc = document(profile, 236, 146)
    doc["canvas"]["paper"] = "#bbae9d"
    doc["brushes"] = {"wide": 74, "flat": 36, "small": 6}
    doc["tools"]["blade"].update(width=32, capacity=270)

    # The pale right sky recedes toward the mouth of the inlet. The near
    # dark headland descends to the left and the tidal water opens rightward.
    masses = [
        ("wide", "#777d90", [(-32, 10, .82, 90), (64, 11, .85, 90), (151, 13, .82, 91), (266, 16, .62, 90)]),
        ("wide", "#b59b8e", [(-34, 40, .65, 90), (52, 39, .82, 89), (153, 36, .82, 91), (270, 37, .76, 90)]),
        ("wide", "#516b77", [(-28, 92, .91, 90), (76, 90, .88, 90), (151, 81, .79, 90), (266, 80, .84, 90)]),
        ("wide", "#283c4c", [(-34, 130, .93, 90), (59, 135, .87, 90), (158, 135, .86, 88), (267, 139, .8, 90)]),
        ("flat", "#454653", [(-19, 59, .91, 75), (21, 54, .93, 90), (59, 61, .92, 111),
                              (91, 67, .83, 99), (123, 75, .62, 107), (144, 77, 0, 90)]),
        ("flat", "#343943", [(-18, 72, .96, 75), (22, 71, .97, 96), (60, 78, .93, 109),
                              (94, 82, .76, 95), (124, 87, 0, 95)]),
        ("flat", "#51606b", [(252, 59, .9, 90), (216, 60, .83, 88), (181, 67, .53, 87), (160, 70, 0, 90)]),
        ("flat", "#8d8588", [(124, 28, 0, 91), (154, 28, .40, 88), (205, 26, .62, 88), (253, 24, .59, 95)]),
        ("flat", "#6c7f87", [(256, 104, .79, 91), (196, 103, .84, 90), (156, 102, .63, 90),
                              (110, 104, .77, 102), (58, 111, .68, 101), (17, 119, 0, 100)]),
        ("flat", "#3d5965", [(-8, 122, .86, 88), (58, 120, .92, 89), (101, 117, .79, 84),
                              (146, 114, .58, 82), (179, 111, 0, 90)]),
    ]
    doc["actions"] = [action for brush, color, points in masses for action in flat(brush, color, points)]
    return doc


def passage(profile, preview):
    doc = block_in(profile)
    with Engine(doc) as engine:
        for action in doc["actions"]:
            engine.apply(action)
        preview.write_bytes(png(engine.pixels(albedo=True)))
    doc["actions"] += [dict(op="wait", seconds=52)]
    after = len(doc["actions"])
    doc["actions"] += [
        load("blade", "#caa580", .85, 1),
        stroke("blade", [[0, 42, 115, 0, 79, .22], [70, 58, 111, .82, 79, .22],
                         [185, 96, 106, .88, 81, .21], [315, 139, 102, .89, 85, .16],
                         [410, 174, 101, .58, 90, .30], [475, 195, 100, 0, 92, .44]]),
        wipe("blade"),
    ]
    for color, points in [
        ("#ac9e91", [(167, 95, 0, 88), (174, 95, .46, 90), (185, 94, .43, 93), (201, 94, 0, 92)]),
        ("#879397", [(150, 122, 0, 87), (165, 121, .52, 90), (188, 119, .37, 94), (200, 119, 0, 92)]),
        ("#3c515c", [(17, 131, 0, 84), (37, 129, .49, 82), (59, 127, .65, 84), (80, 125, 0, 88)]),
        ("#777f83", [(166, 73, 0, 85), (181, 72, .42, 94), (204, 69, .52, 96), (229, 67, 0, 92)]),
    ]:
        doc["actions"] += flat("small", color, points, .72)
    return doc, after


def run(out):
    out.mkdir(parents=True, exist_ok=True)
    for profile in ("card", "knife"):
        doc, after = passage(profile, out / f"{profile}-block-in.png")
        (out / f"{profile}.json").write_text(json.dumps(doc, indent=2) + "\n")
        rows = {}
        with Engine(doc) as engine:
            for index, action in enumerate(doc["actions"], 1):
                engine.apply(action)
                if index in (after + 2, after + 3, len(doc["actions"])):
                    tracer = engine.surface("tracer")
                    rows[index] = dict(**balance(engine), tagged_sites=sum(v > .01 for v in tracer))
            (out / f"{profile}-rgb.png").write_bytes(png(engine.pixels(albedo=True)))
            (out / f"{profile}-relief.png").write_bytes(png(engine.pixels(light=RAKE)))
        (out / f"{profile}-balance.json").write_text(json.dumps(dict(after=after, checkpoints=rows), indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    run(parser.parse_args().output)
