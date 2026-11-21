"""Bound thick-track coverage from the paint deposited in a twelve-width pull."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

from contact_delivery import CASES, extend_body, gesture, start
from flick_loading import stocks
from oil_sheet_reference import EVIDENCE, color_chroma, file_sha256, open_rgb, sample_phase, strip
from second_pull import image_at, study
from support_handoff import check_ledger
from track_runs import common
from wet_tile import Engine, NATIVE_ID, save

PLATE = EVIDENCE / "Long-pulls.png"
LEDGER = EVIDENCE / "long-pulls.json"
PLATE_SHA256 = "20c1645de8b8b45f76a4077326cf4cef8e25611ffa9062c996255c87d4bafe1c"
LEDGER_SHA256 = "e4f0b224e4db8fd679b415a47f361fd5a3563d4a4eece47f6b930b36ad3b81c4"
CENTER = 50
THICKNESS_UM = (2, 5, 6)
STRONG = .75


def curves(depth, chroma):
    strong = chroma >= STRONG
    quantiles = [0, .01, .05, .10, .50, .90, 1]
    heights = np.quantile(depth[strong], quantiles).tolist() if strong.any() else []
    boundaries = (0, .25, .50, .75, 1, 1.5, 2, 2.5, 3, 4, 5, 6, 7, 8, 10, 12, 16, 24, np.inf)
    groups = []
    for left, right in zip(boundaries[:-1], boundaries[1:]):
        selected = (depth >= left) & (depth < right)
        if not selected.any():
            continue
        response = chroma[selected]
        groups.append(dict(lower=left, upper=right if np.isfinite(right) else None,
                           pixels=int(selected.sum()), strong=float((response >= STRONG).mean()),
                           chroma_q10_q50_q90=np.quantile(response, [.1, .5, .9]).tolist()))
    return dict(n=depth.size, strong=float(strong.mean()), strong_q=heights, bins=groups)


def coverage_bound(height_sum, area_cells):
    return {str(t): min(1, height_sum / (area_cells * t)) for t in THICKNESS_UM}


def volume(depth, pitch):
    height_sum = float(depth.sum(dtype=np.float64))
    area_mm2 = (pitch / 1000) ** 2
    return dict(pixels=depth.size, mean=height_sum / depth.size, volume_mm3=height_sum / 1000 * area_mm2,
                bounds=coverage_bound(height_sum, depth.size),
                actual={str(t): float((depth >= t).mean()) for t in THICKNESS_UM})


def verify_replay(released, ledger, index, wipe, rgb, deposit):
    spec = ledger["rows"][2 * index]
    if (spec["wipe"], spec["arm"]) != (wipe, "Recommended"):
        raise ValueError(f"unexpected archive row for {wipe}")
    offset = 2 * index * 114 + 14
    archived_rgb = released[offset:offset + 100]
    if not np.array_equal(rgb, archived_rgb):
        delta = np.abs(rgb.astype(np.int16) - archived_rgb)
        count = int(np.any(delta, axis=2).sum())
        raise ValueError(f"{wipe} differs from archived RGB in {count} pixels, peak {delta.max()} codes")
    if deposit != spec["deposit"]:
        raise ValueError(f"{wipe} gross deposit differs from archive ({deposit} vs {spec['deposit']})")
    return dict(rgb_sha256=hashlib.sha256(rgb.tobytes()).hexdigest(), deposit=deposit,
                changed_pixels=0, gross_delta=0)


def measure_support(support, released, ledger):
    doc, _ = study(.86, support)
    canvas_width = extend_body(doc)
    brush_width = doc["brushes"]["flat"]
    load, action = doc["actions"][:2]
    poses = action["points"]
    span = [round(poses[0][1]), round(poses[-1][1])]
    rect = (0, 0, canvas_width, 100)
    with Engine(doc) as brush:
        brush.apply(dict(load, amount=.2))
        target = stocks(brush).sum()

    bands, depths, comparisons = {}, {}, {}
    for index, (wipe, pressure) in enumerate(CASES):
        with Engine(doc) as brush:
            before = image_at(brush, rect)
            start(brush, load, wipe, target)
            brush.apply(gesture(action, pressure))
            rgb = image_at(brush, rect)
            ground = brush.config["canvas"]["ground_map"]
            pitch = 1000 * ground["mm_per_unit"] / brush.pixels_per_unit
            amount = np.asarray(brush.surface("amount", rect)).reshape(rect[3], rect[2])
            depth = amount * ground["paint_unit_um"]
            deposit = brush.stats()["last_stroke"]["deposited"]
            _, balance = check_ledger(brush)
        if support == "prepared":
            comparisons[wipe] = verify_replay(released, ledger, index, wipe, rgb, deposit)
        band, offsets = strip(color_chroma(rgb, 2), span, (CENTER, CENTER), brush_width)
        bare, _ = strip(color_chroma(before, 2), span, (CENTER, CENTER), brush_width)
        bands[wipe] = band, band - bare
        depths[wipe] = depth, deposit, balance, pitch

    def loaded_scale(band):
        body, _ = sample_phase(band, span, "body")
        return float(np.quantile(body, .95))

    norm, norm_local = map(loaded_scale, bands["Loaded"])
    y = [CENTER + offsets[0], CENTER + offsets[1] + 1]
    rows = []
    for wipe, (depth, deposit, balance, pitch) in depths.items():
        centered_depth = depth[y[0]:y[1], span[0]:span[1]]
        d, x = sample_phase(centered_depth, span, "late")
        full = depth[:, x[0]:x[1]]
        band, local = bands[wipe]
        chroma, _ = sample_phase(band / norm, span, "late")
        local_chroma, _ = sample_phase(local / norm_local, span, "late")
        late = dict(
            x=x,
            center_y=y,
            raw=volume(d, pitch),
            raw_full=volume(full, pitch),
            ideal_full_to_center=coverage_bound(float(full.sum(dtype=np.float64)), d.size),
            optical_native=curves(d, chroma),
            optical_local_native=curves(d, local_chroma),
            optical_common=curves(common(d, brush_width), common(chroma, brush_width)),
        )
        rows.append(dict(ground=support, wipe=wipe, pitch=pitch, deposit=deposit, balance=balance, late=late))
    return rows, comparisons


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=EVIDENCE / "late-dose.json")
    args = parser.parse_args()
    if file_sha256(PLATE) != PLATE_SHA256 or file_sha256(LEDGER) != LEDGER_SHA256:
        raise ValueError("expected the exact released Long-pulls.png and long-pulls.json")
    ledger = json.loads(LEDGER.read_text())
    released = open_rgb(PLATE)
    prepared, comparisons = measure_support("prepared", released, ledger)
    smooth, _ = measure_support("smooth", released, ledger)
    save(args.output, dict(
        kernel=NATIVE_ID,
        reference=dict(kernel=ledger["kernel"], plate=PLATE.name, plate_sha256=PLATE_SHA256,
                       ledger=LEDGER.name, ledger_sha256=LEDGER_SHA256, prepared_replay=comparisons),
        method=dict(
            geometry="Native x and center_y intervals are half-open. Full uses the entire 100-row cross section.",
            bounds="At thickness t, the covered area cannot exceed volume divided by t. Bounds grant perfect "
                   "redistribution at exactly t with empty gaps. The full-to-center bound includes paint outside "
                   "the center band in the same late x interval. Heights are simulated in micrometers.",
            optics="Subtract local flank chroma, then divide by the matching loaded body band's 95th percentile. "
                   "The local check also subtracts the pixel's blank chroma. The common-grid check box-filters "
                   "the painted strip and depth to 40 samples per brush width.",
            strong_chroma=STRONG,
            strong_height_quantiles=[0, .01, .05, .10, .50, .90, 1],
            limit="The observed blue response applies to the simulated pigment, support and view. "
                  "The corresponding photo comparison is appearance evidence with unknown wet film thickness.",
        ),
        rows=prepared + smooth,
    ))


if __name__ == "__main__":
    main()
