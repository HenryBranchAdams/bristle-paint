"""Locate thick oil tracks in the transfer tape and in the final material field."""

import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from contact_delivery import extend_body, gesture, start
from engine import TRANSFER_KINDS
from flick_loading import stocks
from live_squeeze import EVENT
from oil_sheet_reference import sample_phase
from second_pull import image_at, study
from support_handoff import check_ledger
from track_runs import common, summarize_runs
from track_takeover import source_field, track_stats, travel
from wet_tile import Engine, NATIVE_ID, ROOT, save
from wipe_delivery import frame

OUT = ROOT / "outputs/paint-physics/evidence/thick-track-sources"
RETAINED = .36
PEAK = .58
HEIGHT = 5.
ARMS = ("straight", "alternating angle")


def alignment(final, width):
    radius = round(width / 3)
    transverse = np.arange(final.shape[0])
    kernel = np.ones(radius)
    mass = np.convolve(final.sum(axis=0), kernel, "same")
    center = np.convolve(transverse @ final, kernel, "same") / np.maximum(mass, 1e-12)
    half = int(width * .60 / 2)
    rows = np.rint(center).astype(int) + np.arange(-half, half + 1)[:, None]
    return rows.clip(0, final.shape[0] - 1), np.arange(final.shape[1])


def shape(values, width):
    material = common(values, width)
    occupied = material >= HEIGHT
    return dict(mean_um=float(values.mean()), peak_um=float(values.max()),
                substantial_fraction=float(occupied.mean()),
                runs=summarize_runs(occupied, 1, close=True))


def phase_report(lanes, direct, final, ground, span, width, samples, positions):
    columns = slice(span[0], span[1])
    rows, axis = alignment(final[:, columns], width)
    direct_center = direct[:, columns][rows, axis]
    final_center = final[:, columns][rows, axis]
    contributions = lanes[:, :, columns][:, rows, axis]
    relief = ground[:, columns][rows, axis]
    _, phase = sample_phase(final_center, span, "late")
    late = slice(phase[0] - span[0], phase[1] - span[0])
    direct_center, final_center = direct_center[:, late], final_center[:, late]
    contributions, relief = contributions[:, :, late], relief[:, late]
    normalized = direct_center * final_center.sum() / direct_center.sum()
    occupied_direct = common(direct_center, width) >= HEIGHT
    occupied_final = common(final_center, width) >= HEIGHT
    filled = float((occupied_final & ~occupied_direct).mean())
    removed = float((occupied_direct & ~occupied_final).mean())

    supported = np.isin(samples[(positions >= phase[0]) & (positions < phase[1]), :, 4], (1, 3))
    histogram = contributions.sum(axis=(1, 2))
    by_hair = []
    for hair in np.argsort(histogram)[::-1]:
        field = contributions[hair]
        if field.sum() == 0:
            continue
        columns_with_deposit = field.sum(axis=0) > .001
        by_hair.append(dict(index=int(hair), share=float(field.sum() / histogram.sum()),
                            support_fraction=float(supported[:, hair].mean()),
                            columns_printed=float(columns_with_deposit.mean()),
                            continuous_deposit_centers=summarize_runs(columns_with_deposit[None, :], 1,
                                                                     samples_per_width=width)))
    thickness_hair = contributions[:, final_center >= HEIGHT]
    summed = thickness_hair.sum(axis=0)
    local = summed > 0
    main_share = thickness_hair.max(axis=0)[local] / summed[local]
    p10, p90 = np.quantile(relief, [.1, .9])
    return dict(x=phase, direct=shape(direct_center, width), dose_matched_direct=shape(normalized, width),
                final=shape(final_center, width), filled_by_net_transport=filled, depleted_by_net_transport=removed,
                direct_vs_final_abs_diff=float(abs(direct_center - final_center).sum() / final_center.sum()),
                thick_sites_without_direct_source=float((~local).mean()),
                leading_direct_hair_fraction=float(np.mean(main_share)), mean_supported=float(supported.sum(axis=1).mean()),
                supported_count_range=[int(supported.sum(axis=1).min()), int(supported.sum(axis=1).max())],
                relationship_to_relief=dict(p10_um=float(p10), p90_um=float(p90),
                                             below_p10_direct_um=float(direct_center[relief <= p10].mean()),
                                             above_p90_direct_um=float(direct_center[relief >= p90].mean())),
                hair_sources=by_hair,
                source_spacing={str(ratio): track_stats(contributions, round(width * ratio)) for ratio in (.15, 1/3)})


