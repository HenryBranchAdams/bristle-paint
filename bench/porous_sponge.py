"""Reproduce the porous sponge panel and a shoreline painting."""
import argparse
import base64
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))
from engine import Engine, ENGINE_ID, NATIVE_ID, png

SPONGE = "sponge"
PROFILE = dict(kind=SPONGE, width=44, depth=26, capacity=155, pattern_seed=1438)
RAKE = dict(azimuth_deg=224, elevation_deg=19, ambient=.36)


def load(color, amount=.8, tracer=0, tool=SPONGE):
    return dict(op="load", tool=tool, color=color, amount=amount, tracer=tracer)


def gesture(*points, tool=SPONGE):
    return dict(op="stroke", tool=tool, points=list(points))


def dab(x, y, pressure=.72, angle=0, tool=SPONGE):
    return gesture([0, x, y, pressure, angle], tool=tool)


def wipe(tool=SPONGE, fraction=1):
    return dict(op="wipe", tool=tool, fraction=fraction)


def panel():
    width, height = 352, 208
    # A shallow raised strip cuts through the same relief/flat control pose.
    heights = [34. if 279 <= x < 286 and 78 <= y < 118 else 0.
               for y in range(height) for x in range(width)]
    ground = dict(sample_id="Synthetic flat coupon with one raised strip", width=width, height=height,
                  pitch_mm=[.05, .05], mm_per_unit=.1, datum_um=0., full_indent_um=500,
                  paint_unit_um=40, height_um_f32le=base64.b64encode(
                      struct.pack(f"<{len(heights)}f", *heights)).decode())
    doc = dict(format="bristle-paint/2",
               canvas=dict(width=width, height=height, paper="#efeadc", support="primed_canvas",
                           pixels_per_unit=2, ground_map=ground),
               brushes=dict(flat=32), open_seconds=12, tools={
                   SPONGE: dict(PROFILE),
                   "pad": dict(kind="pad", width=44, depth=26, capacity=155),
                   "palette": dict(kind="knife", width=60, depth=40, capacity=1500),
               })
    actions = doc["actions"] = []
    marks = {}

    def add(name, *steps):
        actions.extend(steps)
        marks[name] = len(actions)

    def source(y):
        return (load("#406e76", .85, 1, "palette"),
                gesture([0, 38, y, .82, 0], [460, 148, y, .82, 0], tool="palette"),
                wipe("palette"))

    def stamp(name, pose):
        add(name, load("#456438", .82, .65), pose, wipe())

    add("set_source", *source(101), dict(op="wait", seconds=150))
    add("before", *source(164))
    stamp("light", dab(38, 31, .31))
    stamp("compressed", dab(99, 31, .87))
    stamp("rotated", dab(162, 31, .87, 90))
    add("drag", load("#456438", .82, .65),
        gesture([0, 222, 29, .46, -14], [110, 245, 28, .64, -5],
                [229, 268, 30, .59, 12], [320, 286, 36, .32, 24]), wipe())
    stamp("flat_ground", dab(214, 98, .31))
    stamp("raised_ground", dab(282, 98, .31))
    add("set_contact", dab(84, 101, .86))
    add("pickup", dab(84, 164, .85))
    add("carry", dab(186, 164, .84, 20))
    add("clean", wipe())
    add("clean_receiver", dab(234, 164, .84, 20))
    return doc, marks


def pad_control():
    doc, marks = panel()
    doc["actions"] = doc["actions"][:marks["before"]]
    actions = doc["actions"]
    marks = {"source": len(actions)}

    def add(name, *steps):
        actions.extend(steps)
        marks[name] = len(actions)

    add("pad_loaded", gesture([0, 38, 164, 1, 0], [400, 148, 164, 1, 0], tool="pad"))
    # The wet donor nearly fills the pad. Keep the pad's starting load at
    # least as high as the sponge's and match both within .2% of capacity.
    add("pad_matched", wipe("pad", .299), load("#406e76", .7, 1))
    add("pad_print", dab(235, 164, .87, tool="pad"))
    add("sponge_print", dab(291, 164, .87))
    return doc, marks


