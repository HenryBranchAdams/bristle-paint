"""Measure track handoffs during lean and ferrule-angle changes."""

import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from contact_delivery import extend_body, gesture, start
from flick_loading import stocks
from live_squeeze import EVENT
from oil_sheet_reference import color_chroma, metrics, sample_phase, strip
from relief_displacement import kernel
from second_pull import image_at, study
from selective_wipe import wipe_across
from support_handoff import check_ledger
from wet_tile import Engine, NATIVE_ID, ROOT, save
from wipe_delivery import frame

OUT = ROOT / "outputs/paint-physics/evidence/track-takeover"
CASES = (("Even", .20), ("Wipe left", .58), ("Loaded", .58))
ARMS = ("straight", "changing lean", "alternating angle")


def travel(action, peak, arm, subdivision):
    points = np.asarray(gesture(action, peak)["points"])
    x0, x1 = points[1:3, 1]
    wave_x = np.linspace(x0, x1, 17)
    wave = np.sin(np.linspace(0, 4 * np.pi, len(wave_x)))
    knots = np.unique(np.r_[points[:, 1], wave_x])
    samples = np.r_[np.concatenate([
        np.linspace(left, right, subdivision, endpoint=False) for left, right in zip(knots, knots[1:])
    ]), knots[-1]]
    timed = []
    for x in samples:
        t, y, pressure, angle = (float(np.interp(x, points[:, 1], points[:, i])) for i in (0, 2, 3, 4))
        value = float(np.interp(x, wave_x, wave, left=0., right=0.))
        lean = .45 * value if arm == "changing lean" else 0.
        if arm == "alternating angle":
            angle += 45. * value
        timed.append([t, float(x), y, pressure, angle, lean])
    return dict(action, points=timed)


def source_field(events, rect, hair_count, um_per_volume):
    left, top, width, height = rect
    inside = ((events["x"] >= left) & (events["x"] < left + width) &
              (events["y"] >= top) & (events["y"] < top + height))
    contacts = events[inside & (events["kind"] == 1)]
    shape = (hair_count, height, width)
    lanes = np.zeros(shape, dtype=float)
    np.add.at(lanes, (contacts["first_hair"], contacts["y"] - top, contacts["x"] - left),
              contacts["volume"] * um_per_volume)
    tape = events[inside]
    net = np.zeros(shape[1:], dtype=float)
    np.add.at(net, (tape["y"] - top, tape["x"] - left),
              np.where(tape["kind"] == 0, -1., 1.) * tape["volume"] * um_per_volume)
    return lanes, net


def center_contacts(lanes, window):
    total = lanes.sum(axis=0)
    lateral = np.arange(lanes.shape[1])
    mass = total.sum(axis=0)
    kernel = np.ones(window)
    # Estimate overall steering over a millimeter. An isolated change in
    # which hair prints should not itself shift the registration of a track.
    centers = np.convolve(lateral @ total, kernel, "same") / np.maximum(np.convolve(mass, kernel, "same"), 1e-15)
    live = mass > 0
    center = np.median(centers[live])
    for column in np.flatnonzero(live):
        positions = lateral + centers[column] - center
        for i in range(lanes.shape[0]):
            lanes[i, :, column] = np.interp(positions, lateral, lanes[i, :, column], left=0., right=0.)
    return centers[live]


def track_stats(lanes, offset):
    total = lanes.sum(axis=0)
    shares = lanes / np.where(total > 0, total, 1.)
    minimum = np.minimum(total[:, :-offset], total[:, offset:])
    active = minimum >= .1
    owner = np.argmax(shares, axis=0)
    shared = np.minimum(shares[:, :, :-offset], shares[:, :, offset:]).sum(axis=0)
    mean_share = float(np.average(shared[active], weights=minimum[active])) if active.any() else None
    same = owner[:, :-offset] == owner[:, offset:]
    same_share = float(np.average(same[active], weights=minimum[active])) if active.any() else None
    profiles = total - total.mean(axis=0)
    a, b = profiles[:, :-offset], profiles[:, offset:]
    denominator = np.linalg.norm(a, axis=0) * np.linalg.norm(b, axis=0)
    columns = denominator > 0
    r = float(np.mean((a * b).sum(axis=0)[columns] / denominator[columns])) if columns.any() else None
    return dict(paired_sites=int(active.sum()), source_overlap=mean_share,
                same_dominant_hair=same_share, depth_correlation=r)


