"""Compare pressure-assisted interior feed with the current time-only equilibrium."""

import argparse
import ctypes as ct
from copy import deepcopy
import json

import numpy as np
from PIL import Image, ImageDraw

from contact_delivery import extend_body, gesture, start
from dwell_delivery import CASES, OUT as DWELL, intervention, measure
from engine import TRANSFER_KINDS
from flick_loading import stocks
from live_squeeze import EVENT
from relief_displacement import kernel
from second_pull import image_at, study
from support_handoff import check_ledger
from wet_tile import Engine, NATIVE_ID, ROOT, save

OUT = ROOT / "outputs/paint-physics/evidence/pressure-feed"
HOOKS = [
    ("struct Engine {", "struct Engine {\n    float compressible_charge=0.f, trial_tip_gain=1.f;\n    bool firm_feed=false;"),
    ("    Paint lateral_in;", "    float firm_feed_force=0.f;\n    Paint lateral_in;"),
    ("            float bridge_reach = .15f * peel", """            a.firm_feed_force = pressure>0 ? force : 0.f;
            float bridge_reach = .15f * peel"""),
    (
        "            for (auto &a : b.hairs)\n"
        "                BrushFeed::exchange(a.belly, a.tip, a.belly_capacity, a.tip_capacity, fraction);",
        """            for (auto &a : b.hairs) {
                double capacity = a.belly_capacity;
                if (compressible_charge>0 && a.supported()) {
                    float press=firm_feed ? a.firm_feed_force : unit(a.tip_overlap/(1.f-a.reach));
                    // A smaller interior pore volume favors delivery toward
                    // the tip. Keep actual paint and transfer bounds intact.
                    capacity*=1.f-compressible_charge*std::sqrt(press);
                }
                BrushFeed::exchange(a.belly, a.tip, capacity, a.tip_capacity, fraction);
            }""",
    ),
    ("            tip_share = std::min(1.f, tip_budget / wanted);",
     "            tip_budget*=trial_tip_gain;\n            tip_share = std::min(1.f, tip_budget / wanted);"),
]
ABI = """
extern "C" void set_trial_charge_compression(Engine *engine, float fraction, float gain) {
    engine->compressible_charge = fraction;
    engine->trial_tip_gain = gain;
}
extern "C" void set_firm_feed(Engine *engine, bool enabled) { engine->firm_feed=enabled; }
"""


def calibrate(doc, load, wipe, target, action, deposited):
    def run(gain):
        with Engine(doc) as brush:
            brush.lib.set_trial_charge_compression(brush.handle, .75, gain)
            start(brush, load, wipe, target)
            brush.apply(action)
            return brush.stats()["last_stroke"]["deposited"]
    low, high = 0., 1.
    assert run(low) <= deposited <= run(high)
    for _ in range(15):
        gain = .5 * (low + high)
        value = run(gain)
        if abs(value - deposited) <= .001 * deposited:
            return gain
        if value > deposited:
            high = gain
        else:
            low = gain
    raise AssertionError("could not match gross deposit with one fixed tip gain")


def cross_and_print(lib, settings, *, trace=False, receiver_settings=None):
    from lift_gesture_replay import receiver_actions

    doc = json.loads((ROOT / "studies/artist-flat.json").read_text())
    rows = []
    for compression, gain, firm_only in settings:
        with Engine(doc) as brush:
            for action in doc["actions"][:4]:
                brush.apply(action)
            lib.set_trial_charge_compression(brush.handle, compression, gain)
            lib.set_firm_feed(brush.handle, firm_only)
            for index, action in enumerate([doc["actions"][4], *receiver_actions(doc)]):
                if index==1 and receiver_settings is not None:
                    compression, gain, firm_only = receiver_settings
                    lib.set_trial_charge_compression(brush.handle, compression, gain)
                    lib.set_firm_feed(brush.handle, firm_only)
                blocks = []
                if trace:
                    before = brush.brush_inventory("flat")["stores"]
                    brush.apply(action, transfer_sink=lambda block: blocks.append(bytes(block)))
                else:
                    brush.apply(action)
                stats = brush.stats()
                tracer = stats["tracer"]
                _, balance = check_ledger(brush)
                row = dict(compression=compression, tip_gain=gain, firm_only=firm_only, stroke=index,
                           donor_picked=tracer["last_picked_up"], donor_printed=tracer["last_deposited"],
                           gross=stats["last_stroke"]["deposited"], balance=balance,
                           displaced=stats["last_stroke"]["displaced_volume"])
                if trace:
                    after = brush.brush_inventory("flat")["stores"]
                    tape = np.frombuffer(b"".join(blocks), EVENT)
                    volumes = np.bincount(tape["kind"], weights=tape["donor"], minlength=len(TRANSFER_KINDS))
                    np.testing.assert_allclose([volumes[0], volumes[1:].sum()],
                                               [row["donor_picked"], row["donor_printed"]], rtol=0., atol=.001)
                    row.update(donor_before={k:v["native_donor_volume"] for k,v in before.items()},
                               donor_after={k:v["native_donor_volume"] for k,v in after.items()},
                               donor_by_route=dict(zip(TRANSFER_KINDS, volumes.tolist())))
                rows.append(row)
    return rows


