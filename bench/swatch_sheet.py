"""Make a reference sheet from native Bristle Paint color and surface height."""

import argparse
from base64 import b64decode, b64encode
from copy import deepcopy
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
import sys

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))
from engine import ENGINE_ID, NATIVE_ID, Engine, encode
from paint import revision_id


SIZE = (224, 104)
GROUND_ORIGIN = (188, 98)
RAKE = dict(azimuth_deg=245, elevation_deg=24, ambient=.53)
BLUE = "#34697d"
RUST = "#b5573e"
OCHRE = "#cc9258"
IVORY = "#e9cfa2"
BRUSHES = dict(flat=36, firm=36, soft=36, narrow=12, wide=54, short=22, bank=48)
BLADES = ("knife", "card", "edge")
TOOLS = {
    "knife": dict(kind="knife", width=36, depth=16, capacity=175),
    "card": dict(kind="knife", width=36, depth=16, capacity=175, profile="card"),
    "edge": dict(kind="knife", width=36, depth=16, capacity=175, profile="compliant_edge"),
    "pad": dict(kind="pad", width=38, depth=22, capacity=120, pickup_allocation="proportional"),
    "sponge": dict(kind="sponge", width=32, depth=23, capacity=128, pattern_seed=1438),
    "sponge_alt": dict(kind="sponge", width=32, depth=23, capacity=128, pattern_seed=29),
}
PALETTE = {
    "paper": "#f1eee6", "ink": "#202923", "muted": "#4c5750", "rule": "#c5c9bc",
    "accent": "#26534b", "white": "#fbfaf4",
}


@dataclass
class Swatch:
    key: str
    title: str
    cue: str
    actions: list
    support: str = "prepared"


def starter():
    doc = json.loads((ROOT / "studies" / "artist-flat.json").read_bytes())
    doc.pop("leveling")
    doc["actions"] = []
    doc["brushes"] = BRUSHES.copy()
    doc["brush_profiles"] = {"firm": "firm-sparse-v1", "soft": "compliant-dense-v1"}
    doc["tools"] = deepcopy(TOOLS)
    doc["wet_rework"]["pressure_solver"] = "fast"
    doc["brush_feed"]["light_contact"] = "local"
    doc["seed"] = 41283
    width, height = SIZE
    doc["canvas"].update(width=width, height=height)
    ground = doc["canvas"]["ground_map"]
    pitch = ground["pitch_mm"]
    if pitch != [.05, .05] or ground["width"] != 600 or ground["height"] != 300:
        raise ValueError("expected the 600 × 300 stock ground at 50 µm pitch")
    native = b64decode(ground["height_um_f32le"], validate=True)
    x, y = GROUND_ORIGIN
    rows = [native[4 * (row * 600 + x):4 * (row * 600 + x + width)]
            for row in range(y, y + height)]
    ground.update(width=width, height=height, height_um_f32le=b64encode(b"".join(rows)).decode(),
                  sample_id=ground["sample_id"] + " / swatch crop",
                  tip_transfer="local_relief", surface_response="local_relief")
    return doc


def smooth(prepared):
    doc = deepcopy(prepared)
    ground = doc["canvas"]["ground_map"]
    ground.update(sample_id="Level mapped control for the swatch sheet",
                  width=2, height=2, pitch_mm=[n * .05 / 2 for n in SIZE],
                  height_um_f32le=b64encode(bytes(16)).decode())
    return doc


def load(name="flat", color=BLUE, amount=.66, **settings):
    if name in TOOLS:
        return dict(op="load", tool=name, color=color, amount=amount, **settings)
    dose = dict(tip_fraction=1, coat_fraction=.17)
    dose.update(settings)
    return dict(op="load", brush=name, color=color, amount=amount, **dose)


def clean(name="flat", **settings):
    return {"op": "wipe", "tool" if name in TOOLS else "brush": name, **settings}


def stroke(name, points):
    return {"op": "stroke", "tool" if name in TOOLS else "brush": name, "points": points}


