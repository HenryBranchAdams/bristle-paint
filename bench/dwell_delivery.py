"""Compare a stationary contact with slower travel at the same late timing."""

from copy import deepcopy

import numpy as np
from PIL import Image, ImageDraw

from contact_delivery import extend_body, gesture, start
from flick_loading import stocks
from live_squeeze import EVENT
from second_pull import image_at, study
from support_handoff import check_ledger
from wet_tile import Engine, NATIVE_ID, ROOT, save
from wipe_delivery import frame, inventory

OUT = ROOT / "outputs/paint-physics/evidence/dwell-delivery"
CASES = (("Even", .20), ("Wipe left", .58), ("Loaded", .58))
MODES = ("unchanged", "hold", "slow travel")
DELAY_MS = 200.


def intervention(stroke, peak, mode):
    first, entry, release, end = gesture(stroke, peak)["points"]
    rate = (release[0] - entry[0]) / (release[1] - entry[1])
    # Compare the same physical segment. Hold at its end so both added-time
    # commands share the exact clock and speed in the following segment.
    before = entry[1] + .45 * (release[1] - entry[1])
    after = before + 60.
    time_before = entry[0] + rate * (before - entry[1])
    time_after = entry[0] + rate * (after - entry[1])
    delay = 0. if mode == "unchanged" else DELAY_MS
    at_start = [time_before, before, *entry[2:]]
    at_end = [time_after + delay, after, *entry[2:]]
    transition = [[time_after, after, *entry[2:]]] if mode == "hold" else []
    tail = [[t + delay, x, y, pressure, angle] for t, x, y, pressure, angle in (release, end)]
    action = dict(stroke, points=[first, entry, at_start, *transition, at_end, *tail])
    return action, before, after, time_before, time_after, delay


def phase_summary(events):
    return dict(deposited=float(events["volume"][events["kind"] > 0].sum()),
                direct_tip=float(events["volume"][events["kind"] == 1].sum()),
                picked_up=float(events["volume"][events["kind"] == 0].sum()))


def measure(brush, command, x0, x1, t0, t1, delay, extent):
    snapshots, blocks = [], []

    def observe(ms):
        snapshots.append((ms, frame(brush)))

    brush.apply(command, observer=observe, interval_ms=3, transfer_sink=lambda b: blocks.append(bytes(b)))
    tape = np.frombuffer(b"".join(blocks), EVENT)
    last = brush.stats()["last_stroke"]
    assert abs(last["deposited"] - phase_summary(tape)["deposited"]) < .002
    output = {}
    for name, time_ms in (("before added time", t0), ("at the end of normal travel time", t1),
                          ("rejoin", t1 + delay), ("downstream", t1 + delay + 60.)):
        ms, hairs = min(snapshots, key=lambda s: abs(s[0] - time_ms))
        supported = np.isin(hairs[:, 4], (1, 3))
        output[name] = dict(ms=ms, all=inventory(hairs, slice(None)), on_surface=inventory(hairs, supported))
    timed = tape[(tape["ms"] >= t0) & (tape["ms"] < t1 + delay)]
    after = tape[(tape["ms"] >= t1 + delay) & (tape["ms"] < t1 + delay + 120.)]
    g = brush.config["canvas"]["ground_map"]
    height = np.asarray(brush.surface("amount", (0, 0, extent, 100))).reshape(100, extent) * g["paint_unit_um"]
    bands = {}
    for name, (left, right) in (("conditioning", (x0, x1)), ("downstream", (x1 + 14., x1 + 74.))):
        selection = (tape["x"] >= left) & (tape["x"] < right)
        area = height[:, int(np.ceil(left)):int(np.ceil(right))]
        bands[name] = dict(x=[left, right], **phase_summary(tape[selection]),
                           height_p95_um=float(np.percentile(area, 95)),
                           thick_fraction=float((area > 5.).mean()))
    delay_only = tape[(tape["ms"] > t1 + 1e-6) & (tape["ms"] <= t1 + delay)]
    _, balance = check_ledger(brush)
    return dict(gross=last["deposited"], balance=balance, inventory=output, bands=bands,
                during_interval=phase_summary(timed), after_rejoining=phase_summary(after),
                during_extra_time=phase_summary(delay_only))


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    rows = []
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
        plate = Image.new("RGB", (extent, 118 * len(CASES) * len(MODES)), "#faf8f4")
        draw = ImageDraw.Draw(plate)
        for i, (wipe, peak) in enumerate(CASES):
            base = None
            for j, mode in enumerate(MODES):
                command, x0, x1, t0, t1, delay = intervention(stroke, peak, mode)
                if mode == "hold":
                    base = command["points"][-3:]
                elif mode == "slow travel":
                    assert command["points"][-3:] == base
                with Engine(doc) as brush:
                    start(brush, load, wipe, target)
                    result = measure(brush, command, x0, x1, t0, t1, delay, extent)
                    y = 118 * (i * len(MODES) + j)
                    draw.text((4, y + 3), f"{wipe}  /  {mode}", fill="black")
                    plate.paste(Image.fromarray(image_at(brush, (0, 0, extent, 100))), (0, y + 17))
                    landings = []
                    for p in prints:
                        brush.apply(gesture(p, peak))
                        _, balance = check_ledger(brush)
                        landings.append(dict(deposit=brush.stats()["last_stroke"]["deposited"], balance=balance))
                    rows.append(dict(support=support, wipe=wipe, peak=peak, intervention=mode,
                                     followup=landings, **result))
                    print(support, wipe, mode, flush=True)
        plate.save(OUT / f"{support}.png")
    save(OUT / "comparison.json", dict(kernel=NATIVE_ID, added_time_ms=DELAY_MS, rows=rows))


if __name__ == "__main__":
    main()