def observe(brush, action, rect, width):
    blocks, samples, positions = [], [], []
    points = np.asarray(action["points"])

    def observer(ms):
        positions.append(np.interp(ms, points[:, 0], points[:, 1]))
        samples.append(frame(brush))

    brush.apply(action, observer=observer, interval_ms=5, transfer_sink=lambda block: blocks.append(bytes(block)))
    tape = np.frombuffer(b"".join(blocks), EVENT)
    stats = brush.stats()
    assert stats["last_stroke"]["picked_up"] == 0
    np.testing.assert_allclose(tape["volume"][tape["kind"] > 0].sum(), stats["last_stroke"]["deposited"],
                               atol=.002, rtol=0)
    _, error = check_ledger(brush)
    amount = brush.config["canvas"]["ground_map"]["paint_unit_um"]
    sources, direct = source_field(tape, rect, len(samples[0]), amount * brush.pixels_per_unit**2)
    final = np.asarray(brush.surface("amount", rect)).reshape(rect[3], rect[2]) * amount
    ground = np.asarray(brush.surface("ground_um", rect)).reshape(rect[3], rect[2])
    span = [round(points[0, 1]), round(points[-1, 1])]
    row = phase_report(sources, direct, final, ground, span, width, np.asarray(samples), np.asarray(positions))
    lo, hi = row["x"]
    late = tape[(tape["x"] >= lo) & (tape["x"] < hi) & (tape["y"] >= rect[1]) &
                (tape["y"] < rect[1] + rect[3])]
    row["late_transfer_volume"] = dict(zip(TRANSFER_KINDS, np.bincount(
        late["kind"], weights=late["volume"], minlength=len(TRANSFER_KINDS)).tolist()))
    first = image_at(brush, rect).copy()
    row.update(gross=stats["last_stroke"]["deposited"], pressure_moved=stats["last_stroke"]["displaced_volume"],
               balance=error, leveling=stats.get("leveling"), rgb_sha256=hashlib.sha256(first).hexdigest())
    return row, first


def replay(support):
    doc, _ = study(.86, support)
    load = doc["actions"][0]
    later = [gesture(p, PEAK) for p in deepcopy(doc["actions"][2:4])]
    extend_body(doc)
    stroke = doc["actions"][1]
    width = doc["brushes"]["flat"]
    extent = round(stroke["points"][-1][1]) + 26
    expected = json.loads((ROOT / "outputs/paint-physics/evidence/coat-pulses/medium-turn.json").read_text())
    reference = {r["arm"]: r for r in expected["rows"]
                 if r["support"] == support and r["retained"] == RETAINED}
    with Engine(doc) as brush:
        brush.apply(dict(load, amount=RETAINED))
        target = stocks(brush).sum()
    without_pressure = dict(doc, wet_rework=dict(doc["wet_rework"], squeeze_depth=0.))
    dry_solver = {key: value for key, value in doc.items() if key != "leveling"}
    exchange_only = dict(dry_solver, wet_rework=without_pressure["wet_rework"])
    settings = (("stock", doc), ("no pressure displacement", without_pressure),
                ("no resting flow", dry_solver), ("exchange only", exchange_only))
    rows, images = [], []
    for arm in ARMS:
        action = travel(stroke, PEAK, arm, 1)
        for name, conditions in settings:
            with Engine(conditions) as brush:
                start(brush, load, "Wipe left", target)
                row, image = observe(brush, action, (0, 0, extent, 100), width)
                follow = []
                for mark in later:
                    brush.apply(mark)
                    check_ledger(brush)
                    follow.append(brush.stats()["last_stroke"]["deposited"])
            if name == "stock":
                seen = reference[arm]
                assert row["rgb_sha256"] == seen["first"]["rgb_sha256"]
                assert row["gross"] == seen["first"]["deposit"]
                assert follow == [p["deposit"] for p in seen["receivers"]]
            if name in ("no pressure displacement", "exchange only"):
                assert row["pressure_moved"] == 0.
            if name == "exchange only":
                assert row["direct_vs_final_abs_diff"] < 2e-6
            rows.append(dict(support=support, arm=arm, displacement=name, followup=follow, **row))
            if name in ("stock", "exchange only"):
                images.append((arm, name, image))
            print(support, arm, name, row["gross"], row["direct"]["runs"]["median"],
                  row["final"]["runs"]["median"], flush=True)
    return rows, images


def make_plate(images, path):
    width = images[0][2].shape[1]
    image = Image.new("RGB", (width, 88 * len(images)), "#faf8f4")
    draw = ImageDraw.Draw(image)
    for index, (arm, name, pixels) in enumerate(images):
        top = 88 * index
        draw.text((4, top + 2), f"{arm}, {name}", fill="black")
        image.paste(Image.fromarray(pixels[18:81]), (0, top + 17))
    image.save(path)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUT)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    prepared, images = replay("prepared")
    smooth, _ = replay("smooth")
    save(args.output / "comparison.json", dict(kernel=NATIVE_ID, rows=prepared + smooth))
    make_plate(images, args.output / "Prepared.png")