def pull(name="flat", *, x0=27, x1=195, y=51, p=.60, angle=90, lean=0, ms=450, lift=.13):
    lead = .11
    return stroke(name, [
        [0, x0, y, 0, angle, lean],
        [round(ms * lead), round(x0 + (x1 - x0) * lead, 2), y, p, angle, lean],
        [round(ms * (1 - lift)), round(x1 - (x1 - x0) * lift, 2), y, p, angle, lean],
        [ms, x1, y, 0, angle, lean],
    ])


def dab(name, x, y, p, angle=90):
    return stroke(name, [[0, x, y, p, angle], [55, x, y, 0, angle]])


def drag(name, x0, x1, y=52, p=.80, angle=90, lean=0):
    return stroke(name, [[0, x0, y, p, angle, lean], [340, x1, y, p, angle, lean],
                         [380, x1, y, 0, angle, lean]])


def stock(engine, brush):
    return sum(s["native_volume"] for s in engine.brush_inventory(brush)["stores"].values())


def matched_profile_doses(doc):
    names = ("flat", "firm", "soft")
    with Engine(doc) as engine:
        capacities = {}
        for name in names:
            engine.apply(load(name, amount=1))
            capacities[name] = stock(engine, name)
        dose = .64 * min(capacities.values())
        amounts = {name: dose / capacity for name, capacity in capacities.items()}
        for name in names:
            engine.apply(load(name, amount=amounts[name]))
            if abs(stock(engine, name) - dose) > .005:
                raise ValueError("brush profile swatches require a matched charge")
    return amounts, dose


