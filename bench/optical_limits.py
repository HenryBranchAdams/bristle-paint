"""Separate optical attenuation from deposited paint on registered oil marks."""
import argparse
from hashlib import file_digest, sha256
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from track_reference import Engine, LOADS, NATIVE_ID, native_details, regions, save, scan_fixtures, summed_breaks


GAINS = (1., .5, 2., 4.)
DARK = .65
PALE = .20
DETAILS = {"oil0-02", "oil2-01", "oil0-17", "oil2-08"}


def threshold_agreement(depth, observed_dark):
    """Give each fitted mark and region its best monotone dark-mask cutoff."""
    candidates = np.flatnonzero(depth > 0)
    count = int(observed_dark.sum())
    if not candidates.size or not count:
        return dict(thickness_um=None, matched=0, dark_sites=count, chosen=0, iou=0.)
    ordered = candidates[np.argsort(depth[candidates])[::-1]]
    ties_end = np.flatnonzero(np.r_[np.diff(depth[ordered]) != 0, True])
    overlap = np.cumsum(observed_dark[ordered], dtype=np.int64)[ties_end]
    predicted = ties_end + 1
    iou = overlap / (count + predicted - overlap)
    best = int(iou.argmax())
    return dict(thickness_um=float(depth[ordered[ties_end[best]]]),
                matched=int(overlap[best]), chosen=int(predicted[best]), dark_sites=count,
                iou=float(iou[best]))


def available_near(depth, radius):
    padded = np.pad(depth > 0, radius, mode="constant")
    window = np.lib.stride_tricks.sliding_window_view(padded, (2*radius+1, 2*radius+1))
    return window.any(axis=(-1,-2))


def summarize_material(depth, target, valid, stations, length, width):
    radius = max(1, round(.05*width))
    near = available_near(depth, radius)
    windows = {
        "body": (stations >= .20*length) & (stations <= .70*length),
        "last_width": stations >= length-width,
        "last_quarter_width": stations >= length-.25*width,
    }
    results = {}
    for name, rows in windows.items():
        covered = valid & rows[:, None]
        d, want_dark = depth[covered], target[covered] >= DARK
        want_pale = target[covered] <= PALE
        result = dict(sample_sites=len(d), tolerance_pixels=radius,
                      simulated_empty=int((d == 0).sum()),
                      target_dark_sites=int(want_dark.sum()),
                      target_dark_sites_with_paint=int((want_dark & (d > 0)).sum()),
                      target_dark_sites_with_nearby_paint=int((want_dark & near[covered]).sum()),
                      target_pale_sites=int(want_pale.sum()),
                      target_pale_sites_with_paint=int((want_pale & (d > 0)).sum()),
                      best_cutoff=threshold_agreement(d, want_dark))
        for band, values in (("dark", d[want_dark]), ("pale", d[want_pale])):
            result[f"{band}_site_depth_um"] = np.quantile(values, [.25, .50, .75]).tolist() if values.size else None
        results[name] = result
    return results


def fixed_scale(doc, gain, points):
    from track_ground import rgb_samples, smudges

    configured = dict(doc, optical_depth_scale=doc["optical_depth_scale"] * gain)
    with Engine(configured) as brush:
        before = sha256(brush.hair_states("flat")).hexdigest()
        for index, action in enumerate(doc["actions"]):
            brush.apply(action)
            if index == 0:
                charged = sha256(brush.hair_states("flat")).hexdigest()
        width, height, raw = brush.pixels()
        frame = np.frombuffer(raw, dtype=np.uint8).reshape(height, width, 3)
        material = {name: sha256(brush.surface(name)).hexdigest()
                    for name in ("amount", "mobile", "bound", "free_surface_um", "tracer")}
        fingerprint = dict(fields=material, empty_hairs=before, loaded_hairs=charged,
                           end_hairs=sha256(brush.hair_states("flat")).hexdigest(), ledger=brush.stats())
        next_depth = np.asarray(brush.surface("amount")).reshape(height, width)
        um = brush.config["canvas"]["ground_map"]["paint_unit_um"]
        return rgb_samples(frame, points), smudges.sample(next_depth, points)*um, fingerprint


