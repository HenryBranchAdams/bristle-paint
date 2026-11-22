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


def painting():
    doc = json.loads((ROOT / "studies" / "artist-flat.json").read_text())
    doc.pop("leveling")
    doc["canvas"]["paper"] = "#a2b6b6"
    doc["brushes"] = {"flat": 124, "bank": 54, "edge": 19, "reed": 9}
    doc["tools"] = {SPONGE: dict(PROFILE, width=67, depth=41, capacity=90)}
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

    actions.extend([load("#263e37", .85),
                    gesture([0, -5, 129, .54, 10], [115, 27, 118, .61, 34], [220, 58, 130, .52, 57]),
                    dab(63, 132, .57, 68), dab(84, 145, .56, 20), dab(112, 155, .52, 58),
                    load("#4b6341", .83),
                    gesture([0, 2, 118, .48, 20], [96, 28, 107, .66, 43], [190, 53, 124, .45, 58]),
                    dab(79, 127, .53, 47), dab(104, 147, .46, -16),
                    gesture([0, 126, 150, .31, 17], [127, 153, 154, .45, 13],
                            [230, 168, 156, .3, -16]),
                    load("#768054", .74), dab(26, 105, .39, 18), dab(47, 119, .36, 43),
                    dab(83, 130, .37, 62), dab(122, 146, .30, 26), wipe()])
    brush("reed", "#a4a472", .69, [
        [(34, 178, .4, 0), (29, 157, .36, 6), (24, 148, 0, 3)],
        [(36, 177, .42, 0), (40, 161, .31, 3), (46, 153, 0, 1)],
        [(54, 180, .43, 0), (61, 164, .28, 11), (67, 160, 0, 8)],
        [(190, 170, .29, 0), (186, 154, .3, 11), (184, 148, 0, 8)],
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
        sponge=engine.wet_tool_inventory(SPONGE), transfer=stats["last_stroke"])


def measure(doc, marks, directory):
    report = {}
    with Engine(doc) as engine:
        for rev, action in enumerate(doc["actions"], 1):
            engine.apply(action)
            for name, revision in marks.items():
                if rev == revision:
                    report[name] = dict(revision=revision, **ledger(engine))
                    if name in ("block_in", "painting", "before", "clean_receiver"):
                        (directory / f"{name}.png").write_bytes(png(engine.pixels()))
                    if name in ("before", "clean_receiver"):
                        (directory / f"{name}-relief.png").write_bytes(png(engine.pixels(light=RAKE)))
    return dict(engine=ENGINE_ID, kernel=NATIVE_ID, marks=report)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--painting", action="store_true")
    args = parser.parse_args()
    directory = args.directory
    directory.mkdir(parents=True, exist_ok=True)
    doc, marks = painting() if args.painting else panel()
    (directory / "study.json").write_text(json.dumps(doc) + "\n")
    report = measure(doc, marks, directory)
    (directory / "measurements.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