def swatches(doc):
    amounts, dose = matched_profile_doses(doc)
    set_wait = dict(op="wait", seconds=780)
    blue_bank = [
        load("bank", BLUE, .84, tracer=1),
        stroke("bank", [[0, 96, 15, 0, 0], [55, 96, 25, .77, 0],
                        [320, 96, 81, .77, 0], [390, 96, 92, 0, 0]]),
    ]
    strip = [
        load("card", BLUE, .92, tracer=1),
        drag("card", 31, 139, p=.92),
        clean("card"),
    ]
    underpaint = [
        load("bank", BLUE, .86),
        pull("bank", x0=18, x1=204, p=.78),
        set_wait,
    ]
    overpaint = underpaint + [
        load("card", OCHRE, .79, tracer=1),
        drag("card", 41, 179, p=.73),
    ]
    crossed = [load(color=RUST, amount=.70), pull(p=.78)]
    blade_scrape = drag("knife", 50, 139, p=.93, angle=74, lean=-.92)
    pad_drag = drag("pad", 60, 155, p=.91, angle=58, lean=.08)
    skim = [load(color=IVORY, amount=.58), clean(fraction=.50), pull(p=.35, angle=82)]
    edge_load = load(amount=.72, range=[.53, 1], feather=.08)
    wiped = [load(), clean(fraction=.82)]
    return [
        ("Flat brush profiles", [
            Swatch("ordinary-flat", "Ordinary flat", f"36 px · {dose:.0f} native units charged",
                   [load(amount=amounts["flat"]), pull()]),
            Swatch("firm-sparse", "Firm and sparse", "Matched width, charge and gesture",
                   [load("firm", amount=amounts["firm"]), pull("firm")]),
            Swatch("compliant-dense", "Compliant and dense", "Matched width, charge and gesture",
                   [load("soft", amount=amounts["soft"]), pull("soft")]),
        ]),
        ("Brush width", [
            Swatch("fine-width", "Fine flat", "12 px / 0.60 mm · .66 load fraction",
                   [load("narrow"), pull("narrow")]),
            Swatch("medium-width", "Medium flat", "36 px / 1.80 mm · .66 load fraction",
                   [load(), pull()]),
            Swatch("wide-width", "Wide flat", "54 px / 2.70 mm · .66 load fraction",
                   [load("wide"), pull("wide")]),
        ]),
        ("Pressure", [
            Swatch("light-pressure", "Light contact", "Peak pressure .20 · same charge",
                   [load(), pull(p=.20)]),
            Swatch("middle-pressure", "Middle pressure", "Peak pressure .48 · same charge",
                   [load(), pull(p=.48)]),
            Swatch("firm-pressure", "Firm contact", "Peak pressure .84 · same charge",
                   [load(), pull(p=.84)]),
        ]),
        ("Rotation and bearing", [
            Swatch("face-on", "Broad face", "90 deg ferrule across a horizontal pull",
                   [load(), pull()]),
            Swatch("edge-on", "On the narrow edge", "10 deg ferrule · same handle path",
                   [load(), pull(angle=10)]),
            Swatch("ferrule-roll", "Roll in and open out", "90 to 10 to 90 deg over a shallow turn",
                   [load(), stroke("flat", [[0, 26, 64, 0, 90], [60, 47, 64, .60, 90],
                                            [240, 116, 43, .60, 10], [385, 171, 48, .60, 90],
                                            [450, 197, 57, 0, 90]])]),
        ]),
        ("Speed and lift", [
            Swatch("fast-pull", "Quick pull", "210 ms · matched path and pressure",
                   [load(), pull(ms=210)]),
            Swatch("slow-pull", "Slow pull", "980 ms · matched path and pressure",
                   [load(), pull(ms=980)]),
            Swatch("early-lift", "Early, moving lift", "Ease off during the final 44% of travel",
                   [load(), pull(lift=.44)]),
        ]),
        ("Where the paint starts", [
            Swatch("tip-load", "Tip-first charge", "Load .48 · tip preference 1",
                   [load(amount=.48, tip_fraction=1), pull()]),
            Swatch("belly-load", "Belly-first charge", "Load .48 · tip preference 0",
                   [load(amount=.48, tip_fraction=0), pull()]),
            Swatch("split-charge", "Split the ferrule", "Blue and ochre occupy different sides",
                   [load(color=BLUE, range=[0, .48], feather=.06),
                    load(color=OCHRE, range=[.52, 1], feather=.06, mode="topup"), pull()]),
        ]),
        ("Wipe and top up", [
            Swatch("wipe-control", "Loaded brush", "Starting charge .66 · pressure .38",
                   [load(), pull(p=.38)]),
            Swatch("even-wipe", "Wipe the whole ferrule", "Remove .82 of the charge · same pull",
                   wiped + [pull(p=.38)]),
            Swatch("mixing-topup", "Top up a wiped brush", "Add .28 ochre to the remaining blue",
                   wiped + [load(color=OCHRE, amount=.28, mode="topup"), pull(p=.38)]),
        ]),
        ("Lean and retained charge", [
            Swatch("bear-charged", "Bear on the charged edge", "Charge near range 1 · lean +.62",
                   [edge_load, pull(p=.35, lean=.62)]),
            Swatch("bear-clean", "Bear on the cleaner edge", "Same partial charge · lean -.62",
                   [edge_load, pull(p=.35, lean=-.62)]),
            Swatch("one-load", "Three pulls, one charge", "Read from top to bottom at equal pressure",
                   [load("short", amount=.18), *[pull("short", y=y, p=.52) for y in (20, 52, 84)]]),
        ]),
        ("Wet and set paint", [
            Swatch("wet-crossing", "Cross fresh blue", "Red crosses a workable stripe",
                   blue_bank + crossed),
            Swatch("set-crossing", "Cross set blue", "Same deposits and gesture after setting",
                   blue_bank + [set_wait] + crossed),
            Swatch("brush-prints", "Pick up and print", "End the crossing, then land twice at right",
                   blue_bank + [load(amount=.78, color=RUST),
                                pull(x0=23, x1=114, p=.78),
                                pull("flat", x0=147, x1=207, y=27, p=.52, ms=195),
                                pull("flat", x0=147, x1=207, y=79, p=.52, ms=195)]),
        ]),
        ("Blade profiles over a set ridge", [
            Swatch("ordinary-knife", "Ordinary knife", "36 x 16 px · same starting ridge and pass",
                   blue_bank + [set_wait, load("knife", OCHRE, .85), drag("knife", 31, 185, p=.80)]),
            Swatch("card-blade", "Card", "36 x 16 px · same starting ridge and pass",
                   blue_bank + [set_wait, load("card", OCHRE, .85), drag("card", 31, 185, p=.80)]),
            Swatch("compliant-edge", "Compliant edge", "36 x 16 px · same starting ridge and pass",
                   blue_bank + [set_wait, load("edge", OCHRE, .85), drag("edge", 31, 185, p=.80)]),
        ]),
        ("Move wet paint with a blade", [
            Swatch("blade-bank", "Before the blade pass", "Blue strip before scraping and printing", strip),
            Swatch("blade-rework", "Clean edge through wet paint", "Pressure .93 · lean -.92",
                   strip + [blade_scrape]),
            Swatch("blade-print", "Print the retained paint", "Same scrape · separate face-down print",
                   strip + [blade_scrape, drag("knife", 171, 206, p=.82)]),
        ]),
        ("Blot and lift", [
            Swatch("pad-blot", "Blot a wet veil", "Clean pad under one contact",
                   overpaint + [dab("pad", 99, 52, .80)]),
            Swatch("pad-drag", "Drag through a wet veil", "Clean pad pulls a strip through the ochre",
                   overpaint + [pad_drag]),
            Swatch("pad-set", "Drag across a set veil", "Same gesture after the upper coat sets",
                   overpaint + [set_wait, pad_drag]),
        ]),
        ("Sponge marks and prints", [
            Swatch("sponge-dabs", "Dab with a loaded sponge", "Pressure .40 to .83 · rotate between dabs",
                   [load("sponge", RUST, .83), dab("sponge", 49, 51, .40, 20),
                    dab("sponge", 109, 51, .64, 45), dab("sponge", 171, 51, .83, 90)]),
            Swatch("sponge-drag", "Drag a loaded sponge", "Pressure .58 · seeded pores",
                   [load("sponge_alt", RUST, .83), drag("sponge_alt", 36, 184, p=.58, angle=32)]),
            Swatch("sponge-prints", "Lift, then dab twice", "Fresh donor at left · two receivers",
                   [load("card", BLUE, .94, tracer=1), drag("card", 31, 72, p=.96),
                    dab("sponge", 49, 52, .85), dab("sponge", 118, 52, .84, 20),
                    dab("sponge", 178, 52, .84, 20)]),
        ]),
        ("Ground and scumble", [
            Swatch("smooth-ground", "Light pass on smooth ground", "Mapped level control · charge .36",
                   [load(amount=.36), pull(p=.32)], "smooth"),
            Swatch("prepared-ground", "Light pass on primed cotton", "Same charge, path and pressure",
                   [load(amount=.36), pull(p=.32)]),
            Swatch("scumble", "Scumble across set paint", "Wipe half of a .58 charge · pressure .35",
                   blue_bank + [set_wait] + skim),
        ]),
    ]


