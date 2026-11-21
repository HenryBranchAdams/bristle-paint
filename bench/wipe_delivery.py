"""Locate when, where and from which brush stores a matched wipe releases paint."""

import argparse
import ctypes as ct
import hashlib
import json

import numpy as np
from PIL import Image, ImageDraw

from blue_lanes import chroma
from engine import HAIR_FIELDS, TRANSFER_KINDS
from flick_loading import stocks
from live_squeeze import EVENT
from relief_displacement import kernel
from second_pull import image_at, metrics, study
from selective_wipe import wipe_across
from support_handoff import check_ledger
from wet_tile import Engine, NATIVE_ID, ROOT, save

OUT = ROOT / "outputs/paint-physics/evidence/wipe-delivery"
STORE_NAMES = ("tip", "belly", "skin", "pocket")
STORE_COLUMNS = [HAIR_FIELDS.index(name) for name in STORE_NAMES]
CONTACT_COLUMN = HAIR_FIELDS.index("contact")
WIPES = ("Even", "Wipe left", "Wipe right")
POCKET_FLOW_HOOKS = [
    ("struct Engine {", "struct Engine {\n    float pocket_flow_trial = 0;"),
    ("        float cap = a.tip_capacity;", """        if (pocket_flow_trial > 0 && a.supported() && contact > 0) {
            // Trial: a supported tip can wick from between hairs into a thin
            // exterior coat as it travels. Debit that hair's existing pocket.
            float room = std::max(0.f, .12f * a.skin_capacity - a.skin.amount);
            float exchange = a.pocket.amount * -std::expm1(
                -pocket_flow_trial * travel / width * contact * (1.f - peel));
            float q = a.pocket.remove(std::min(room, exchange));
            a.skin.add(q, a.pocket.color);
        }
        float cap = a.tip_capacity;"""),
]
POCKET_FLOW_ABI = """
extern "C" void set_pocket_flow_trial(Engine *engine, float rate) {
    engine->pocket_flow_trial = rate;
}
"""


def inventory(state, selected):
    return dict(zip(STORE_NAMES, state[selected][:, STORE_COLUMNS].sum(axis=0, dtype=float)))


def frame(brush):
    return np.asarray(brush.hair_states("flat")).reshape(-1, len(HAIR_FIELDS))


def regions(final, rgb, blank, paint, lift_x):
    # Use full lane height so an edge wipe cannot improve a metric just by
    # moving its main band beyond a centered scoring window.
    windows = {"body": slice(76, 208), "ending": slice(lift_x - 14, lift_x + 25)}
    result = {}
    for name, window in windows.items():
        depth = final[:, window]
        back = chroma(blank[:, window])
        blue = (chroma(rgb[:, window]) - back) / (chroma(paint) - back)
        result[name] = dict(
            mean_depth_um=float(depth.mean()),
            covered_above_5um_fraction=float((depth > 5).mean()),
            p95_depth_um=float(np.percentile(depth, 95)),
            peak_height_um=float(depth.max()),
            strong_chroma_fraction=float((blue > .75).mean()),
        )
    return result


