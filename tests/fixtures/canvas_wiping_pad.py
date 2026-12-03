"""Canvas wiping pad regression fixtures."""
from .oil import legacy_study


PAD = "pad"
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
    doc = legacy_study()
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
