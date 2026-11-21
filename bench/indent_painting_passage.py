"""Replay six Squall gestures at two prepared-ground indentation settings."""
import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile

import numpy as np
from PIL import Image, ImageDraw

from counterweight import EVIDENCE, ROOT, write_report
from leveling_cost import passage
import engine

CROP = (79, 74, 125, 150)
CLOSE = (96, 95, 71, 111)
BANDS = {
    "lift_end": (96, 92, 71, 32),
    "body": (96, 124, 71, 34),
    "touchdown": (96, 158, 71, 58),
}
LEVELS = (.5, 2., 5., 10., 20., 40.)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def box(crop):
    x, y, w, h = crop
    return x, y, x + w, y + h


def image_at(brush, crop=None):
    width, height, raw = brush.pixels(crop)
    return Image.frombytes("RGB", (width, height), raw)


def quantify(brush, blank, crop, image):
    height_um = brush.config["canvas"]["ground_map"]["paint_unit_um"]
    amount = np.asarray(brush.surface("amount", crop), dtype=np.float64)
    mobile = np.asarray(brush.surface("mobile", crop), dtype=np.float64)
    thickness = amount * height_um
    on_mark = thickness[thickness >= .5]
    difference = np.abs(np.asarray(image, dtype=np.int16) - np.asarray(blank.crop(box(crop)), dtype=np.int16))
    area = 1 / brush.pixels_per_unit**2
    return dict(
        occupied=int(np.count_nonzero(thickness > 0)),
        above_um={str(level): int(np.count_nonzero(thickness >= level)) for level in LEVELS},
        visible_rgb8_delta_gt_5=int(np.count_nonzero(difference.max(axis=-1) > 5)),
        summed_native_volume=float(amount.sum() * area),
        mobile_native_volume=float(mobile.sum() * area),
        height_um_percentiles_ge_half={
            str(p): float(np.percentile(on_mark, p)) if on_mark.size else 0 for p in (10, 50, 90, 99)
        },
        max_um=float(thickness.max()),
    )


def verify_archive(fixture, archive):
    with ZipFile(archive) as original:
        raw = original.read("gestures.json")
    if sha(raw) != fixture["gesture_sha256"]:
        raise ValueError("expected the original Squall gesture archive")
    doc = json.loads(raw)
    first, last = fixture["one_based_strokes"]
    selected, count = [], 0
    for index, action in enumerate(doc["actions"]):
        if action["op"] != "stroke":
            continue
        count += 1
        if first <= count <= last:
            selected.extend(doc["actions"][index - 2:index + 1])
        if count == last:
            break
    if selected != fixture["actions"] or any(doc["brushes"][name] != width for name, width in fixture["brushes"].items()):
        raise ValueError("archived strokes, loads or brush widths differ from the fixture")


def replay(base, indent):
    doc = deepcopy(base)
    doc["canvas"]["ground_map"]["full_indent_um"] = indent
    with engine.Engine(doc) as brush:
        blank = image_at(brush)
        rows = []
        for revision, action in enumerate(doc["actions"], 1):
            brush.apply(action)
            if action["op"] != "stroke":
                continue
            stats = brush.stats()
            mark = image_at(brush, CROP)
            rows.append(dict(
                revision=revision, brush=action["brush"], material=stats["last_stroke"],
                brush_after=stats["brushes"][action["brush"]], balance=stats["balance_error"],
                on_canvas=stats["on_paper"], field=quantify(brush, blank, CROP, mark),
                decoded_rgb_sha256=sha(mark.tobytes()),
            ))
        end = dict(
            full_indent_um=indent, strokes=rows, final_crop=rows[-1]["field"],
            final_regions={name: quantify(brush, blank, region, image_at(brush, region))
                           for name, region in BANDS.items()},
            bare_ground_rgb=sha(blank.tobytes()), amount_sha256=sha(brush.surface("amount")),
            final_decoded_rgb_sha256=sha(mark.tobytes()), final_stats=brush.stats(),
        )
        return end, mark, image_at(brush, CLOSE)


def comparison_sheet(painting, offset, marks):
    with Image.open(painting) as original:
        source = original.convert("RGB")
    if source.size != (2560, 1600):
        raise ValueError("expected the 2560 by 1600 finished Squall painting")
    x, y, w, h = CROP
    sx, sy = x - offset[0], y - offset[1]
    original_box = box((sx, sy, w, h))
    overview = source.resize((256, 160), Image.Resampling.LANCZOS)
    ImageDraw.Draw(overview).rectangle(tuple(round(value / 10) for value in original_box),
                                       outline="#ecdf95", width=1)
    sheet = Image.new("RGB", (734, 563), "#faf7f0")
    draw = ImageDraw.Draw(sheet)
    ink = "#201f1d"
    draw.text((10, 7), "A Break in the Squall", fill=ink)
    draw.text((10, 201), "Detail from the finished painting", fill=ink)
    sheet.paste(overview, (10, 25))
    sheet.paste(source.crop(original_box).resize((250, 300), Image.Resampling.NEAREST), (10, 221))
    for left, (receipt, whole, close) in zip((289, 509), marks):
        indent = receipt["full_indent_um"]
        draw.text((left, 7), f"{indent} micrometers on fresh ground", fill=ink)
        sheet.paste(whole, (left, 25))
        draw.text((left, 188), "Native detail at 3x", fill=ink)
        sheet.paste(close.resize((3 * close.width, 3 * close.height), Image.Resampling.NEAREST), (left, 207))
    return sheet


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, help="original A Break in the Squall - Stroke Record.zip")
    parser.add_argument("painting", type=Path, help="finished A Break in the Squall.png")
    parser.add_argument("--output", type=Path, default=EVIDENCE.parent / "indent-sensitivity")
    args = parser.parse_args()
    fixture = json.loads((ROOT / "bench/fixtures/squall-turning-lip.json").read_text())
    verify_archive(fixture, args.archive)
    base = passage()
    base.pop("leveling")
    ground = base["canvas"]["ground_map"]
    if ground["full_indent_um"] != 500:
        raise ValueError("the comparison requires the archived 500 micrometer baseline")
    marks = [replay(base, indent) for indent in (500, 180)]
    sheet = comparison_sheet(args.painting, fixture["offset_px"], marks)
    args.output.mkdir(parents=True, exist_ok=True)
    sheet.save(args.output / "Painting-passage.png")
    write_report(args.output / "painting-passage.json", dict(
        native=engine.NATIVE_ID, engine=engine.ENGINE_ID, gesture_sha256=fixture["gesture_sha256"],
        source_stroke_range=fixture["one_based_strokes"],
        context_image_sha256=sha(args.painting.read_bytes()),
        same_source_gestures_and_previous_two_charge_actions=True,
        scope="The two replays use six archived strokes and their exact preceding charge actions on fresh prepared ground with resting flow off. The finished painting locates those strokes in context.",
        crop=CROP, close_crop=CLOSE, crop_bands=BANDS, ground_source=ground["sample_id"],
        cases=[receipt for receipt, _, _ in marks],
    ))


if __name__ == "__main__":
    main()
