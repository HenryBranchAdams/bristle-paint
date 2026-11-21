"""Measure a repeated nominal thickness in Pozo-Antonio et al., Fig. 2D and Table 2."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

import numpy as np
from PIL import Image

PDF_SHA = "e2f57bfe326a357f622181f3c8463c4055c407186aba0cc1d9ea1f607487ee34"
CHART_SHA = "fd3be085c8fec90a97353a4fbf6cbc9d5bb19f9a422e447d1225c2f77bf2a292"


def segments(values):
    values = np.flatnonzero(values)
    return np.split(values, np.flatnonzero(np.diff(values) > 1) + 1) if len(values) else []


def checked_pixels(pdf):
    if hashlib.sha256(pdf.read_bytes()).hexdigest() != PDF_SHA:
        raise ValueError("expected the authors’ University of Granada PDF")
    with tempfile.TemporaryDirectory() as folder:
        prefix = Path(folder) / "fig"
        subprocess.run(["pdfimages", "-f", "8", "-l", "8", "-j", str(pdf), str(prefix)], check=True)
        chart = prefix.with_name("fig-000.jpg")
        if hashlib.sha256(chart.read_bytes()).hexdigest() != CHART_SHA:
            raise ValueError("the original figure JPEG is different")
        return np.asarray(Image.open(chart).convert("RGB"), dtype=int)


def extract(pixels, threshold, half_window):
    red, green, blue = pixels.transpose(2, 0, 1)
    ink = (blue-red > threshold) & (blue-green > threshold)
    dark = np.max(pixels, axis=2) < 160
    xticks = [1590+s.mean() for s in segments(dark[1869, 1590:2590])]
    yticks = [1110+s.mean() for s in segments(dark[1110:1871, 1620])]
    assert len(xticks) == len(yticks) == 5
    xline = np.polyfit([450, 500, 550, 600, 650], xticks, 1)
    yline = np.polyfit(yticks, [.8, .6, .4, .2, 0], 1)
    assert np.max(abs(np.polyval(xline, [450,500,550,600,650]) - xticks)) < 1.
    assert np.max(abs(np.polyval(yline, yticks) - [.8,.6,.4,.2,0])) < .001

    # These independent horizontal sections of the legend and the plotted lines
    # identify 5L by its long dashes and 4L by its dash/dot/dot sequence.
    def dash_lengths(y0, y1, x0, x1):
        return [len(s) for s in segments(ink[y0:y1, x0:x1].any(axis=0))][1:-1]
    long_key = dash_lengths(1408, 1421, 2190, 2402)
    mixed_key = dash_lengths(1361, 1374, 2190, 2402)
    long_curve = dash_lengths(1805, 1823, 2160, 2370)
    mixed_curve = dash_lengths(1850, 1862, 2160, 2370)
    assert min(long_key + long_curve) >= 39
    assert max(mixed_key + mixed_curve) <= 36 and min(mixed_key) <= 10 and min(mixed_curve) <= 10
    points = []
    for wavelength in range(555, 636, 5):
        x = int(round(np.polyval(xline, wavelength)))
        window = ink[1720:1862, x-half_window:x+half_window+1]
        groups = segments(window.sum(axis=1) >= 4)
        # The 2L and 3L strokes can overlap within the intermediate group.
        assert len(groups) >= 4, (wavelength, len(groups))
        values = []
        for band in (groups[-1], groups[1]):
            y = 1720 + np.average(band, weights=window[band].sum(axis=1))
            values.append(float(np.polyval(yline, y)))
        points.append([wavelength, *values])
    return np.asarray(points), dict(x_ticks_px=xticks, y_ticks_px=yticks,
                                   legend_5L=long_key, curve_5L=long_curve,
                                   legend_4L=mixed_key, curve_4L=mixed_curve)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    pixels = checked_pixels(args.pdf)
    data, calibration = extract(pixels, 80, 30)
    alternate, _ = extract(pixels, 100, 25)
    args.output.mkdir(parents=True, exist_ok=True)
    with (args.output / "azurite-optical-pair.csv").open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["wavelength_nm", "four_coats_reflectance", "five_coats_reflectance"])
        writer.writerows(data)
    delta = data[:, 2] - data[:, 1]
    result = dict(source="https://www.mdpi.com/2079-6412/12/5/601", pdf_sha256=PDF_SHA,
                  figure=2, panel="D", thickness_table=2, jpeg_sha256=CHART_SHA,
                  reported_four_coats_um=[441, 5], reported_five_coats_um=[441, 8],
                  wavelength_nm=[555, 635], digitized_bands=len(data),
                  rms_reflectance_difference=float(np.sqrt(np.mean(delta**2))),
                  mean_reflectance_difference=float(delta.mean()), reflection_difference_range=delta[[delta.argmin(), delta.argmax()]].tolist(),
                  equal_mean_depth_best_possible_two_sample_rmse=float(.5*np.sqrt(np.mean(delta**2))),
                  digitization_max_change=float(np.max(abs(alternate[:,1:] - data[:,1:]))),
                  calibration=calibration)
    (args.output / "azurite-optical-pair.json").write_text(json.dumps(result, indent=2, allow_nan=False)+"\n")
    print(result["mean_reflectance_difference"], result["digitization_max_change"])


if __name__ == "__main__":
    main()
