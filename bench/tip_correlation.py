"""Compare matched prepared-ground pulls with reordered native bristle tip heights."""

import argparse
from contextlib import nullcontext
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from coat_pulses import FINE
from contact_delivery import extend_body, gesture, start
from flick_loading import stocks
from material_grid import regrid
from oil_sheet_reference import color_chroma, sample_phase, strip
from relief_displacement import kernel
from second_pull import image_at, study
from support_handoff import check_ledger
from track_reference import interruption
from wet_tile import Engine, NATIVE_ID, ROOT


OUT = ROOT / "outputs/paint-physics/evidence/tip-correlation"
STOCK_PRESSURE = .32
# Fit to the standard fixture's first deposit on a .001 pressure grid.
# Keep both settings fixed under changes to movement and material sampling.
MATCHED_PRESSURES = {"Wipe left": .334, "Loaded": .325}
SAMPLING = ("standard", "half-movement", "25um")


def reordered_profile(raw):
    """Cluster neighboring recessions while holding each ferrule half's distribution."""
    count = len(raw)
    heights = raw[:, 1].copy()
    halves = (np.arange(count // 2), np.arange(count // 2, count))
    for half in halves:
        sorted_heights = np.sort(heights[half])
        band = round(.32 * len(half))
        ranks = np.arange(len(half))
        order = np.r_[ranks[:band], ranks[2 * band:][::-1], ranks[band:2 * band]]
        heights[half] = sorted_heights[order[::-1] if half[0] == 0 else order]
    return [[0., heights[0]], *np.column_stack((raw[:, 0], heights)).tolist(), [1., heights[-1]]]


def compare(sampling):
    doc, _ = study(.86, "prepared")
    doc.pop("leveling")
    doc["canvas"]["ground_map"]["tip_transfer"] = "local_relief"
    doc["wet_rework"]["pressure_solver"] = "fast"
    extend_body(doc)
    if sampling == "25um":
        doc = regrid(doc, 8)
    width = doc["brushes"]["flat"]
    load = doc["actions"][0]
    actions = doc["actions"][1:4]
    with Engine(doc) as brush:
        raw = np.array(brush.tip_profile("flat"))
        brush.apply(dict(load, amount=.36))
        target = stocks(brush).sum()
    profile = reordered_profile(raw)
    candidate = dict(doc, tip_recession_um={"flat": profile})
    body_data = {}
    native_images = {}
    for case, matched_pressure in MATCHED_PRESSURES.items():
        body_data[case] = {}
        native_images[case] = {}
        scale = None
        stock_inventory = None
        arms = (("stock", doc, STOCK_PRESSURE), ("clustered", candidate, STOCK_PRESSURE),
                ("matched", candidate, matched_pressure))
        for name, spec, pressure in arms:
            with Engine(spec) as brush:
                if name != "stock":
                    np.testing.assert_allclose(brush.tip_profile("flat"), profile[1:-1], rtol=0, atol=.0001)
                start(brush, load, case, target)
                if stock_inventory is None:
                    stock_inventory = stocks(brush)
                else:
                    np.testing.assert_array_equal(stocks(brush), stock_inventory)
                pulls = []
                images = []
                for move in actions:
                    action = gesture(move, pressure)
                    brush.apply(action)
                    stats = brush.stats()["last_stroke"]
                    _, error = check_ledger(brush)
                    span = tuple(round(action["points"][k][1]) for k in (0, -1))
                    center_y = round(action["points"][0][2])
                    margin = round(.8 * width)
                    right = min(brush.width, span[1] + round(.5 * width))
                    rgb = image_at(brush, (0, center_y - margin, right, 2 * margin))
                    lane, _ = strip(color_chroma(rgb, 2), span, (margin, margin), width)
                    body, _ = sample_phase(lane, span, "body")
                    if scale is None:
                        scale = float(np.quantile(body, .95))
                    contrast = (body / scale).T
                    events = interruption(contrast, np.isfinite(contrast), width, .65)
                    pulls.append(dict(deposit=stats["deposited"], picked_up=stats["picked_up"],
                                      displaced=stats["displaced_volume"], balance_error=error,
                                      breaks=events["breaks"], resumed=events["break_then_resume"]))
                    images.append(rgb)
            body_data[case][name] = dict(pressure=pressure, pulls=pulls)
            native_images[case][name] = images
    return body_data, native_images


def save_native(output, case, arms):
    rows = [("Stock", arms["stock"]), ("Clustered at stock pressure", arms["clustered"]),
            ("Clustered at matched first deposit", arms["matched"])]
    height, width, _ = rows[0][1][0].shape
    label_height = 18
    sheet = Image.new("RGB", (width, len(rows) * (3 * height + label_height)), "#f8f3e7")
    labels = ImageDraw.Draw(sheet)
    top = 0
    for label, pulls in rows:
        labels.text((4, top + 2), label, fill="black")
        top += label_height
        for pixels in pulls:
            sheet.paste(Image.fromarray(pixels), (0, top))
            top += height
    sheet.save(output / f"{case.lower().replace(' ', '-')}.png")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUT)
    parser.add_argument("--sampling", nargs="+", choices=SAMPLING, default=SAMPLING)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    results = {}
    for sampling in args.sampling:
        with kernel(substitutions=FINE) if sampling == "half-movement" else nullcontext():
            results[sampling], images = compare(sampling)
        if sampling == "standard":
            for case, arms in images.items():
                save_native(args.output, case, arms)
        print(f"Finished {sampling}", flush=True)
    report = dict(kernel=NATIVE_ID, source="Synthetic prepared-ground coupon",
                  material_parameters="Empirical profile ordering and normalized pressure controls",
                  strong_body_contrast=.65, cases=results)
    (args.output / "measurements.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
