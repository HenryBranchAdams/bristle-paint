"""Compare stock flat-brush rotation and lean after a medium one-sided wipe."""

import argparse
from copy import deepcopy
import hashlib
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from contact_delivery import extend_body, gesture, start
from flick_loading import stocks
from oil_sheet_reference import color_chroma, sample_phase, strip
from second_pull import image_at, study
from support_handoff import check_ledger
from track_runs import common, measures, summarize_runs
from track_takeover import ARMS, travel
from wet_tile import Engine, NATIVE_ID, ROOT, save
from wipe_delivery import frame

OUT = ROOT / "outputs/paint-physics/evidence/coat-pulses"
CENTER = 50
PRESSURE = .58
THICKNESS_UM = (2, 5, 6)
CENTER_SMOOTHING_PX = 20


def thickness(depth, width):
    resampled = common(depth, width)
    thresholds = {}
    for height in THICKNESS_UM:
        occupied = resampled >= height
        thresholds[str(height)] = dict(coverage=float(occupied.mean()), runs=summarize_runs(occupied, 1, close=True))
    strongest = resampled >= np.quantile(resampled, .75)
    return dict(mean=float(depth.mean()), p95=float(np.quantile(depth, .95)),
                bare=float((depth == 0).mean()),
                high_native={str(t): float((depth >= t).mean()) for t in THICKNESS_UM},
                common_thresholds=thresholds, common_rank_runs=summarize_runs(strongest, 1, close=True))


def pull(brush, command, rect):
    assert not np.any(brush.surface("amount", rect))
    brush.apply(command)
    stats = brush.stats()
    assert stats["last_stroke"]["picked_up"] == 0
    _, error = check_ledger(brush)
    row = dict(deposit=stats["last_stroke"]["deposited"], donor=stats["tracer"]["last_deposited"],
               pickup=stats["last_stroke"]["picked_up"], inventory=stocks(brush).sum(axis=0).tolist(),
               balance=error)
    amount = np.asarray(brush.surface("amount", rect)).reshape(rect[3], rect[2])
    depth = amount * brush.config["canvas"]["ground_map"]["paint_unit_um"]
    rgb = image_at(brush, rect)
    row["rgb_sha256"] = hashlib.sha256(rgb.tobytes()).hexdigest()
    return row, depth, rgb


def phases(rgb, depth, span, width, scale):
    chroma = color_chroma(rgb, 2)
    band, offsets = strip(chroma, span, (CENTER, CENTER), width)
    y0, y1 = CENTER + offsets[0], CENTER + offsets[1] + 1
    field = depth[:, span[0]:span[1]]

    kernel = np.ones(CENTER_SMOOTHING_PX)
    height_sum = np.convolve(field.sum(axis=0), kernel, "same")
    centroids = np.convolve(np.arange(field.shape[0]) @ field, kernel, "same") / np.maximum(1e-12, height_sum)
    rows = np.arange(offsets[0], offsets[1] + 1)[:, None] + np.rint(centroids).astype(int)
    rows = rows.clip(0, field.shape[0] - 1)
    stations = np.arange(field.shape[1])
    adjusted = field[rows, stations]
    full_chroma = chroma[:, span[0]:span[1]]
    flank = CENTER + np.rint(width * np.array([-.73, -.66, -.60, .60, .66, .73])).astype(int)
    background = np.median(full_chroma[flank], axis=0)
    np.testing.assert_allclose(full_chroma[y0:y1] - background, band)
    shifted_chroma = full_chroma[rows, stations] - background

    result = {}
    for phase in ("body", "late"):
        window, x = sample_phase(field, span, phase)
        fixed_color, _ = sample_phase(band, span, phase)
        translated, _ = sample_phase(adjusted, span, phase)
        translated_color, _ = sample_phase(shifted_chroma, span, phase)
        center, _ = sample_phase(centroids[None, :], span, phase)
        result[phase] = dict(
            x=x,
            center=thickness(window[y0:y1], width),
            whole=thickness(window, width),
            chroma=measures(common(fixed_color / scale, width)),
            translated_center=thickness(translated, width),
            translated_chroma=measures(common(translated_color / scale, width)),
            center_range=np.quantile(center, [.1, .5, .9]).tolist(),
        )
    return result