def main(matched, firm_only):
    OUT.mkdir(parents=True, exist_ok=True)
    baseline = json.loads((DWELL / "comparison.json").read_text())
    assert baseline["kernel"] == NATIVE_ID
    rows = []
    with kernel(ABI, HOOKS) as lib:
        lib.set_trial_charge_compression.argtypes = [ct.c_void_p, ct.c_float, ct.c_float]
        lib.set_trial_charge_compression.restype = None
        lib.set_firm_feed.argtypes = [ct.c_void_p, ct.c_bool]
        lib.set_firm_feed.restype = None
        if firm_only:
            prior = json.loads((OUT / "matched.json").read_text())
            loaded_gain = next(r["tip_gain"] for r in prior["rows"] if
                               (r["support"], r["wipe"], r["compression"]) == ("prepared", "Loaded", .75))
            settings = [(0., 1., False), (.75, loaded_gain, False), (.75, loaded_gain, True)]
            crossing = cross_and_print(lib, settings, trace=True)
            for expected, actual in zip(prior["crossing"], crossing[:6], strict=True):
                assert all(actual[key] == value for key, value in expected.items())
            stock, pressure, _ = settings
            staged = {
                "stock_cross_trial_prints": cross_and_print(lib, [stock], trace=True, receiver_settings=pressure),
                "trial_cross_stock_prints": cross_and_print(lib, [pressure], trace=True, receiver_settings=stock),
            }
            save(OUT / "firm-only.json", dict(kernel=NATIVE_ID, crossing=crossing, staged_crossing=staged))
            return

        for support in ("prepared", "smooth"):
            doc, _ = study(.86, support)
            load = doc["actions"][0]
            prints = deepcopy(doc["actions"][2:4])
            extend_body(doc)
            stroke = doc["actions"][1]
            extent = round(stroke["points"][-1][1]) + 26
            with Engine(doc) as brush:
                brush.apply(dict(load, amount=.2))
                target = stocks(brush).sum()
            plate = Image.new("RGB", (extent, 118 * len(CASES) * 2), "#faf8f4")
            draw = ImageDraw.Draw(plate)
            for j, (wipe, peak) in enumerate(CASES):
                comparison = next(r for r in baseline["rows"] if (r["support"], r["wipe"], r["intervention"]) ==
                                  (support, wipe, "unchanged"))
                action = intervention(stroke, peak, "unchanged")
                match = calibrate(doc, load, wipe, target, action[0], comparison["gross"]) if matched else 1.
                if support == "prepared" and wipe == "Loaded":
                    loaded_gain = match
                for k, compression in enumerate((0., .75)):
                    with Engine(doc) as brush:
                        gain = match if compression else 1.
                        lib.set_trial_charge_compression(brush.handle, compression, gain)
                        start(brush, load, wipe, target)
                        result = measure(brush, *action, extent)
                        if not compression:
                            assert all(comparison[key] == value for key, value in result.items())
                        elif matched:
                            np.testing.assert_allclose(result["gross"], comparison["gross"], atol=.001, rtol=.001)
                        region = (0, 0, extent, 100)
                        height = np.asarray(brush.surface("amount", region)).reshape(100, extent)
                        height_um = height * doc["canvas"]["ground_map"]["paint_unit_um"]
                        body = height_um[14:86, 84:extent-70]
                        y = 118 * (2*j+k)
                        draw.text((4, y + 3), f"{wipe}  /  {'pressure-assisted feed' if compression else 'recommended'}",
                                  fill="black")
                        plate.paste(Image.fromarray(image_at(brush, region)), (0, y + 17))
                        followup = []
                        for p in prints:
                            brush.apply(gesture(p, peak))
                            _, error = check_ledger(brush)
                            followup.append(dict(deposit=brush.stats()["last_stroke"]["deposited"], balance=error))
                        rows.append(dict(support=support, wipe=wipe, compression=compression, tip_gain=gain,
                                         body_p95_um=float(np.percentile(body, 95)),
                                         body_bare_fraction=float((body == 0.).mean()),
                                         body_above_5_um=float((body >= 5.).mean()),
                                         followup=followup, **result))
                        print(support, wipe, compression, flush=True)
            plate.save(OUT / f"{support}{'-matched' if matched else ''}.png")
        settings = [(0., 1., False), (.75, loaded_gain if matched else 1., False)]
        crossing = cross_and_print(lib, settings)
    name = "matched.json" if matched else "comparison.json"
    save(OUT / name, dict(kernel=NATIVE_ID, rows=rows, crossing=crossing))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--matched", action="store_true", help="match the first gross deposit")
    modes.add_argument("--firm-only", action="store_true", help="test firm contact on a wet stripe")
    args = parser.parse_args()
    main(args.matched, args.firm_only)
