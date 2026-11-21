"""Measure continuous color-track lengths in the flat-shader photo and twelve-width replays."""

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

from oil_sheet_reference import (
    ARTICLE,
    ASSET,
    BAND_FRACTION,
    COMMON_SAMPLES_PER_WIDTH,
    EVIDENCE,
    PHASES,
    PHOTO_STROKES,
    SHEET_SHA256,
    color_chroma,
    file_sha256,
    open_rgb,
    photo_width,
    sample_phase,
    strip,
)


def common(sample, width, samples_per_width=COMMON_SAMPLES_PER_WIDTH):
    """Resample a transverse-by-longitudinal strip to a common brush-relative pitch."""
    rows, columns = sample.shape
    magnification = samples_per_width / width
    size = (round(columns * magnification), round(rows * magnification))
    image = Image.fromarray(sample.astype(np.float32))
    return np.asarray(image.resize(size, Image.Resampling.BOX))


def summarize_runs(mask, axis, close=False, samples_per_width=COMMON_SAMPLES_PER_WIDTH):
    """Get brush-width run lengths along axis 1 or across axis 0, weighted by occupied samples."""
    lanes = mask if axis == 1 else mask.T
    if close:
        lanes = lanes.copy()
        lanes[:, 1:-1] |= lanes[:, :-2] & lanes[:, 2:]

    spans, at_edge = [], []
    for lane in lanes:
        edges = np.flatnonzero(np.diff(np.r_[False, lane, False]))
        start, end = edges[::2], edges[1::2]
        spans.extend(end - start)
        at_edge.extend((start == 0) | (end == len(lane)))
    occupied = sum(spans)
    if not occupied:
        return None
    lengths = np.repeat(spans, spans) / samples_per_width
    return dict(
        runs=len(spans),
        median=round(float(np.median(lengths)), 3),
        above_half=round(float((lengths >= .5).mean()), 3),
        above_one=round(float((lengths >= 1).mean()), 3),
        edge_censored=round(float(np.dot(spans, at_edge) / occupied), 3),
    )


def measures(sample, samples_per_width=COMMON_SAMPLES_PER_WIDTH):
    """Measure normalized color tracks at fixed levels and at matched rank occupancy."""
    thresholds = (("strong_50", .5), ("strong_75", .75), ("rank_25", np.quantile(sample, .75)))
    rows = {}
    for name, level in thresholds:
        occupied = sample >= level
        rows[name] = dict(
            level=round(float(level), 3),
            coverage=round(float(occupied.mean()), 3),
            along=summarize_runs(occupied, 1, close=True, samples_per_width=samples_per_width),
            along_raw=summarize_runs(occupied, 1, samples_per_width=samples_per_width),
            across=summarize_runs(occupied, 0, samples_per_width=samples_per_width),
        )
    return rows


def sample_runs(values, span, width, scale):
    """Measure both phases of a native, ground-subtracted color band using a fixed chroma scale."""
    rows = {}
    for phase in PHASES:
        band, x = sample_phase(values, span, phase)
        sample = common(band / scale, width)
        rows[phase] = dict(x=x, shape=list(sample.shape), readouts=measures(sample))
    return rows


def row(name, band, span, width, scale):
    return dict(name=name, w=width, span=list(span), scale=round(float(scale), 6),
                stats=sample_runs(band, span, width, scale))


def photograph(image):
    chroma = color_chroma(image, 0)
    rows = []
    for index, (span, centers) in enumerate(PHOTO_STROKES, 1):
        width = photo_width(chroma, span, centers)
        band, _ = strip(chroma, span, centers, width)
        body, _ = sample_phase(band, span, "body")
        results = row(f"photo {index}", band, span, width, np.quantile(body, .95))
        results["center_y"] = list(centers)
        rows.append(results)
    return rows


def replays(plate, source):
    width = 60
    span = (28, 28 + 12 * width)
    centers = (50, 50)
    if source["travel_widths"] != 12 or len(source["rows"]) != 6 or plate.shape != (684, 1080, 3):
        raise ValueError("expected the six released twelve-width replays and their 1080×684 plate")

    def band(index):
        y = 114 * index + 14
        chroma = color_chroma(plate[y:y + 100], 2)
        return strip(chroma, span, centers, width)[0]

    scales = {}
    for index, spec in enumerate(source["rows"]):
        if spec["wipe"] == "Loaded":
            body, _ = sample_phase(band(index), span, "body")
            scales[spec["arm"]] = np.quantile(body, .95)

    rows = []
    for index, spec in enumerate(source["rows"]):
        results = row(f"{spec['wipe']} {spec['arm']}", band(index), span, width, scales[spec["arm"]])
        for phase, v in results["stats"].items():
            if v["x"] != spec["color_tracks"][phase]["x"]:
                raise ValueError("the plate and ledger must use the same native sampling windows")
        results.update(plate_origin=[0, 114 * index + 14], center_y=list(centers), deposit=spec["deposit"])
        rows.append(results)
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sheet", type=Path, help="original Princeton brush review sheet, Image-75.jpg")
    parser.add_argument("--plate", type=Path, default=EVIDENCE / "Long-pulls.png")
    parser.add_argument("--ledger", type=Path, default=EVIDENCE / "long-pulls.json")
    parser.add_argument("--output", type=Path, default=EVIDENCE / "track-runs.json")
    args = parser.parse_args()
    if file_sha256(args.sheet) != SHEET_SHA256:
        raise ValueError("expected the unmodified 1800×1200 Jackson's Art specimen photograph")
    source = json.loads(args.ledger.read_text())
    results = dict(
        photo=dict(article=ARTICLE, sheet=ASSET + "75.jpg", sha256=SHEET_SHA256,
                   setup="Emily Harman, Princeton Velvetouch Flat Shader size 10, "
                         "Jackson's Professional Quinacridone Magenta oil, universal-primed cotton.",
                   limits="The two photo marks show appearance. Their motion, direction, shared load, "
                          "pressure and film thickness are unknown. The right-hand window shows visible thinning."),
        replay=dict(plate=args.plate.name, plate_sha256=file_sha256(args.plate),
                    ledger=args.ledger.name, ledger_sha256=file_sha256(args.ledger), kernel=source["kernel"]),
        method=dict(samples_per_brush_width=COMMON_SAMPLES_PER_WIDTH,
                    band_fraction=BAND_FRACTION, phase_fractions=PHASES,
                    normalization="Subtract local ground chroma. Divide by the 95th percentile of the body "
                                  "band of the same physical mark or the loaded replay of the same arm.",
                    runs="Count contiguous samples in one row or column. Length statistics are "
                         "weighted by occupied samples. Edge-touching runs give lower bounds. "
                         "Along lengths bridge single-sample gaps. Along raw and across do not.",
                    rank="The top quarter is selected per sampled window. Ties can increase occupancy. "
                         "Check fixed thresholds and material depth before treating a ranked run as substantial."),
        rows=photograph(open_rgb(args.sheet)) + replays(open_rgb(args.plate), source),
    )
    args.output.write_text(json.dumps(results, indent=2, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