def measure_support(support, retained, include_plain=False):
    doc, _ = study(.86, support)
    load = doc["actions"][0]
    landings = [gesture(p, PRESSURE) for p in deepcopy(doc["actions"][2:4])]
    extend_body(doc)
    action = doc["actions"][1]
    span = [round(action["points"][0][1]), round(action["points"][-1][1])]
    rect = (0, 0, span[1] + 26, 100)
    width = doc["brushes"]["flat"]
    with Engine(doc) as brush:
        brush.apply(dict(load, amount=retained))
        target = stocks(brush).sum()
    with Engine(doc) as brush:
        brush.apply(load)
        _, _, loaded = pull(brush, gesture(action, PRESSURE), rect)
        band, _ = strip(color_chroma(loaded, 2), span, (CENTER, CENTER), width)
        body, _ = sample_phase(band, span, "body")
        scale = np.quantile(body, .95)

    default = travel(action, PRESSURE, "straight", 1)["points"]
    options = ("plain", *ARMS) if include_plain else ARMS
    rows, visual = [], {}
    prefix = None
    for arm in options:
        command = gesture(action, PRESSURE) if arm == "plain" else travel(action, PRESSURE, arm, 1)
        if arm != "plain":
            np.testing.assert_array_equal(np.asarray(command["points"])[:, :4], np.asarray(default)[:, :4])
        with Engine(doc) as brush:
            start(brush, load, "Wipe left", target)
            key = hashlib.sha256(frame(brush).tobytes()).hexdigest()
            prefix = prefix or key
            assert key == prefix
            first, depth, rgb = pull(brush, command, rect)
            first["regions"] = phases(rgb, depth, span, width, scale)
            receivers, prints = [], []
            for n, receiver in enumerate(landings, 1):
                mark, amount, follow = pull(brush, receiver, (0, n * 100, 300, 100))
                mark["center_body"] = thickness(amount[32:69, 76:208], width)
                mark["whole_body"] = thickness(amount[:, 76:208], width)
                receivers.append(mark)
                prints.append(follow)
        rows.append(dict(support=support, retained=retained, charge_native=float(target), arm=arm, prefix=prefix,
                         command=command["points"], first=first, receivers=receivers))
        visual[arm] = rgb, prints
    if include_plain:
        assert rows[0]["first"] == rows[1]["first"] and rows[0]["receivers"] == rows[1]["receivers"]
    return rows, visual


def draw_prepared(visual, destination):
    first, _ = visual["straight"]
    plate = Image.new("RGB", (first.shape[1], 170 * len(ARMS)), "#faf8f4")
    draw = ImageDraw.Draw(plate)
    for index, arm in enumerate(ARMS):
        y = index * 170
        rgb, prints = visual[arm]
        draw.text((5, y + 2), f"Prepared canvas, 0.36 retained, {arm}", fill="#181714")
        image = Image.fromarray(rgb)
        plate.paste(image.crop((0, 17, first.shape[1], 81)), (0, y + 16))
        draw.text((5, y + 83), "Late detail", fill="#181714")
        plate.paste(image.crop((532, 28, 705, 72)), (0, y + 105))
        for n, print_rgb in enumerate(prints, 1):
            left = 180 + (n - 1) * 296
            draw.text((left + 3, y + 83), f"Landing {n + 1}, same brush load", fill="#181714")
            plate.paste(Image.fromarray(print_rgb).crop((0, 17, 296, 81)), (left, y + 97))
    destination.parent.mkdir(parents=True, exist_ok=True)
    plate.save(destination, optimize=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUT / "medium-turn.json")
    parser.add_argument("--plate", type=Path, default=OUT / "Medium-turn.png")
    args = parser.parse_args()
    prepared, visual = measure_support("prepared", .36, include_plain=True)
    smooth, _ = measure_support("smooth", .36)
    higher_load, _ = measure_support("prepared", .40)
    draw_prepared(visual, args.plate)
    save(args.output, dict(
        kernel=NATIVE_ID,
        method=dict(
            pressure=PRESSURE,
            retained="Stock left-side wipe to the total inventory of a fresh uniform load at the stated amount.",
            gesture="Twelve widths. Match x, y, pressure and time. Test a changing roll across the two edges "
                    "and a separate alternating ferrule angle of ±45°. Two clean landings use the original "
                    "four-width level gestures and the first pull's remaining paint.",
            geometry="Fixed center band y=[32,69), body x=[172,424), late x=[532,705). Whole spans all 100 rows.",
            alignment="Translate each column to its thickness-weighted center, smoothed over 20 native pixels. "
                      "The same translation applies to depth and blue chroma. This removes whole-band steering.",
            normalization="For each support, subtract neighboring ground chroma and normalize by the 95th "
                          "percentile of the loaded straight pull's body band. Run lengths use 40 samples "
                          "per brush width. Simulated deposited thickness is in micrometers.",
        ),
        rows=prepared + smooth + higher_load,
    ))


if __name__ == "__main__":
    main()
