"""Compare stronger and weaker bristle contacts at matched first-pull release."""

import argparse
import base64
import ctypes as ct
import json

import numpy as np
from PIL import Image, ImageDraw

from flick_loading import stocks
from oil_sheet_reference import color_chroma, metrics, sample_phase, strip
from relief_displacement import kernel
from second_pull import study
from selective_wipe import wipe_across
from wet_tile import Engine, NATIVE_ID, ROOT, save
from wipe_delivery import observe_pull
from wiped_transport import profile_persistence

OUT = ROOT / "outputs/paint-physics/evidence/contact-delivery"
CASES = (("Even", .20), ("Wipe left", .58), ("Loaded", .58))
HOOKS = [
    ("struct Engine {", "struct Engine {\n    float contact_delivery_gain = 0;"),
    ("                if (skim > 0) {\n                    // At light pressure",
     """                if (contact_delivery_gain > 0) {
                    // Concentrate release where a pressed bristle has more
                    // overlap. Geometry and the source inventory bound stay
                    // in place. The input contact is sqrt(normal approach).
                    demand *= contact_delivery_gain * (.15f + contact * contact);
                }
                if (skim > 0) {
                    // At light pressure"""),
]
ABI = """
extern "C" void probe_contact_delivery(Engine *e, float gain) {
    e->contact_delivery_gain = gain;
}
"""


def extend_body(doc):
    """Increase travel to twelve brush widths while retaining entry and lift."""
    canvas = doc["canvas"]
    ground = canvas["ground_map"]
    extra = int(8 * doc["brushes"]["flat"])
    previous_width = canvas["width"]
    assert ground["width"] == previous_width
    samples = np.frombuffer(base64.b64decode(ground["height_um_f32le"]), "<f4")
    samples = samples.reshape(ground["height"], previous_width)
    width = previous_width + extra
    samples = samples[:, np.arange(width) % previous_width]
    ground.update(width=width, height_um_f32le=base64.b64encode(samples.tobytes()).decode())
    canvas["width"] = width
    for action in doc["actions"][1:]:
        points = action["points"]
        middle = points[1:3]
        ms_per_pixel = (middle[1][0] - middle[0][0]) / (middle[1][1] - middle[0][1])
        for point in points[2:]:
            point[0] += extra * ms_per_pixel
            point[1] += extra
    return width


def start(brush, load, wipe, target):
    brush.apply(load)
    if wipe != "Loaded":
        wipe_across(brush, wipe, target)
        np.testing.assert_allclose(stocks(brush).sum(), target, atol=.0002, rtol=0)


def gesture(action, pressure):
    return dict(action, points=[
        [t, x, y, p * pressure / .58, angle] for t, x, y, p, angle in action["points"]
    ])


def first_deposit(doc, load, wipe, target, pressure, gain):
    with Engine(doc) as brush:
        brush.lib.probe_contact_delivery(brush.handle, gain)
        start(brush, load, wipe, target)
        brush.apply(gesture(doc["actions"][1], pressure))
        return brush.stats()["last_stroke"]["deposited"]


def match_first(doc, load, wipe, target, pressure):
    volume = first_deposit(doc, load, wipe, target, pressure, 0)
    low, high = 0, 8.
    assert first_deposit(doc, load, wipe, target, pressure, high) >= volume
    for _ in range(18):
        gain = (low + high) / 2
        laid = first_deposit(doc, load, wipe, target, pressure, gain)
        if abs(laid - volume) <= .001 * volume:
            return gain
        if laid < volume:
            low = gain
        else:
            high = gain
    raise AssertionError("could not match first-pull deposit")


def series(doc, paint, load, wipe, target, pressure, gain):
    rows, images = [], []
    with Engine(doc) as brush:
        brush.lib.probe_contact_delivery(brush.handle, gain)
        start(brush, load, wipe, target)
        for i, a in enumerate(doc["actions"][1:4]):
            row, image = observe_pull(brush, gesture(a, pressure), paint, i)
            height = np.asarray(brush.surface("amount", (76, 100 * i + 40, 132, 21))).reshape(21, 132)
            row["depth_correlation_1mm"] = profile_persistence(height, 20)
            rows.append(row)
            images.append(image)
    return rows, images