def painting():
    doc = json.loads((ROOT / "studies" / "artist-flat.json").read_text())
    doc.pop("leveling")
    doc["canvas"]["paper"] = "#a2b6b6"
    doc["brushes"] = {"flat": 124, "bank": 54, "edge": 19, "reed": 8}
    doc["tools"] = {SPONGE: dict(PROFILE, width=33, depth=22, capacity=24)}
    actions = doc["actions"] = []

    def brush(name, color, amount, paths):
        actions.append(dict(op="load", brush=name, color=color, amount=amount,
                            tip_fraction=1, coat_fraction=.15))
        for controls in paths:
            actions.append(dict(op="stroke", brush=name, points=[
                [i * 104, x, y, pressure, angle] for i, (x, y, pressure, angle) in enumerate(controls)]))

    # A pale sky over cool water. The dark headland is strongest on the left,
    # thins toward the bend, and has a quieter reflected mass beneath it.
    brush("flat", "#c1cebf", .78, [
        [(-42, 69, .25, 90), (120, 63, .36, 90), (313, 70, .31, 90), (630, 76, .20, 90)],
        [(-38, 109, .20, 89), (161, 101, .29, 89), (350, 110, .24, 91), (630, 113, .21, 90)],
    ])
    brush("flat", "#678991", .86, [
        [(-55, 207, .39, 89), (103, 214, .32, 92), (277, 195, .31, 92), (625, 201, .39, 90)],
        [(-46, 290, .45, 88), (154, 279, .35, 94), (354, 259, .28, 92), (631, 243, .27, 91)],
    ])
    brush("bank", "#384f56", .85, [
        [(-29, 175, .73, 85), (41, 180, .72, 87), (100, 191, .61, 86), (160, 189, .40, 76),
         (218, 181, .23, 62), (277, 169, .12, 40), (305, 162, 0, 51)],
        [(-25, 143, .74, 91), (44, 150, .68, 82), (89, 160, .71, 71), (145, 173, .49, 64),
         (205, 168, .28, 69), (256, 159, .1, 41), (282, 155, 0, 44)],
    ])
    brush("bank", "#44605b", .83, [
        [(-25, 137, .66, 74), (31, 128, .61, 60), (61, 143, .58, 71), (106, 150, .41, 80),
         (140, 169, .32, 60), (186, 159, .25, 72), (229, 155, .11, 43), (265, 153, 0, 47)],
    ])
    brush("edge", "#a0b2ab", .43, [
        [(111, 211, 0, 20), (142, 208, .26, 51), (205, 202, .25, 51), (289, 188, .1, 25), (353, 187, 0, 40)],
        [(235, 231, 0, 40), (268, 230, .26, 42), (310, 220, .19, 43), (388, 214, 0, 20)],
    ])
    brush("edge", "#516863", .57, [
        [(285, 151, 0, 60), (337, 150, .23, 57), (373, 149, .14, 64), (424, 152, .17, 66),
         (464, 148, .14, 71), (585, 158, .24, 60), (620, 157, .21, 45)],
    ])
    marks = {"block_in": len(actions)}

    def foliage(color, amount, *gestures):
        actions.append(load(color, amount, tracer=1))
        actions.extend(gesture(*points) for points in gestures)

    foliage("#344b41", .84,
            ([0, -7, 124, .54, 31], [95, 8, 115, .72, -16], [205, 26, 124, .47, 53]),
            ([0, 25, 118, .60, 58], [102, 39, 128, .63, 107], [181, 51, 137, .37, 126]),
            ([0, 53, 132, .50, -45], [81, 65, 126, .55, -11], [172, 86, 142, .53, 32]))
    foliage("#3b5446", .79,
            ([0, 62, 139, .58, 18], [91, 81, 141, .51, 53], [221, 103, 154, .31, 19]),
            ([0, 103, 150, .46, -33], [113, 121, 153, .43, -6], [247, 152, 164, .28, 25]),
            ([0, 159, 159, .43, 80], [105, 174, 157, .32, 97], [195, 194, 160, .18, 79]))
    foliage("#647153", .73,
            ([0, 1, 115, .36, 25], [70, 13, 111, .55, 64], [166, 27, 119, .37, 89]),
            ([0, 31, 113, .38, 51], [102, 43, 126, .43, 77], [167, 50, 130, .24, 63]),
            ([0, 62, 125, .42, -4], [111, 79, 136, .42, 38], [208, 95, 141, .30, 17]))
    foliage("#8a8960", .53,
            ([0, 19, 110, .32, 50], [74, 23, 105, .45, 47], [162, 36, 112, .25, 29]),
            ([0, 42, 121, .32, 73], [75, 52, 119, .37, 36], [154, 63, 124, .21, 55]),
            ([0, 73, 131, .33, 14], [74, 81, 134, .38, 12], [160, 94, 141, .25, 18]),
            ([0, 111, 149, .30, 36],), ([0, 145, 155, .29, 43],))
    actions.append(wipe())
    brush("reed", "#a4a472", .25, [
        [(39, 177, .15, 0), (36, 165, .10, 6), (32, 158, 0, 3)],
        [(40, 177, .13, 0), (44, 167, .09, 3), (49, 160, 0, 1)],
        [(58, 180, .14, 0), (65, 168, .08, 11), (71, 164, 0, 8)],
    ])
    marks["painting"] = len(actions)
    return doc, marks


