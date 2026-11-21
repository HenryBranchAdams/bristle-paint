"""Measure local backing visibility and physical coverage through thirteen red-over-blue oil lifts."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

from crossings import OLD, OUT, PROTOCOL, ROOT, archive, arrays, engine, fitted, make_original
from loaded_reference import ACROSS, PAD, Pair, locations, rgb_samples, save, smudges
import backings


DEST = OUT / "optical-lift"
DESIGN = json.loads(Path(__file__).with_name("lift-photometry.json").read_text())
WEIGHTS = np.array([0.2126, 0.7152, 0.0722])
LINEAR = np.array([backings.linear(i) for i in range(256)])


def reduced(values, size, scale):
    w, h = size
    return values.reshape(h, scale, w, scale).mean(axis=(1, 3))


def illuminance(rgb):
    return LINEAR[rgb] @ WEIGHTS


def normalize(samples, paper, strength):
    return np.max(abs(samples - paper), axis=-1) / strength


def measure(pair, fit, scale):
    i = pair.index
    doc = make_original(pair.size, pair.paths, fit, scale)
    doc["wet_exchange"] = "film_split"
    rect = [PAD, PAD, *pair.size]
    crop = [v * scale for v in rect]
    readings = backings.observe(doc, crop=crop, dark=DESIGN["backing_reflectance"][0],
                                light=DESIGN["backing_reflectance"][1])
    with engine.Engine(doc) as brush:
        for action in doc["actions"]:
            brush.apply(action)
        np.testing.assert_array_equal(brush.surface("amount", crop), readings["amount"])
        np.testing.assert_array_equal(brush.surface("tracer", crop), readings["donor"])
        rgb = smudges.raster(brush, rect, scale)
    real = arrays(OLD / f"photographs/{i:02d}.npz")
    simulated = arrays(OUT / f"contact/{scale}x/{i:02d}.npz")
    native_reference = json.loads((OUT / f"contact/{scale}x/{i:02d}.json").read_text())
    scan_reference = json.loads((OLD / f"photographs/{i:02d}.json").read_text())
    t, xy = locations(pair.paths[1], ACROSS)
    progress = t * pair.paths[1][2] / pair.paths[1][1][-1]
    optical = {}
    for label, img, reference in (("native", rgb, native_reference), ("scan", pair.photo, scan_reference)):
        paper = np.array(reference["paper"], float)
        strength = min(np.max(abs(np.array(reference[k]) - paper)) for k in ("receiver", "donor"))
        optical[label] = normalize(rgb_samples(img.astype(float), xy), paper, strength)
    arms = {}
    for arm, fields in readings["arms"].items():
        arms[arm] = {}
        for stage in ("bare", "coated"):
            image = np.frombuffer(fields[stage], dtype=np.uint8).reshape(crop[3], crop[2], 3)
            arms[arm][stage] = smudges.sample(reduced(illuminance(image), pair.size, scale), xy)
    dark, light = arms["dark"], arms["light"]
    residual = (light["coated"] - dark["coated"]) / (light["bare"] - dark["bare"])
    depth = np.asarray(readings["amount"])
    amount = smudges.sample(reduced(depth, pair.size, scale), xy)
    covered = smudges.sample(reduced(depth > 0, pair.size, scale), xy)
    base_mask = (real["foundation"] < .01) & (real["before"] < .04) & (simulated["prior"] == 0)
    base_mask &= np.isfinite(residual) & np.isfinite(optical["scan"]) & (abs(ACROSS) < .30)
    rows = []
    for start, end in ((.70, .85), (.85, .91), (.91, 1.0)):
        subset = base_mask & ((progress >= start) & (progress < end))[:, None]
        if not subset.any():
            continue
        faint = optical["native"][subset] < DESIGN["gap_cutoff"]
        scan_faint = optical["scan"][subset] < DESIGN["gap_cutoff"]
        # Black in every occupied native cell provides a strict maximum-contrast limit
        # against white. Include the scanner's area averaging and bilinear sample footprint.
        scan_paper = np.array(scan_reference["paper"], dtype=float)
        scan_span = min(np.max(abs(np.array(scan_reference[k]) - scan_paper)) for k in ("receiver", "donor"))
        opaque_faint = covered[subset] * scan_paper.max() < DESIGN["gap_cutoff"] * scan_span
        row = dict(mark=i, from_fraction=start, to_fraction=end, samples=int(subset.sum()),
                   scan_faint=float(scan_faint.mean()), native_faint=float(faint.mean()),
                   native_bare_area=float((1 - covered[subset]).mean()),
                   always_faint_if_opaque=float(opaque_faint.mean()),
                   scan_painted_beyond_opaque_footprint=float((~scan_faint & opaque_faint).mean()),
                   native_faint_where_scan_painted=float((~scan_faint & faint).mean()),
                   mean_backing_difference=float(residual[subset].mean()))
        for label, part in (("faint", faint), ("visible", ~faint)):
            if part.any():
                row[label + "_mean_backing_difference"] = float(residual[subset][part].mean())
                row[label + "_median_depth"] = float(np.median(amount[subset][part]))
        rows.append(row)
    return rows


def run(scale, archive_path):
    if archive_path:
        smudges.ARCHIVE = archive_path
    fit = fitted()
    ids = PROTOCOL["ids"] if scale == 2 else PROTOCOL["additional_4x_ids"]
    rows = []
    with archive() as source:
        for i in ids:
            rows.extend(measure(Pair(source, i, fit["source_widths"]), fit, scale))
    summary = []
    for start in (.70, .85, .91):
        cases = [r for r in rows if r["from_fraction"] == start]
        keys = sorted({k for r in cases for k in r} - {"mark", "from_fraction", "to_fraction", "samples"})
        summary.append(dict(from_fraction=start, marks=len(cases),
                            **{k:float(np.mean([r[k] for r in cases if k in r])) for k in keys}))
    save(DEST / f"registered-{scale}x.json", dict(kernel=engine.NATIVE_ID, scale=scale, marks=ids,
         study_design_sha256=hashlib.sha256(Path(__file__).with_name("lift-photometry.json").read_bytes()).hexdigest(),
         rows=rows, equal_mark_means=summary))
    print(scale, len(ids), summary[-1], flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scale", type=int, choices=(1, 2, 4))
    parser.add_argument("--archive", type=Path)
    args = parser.parse_args()
    run(args.scale, args.archive)