def observe_pull(brush, action, paint, index):
    rect = (0, 100 * index, 300, 100)
    blank = image_at(brush, rect)
    assert not any(brush.surface("amount", rect))
    before = frame(brush)
    observations, blocks = [], []

    def record(ms):
        observations.append((ms, frame(brush)))

    brush.apply(action, observer=record, interval_ms=2, transfer_sink=lambda block: blocks.append(bytes(block)))
    stats = brush.stats()
    gross = stats["last_stroke"]["deposited"]
    events = np.frombuffer(b"".join(blocks), EVENT)
    np.testing.assert_allclose(events["volume"][events["kind"] > 0].sum(), gross, atol=.001, rtol=0)
    np.testing.assert_allclose(events["volume"][events["kind"] == 0].sum(),
                               stats["last_stroke"]["picked_up"], atol=.001, rtol=0)
    np.testing.assert_allclose(events["donor"][events["kind"] > 0].sum(),
                               stats["tracer"]["last_deposited"], atol=.001, rtol=0)
    _, error = check_ledger(brush)
    _, entry, lift, finish = action["points"]
    parts = {}
    # The pose at the last full-pressure knot belongs to the steady body.
    phase_boundaries = np.array([entry[0], lift[0]]) + 1e-6
    phase = np.searchsorted(phase_boundaries, events["ms"])
    assert np.all(events["ms"] <= finish[0] + 1e-6)
    for index_in_stroke, name in enumerate(("entry", "body", "lift")):
        selection = phase == index_in_stroke
        volumes = np.bincount(events["kind"][selection], weights=events["volume"][selection],
                              minlength=len(TRANSFER_KINDS))
        parts[name] = dict(zip(TRANSFER_KINDS, map(float, volumes)))
    np.testing.assert_allclose(sum(sum(v[k] for k in TRANSFER_KINDS[1:]) for v in parts.values()),
                               gross, atol=.001, rtol=0)

    moments = {"first contact": 0, "early body": 100, "middle body": 250,
               "before lift": lift[0] - 2, "during lift": (lift[0] + finish[0]) / 2}
    samples = {}
    for name, requested in moments.items():
        ms, state = min(observations, key=lambda pair: abs(pair[0] - requested))
        firm = state[:, CONTACT_COLUMN] == 1
        supported = firm | (state[:, CONTACT_COLUMN] == 3)
        samples[name] = dict(ms=ms, firm_count=int(firm.sum()), supported_count=int(supported.sum()),
                             all=inventory(state, slice(None)), supported=inventory(state, supported))
    rgb = image_at(brush, rect)
    height_unit = brush.config["canvas"]["ground_map"]["paint_unit_um"]
    depth = np.asarray(brush.surface("amount", rect)).reshape(rect[3], rect[2]) * height_unit
    return dict(
        gross=gross, balance=error, entry_stores=inventory(before, slice(None)),
        end_stores=inventory(frame(brush), slice(None)), phases=parts, snapshots=samples,
        rgb_sha256=hashlib.sha256(rgb).hexdigest(), body_window=metrics(rgb, blank, paint, depth),
        regions=regions(depth, rgb, blank, paint, round(lift[1])),
    ), Image.fromarray(rgb)


def measure(doc, paint, load, mode, target, pressure, setup=None):
    actions = [load]
    results, images = [], []
    with Engine(doc) as brush:
        if setup is not None:
            setup(brush)
        brush.apply(load)
        if mode in WIPES:
            actions.extend(wipe_across(brush, mode, target))
            np.testing.assert_allclose(stocks(brush).sum(), target, atol=.0002, rtol=0)
        for index, gesture in enumerate(doc["actions"][1:4]):
            action = dict(gesture, points=[
                [ms, x, y, p * pressure / .58, angle] for ms, x, y, p, angle in gesture["points"]
            ])
            record, image = observe_pull(brush, action, paint, index)
            actions.append(action)
            results.append(record)
            images.append(image)
        pixels = brush.pixels()[2]
        final_stats = brush.stats()
    # Reproduce the observed run using ordinary actions and no event or pose observer.
    with Engine(doc) as brush:
        if setup is not None:
            setup(brush)
        for action in actions:
            brush.apply(action)
        assert brush.pixels()[2] == pixels
        assert brush.stats() == final_stats
    return results, images


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    previous = json.loads((OUT.parent / "selective-wipe/comparison.json").read_text())
    rows = []
    for support in ("prepared", "smooth"):
        doc, paint = study(.86, support)
        load = doc["actions"][0]
        with Engine(doc) as brush:
            brush.apply(dict(load, amount=.2))
            target = stocks(brush).sum()
        cases = [(mode, pressure) for pressure in (.2, .58) for mode in WIPES]
        cases.append(("Loaded", .58))
        plate = Image.new("RGB", (900, 164 * len(cases)), "#faf8f4")
        draw = ImageDraw.Draw(plate)
        for row, (mode, pressure) in enumerate(cases):
            results, images = measure(doc, paint, load, mode, target, pressure)
            if mode in WIPES:
                old = next(r for r in previous["rows"] if (r["support"], r["mode"], r["peak"]) ==
                           (support, mode, pressure))
                for result, baseline in zip(results[:2], old["pulls"]):
                    np.testing.assert_allclose(result["gross"], baseline["deposit"], atol=.0001, rtol=0)
                    assert result["body_window"]["blue_rich"] == baseline["blue_rich"]
            for pull, image in enumerate(images):
                x, y = 300 * pull, 164 * row
                draw.text((x + 4, y + 2), f"{mode}, {pressure:.2f} pressure, pull {pull + 1}", fill="black")
                plate.paste(image, (x, y + 16))
                # Body and ending use the same native scale in the detail strip.
                plate.paste(image.crop((145, 40, 285, 61)).resize((280, 42), Image.Resampling.NEAREST),
                            (x + 4, y + 116))
            rows.append(dict(support=support, wipe=mode, peak=pressure, pulls=results))
            print(support, mode, pressure, flush=True)
        plate.save(OUT / f"{support.capitalize()}.png")
    save(OUT / "measurements.json", dict(kernel=NATIVE_ID, pitches_um=50, rows=rows))