def brush_neighbors(samples):
    # Effective footprint radii provide a repeatable proxy for tip proximity.
    # An x/y overlap alone does not resolve a real three-dimensional meniscus.
    state = np.asarray(samples)
    n = state.shape[1]
    i, j = np.triu_indices(n, 1)
    supported = np.isin(state[:, :, 4], (1, 3))
    d = np.linalg.norm(state[:, i, 2:4] - state[:, j, 2:4], axis=-1)
    radii = state[:, i, 5] + state[:, j, 5]
    result = []
    for reach in (.75, 1., 1.25):
        close = supported[:, i] & supported[:, j] & (d <= reach * radii)
        result.append(dict(reach_in_radius_sums=reach, distinct_pairs=int(close.any(axis=0).sum()),
                           pairs_beyond_root_neighbors=int(close[:, j - i > 1].any(axis=0).sum()),
                           entrances=int((~close[:-1] & close[1:]).sum()),
                           exits=int((close[:-1] & ~close[1:]).sum())))
    return result


def traced_pull(brush, command, index, long, native_width):
    top = 100 * index
    wide_rect = (0, top, native_width, 100)
    body = (76, top + 10, native_width - 160, 80) if long else (76, top + 10, 132, 80)
    blocks, samples = [], []

    def observe(ms):
        if long and command["points"][0][0] + 200 < ms < command["points"][-1][0] - 230:
            samples.append(frame(brush))

    brush.apply(command, observer=observe, interval_ms=6, transfer_sink=lambda b: blocks.append(bytes(b)))
    tape = np.frombuffer(b"".join(blocks), EVENT)
    _, balance = check_ledger(brush)
    stats = brush.stats()
    volume = stats["last_stroke"]["deposited"]
    np.testing.assert_allclose(tape["volume"][tape["kind"] > 0].sum(), volume, atol=.002, rtol=0)
    g = brush.config["canvas"]["ground_map"]
    dx = g["mm_per_unit"] / brush.pixels_per_unit
    millimeter = round(1. / dx)
    lanes, net = source_field(tape, body, len(stocks(brush)), g["paint_unit_um"] * brush.pixels_per_unit**2)
    original = track_stats(lanes, millimeter)
    height = np.asarray(brush.surface("amount", body)).reshape(body[3], body[2]) * g["paint_unit_um"]
    # This residual includes post-deposit pressure movement and resting flow.
    surface_change = float(np.abs(height - net).sum() / max(height.sum(), 1.e-15))
    fingerprint = image_at(brush, wide_rect)
    centers = center_contacts(lanes, millimeter + 1)
    row = dict(deposited=volume, balance=balance, remaining=stats["brushes"]["flat"]["load"],
               displaced=stats["last_stroke"]["displaced_volume"], center_travel_mm=float(np.ptp(centers) * dx),
               depth_p95_um=float(np.percentile(height, 95)), substantial_fraction=float((height >= 5.).mean()),
               post_exchange_surface_difference=surface_change, as_laid=original,
               centered=track_stats(lanes, millimeter), rgb_sha256=hashlib.sha256(fingerprint).hexdigest())
    if samples:
        row["close_pairs"] = brush_neighbors(samples)
    return row, Image.fromarray(fingerprint)


def run(subdivision, fine_movement=False):
    OUT.mkdir(parents=True, exist_ok=True)
    rows = []
    for support in ("prepared", "smooth"):
        doc, _ = study(.86, support)
        load = doc["actions"][0]
        prints = deepcopy(doc["actions"][2:4])
        extend_body(doc)
        path = doc["actions"][1]
        extent = round(path["points"][-1][1]) + 26
        with Engine(doc) as brush:
            brush.apply(dict(load, amount=.2))
            target = stocks(brush).sum()
        plate = Image.new("RGB", (extent, 118 * len(CASES) * len(ARMS)), "#faf8f4")
        draw = ImageDraw.Draw(plate)
        for j, (wipe, peak) in enumerate(CASES):
            for k, arm in enumerate(ARMS):
                with Engine(doc) as brush:
                    start(brush, load, wipe, target)
                    first = travel(path, peak, arm, subdivision)
                    first_row, image = traced_pull(brush, first, 0, True, extent)
                    landings = [traced_pull(brush, gesture(p, peak), n, False, 300)[0]
                                for n, p in enumerate(prints, 1)]
                rows.append(dict(support=support, wipe=wipe, peak=peak, arm=arm,
                                 first=first_row, landings=landings))
                y = 118 * (j * len(ARMS) + k)
                draw.text((4, y + 3), f"{wipe}  /  {arm}", fill="black")
                plate.paste(image, (0, y + 17))
                print(support, wipe, arm, flush=True)
        if subdivision == 1 and not fine_movement:
            plate.save(OUT / f"{support}-{subdivision}.png")
    name = "tracks-fine" if fine_movement else f"tracks-{subdivision}"
    save(OUT / f"{name}.json", dict(kernel=NATIVE_ID, subdivision=subdivision, rows=rows))


