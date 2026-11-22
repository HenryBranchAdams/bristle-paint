"""Paint a tidal headland and preserve the chosen strokes as native replay."""

import argparse
import json
from pathlib import Path

from brush_profiles import Engine, image, ledger, load, stroke, study, wipe


def gesture(brush, coords):
    return stroke(*[(i*80, *pose) for i, pose in enumerate(coords)], brush=brush)


def block_in():
    doc = study(420, 260, "#7b8590")
    doc["brushes"] = dict(flat=106, soft=40, firm=40)
    doc["brush_profiles"] = {"soft": "compliant-dense-v1", "firm": "firm-sparse-v1"}
    actions = []

    def mass(color, amount, *paths):
        actions.extend([wipe(), dict(op="load", brush="flat", color=color, amount=amount,
                                     tip_fraction=.7, coat_fraction=.16)])
        actions.extend(gesture("flat", path) for path in paths)

    # The pale sky opens over the left inlet. Cool water sits below it.
    mass("#a6abb1", .69,
         [(-15,53,.58,81),(86,32,.76,85),(202,22,.75,90),(319,28,.68,90),(424,36,0,90)],
         [(-15,90,.48,85),(85,58,.67,80),(200,49,.72,85),(322,60,.65,105),(436,79,0,105)])
    mass("#dfc5a5", .52,
         [(-11,108,.49,85),(71,90,.56,82),(145,78,.54,86),(231,69,.38,92),(303,63,0,92)])
    mass("#687e89", .67,
         [(-18,149,.55,83),(76,138,.68,88),(178,128,.62,91),(303,125,.56,92),(439,127,0,90)],
         [(-18,207,.58,85),(81,191,.7,86),(191,172,.67,93),(308,161,.54,96),(439,156,0,90)],
         [(-15,259,.7,78),(106,237,.75,81),(210,211,.61,85),(335,197,.54,92),(443,192,0,93)])
    # A low headland enters from the right. The foreground bank runs diagonally down to the inlet.
    mass("#535d63", .51,
         [(441,100,.39,83),(371,104,.53,77),(311,112,.43,76),(259,118,.29,87),(228,121,0,96)])
    mass("#353e47", .74,
         [(436,198,.72,65),(381,204,.77,61),(335,224,.68,65),(281,245,.62,69),(238,269,0,77)],
         [(444,248,.77,82),(390,242,.8,85),(327,251,.7,72),(288,277,0,70)])
    mass("#655b50", .48,
         [(435,179,.37,51),(390,193,.52,64),(341,211,.47,69),(313,219,.23,73),(285,235,0,72)])
    doc["actions"] = actions
    return doc


def accents():
    actions = []
    for tint, path in (
        ("#dec6a2", [(11,117,.52,83),(69,114,.53,83),(120,114,.54,89),(167,111,.39,89),(203,108,0,91)]),
        ("#b9b4a1", [(100,129,.52,84),(149,128,.56,81),(216,124,.52,87),(266,120,.33,92),(296,114,0,88)]),
        ("#c6bea7", [(25,168,.42,83),(76,158,.53,79),(129,155,.49,84),(171,151,0,91)]),
    ):
        actions.extend((wipe("soft"), load(tint, 170, brush="soft"), gesture("soft", path)))
    # Short rising gestures leave separated gold stems against the shaded rock.
    for tint, path in (
        ("#dba454", [(326,235,.51,18),(314,216,.58,17),(313,198,.31,6),(304,183,0,9)]),
        ("#b88354", [(355,242,.57,9),(347,222,.55,10),(343,198,.39,6),(346,181,0,12)]),
        ("#c8934f", [(392,216,.54,-8),(379,192,.59,-4),(374,177,.37,3),(367,159,0,9)]),
        ("#e8bf77", [(417,209,.49,6),(413,183,.52,14),(410,171,.35,23),(405,157,0,15)]),
        ("#967353", [(297,246,.53,14),(291,231,.55,20),(278,216,.35,22),(275,203,0,15)]),
    ):
        actions.extend((wipe("firm"), load(tint, 150, brush="firm"), gesture("firm", path)))
    return actions


def run(out, block_only):
    out.mkdir(parents=True, exist_ok=True)
    doc = block_in()
    with Engine(doc) as engine:
        for action in doc["actions"]:
            engine.apply(action)
        image(engine).save(out / "headland-block-in.png")
    if block_only:
        return
    doc["actions"] += accents()
    (out / "headland.json").write_text(json.dumps(doc, separators=(",", ":")) + "\n")
    control = dict(doc)
    del control["brush_profiles"]
    measurements = {}
    for name, painting in (("headland", doc), ("headland-default", control)):
        with Engine(painting) as engine:
            measurements[name] = []
            for revision, action in enumerate(painting["actions"], 1):
                engine.apply(action)
                measurements[name].append(dict(revision=revision, ledger=ledger(engine)))
            image(engine).save(out / (name + ".png"))
            image(engine, True).save(out / (name + "-relief.png"))
    (out / "headland-ledger.json").write_text(json.dumps(measurements, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--block-only", action="store_true")
    args = parser.parse_args()
    run(args.out, args.block_only)
