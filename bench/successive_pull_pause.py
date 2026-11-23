"""Replay identical final pulls with different off-canvas intervals."""

import argparse
from hashlib import sha256
import json
from math import fsum
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryFile

import numpy as np
from PIL import Image

from contact_delivery import gesture
from depletion_pressure_order import SAMPLINGS, inspect, instrument, oil_fast, write_study
from engine import Engine, NATIVE_ID
from material_grid import regrid
from pose_clock import read_path
from restart import native_stream
from second_pull import study
from shoreline_contact import crop_fields, image, read_study
from wet_tile import ROOT

PAUSES = (0.0, 0.16, 0.64)
CHARGE_AND_PRESSURE = {
    "light": (.20, .20),
    "light-firm": (.20, .58),
    "loaded-gentle": (.86, .20),
    "loaded": (.86, .58),
}
COUPONS = [(0, 100 * i, 300, 100) for i in range(3)]
PAINTING_CROP = (300, 158, 105, 58)


def stores(brush, name):
    inventory = brush.brush_inventory(name)["stores"]
    return {
        store: [entry["native_volume"], entry["native_donor_volume"]]
        for store, entry in inventory.items()
    }


def check_pause(brush, name, crop, seconds, clean):
    before = stores(brush, name)
    width, height, pixels = brush.pixels()
    rgb = np.frombuffer(pixels, np.uint8).reshape(height, width, 3)
    initial = crop_fields(brush, crop)
    if seconds:
        brush.apply({"op": "wait", "seconds": seconds})
    after = stores(brush, name)
    final = crop_fields(brush, crop)
    aged_rgb = np.frombuffer(brush.pixels()[2], np.uint8).reshape(rgb.shape)
    difference = np.abs(rgb.astype(np.int16) - aged_rgb)
    canvas_by_field = {
        "rgb_changed_pixels": int((difference != 0).any(axis=2).sum()),
        "rgb_max_channel_change": int(difference.max()),
    }
    if clean:
        x, y, w, h = crop
        # Paint on the earlier coupons can age during the wait. The final
        # receiving coupon is clean and should retain the same appearance.
        assert not difference[y:y + h, x:x + w].any()
    for field, tolerance in (("amount", .000002), ("free_surface_um", .00005)):
        delta = float(np.max(np.abs(initial[field] - final[field])))
        assert delta <= (0 if clean else tolerance), (field, delta)
        canvas_by_field[field] = delta
    for column in (0, 1):
        np.testing.assert_allclose(
            fsum(store[column] for store in before.values()),
            fsum(store[column] for store in after.values()),
            rtol=0, atol=.002,
        )
    return {"before": before, "after": after, "max_canvas_change": canvas_by_field}


def measure(brush, action, crop, step, scale):
    path, _, _ = read_path(action["points"], brush.config["canvas"])
    knots = np.linspace(path[0][0], path[-1][0], 5)
    row, fields = inspect(brush, action, knots, crop, step, straight_scale=scale)
    if scale:
        body = fields[0][30 * scale:71 * scale, 76 * scale:208 * scale]
        row["body_fractions"] = {
            "bare": float((body == 0).mean()),
            "paint_under_1um": float(((body > 0) & (body < 1)).mean()),
            "at_least_1um": float((body >= 1).mean()),
            "at_least_5um": float((body >= 5).mean()),
        }
    return row


def exact_public_render(out, path, expected):
    png = out / (path.stem + ".png")
    subprocess.run(
        [sys.executable, ROOT / "paint.py", "render", path, png],
        check=True, stdout=subprocess.DEVNULL,
    )
    with Image.open(png) as result:
        rgb = sha256(result.convert("RGB").tobytes()).hexdigest()
    assert rgb == expected, path
    return rgb


def study_at_sampling(out, label, doc, crops, straight, movement, scale):
    actions = doc["actions"]
    prefix, final = actions[:-1], actions[-1]
    name = final["brush"]
    assert all(action["op"] == "stroke" and action["brush"] == name for action in actions[-3:])
    rects = [tuple(value * scale for value in crop) for crop in crops]
    rows, public = {}, []
    with TemporaryFile() as checkpoint, Engine(doc) as brush:
        for action in prefix[:-2]:
            brush.apply(action)
        first_two = [
            measure(brush, action, crop, movement, scale if straight else None)
            for action, crop in zip(prefix[-2:], rects[:2], strict=True)
        ]
        start_rgb = sha256(brush.pixels()[2]).hexdigest()
        native_stream(brush, checkpoint, True)
        brush_tracer = brush.tracer_in_use
        width, height = rects[-1][2:]
        plate = Image.new("RGB", (width, height * len(PAUSES)))
        for index, seconds in enumerate(PAUSES):
            checkpoint.seek(0)
            native_stream(brush, checkpoint, False)
            brush.tracer_in_use = brush_tracer
            assert sha256(brush.pixels()[2]).hexdigest() == start_rgb
            pause = check_pause(brush, name, rects[-1], seconds, straight)
            final_row = measure(brush, final, rects[-1], movement, scale if straight else None)
            rgb = sha256(brush.pixels()[2]).hexdigest()
            key = f"{seconds * 1000:.0f}ms"
            rows[key] = dict(pause=pause, final=final_row, end_stores=stores(brush, name), rgb=rgb)
            if movement == 1:
                plate.paste(Image.fromarray(image(brush, rects[-1])), (0, height * index))
            if movement == 1 and scale == 1:
                wait = [{"op": "wait", "seconds": seconds}] if seconds else []
                path = out / f"{label}-{key}.json"
                write_study(path, dict(doc, actions=prefix + wait + [final]))
                public.append((path, rgb, rows[key]))
        if movement == 1:
            plate.save(out / f"{label}-{scale}x-detail.png")
    return {"prefix_rgb": start_rgb, "first_two": first_two, "waits": rows}, public


def main(out):
    out.mkdir(parents=True, exist_ok=False)
    cases = {}
    for support in ("smooth", "prepared"):
        for name, (charge, pressure) in CHARGE_AND_PRESSURE.items():
            doc, _ = study(charge, support)
            oil_fast(doc)
            doc["actions"] = [doc["actions"][0], *(gesture(a, pressure) for a in doc["actions"][1:4])]
            cases[f"{support}-{name}"] = (doc, COUPONS, True)
    painting = read_study(ROOT / "paintings/last-tack/revision-30/study.json.gz")
    painting["actions"] = painting["actions"][:32]
    cases["last-tack"] = (painting, [PAINTING_CROP] * 3, False)

    report, public = {}, []
    with instrument():
        for name, (doc, crops, straight) in cases.items():
            report[name] = {}
            for sampling, (grid, movement) in SAMPLINGS.items():
                if not straight and grid != 4:
                    continue
                sampled = regrid(doc, grid) if straight else doc
                row, replay_cases = study_at_sampling(out, name, sampled, crops, straight, movement, grid // 4)
                report[name][sampling] = row
                public.extend(replay_cases)
                print(name, sampling, [round(wait["final"]["stroke"]["deposited"], 4)
                                       for wait in row["waits"].values()], flush=True)
    for path, expected, row in public:
        row["public_rgb"] = exact_public_render(out, path, expected)
    (out / "report.json").write_text(json.dumps(dict(kernel=NATIVE_ID, cases=report), indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    main(parser.parse_args().output.resolve())
