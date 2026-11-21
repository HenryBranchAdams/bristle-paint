"""Read the published Figure 3 vectors and a complete, hash-checked OSF height map."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import struct
import subprocess

import numpy as np
import pdfplumber


PAPER_HASH = "68cfbeabd199b40ea1b4fc47a53d0fe124457f8ebf2443d2d5e59ae83435314c"
HEIGHT_HASH = "1f226be1b5cc8d74acd998933a0f07e209a3e2c97547acc1c16a29931b1f84a4"
RECIPES = (("oil", 10, 1, 59, 6), ("coated", 21, 5, 66, 4), ("capillary", 3075, 392, 350, 29))


def check(path, digest):
    if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
        raise ValueError(f"unexpected source bytes in {path}")


def profile_metrics(x, y):
    """Time-independent lateral statistics of one 10 mm line sampled at 50 micrometres."""
    if len(x) != 201 or not np.allclose(np.diff(x), 0.05):
        raise ValueError("use 201 equally spaced samples across 10 mm")
    detrended = y - np.polyval(np.polyfit(x, y, 1), x)
    energy = detrended @ detrended
    half = None
    if energy > 1e-18:
        ac = np.correlate(detrended, detrended, "full")[len(x) - 1:] / energy
        hits = np.flatnonzero(ac[:81] <= .5)
        if hits.size:
            i = hits[0]
            half = float((i - 1 + (ac[i - 1] - .5) / (ac[i - 1] - ac[i])) * .05)
    return dict(acf_half_mm=half, p95_minus_p05=float(np.percentile(y, 95) - np.percentile(y, 5)))


def figure3(path, out):
    check(path, PAPER_HASH)
    with pdfplumber.open(path) as document:
        page = document.pages[3]
        lines = page.lines
        # Three vertical axes span 0–500 µm, and four major bottom ticks span 0–30 mm.
        axes = sorted((l for l in lines if 267 < l["x0"] < 268 and
                       abs(l["width"]) < .002 and 29.9 < l["height"] < 30.1), key=lambda l: l["top"])
        bottom_ticks = sorted(l["x0"] for l in lines if 267 < l["x0"] < 413 and 180 < l["top"] < 181 and
                              abs(l["width"]) < .002 and 3.7 < l["height"] < 3.8)
        profiles = sorted((c for c in page.curves if len(c["pts"]) > 1000 and
                           c["stroking_color"] == (0.11765, 0.23529, 1.0)), key=lambda c: c["top"])
        if len(axes) != 3 or len(profiles) != 3 or len(bottom_ticks) != 4:
            raise ValueError("Figure 3b axes or traces did not match the source")
        result = []
        with (out / "ranquet-profiles.csv").open("w", newline="") as file:
            rows = csv.writer(file)
            rows.writerow(("formulation", "distance_mm", "profile_ordinate_um"))
            for recipe, axis, curve in zip(RECIPES, axes, profiles):
                points = np.array(curve["pts"])
                xx = (points[:, 0] - bottom_ticks[0]) * 30 / (bottom_ticks[-1] - bottom_ticks[0])
                yy = (axis["bottom"] - points[:, 1]) * 500 / axis["height"]
                if not np.all(np.diff(xx) >= 0):
                    raise ValueError("unexpected folded plot path")
                xs, indices, counts = np.unique(xx, return_inverse=True, return_counts=True)
                # Vertical vector segments can share an x coordinate. Use their mean ordinate.
                ys = np.bincount(indices, weights=yy) / counts
                # PDF rounding puts the first vertex within 1 µm of zero.
                grid = np.arange(0, int(np.floor(xs[-1] * 20)) + 1) * .05
                observed = np.interp(grid, xs, ys)
                rows.writerows((recipe[0], f"{x:.2f}", f"{y:.4f}") for x, y in zip(grid, observed))
                interior = (grid >= 10) & (grid <= 20)
                result.append(dict(formulation=recipe[0], yield_Pa=recipe[1], yield_sd_Pa=recipe[2],
                                   reported_Rz_um=recipe[3], Rz_sd_um=recipe[4], vector_vertices=len(xx),
                                   last_sample_mm=float(grid[-1]), **profile_metrics(grid[interior], observed[interior])))
    return result


def ji(path, out):
    check(path, HEIGHT_HASH)
    with path.open("rb") as f:
        size = struct.unpack(">IIBBBBB", f.read(29)[16:29])
    if size != (2401, 3001, 16, 2, 0, 0, 0):
        raise ValueError("expected the authors' 16-bit RGB PNG at scanner dimensions")
    raw = subprocess.check_output(["ffmpeg", "-loglevel", "error", "-i", str(path),
                                   "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb48be", "pipe:1"])
    rgb = np.frombuffer(raw, dtype=">u2").reshape(3001, 2401, 3)
    codes = rgb[:, :, 0]
    if not (np.array_equal(codes, rgb[:, :, 1]) and np.array_equal(codes, rgb[:, :, 2])):
        raise ValueError("the published encoding specifies three identical height channels")
    height = codes.astype("float64") * (500 / 65535) - 200
    lo, med, hi = np.percentile(height, (5, 50, 95))
    # Detect tails and bracket only what survived the authors' grayscale encoding.
    y0 = (height.shape[0] - 201) // 2
    x0 = (height.shape[1] - 201) // 2
    patch = height[y0:y0 + 201, x0:x0 + 201]
    np.save(out / "ji-center-10mm.npy", patch.astype("<f4"), allow_pickle=False)
    grid = np.arange(201) * .05
    return dict(file="fgp1.png", osf="https://osf.io/download/vfxyj/", sha256=HEIGHT_HASH,
                dimensions_xy=list(size[:2]), stored_depth_bits=16, three_channels_identical=True,
                pitch_um=50, width_between_centers_mm=120, height_between_centers_mm=150,
                p05_um=lo, median_um=med, p95_um=hi,
                low_endpoint_fraction=float(np.mean(codes == 0)),
                high_endpoint_fraction=float(np.mean(codes == 65535)),
                patch_origin_xy=[x0, y0], center_x_section=profile_metrics(grid, patch[100, :]),
                center_y_section=profile_metrics(grid, patch[:, 100]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ranquet_pdf", type=Path)
    parser.add_argument("ji_png", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    result = dict(ranquet=figure3(args.ranquet_pdf, args.output), ji=ji(args.ji_png, args.output))
    (args.output / "physical-reference.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
