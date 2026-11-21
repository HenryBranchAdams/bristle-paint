"""Compare transverse color-track persistence in a photographed oil sheet and the delivery replay."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image


ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "outputs/paint-physics/evidence/contact-delivery"
ARTICLE = "https://www.jacksonsart.com/blog/2023/06/07/princeton-brushes-for-oil-acrylic-and-watercolour/"
ASSET = "https://www.jacksonsart.com/blog/wp-content/uploads/2023/06/Princeton_Brush_Review_Blog_Image-"
SHEET_SHA256 = "d9692b57007055703f92d0822f2985beed363d405f79d3e520d91ecc0f1e2f0a"
DETAIL_SHA256 = "3cda0f93b70c392029570f56a8a4664e319932a1a4085a496dc10a3ad3ee47ec"
PHOTO_STROKES = (((507, 1028), (289, 294)), ((513, 1032), (373, 370)))
PHASES = {"body": (.20, .55), "late": (.70, .94)}
SIMULATION_CASES = ("even wipe", "left wipe", "loaded")
SPACING = 1 / 3
BAND_FRACTION = .60
COMMON_SAMPLES_PER_WIDTH = 40


def open_rgb(file):
    with Image.open(file) as image:
        return np.asarray(image.convert("RGB"))


def file_sha256(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def color_chroma(rgb, channel):
    total = rgb.sum(axis=-1, dtype=float)
    return (3 * rgb[..., channel].astype(float) - total) / np.maximum(1, total)


def interval(span, fractions):
    start, stop = span
    return [round(start + f * (stop - start)) for f in fractions]


def center_at(span, centers, x):
    return np.interp(x, span, centers).round().astype(int)


def photo_width(chroma, span, centers):
    first, last = interval(span, PHASES["body"])
    x = np.arange(first, last)
    # Measure the span of visible red across the loaded part of the stroke.
    y = center_at(span, centers, x) + np.arange(-32, 33)[:, None]
    selected = chroma[y, x] > .25
    assert selected.any(axis=0).all()
    width = 65 - selected.argmax(axis=0) - selected[::-1].argmax(axis=0)
    return float(np.median(width))


def strip(chroma, span, centers, width):
    x = np.arange(*span)
    y = center_at(span, centers, x)
    half = int(width * BAND_FRACTION / 2)
    band = chroma[y + np.arange(-half, half + 1)[:, None], x]
    outside = np.rint(width * np.array([-.73, -.66, -.60, .60, .66, .73])).astype(int)
    ground = np.median(chroma[y + outside[:, None], x], axis=0)
    return band - ground, [-half, half]


def sample_phase(values, span, phase):
    left, right = interval(span, PHASES[phase])
    return values[:, left - span[0]:right - span[0]], [left, right]


def persistence(values, separation):
    # Same cross-stroke centering as wiped_transport.profile_persistence.
    # Exclude near-flat columns where camera or quantization noise dominates.
    centered = values - values.mean(axis=0)
    left, right = centered[:, :-separation], centered[:, separation:]
    valid = (left.std(axis=0) > .015) & (right.std(axis=0) > .015)
    if not valid.any():
        return {"r": None, "pairs": 0, "separation_px": separation}
    a, b = left[:, valid], right[:, valid]
    correlations = (a * b).sum(axis=0) / (np.linalg.norm(a, axis=0) * np.linalg.norm(b, axis=0))
    return {"r": round(float(correlations.mean()), 4), "pairs": int(valid.sum()), "separation_px": separation}


def metrics(values, span, width, scale):
    phases = {}
    for phase in PHASES:
        band, x = sample_phase(values, span, phase)
        normalized = band / scale
        magnification = COMMON_SAMPLES_PER_WIDTH / width
        rows, columns = normalized.shape
        common = np.asarray(Image.fromarray(normalized.astype(np.float32)).resize(
            (round(columns * magnification), round(rows * magnification)), Image.Resampling.BOX))
        phases[phase] = dict(
            x=x,
            median=round(float(np.median(normalized)), 4),
            ground_like=round(float((normalized < .25).mean()), 4),
            strong_color=round(float((normalized > .75).mean()), 4),
            native=persistence(normalized, round(width * SPACING)),
            common=persistence(common, round(COMMON_SAMPLES_PER_WIDTH * SPACING)),
        )
    return phases


def photograph(sheet):
    chroma = color_chroma(sheet, 0)
    rows = []
    for number, (span, centers) in enumerate(PHOTO_STROKES, 1):
        width = photo_width(chroma, span, centers)
        band, offsets = strip(chroma, span, centers, width)
        reference, _ = sample_phase(band, span, "body")
        scale = float(np.quantile(reference, .95))
        rows.append(dict(stroke=number, x=span, center_y=centers, width_px=width, y_offsets=offsets,
                         chroma_reference=round(scale, 5), phases=metrics(band, span, width, scale)))
    return rows


def simulation(plate):
    if plate.shape != (1584, 600, 3):
        raise ValueError("expected the 600×1584 prepared contact-delivery plate")
    rows = []
    span, centers, width = (28, 268), (50, 50), 60
    for variant, left in (("recommended", 0), ("overlap-weighted", 300)):
        # Use a loaded, first-pull reference for all nine replays in the column
        # so a trace of paint cannot become the apparent darkest available oil.
        top = 176 * 6 + 17
        loaded = color_chroma(plate[top:top + 100, left:left + 300], 2)
        loaded_band, _ = strip(loaded, span, centers, width)
        reference, _ = sample_phase(loaded_band, span, "body")
        scale = float(np.quantile(reference, .95))
        for index in range(9):
            top = 176 * index + 17
            sample = color_chroma(plate[top:top + 100, left:left + 300], 2)
            band, offsets = strip(sample, span, centers, width)
            rows.append(dict(variant=variant, case=SIMULATION_CASES[index // 3], pull=index % 3 + 1,
                             plate_origin=[left, top], x=span, center_y=centers, width_px=width,
                             y_offsets=offsets, chroma_reference=round(scale, 5),
                             phases=metrics(band, span, width, scale)))
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sheet", type=Path, help="original Princeton brush review sheet, Image-75.jpg")
    parser.add_argument("--plate", type=Path, default=EVIDENCE / "Prepared.png")
    parser.add_argument("--output", type=Path, default=EVIDENCE / "oil-sheet-reference.json")
    args = parser.parse_args()
    if file_sha256(args.sheet) != SHEET_SHA256:
        raise ValueError("expected the unmodified 1800×1200 Jackson's Art specimen photograph")
    output = dict(
        photograph=dict(
            article=ARTICLE,
            author="Emily Harman",
            sheet=dict(url=ASSET + "75.jpg", sha256=SHEET_SHA256, size_px=[1800, 1200]),
            detail=dict(url=ASSET + "74.jpg", sha256=DETAIL_SHA256, size_px=[1800, 1200]),
            brush="Princeton Velvetouch 3950FS short-handled synthetic Flat Shader, size 10",
            color="Jackson's Professional oil in Quinacridone Magenta, named in the close-up caption",
            support="Jackson's 10 × 12 in universal-primed 380gsm cotton canvas pad",
            limits="Published setup and image evidence. Gesture, charge, force and wet height are unknown. "
                   "The right-hand windows are labeled late based on the visible thinning. "
                   "Stroke direction, sequence and common loading are unverified.",
        ),
        plate=dict(file=args.plate.name, sha256=file_sha256(args.plate)),
        method=dict(
            phase_fractions=PHASES,
            strip_width_in_brush_widths=BAND_FRACTION,
            separation_in_brush_widths=SPACING,
            common_samples_per_brush_width=COMMON_SAMPLES_PER_WIDTH,
            photo_width="Median visible width inside the body window using red chroma > 0.25.",
            simulation_width="Commanded 3 mm flat at 50 µm material pitch.",
            normalization="Subtract neighboring bare-ground chroma per column. Divide by the body-band's 95th "
                          "percentile for each physical stroke and the corresponding loaded first digital pull.",
            persistence="Mean Pearson r of transverse color profiles. Both profiles must have normalized "
                        "standard deviation above 0.015. A box filter reduces samples to the common image scale.",
            coordinates="Native x intervals are half-open. Centers interpolate between span endpoints. "
                        "Y offsets are inclusive. Digital coordinates are relative to the original row crop.",
            note="Appearance comparison at relative brush scale. The photo marks travel about 12 measured "
                 "widths, the digital gestures 4 commanded widths.",
        ),
        physical=photograph(open_rgb(args.sheet)),
        simulation=simulation(open_rgb(args.plate)),
    )
    args.output.write_text(json.dumps(output, indent=2, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