def render(swatch, blank):
    with Engine(blank) as engine:
        digest = revision_id(ENGINE_ID, encode(engine.config))
        transfers = []
        for revision, action in enumerate(swatch.actions, 1):
            engine.apply(action)
            digest = revision_id(digest, encode(action))
            if action["op"] == "stroke":
                state = engine.stats()
                transfer = state["last_stroke"]
                donor = state.get("tracer", {})
                transfers.append(dict(
                    revision=revision, deposited=transfer["deposited"], picked_up=transfer["picked_up"],
                    displaced=transfer.get("displaced_volume", 0),
                    tagged_deposited=donor.get("last_deposited", 0),
                    tagged_picked_up=donor.get("last_picked_up", 0),
                ))
        standard = engine.pixels()[2]
        rake = engine.pixels(light=RAKE)[2]
        height = engine.surface("free_surface_um")
        ground = engine.surface("ground_um")
        deposit = [max(0, top - base) for top, base in zip(height, ground, strict=True)]
    record = dict(
        title=swatch.title, cue=swatch.cue, support=swatch.support, actions=swatch.actions,
        revision_id=digest, standard_rgb_sha256=sha256(standard).hexdigest(),
        raking_rgb_sha256=sha256(rake).hexdigest(), height_sha256=sha256(height.tobytes()).hexdigest(),
        mean_paint_um=sum(deposit) / len(deposit), peak_paint_um=max(deposit), transfers=transfers,
    )
    return Image.frombytes("RGB", SIZE, standard), Image.frombytes("RGB", SIZE, rake), record