def pocket_flow():
    baseline = json.loads((OUT / "measurements.json").read_text())
    assert baseline["kernel"] == NATIVE_ID
    rows = []
    with kernel(POCKET_FLOW_ABI, POCKET_FLOW_HOOKS) as lib:
        lib.set_pocket_flow_trial.argtypes = [ct.c_void_p, ct.c_float]
        lib.set_pocket_flow_trial.restype = None
        for support in ("prepared", "smooth"):
            doc, paint = study(.86, support)
            load = doc["actions"][0]
            with Engine(doc) as brush:
                brush.apply(dict(load, amount=.2))
                target = stocks(brush).sum()
            cases = (("Even", .2), ("Wipe left", .58), ("Loaded", .58))
            plate = Image.new("RGB", (600, 126 * len(cases)), "#faf8f4")
            draw = ImageDraw.Draw(plate)
            for row, (mode, pressure) in enumerate(cases):
                expected = next(r for r in baseline["rows"] if
                                (r["support"], r["wipe"], r["peak"]) == (support, mode, pressure))
                for index, rate in enumerate((0, 4)):
                    results, images = measure(doc, paint, load, mode, target, pressure,
                                              lambda b: lib.set_pocket_flow_trial(b.handle, rate))
                    if rate == 0:
                        assert results == expected["pulls"]
                    x, y = 300 * index, 126 * row
                    label = "pocket flow trial" if rate else "recommended"
                    draw.text((x + 4, y + 4), f"{mode}, pull 2, {label}", fill="black")
                    plate.paste(images[1], (x, y + 20))
                    rows.append(dict(support=support, wipe=mode, peak=pressure, rate=rate, pulls=results))
            plate.save(OUT / f"{support.capitalize()}-pocket-flow.png")
        lift = rounded_lift(lib)
    save(OUT / "pocket-flow.json", dict(kernel=NATIVE_ID, rows=rows, rounded_lift=lift))


def rounded_lift(lib):
    from lift_supply import GESTURE, geometry, receiver_actions

    starter = json.loads((ROOT / "studies/artist-oil.json").read_text())
    doc = geometry(starter, "prepared", large=True)
    rows = []
    plate = Image.new("RGB", (512, 196), "#faf8f4")
    draw = ImageDraw.Draw(plate)
    for index, rate in enumerate((0, 4)):
        with Engine(doc) as brush:
            lib.set_pocket_flow_trial(brush.handle, rate)
            brush.apply(dict(doc["actions"][3], amount=.2, tracer=1))
            brush.apply(GESTURE)
            stats = brush.stats()
            row = dict(rate=rate, stroke=stats["last_stroke"], donor_prints=[])
            rgb = image_at(brush, (0, 0, 256, 112))
            x = index * 256
            draw.text((x + 4, 4), "Pocket flow trial" if rate else "Recommended", fill="black")
            image = Image.fromarray(rgb)
            plate.paste(image, (x, 20))
            plate.paste(image.crop((151, 39, 249, 66)).resize((196, 54), Image.Resampling.NEAREST),
                        (x + 4, 138))
            for action in receiver_actions(doc):
                brush.apply(action)
                tracer = brush.stats()["tracer"]
                row["donor_prints"].append(tracer["last_deposited"] - tracer["last_picked_up"])
            _, row["balance"] = check_ledger(brush)
            rows.append(row)
    plate.save(OUT / "Rounded-lift.png")
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pocket-flow", action="store_true", help="test pocket to exterior flow on the saved pulls")
    args = parser.parse_args()
    if args.pocket_flow:
        pocket_flow()
    else:
        main()
