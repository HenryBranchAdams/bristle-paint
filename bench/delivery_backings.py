"""Read the same lightly deposited oil film over black and white."""

import hashlib

import numpy as np
from PIL import Image, ImageDraw

from contact_delivery import extend_body
from dwell_delivery import intervention
from flick_loading import stocks
from second_pull import study
from selective_wipe import wipe_across
from wet_tile import Engine, NATIVE_ID, ROOT, save
from backings import observe, response

OUT = ROOT / "outputs/paint-physics/evidence/delivery-backings"


def compare(doc, wipe, peak, target):
    load = doc["actions"][0]
    with Engine(doc) as brush:
        brush.apply(load)
        wipes = wipe_across(brush, wipe, target)
    action, _, end, *_ = intervention(doc["actions"][1], peak, "unchanged")
    x = int(np.ceil(end + 14))
    window = [x, 24, 82, 52]
    # A wide preceding pass is absent. Its bounded first coat stays the
    # same pigment throughout, on both independently replayed backings.
    baseline = doc["optical_depth_scale"]
    base = None
    rows, images = [], []
    for factor in (1., 2., 4.):
        replay = dict(doc, actions=[load, *wipes, action], optical_depth_scale=factor * baseline)
        reading = observe(replay, crop=window, dark=0., light=1.)
        amount = reading["amount"]
        _, residual = response(reading)
        depth = np.asarray(amount, dtype=float) * doc["canvas"]["ground_map"]["paint_unit_um"]
        painted = depth > 0
        assert painted.any()
        remain = np.asarray(residual)
        fingerprint = hashlib.sha256(amount).hexdigest()
        state = (reading["state"], fingerprint)
        if base is None:
            base = state
        else:
            assert base == state
        rows.append(dict(depth_factor=factor, crop=window, material_sha256=state[0], height_sha256=state[1],
                         height_p95_um=float(np.percentile(depth, 95)),
                         bare_fraction=float((~painted).mean()), above_5um=float((depth > 5.).mean()),
                         coated_median_backing_fraction=float(np.median(remain[painted])),
                         almost_hiding_fraction=float((remain < .15).mean())))
        images.append([Image.frombytes("RGB", tuple(window[2:]), reading["arms"][key]["coated"])
                       for key in ("dark", "light")])
    return rows, images


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    rows = []
    plate = Image.new("RGB", (510, 78 * 4), "#faf8f4")
    draw = ImageDraw.Draw(plate)
    for j, support in enumerate(("prepared", "smooth")):
        doc, _ = study(.86, support)
        extend_body(doc)
        with Engine(doc) as brush:
            brush.apply(dict(doc["actions"][0], amount=.2))
            target = stocks(brush).sum()
        for k, (wipe, peak) in enumerate((("Even", .2), ("Wipe left", .58))):
            result, images = compare(doc, wipe, peak, target)
            y = 78 * (2 * j + k)
            for i, pair in enumerate(images):
                x = 170 * i
                draw.text((x+3, y+3), f"{support} / {wipe} / {2**i}x", fill="black")
                for n, image in enumerate(pair):
                    plate.paste(image, (x + n * 83, y + 19))
            rows.append(dict(support=support, wipe=wipe, peak=peak, results=result))
            print(support, wipe, flush=True)
    plate.save(OUT / "Backings.png")
    save(OUT / "comparison.json", dict(kernel=NATIVE_ID, rows=rows))


if __name__ == "__main__":
    main()