def long_pulls():
    """Use the frozen normal-step gains on paths closer to the real sheet length."""
    coarse = json.loads((OUT / "contact.json").read_text())
    assert coarse["kernel"] == NATIVE_ID
    rows = []
    with kernel(ABI, HOOKS) as lib:
        lib.probe_contact_delivery.argtypes = [ct.c_void_p, ct.c_float]
        lib.probe_contact_delivery.restype = None
        doc, _ = study(.86, "prepared")
        width = extend_body(doc)
        load = doc["actions"][0]
        with Engine(doc) as brush:
            brush.apply(dict(load, amount=.2))
            target = stocks(brush).sum()
        sample_poses = doc["actions"][1]["points"]
        span = [round(sample_poses[0][1]), round(sample_poses[-1][1])]
        centers = [50, 50]
        bands = {}
        plate = Image.new("RGB", (width, len(CASES) * 228), "#faf8f4")
        draw = ImageDraw.Draw(plate)
        for index, (wipe, pressure) in enumerate(CASES):
            gain = next(r["gain"] for r in coarse["rows"] if r["support"] == "prepared" and r["wipe"] == wipe)
            for j, (label, rate) in enumerate((("Recommended", 0), ("Overlap-weighted", gain))):
                with Engine(doc) as brush:
                    lib.probe_contact_delivery(brush.handle, rate)
                    start(brush, load, wipe, target)
                    brush.apply(gesture(doc["actions"][1], pressure))
                    rgb = brush.pixels((0, 0, width, 100))
                    image = Image.frombytes("RGB", rgb[:2], rgb[2])
                    band, _ = strip(color_chroma(np.asarray(image), 2), span, centers, doc["brushes"]["flat"])
                    bands[(wipe, label)] = band
                    row = brush.stats()
                    assert abs(row["balance_error"]) < .002
                    rows.append(dict(wipe=wipe, pressure=pressure, arm=label, gain=rate,
                                     deposit=row["last_stroke"]["deposited"], balance=row["balance_error"]))
                    y = 114 * (index * 2 + j)
                    draw.text((4, y + 1), f"{label} / {wipe} / pressure {pressure:.2f}", fill="black")
                    plate.paste(image, (0, y + 14))
                print("long", wipe, label, flush=True)
        for row in rows:
            reference, _ = sample_phase(bands[("Loaded", row["arm"])], span, "body")
            scale = float(np.quantile(reference, .95))
            row["color_tracks"] = metrics(bands[(row["wipe"], row["arm"])], span, doc["brushes"]["flat"], scale)
    plate.save(OUT / "Long-pulls.png")
    save(OUT / "long-pulls.json", dict(kernel=NATIVE_ID, travel_widths=12, rows=rows))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--fine", action="store_true", help="halve movement and tip stamp steps")
    mode.add_argument("--long", action="store_true", help="replay a twelve-width pull with frozen gains")
    args = p.parse_args()
    if args.long:
        long_pulls()
        return
    fine = args.fine
    OUT.mkdir(parents=True, exist_ok=True)
    hooks = HOOKS.copy()
    if fine:
        hooks.extend([("std::ceil(sweep / .72)", "std::ceil(sweep / .36)"),
                      ("std::ceil(travel / .78f)", "std::ceil(travel / .39f)")])
        coarse = json.loads((OUT / "contact.json").read_text())
        assert coarse["kernel"] == NATIVE_ID
    rows = []
    with kernel(ABI, hooks) as lib:
        lib.probe_contact_delivery.argtypes = [ct.c_void_p, ct.c_float]
        lib.probe_contact_delivery.restype = None
        for support in ("prepared", "smooth"):
            doc, paint = study(.86, support)
            load = doc["actions"][0]
            with Engine(doc) as brush:
                brush.apply(dict(load, amount=.2))
                target = stocks(brush).sum()
            row_height = 176
            plate = Image.new("RGB", (600, len(CASES) * 3 * row_height), "#faf8f4")
            draw = ImageDraw.Draw(plate)
            for case_index, (wipe, pressure) in enumerate(CASES):
                if fine:
                    gain = next(r["gain"] for r in coarse["rows"]
                                if (r["support"], r["wipe"], r["peak"]) == (support, wipe, pressure))
                else:
                    gain = match_first(doc, load, wipe, target, pressure)
                zero, before = series(doc, paint, load, wipe, target, pressure, 0)
                after, images = series(doc, paint, load, wipe, target, pressure, gain)
                if not fine:
                    np.testing.assert_allclose(after[0]["gross"], zero[0]["gross"], rtol=.001, atol=0)
                rows.append(dict(support=support, wipe=wipe, peak=pressure, gain=gain,
                                 recommended=zero, weighted=after))
                for i, pair in enumerate(zip(before, images)):
                    y = row_height * (case_index * 3 + i)
                    label = f"{wipe} / {pressure:.2f} / pull {i + 1}"
                    for j, (heading, image) in enumerate(zip(("Recommended", "Overlap-weighted"), pair)):
                        draw.text((300 * j + 4, y + 1), f"{heading} / {label}", fill="black")
                        plate.paste(image, (300 * j, y + 17))
                        detail = image.crop((88, 34, 224, 59))
                        plate.paste(detail.resize((272, 50), Image.Resampling.NEAREST),
                                    (300 * j + 4, y + 122))
                print(support, wipe, pressure, gain, flush=True)
            plate.save(OUT / f"{support.capitalize()}{'-fine' if fine else ''}.png")
    save(OUT / ("fine.json" if fine else "contact.json"), dict(kernel=NATIVE_ID, rows=rows))


if __name__ == "__main__":
    main()