def sheet(groups, blanks, output, title):
    width, height = SIZE
    pad, gap, pair_gap = 29, 16, 9
    columns = max(len(cases) for _, cases in groups)
    card_width = width * 2 + pair_gap + 16
    header, row = 112, 220
    sheet_width = 2 * pad + columns * card_width + (columns - 1) * gap
    plate = Image.new("RGB", (sheet_width, header + len(groups) * row + 35), PALETTE["paper"])
    draw = ImageDraw.Draw(plate)
    font = {size: ImageFont.load_default(size) for size in (13, 15, 16, 19, 36)}
    draw.text((pad, 19), title, fill=PALETTE["ink"], font=font[36])
    draw.text((pad, 70), "Native material grid · 50 micrometres per pixel",
              fill=PALETTE["muted"], font=font[16])
    scale_end = sheet_width - pad
    draw.text((scale_end, 64), "2 mm of canvas", fill=PALETTE["muted"], font=font[13], anchor="rt")
    draw.line((scale_end - 40, 85, scale_end, 85), fill=PALETTE["ink"], width=2)
    for x in (scale_end - 40, scale_end):
        draw.line((x, 81, x, 89), fill=PALETTE["ink"], width=2)
    records = {}
    for index, (group, cases) in enumerate(groups):
        top = header + index * row
        draw.text((pad, top), group, fill=PALETTE["ink"], font=font[19])
        draw.line((pad, top + 27, sheet_width - pad, top + 27), fill=PALETTE["rule"])
        for col, swatch in enumerate(cases):
            x = pad + col * (card_width + gap)
            draw.rectangle((x, top + 34, x + card_width - 1, top + row - 8), fill=PALETTE["white"])
            start = x + 8
            draw.text((start, top + 40), swatch.title, fill=PALETTE["ink"], font=font[15])
            draw.text((x + card_width - 8, top + 44), swatch.key, fill=PALETTE["muted"],
                      font=font[13], anchor="rt")
            draw.text((start, top + 64), swatch.cue, fill=PALETTE["muted"], font=font[13])
            standard, rake, record = render(swatch, blanks[swatch.support])
            for side, panel in enumerate((standard, rake)):
                left = start + side * (width + pair_gap)
                draw.text((left, top + 82), ("STANDARD", "RAKING")[side], fill=PALETTE["accent"], font=font[13])
                plate.paste(panel, (left, top + 98))
            record.update(group=group, sheet_xywh=[x, top + 34, card_width, row - 41])
            records[swatch.key] = record
    plate.save(output / "swatch-sheet.png")
    return records


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    pick = parser.add_mutually_exclusive_group()
    pick.add_argument("--case", help="show and export one swatch at native size")
    pick.add_argument("--row", help="show a complete row, using its name on the sheet")
    args = parser.parse_args()
    prepared = starter()
    blanks = {"prepared": prepared, "smooth": smooth(prepared)}
    groups = swatches(prepared)
    if args.case:
        groups = [(title, [c for c in cases if c.key == args.case])
                  for title, cases in groups if any(c.key == args.case for c in cases)]
    if args.row:
        groups = [(title, cases) for title, cases in groups if title.casefold() == args.row.casefold()]
    if not groups:
        parser.error("unknown swatch or row name. See the reference sheet and its swatches.json.")
    args.output.mkdir(parents=True, exist_ok=True)
    records = sheet(groups, blanks, args.output, "Bristle Paint swatch sheet")
    report = dict(kit="oil-fast on effective primed cotton", engine=ENGINE_ID, kernel=NATIVE_ID,
                  canvas_px=SIZE, native_pitch_um=50, raking_light=RAKE,
                  ground_origin_xy=GROUND_ORIGIN, brushes=BRUSHES, brush_profiles=prepared["brush_profiles"],
                  tools=TOOLS, swatches=records)
    path = args.output / "swatches.json"
    path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    if args.case:
        swatch = groups[0][1][0]
        doc = dict(blanks[swatch.support], actions=swatch.actions)
        (args.output / "study.json").write_text(encode(doc) + "\n", encoding="utf-8")
    print(f"{len(records)} native swatch pairs in {args.output}")


if __name__ == "__main__":
    main()
