"""Measure how pressure and ferrule rotation change marks from an equally wiped flat."""

from copy import deepcopy

import numpy as np
from PIL import Image, ImageDraw

from contact_delivery import extend_body, gesture, start
from dwell_delivery import intervention
from flick_loading import stocks
from oil_sheet_reference import color_chroma, sample_phase, strip
from second_pull import study
from skim_footprint import observe, summarize
from support_handoff import check_ledger
from track_takeover import travel
from wet_tile import Engine, NATIVE_ID, ROOT, save

OUT = ROOT / "outputs/paint-physics/evidence/exterior-contact"
PRESSURES = (.20, .30, .38, .46, .54, .58, .72, .86)
TURN_PRESSURES = (.58, .72, .86)


def replay(support):
    doc, _ = study(.86, support)
    load = doc["actions"][0]
    prints = deepcopy(doc["actions"][2:4])
    extend_body(doc)
    stroke = doc["actions"][1]
    span = [round(stroke["points"][i][1]) for i in (0, -1)]
    extent = span[-1] + 26
    width = doc["brushes"]["flat"]
    with Engine(doc) as brush:
        brush.apply(dict(load, amount=.2))
        charge = stocks(brush).sum()
    with Engine(doc) as brush:
        brush.apply(load)
        _, rgb, _ = observe(brush, intervention(stroke, .58, "unchanged")[0], extent)
    band, _ = strip(color_chroma(rgb, 2), span, [50, 50], width)
    scale = float(np.quantile(sample_phase(band, span, "body")[0], .95))
    rows, images = [], {}
    for wipe in ("Even", "Wipe left"):
        for pressure in PRESSURES:
            variants = ("straight", "alternating angle") if support == "prepared" and pressure in TURN_PRESSURES else ("straight",)
            for variant in variants:
                action = travel(stroke, pressure, variant, 1)
                with Engine(doc) as brush:
                    start(brush, load, wipe, charge)
                    result, rgb, depth = observe(brush, action, extent)
                    summarize(result, rgb, depth, span, width, scale)
                    landings = []
                    for follow in prints:
                        brush.apply(gesture(follow, pressure))
                        check_ledger(brush)
                        landings.append(brush.stats()["last_stroke"]["deposited"])
                rows.append(dict(support=support, wipe=wipe, peak=pressure, gesture=variant,
                                 followup=landings, **result))
                if support == "prepared":
                    images[(wipe, pressure, variant)] = Image.fromarray(rgb[18:79])
            print(support, wipe, pressure, flush=True)
    return rows, images


def plate(images):
    cases = [(wipe, pressure, variant) for wipe in ("Even", "Wipe left")
             for pressure, variant in ((.20, "straight"), (.30, "straight"),
                                       (.72, "straight"), (.72, "alternating angle"))]
    width = next(iter(images.values())).width
    sheet = Image.new("RGB", (width, 78 * len(cases)), "#faf8f4")
    draw = ImageDraw.Draw(sheet)
    for index, key in enumerate(cases):
        wipe, pressure, variant = key
        y = 78 * index
        draw.text((4, y + 2), f"{wipe}, {pressure:.2f}, {variant}", fill="black")
        sheet.paste(images[key], (0, y + 14))
    sheet.save(OUT / "Pressure-and-turn.png")


if __name__ == "__main__":
    prepared, pictures = replay("prepared")
    smooth, _ = replay("smooth")
    OUT.mkdir(parents=True, exist_ok=True)
    save(OUT / "pressure.json", dict(kernel=NATIVE_ID, pressures=PRESSURES, rows=prepared + smooth))
    plate(pictures)