def compare_color():
    """Apply the photographic comparison's scale and color metric to the prepared panel."""
    with Image.open(OUT / "prepared-1.png") as image:
        plate = np.asarray(image.convert("RGB"))
    assert plate.shape[:2] == (1062, 774)
    span = [28, 748]
    rows = []
    for k, arm in enumerate(ARMS):
        bands = []
        for j, (wipe, _) in enumerate(CASES):
            y = 118 * (j * len(ARMS) + k) + 17
            source = plate[y:y + 100]
            band, _ = strip(color_chroma(source, 2), span, [50, 50], 60)
            bands.append((wipe, band))
        loaded, _ = sample_phase(bands[-1][1], span, "body")
        scale = float(np.quantile(loaded, .95))
        for wipe, band in bands:
            rows.append(dict(wipe=wipe, arm=arm, color_tracks=metrics(band, span, 60, scale)))
    save(OUT / "color-tracks.json", dict(kernel=NATIVE_ID, rows=rows))


def export_example(destination):
    doc, _ = study(.86, "prepared")
    load = doc["actions"][0]
    prints = deepcopy(doc["actions"][2:4])
    extend_body(doc)
    with Engine(doc) as brush:
        brush.apply(dict(load, amount=.2))
        target = stocks(brush).sum()
    with Engine(doc) as brush:
        brush.apply(load)
        wipes = wipe_across(brush, "Wipe left", target)
    actions = [load, *wipes, travel(doc["actions"][1], .58, "alternating angle", 1)]
    actions += [gesture(p, .58) for p in prints]
    save(destination, dict(doc, actions=actions))


def turn_during(action, first, last, excursion):
    """Add one angle excursion while retaining all original position and pressure knots."""
    points = np.asarray(action["points"])
    knots = np.linspace(first, last, 9)
    angles = excursion * np.sin(np.linspace(0, 2 * np.pi, len(knots)))
    samples = np.unique(np.r_[points[:, 0], knots])
    shifted = []
    for t in samples:
        x, y, pressure, angle = (float(np.interp(t, points[:, 0], points[:, i])) for i in (1, 2, 3, 4))
        angle += float(np.interp(t, knots, angles, left=0., right=0.))
        shifted.append([float(t), x, y, pressure, angle])
    return dict(action, points=shifted)


def wet_and_lift():
    from lift_gesture_replay import receiver_actions
    from lift_supply import GESTURE, geometry

    flat = json.loads((ROOT / "studies/artist-flat.json").read_text())
    oil = json.loads((ROOT / "studies/artist-oil.json").read_text())
    rounded = geometry(oil, "prepared", large=True)
    inputs = (
        ("wet crossing", flat, flat["actions"][:4], flat["actions"][4], (65, 286), (0, 65, 300, 90)),
        ("rounded lift", rounded, [dict(rounded["actions"][3], amount=.2, tracer=1)],
         GESTURE, (395, 550), (0, 20, 256, 92)),
    )
    OUT.mkdir(parents=True, exist_ok=True)
    rows = []
    plate = Image.new("RGB", (900, 2 * 112), "#faf8f4")
    draw = ImageDraw.Draw(plate)
    for row, (fixture, doc, prefix, stroke, span, crop) in enumerate(inputs):
        for col, angle in enumerate((0., 45., -45.)):
            with Engine(doc) as brush:
                for action in prefix:
                    brush.apply(action)
                given = turn_during(stroke, *span, angle)
                records = []
                for i, action in enumerate([given, *receiver_actions(doc)]):
                    brush.apply(action)
                    s = brush.stats()
                    held, error = check_ledger(brush)
                    records.append(dict(
                        gross=s["last_stroke"]["deposited"], displaced=s["last_stroke"]["displaced_volume"],
                        release=s["last_stroke"]["release_timing"], picked=s["tracer"]["last_picked_up"],
                        donor_printed=s["tracer"]["last_deposited"], held=held, balance=error))
                    if i == 0:
                        x, y = 300 * col, 112 * row
                        draw.text((x + 4, y + 2), f"{fixture}  /  {angle:+g} degrees", fill="black")
                        plate.paste(Image.fromarray(image_at(brush, crop)), (x, y + 16))
                rows.append(dict(fixture=fixture, angle=angle, marks=records))
    plate.save(OUT / "Wet-and-lift.png")
    save(OUT / "wet-and-lift.json", dict(kernel=NATIVE_ID, rows=rows))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--subdivide", type=int, choices=(1, 4), default=1)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--wet-and-lift", action="store_true")
    modes.add_argument("--color", action="store_true", help="read the prepared plate using the oil-sheet metric")
    modes.add_argument("--fine-movement", action="store_true", help="halve native handle and tip-stamp steps")
    modes.add_argument("--export-example", type=Path, help="save the rotated trial and two landings as a paint study")
    args = parser.parse_args()
    if args.wet_and_lift:
        wet_and_lift()
    elif args.color:
        compare_color()
    elif args.fine_movement:
        hooks = [("std::ceil(sweep / .72)", "std::ceil(sweep / .36)"),
                 ("std::ceil(travel / .78f)", "std::ceil(travel / .39f)")]
        with kernel("", hooks):
            run(args.subdivide, fine_movement=True)
    elif args.export_example:
        export_example(args.export_example)
    else:
        run(args.subdivide)