def draw_details(output, panels):
    width = max(part.width for _, images in panels for part in images) + 10
    height = max(part.height for _, images in panels for part in images) + 9
    labels = ("Oil scan", "Current", "Half attenuation", "Four times attenuation", "Simulated thickness")
    plate = Image.new("RGB", (155 + len(labels)*width, 22 + len(panels)*height), "#faf6ef")
    draw = ImageDraw.Draw(plate)
    for index, label in enumerate(labels):
        draw.text((155 + index*width, 5), label, fill="#222")
    for i, (name, row) in enumerate(panels):
        y = 22 + i*height
        draw.text((4, y+5), name, fill="#222")
        for j, rgb in enumerate(row):
            plate.paste(rgb, (155 + j*width, y))
    plate.save(output/"registered-optics.png")


def run(archive, output, selected=None, charges=LOADS, finer_material=False):
    from lift_path import image_contrast

    rows, pictures = [], []
    for mark, studies, points, stations, length, width, observed, target, valid in scan_fixtures(archive, selected, charges):
        params = mark["fitted_colors"]
        for q, doc in studies:
            grid_points = points
            if finer_material:
                from material_grid import regrid

                scale = doc["canvas"].get("pixels_per_unit", 1)
                doc = regrid(doc, scale * 2)
                grid_points = points * 2
            pitch = (1000*doc["canvas"]["ground_map"]["mm_per_unit"] /
                     doc["canvas"].get("pixels_per_unit", 1))
            colors, results = {}, {}
            for gain in GAINS:
                rgb, depth, fingerprint = fixed_scale(doc, gain, grid_points)
                if not np.isfinite(rgb[valid]).all() or not np.isfinite(depth[valid]).all():
                    raise ValueError(f"Sample outside the render for {mark['mark']}")
                if gain == 1.:
                    baseline = fingerprint
                    material = summarize_material(depth, target, valid, stations, length, width)
                else:
                    assert fingerprint == baseline, (mark["mark"], q, gain)
                con = image_contrast(rgb, params)
                phase = regions(con, valid, stations, length, width)
                for name, window in (("body", (stations >= .20*length) & (stations <= .70*length)),
                                     ("last_quarter_width", stations >= length - .25*width)):
                    sites = valid & window[:, None]
                    phase[name]["dark_sites_matching_scan"] = int(((con >= DARK) & (target >= DARK) & sites).sum())
                    phase[name]["contrast_absolute_error"] = float(np.abs(con[sites]-target[sites]).mean()) if sites.any() else None
                results[str(gain)] = phase
                colors[gain] = rgb
            # Thickness is displayed on a fixed 0–20 µm white-to-dark scale.
            if q == .86 and mark["mark"] in DETAILS:
                gray = np.rint((1 - np.clip(depth/20, 0, 1))*255)
                shaded = np.repeat(gray[..., None], 3, axis=2)
                seq = [(part, valid) for part in (observed, colors[1.], colors[.5], colors[4.], shaded)]
                for phase, images in zip(("Body", "Ending"), native_details(seq, width, length), strict=True):
                    pictures.append((f"{mark['mark']} · {phase}", images))
            mark["loads"].append(dict(charge=q, native_scale=doc["optical_depth_scale"], material_pitch_um=pitch,
                                      material=material, variants=results, exact_material=baseline))
            print(mark["mark"], q, "dark ending with paint",
                  material["last_quarter_width"]["target_dark_sites_with_paint"], flush=True)
        rows.append(mark)
    if not rows:
        raise ValueError("Select at least one oil scan")
    with archive.open("rb") as stream:
        digest = file_digest(stream, "sha256").hexdigest()
    summary = {str(q): {str(g): summed_breaks([a["variants"][str(g)] for row in rows for a in row["loads"] if a["charge"]==q])
                        for g in GAINS} for q in charges}
    report = dict(native=NATIVE_ID, archive_sha256=digest, gain_multipliers=GAINS, finer_material=finer_material,
                  reference="Registered one-scan-pixel samples; load and motion inferred.",
                  method="Re-execute identical commands at four optical scales, with exact material and brush state checks.",
                  thickness_plate_um=[0,20], dark=DARK, pale=PALE, scans=summed_breaks([row["scan"] for row in rows]),
                  summary=summary, models=rows)
    output.mkdir(parents=True, exist_ok=True)
    save(output/"measurements.json", report)
    if pictures:
        draw_details(output, pictures)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--mark", action="append")
    parser.add_argument("--charge", type=float, action="append")
    parser.add_argument("--finer-material", action="store_true", help="halve material pitch at fixed brush width")
    options = parser.parse_args()
    try:
        run(options.archive, options.output, options.mark, options.charge or LOADS, options.finer_material)
    except ModuleNotFoundError as error:
        if error.name != "matplotlib":
            raise
        parser.error("the optional oil-scan image-analysis dependencies include Matplotlib")
