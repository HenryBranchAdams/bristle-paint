"""Porous sponge regression fixtures."""
import base64
import struct


SPONGE = "sponge"
PROFILE = dict(kind=SPONGE, width=44, depth=26, capacity=155, pattern_seed=1438)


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
    doc: dict[str, object] = dict(format="bristle-paint/2",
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
