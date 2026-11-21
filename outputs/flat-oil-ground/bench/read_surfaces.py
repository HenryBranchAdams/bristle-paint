"""Recover published cotton maps and canvas profiles from their calibrated figure legends."""
import argparse
import csv
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image


def figure(path, digest):
    if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
        raise ValueError(f"Unexpected source figure {path}")
    return np.asarray(Image.open(path).convert("RGB"))


def read_colorbar(image, rect, bar_x, ticks, limits):
    left, top, right, bottom = rect
    colors = image[top:bottom, left:right].astype("int32")
    slope, intercept = np.polyfit([v[0] for v in ticks], [v[1] for v in ticks], 1)
    last, first = sorted((round((v - intercept) / slope) for v in limits), reverse=True)
    rows = np.arange(first, last + 1)
    palette = np.median(image[rows, bar_x-10:bar_x+11], axis=1).astype("float32")
    # Bound quantization to two RGB counts per channel before looking up the closest legend color.
    bins = colors // 4
    encoded = (bins[:, :, 0] * 64 + bins[:, :, 1]) * 64 + bins[:, :, 2]
    unique, inverse = np.unique(encoded.ravel(), return_inverse=True)
    table = np.column_stack((unique // 4096, (unique // 64) % 64, unique % 64)) * 4 + 1.5
    indices = []
    residuals = []
    for start in range(0, len(table), 192):
        sample = table[start:start+192].astype("float32")
        squared = ((sample[:, None] - palette[None, :]) ** 2).sum(axis=2)
        best = np.argmin(squared, axis=1)
        indices.extend(best)
        residuals.extend(np.sqrt(squared[np.arange(len(best)), best]))
    z = (slope * rows[np.asarray(indices)] + intercept)[inverse].reshape(encoded.shape)
    residual = np.asarray(residuals)[inverse]
    return z, dict(color_distance_rgb_p50_p95=np.percentile(residual, (50, 95)).tolist(),
                   height_um_per_legend_pixel=abs(slope), tick_residual_um=float(max(
                       abs(slope * t + intercept - z) for t, z in ticks)))


def rebin(z, size=300):
    # Average the figure's pixels over 50 µm cells in the 15 × 15 mm square.
    def weights(count):
        left = np.arange(size)[:, None] * count / size
        right = left + count / size
        pixels = np.arange(count)
        return np.maximum(0, np.minimum(right, pixels + 1) - np.maximum(left, pixels)) * size / count
    return weights(z.shape[0]) @ z @ weights(z.shape[1]).T


def remove_mount_waviness(z):
    # Gaussian half-amplitude cutoff at the paper's 1.4 mm. Reflect boundaries.
    sigma_cells = np.sqrt(np.log(2) / 2) / np.pi * 1.4 / .05
    radius = int(np.ceil(4 * sigma_cells))
    g = np.exp(-.5 * (np.arange(-radius, radius + 1) / sigma_cells) ** 2)
    g /= g.sum()
    def smooth(row):
        return np.convolve(np.pad(row, radius, mode="reflect"), g, mode="valid")
    return z - np.apply_along_axis(smooth, 1, np.apply_along_axis(smooth, 0, z))


def canvas_profiles(image, output):
    # x bounds are the ends of the 10 mm axis. Each vertical black bar spans 200 µm.
    panels = [(95, 1579, 676, 772, 56), (2390, 3693, 790, 862, 71), (1347, 2568, 2885, 2988, 48)]
    stats = []
    with (output / "stretched-canvas-profiles.csv").open("w", newline="") as stream:
        rows = csv.writer(stream)
        rows.writerow(("canvas", "x_mm", "relative_height_um", "has_green_trace"))
        for panel, (left, right, lo, hi, bar) in enumerate(panels, 1):
            r, g, b = image[lo:hi, left:right].astype(int).transpose(2, 0, 1)
            score = np.minimum(g-r, g-b)
            signal = np.maximum(0, score - 4)
            total = signal.sum(axis=0)
            good = total > 0
            center = (signal * np.arange(hi-lo)[:, None]).sum(axis=0) / np.maximum(1, total)
            z = -(center - np.median(center[good])) * 200 / bar
            x = (np.arange(len(z)) + .5) * 10 / len(z)
            for xx, zz, valid in zip(x, z, good):
                rows.writerow((panel, xx, zz if valid else "", int(valid)))
            filled = np.interp(x, x[good], z[good])
            power = abs(np.fft.rfft(np.hanning(len(z)) * (filled - filled.mean())))**2
            # Look between 3 and 14 repeats across the published centimetre.
            peak = int(3 + np.argmax(power[3:15]))
            stats.append(dict(canvas=panel, author_threads_per_cm=(9, 7, 5)[panel-1],
                              strongest_frequency_cycles_per_cm=peak,
                              trace_observed_fraction=float(good.mean()),
                              relief_p95_minus_p05_um=float(np.ptp(np.percentile(z[good], (5, 95)))),
                              plotted_um_per_pixel=200/bar))
    return stats


def run(source, output):
    output.mkdir(parents=True, exist_ok=True)
    raw = figure(source/"cotton-unfiltered-fig5.png", "45a6b9c2d851b07f05d211952c0ae90206be5a9859cd78a6f52edec7c58d8daa")
    filtered = figure(source/"cotton-before-after-fig7.png", "8228f8f9e65d1817c446e1f1e9abc327ef0a7c86aa757b6bb14610f1213880cc")
    canvas = figure(source/"canvas-survey-fig6.png", "edbd64108b41cb3882d1a1cbfd39bf9be9294cd40a6a28e00211ee591814c6bc")
    specs = {
        "plain": (raw, (205, 47, 1435, 1275), 1624, [(466, 1500), (657, 1000), (848, 500)], (0, 1965)),
        "abraded": (raw, (2206, 47, 3436, 1275), 3614, [(323, 1400), (423, 1200), (526, 1000),
                    (630, 800), (733, 600), (833, 400), (936, 200)], (0, 1469)),
        "published_filtered_abraded": (filtered, (2206, 51, 3436, 1279), 3620,
                    [(324, 500), (467, 400), (613, 300), (755, 200), (901, 100)], (0, 523))}
    arrays, results = {}, {}
    for name, args in specs.items():
        z, result = read_colorbar(*args)
        z = rebin(z)
        arrays[name] = z.astype("<f4")
        if name in ("plain", "abraded"):
            z = remove_mount_waviness(z)
            arrays[name + "_relief_um"] = z.astype("<f4")
        result["relief_p05_p50_p95_um"] = np.percentile(z, (5, 50, 95)).tolist()
        results[name] = result
    a, b = (arrays[n][20:-20, 20:-20].astype(float) for n in ("abraded_relief_um", "published_filtered_abraded"))
    results["independent_abraded_filter_check"] = dict(
        central_mm=13., correlation=float(np.corrcoef(a.ravel(), b.ravel())[0, 1]),
        centered_rmse_um=float(np.sqrt(np.mean(((a-a.mean())-(b-b.mean()))**2))))
    results["stretched_canvas"] = canvas_profiles(canvas, output)
    np.savez_compressed(output/"cotton-grounds.npz", **arrays)
    (output/"source-checks.json").write_text(json.dumps(results, indent=2, allow_nan=False)+"\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    run(args.source, args.output)
