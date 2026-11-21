"""Compare constant, slow-first and fast-first pulls at the same path duration."""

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

OUT = ROOT / "outputs/paint-physics/evidence/speed-delivery"
CASES = (("Even", .2), ("Wipe left", .58), ("Loaded", .58))
PROFILES = (("Constant", 0.), ("Slow first", .65), ("Fast first", -.65))


def retime(action, peak, amplitude):
    first, enter, exit, last = gesture(action, peak)["points"]
    u = np.linspace(0., 1., 65)
    shift = amplitude * (1. - np.cos(2. * np.pi * u)) / (2. * np.pi)
    clock = enter[0] + (exit[0] - enter[0]) * (u + shift)
    x = enter[1] + (exit[1] - enter[1]) * u
    body = [[float(t), float(px), enter[2], enter[3], enter[4]] for t, px in zip(clock, x)]
    return dict(action, points=[first, *body, last])


def measure(brush, action, width):
    knots = np.array(action["points"])
    body_x = np.linspace(knots[1, 1], knots[-2, 1], 9)
    sample_t = np.interp(.5 * (body_x[1:] + body_x[:-1]), knots[:, 1], knots[:, 0])
    snapshots, blocks = [], []

    def record(ms):
        snapshots.append((ms, frame(brush)))

    brush.apply(action, observer=record, interval_ms=4, transfer_sink=lambda b: blocks.append(bytes(b)))
    transfer = np.frombuffer(b"".join(blocks), EVENT)
    stats = brush.stats()
    assert abs(transfer["volume"][transfer["kind"] > 0].sum() - stats["last_stroke"]["deposited"]) < .002
    g = brush.config["canvas"]["ground_map"]
    height = np.asarray(brush.surface("amount", (0, 0, width, 100))).reshape(100, width) * g["paint_unit_um"]
    regions = []
    ends_ms = np.interp(body_x, knots[:, 1], knots[:, 0])
    for i, (left, right) in enumerate(zip(body_x, body_x[1:])):
        local = transfer[(transfer["x"] >= left) & (transfer["x"] < right)]
        selected_ms, state = min(snapshots, key=lambda s: abs(s[0] - sample_t[i]))
        supported = np.isin(state[:, 4], (1, 3))
        wet = height[:, int(np.ceil(left)):int(np.ceil(right))]
        regions.append(dict(
            x=[left, right], duration_ms=ends_ms[i+1]-ends_ms[i], inventory_ms=selected_ms,
            supported=int(supported.sum()), stores=inventory(state, supported),
            tip=float(local["volume"][local["kind"] == 1].sum()),
            gross=float(local["volume"][local["kind"] > 0].sum()),
            height_p95_um=float(np.percentile(wet, 95)),
            above_5um=float((wet >= 5.).mean()),
        ))
    _, balance = check_ledger(brush)
    return dict(body=regions, first_deposit=stats["last_stroke"]["deposited"], balance=balance,
                final_stores=inventory(frame(brush), slice(None)))


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    rows = []
    for support in ("prepared", "smooth"):
        doc, _ = study(.86, support)
        load = doc["actions"][0]
        prints = deepcopy(doc["actions"][2:4])
        extend_body(doc)
        long = doc["actions"][1]
        width = round(long["points"][-1][1]) + 26
        with Engine(doc) as brush:
            brush.apply(dict(load, amount=.2))
            target = stocks(brush).sum()
        plate = Image.new("RGB", (width, 118 * len(CASES) * len(PROFILES)), "#faf8f4")
        draw = ImageDraw.Draw(plate)
        for i, (wipe, peak) in enumerate(CASES):
            for j, (label, amplitude) in enumerate(PROFILES):
                with Engine(doc) as brush:
                    start(brush, load, wipe, target)
                    command = retime(long, peak, amplitude)
                    row = measure(brush, command, width)
                    y = 118 * (i * len(PROFILES) + j)
                    draw.text((4, y + 3), f"{wipe}  /  {label}", fill="black")
                    plate.paste(Image.fromarray(image_at(brush, (0, 0, width, 100))), (0, y + 17))
                    landings = []
                    for p in prints:
                        brush.apply(gesture(p, peak))
                        entry = brush.stats()["last_stroke"]["deposited"]
                        _, error = check_ledger(brush)
                        landings.append(dict(deposit=entry, balance=error))
                    rows.append(dict(support=support, wipe=wipe, pressure=peak, profile=label,
                                     landings=landings, **row))
                    print(support, wipe, label, flush=True)
        plate.save(OUT / f"{support}.png")
    save(OUT / "comparison.json", dict(kernel=NATIVE_ID, rows=rows))


if __name__ == "__main__":
    main()