def ledger(engine):
    stats = engine.stats()
    tracer = stats.get("tracer", {})
    canvas_tag = engine.lib.bp_canvas_donor(engine.handle)
    retained_tag = sum(tracer.get("on_brushes", {}).values()) + sum(tracer.get("on_tools", {}).values())
    return dict(
        total=dict(supplied=stats["supplied"],
                   retained=sum(b["load"] for b in stats["brushes"].values()) +
                   sum(t["load"] for t in stats["tools"].values()),
                   canvas=engine.canvas_amount(), discarded=stats["wiped"], error=stats["balance_error"]),
        tagged=dict(supplied=tracer.get("supplied", 0), retained=retained_tag, canvas=canvas_tag,
                    discarded=tracer.get("wiped", 0),
                    error=tracer.get("supplied", 0) - retained_tag - canvas_tag - tracer.get("wiped", 0)),
        sponge=engine.wet_tool_inventory(SPONGE), tools=stats["tools"], transfer=stats["last_stroke"])


def measure(doc, marks, directory):
    report = {}
    entries = []
    labels = {revision: name for name, revision in marks.items()}
    with Engine(doc) as engine:
        for rev, action in enumerate(doc["actions"], 1):
            engine.apply(action)
            state = dict(revision=rev, op=action["op"], **ledger(engine))
            entries.append(state)
            if rev not in labels:
                continue
            name = labels[rev]
            report[name] = state
            if name in ("block_in", "painting", "before", "clean_receiver", "sponge_print"):
                (directory / f"{name}.png").write_bytes(png(engine.pixels(albedo=True)))
            if name in ("before", "clean_receiver", "sponge_print"):
                (directory / f"{name}-relief.png").write_bytes(png(engine.pixels(light=RAKE)))
    return dict(engine=ENGINE_ID, kernel=NATIVE_ID, marks=report, entries=entries)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--painting", action="store_true")
    modes.add_argument("--pad-control", action="store_true")
    args = parser.parse_args()
    directory = args.directory
    directory.mkdir(parents=True, exist_ok=True)
    if args.painting:
        doc, marks = painting()
    elif args.pad_control:
        doc, marks = pad_control()
    else:
        doc, marks = panel()
    (directory / "study.json").write_text(json.dumps(doc) + "\n")
    (directory / "revisions.json").write_text(json.dumps(marks, indent=2) + "\n")
    report = measure(doc, marks, directory)
    (directory / "measurements.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
