"""Compare paired exposed and buried primer contours in published linen sections."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view
from PIL import Image

from prepared_ground import GROUND, prepare


SOURCE = "https://www.mdpi.com/1996-1944/18/17/4041"
LENGTH_UM = 750
SECTIONS = {
    "T3P Claessens B166": {
        "raster": 8, "sha256": "d9e025c46cbff2a8dddae2fdf74de6bce12f7b3cf309174f3a152a941485a5b8",
        "bar_endpoints_px": (224, 351),
        "outer_row_hints": (67, 65, 70, 77, 81, 84, 76, 68),
        "buried_row_hints": (115, 130, 135, 137, 133, 124, 120, 111),
    },
    "T4P Vicenç Piera T300S-P": {
        "raster": 11, "sha256": "99a68d1af8896ce4b300263d17390503ab4711ccd7853118e2455f4679233411",
        "bar_endpoints_px": (226, 353),
        "outer_row_hints": (92, 92, 92, 93, 95, 85, 83, 85),
        "buried_row_hints": (129, 128, 126, 146, 161, 169, 138, 127),
    },
}


def scan(pdf):
    with TemporaryDirectory() as directory:
        prefix = Path(directory) / "section"
        subprocess.run(["pdfimages", "-f", "10", "-l", "10", "-j", str(pdf), str(prefix)], check=True)
        images = {}
        for name, section in SECTIONS.items():
            path = prefix.with_name(f"section-{section['raster']:03}.jpg")
            if hashlib.sha256(path.read_bytes()).hexdigest() != section["sha256"]:
                raise ValueError(f"unexpected Table 2 raster for {name}")
            with Image.open(path) as image:
                images[name] = np.asarray(image.convert("L"), dtype=float)
        return images


def edges(image, section, lateral, vertical):
    # Avoid the panel frame and the marked right-hand arrow. A coarse guide
    # localizes each interface so bright particles cannot select another layer.
    x = np.arange(16, 343)
    averaged = sliding_window_view(image, 2*lateral+1, axis=1).mean(axis=-1)
    gradient = (averaged[2*vertical:] - averaged[:-2*vertical])[:, x-lateral]
    traces = {}
    for face, sign in (("outer", 1), ("buried", -1)):
        hints = section[f"{face}_row_hints"]
        expected = np.rint(np.interp(x, np.linspace(0, image.shape[1]-1, len(hints)), hints)).astype(int)
        rows = expected[None, :] + np.arange(-12, 13)[:, None]
        columns = np.arange(x.size)
        strength = sign*gradient[rows-vertical, columns]
        if np.any(strength.max(axis=0) <= 0):
            raise ValueError(f"missing {face} contrast on the registered line")
        traces[face] = rows[strength.argmax(axis=0), columns]
    left, right = section["bar_endpoints_px"]
    pixel_um = 300 / (right-left)
    return (x-x.mean()) * pixel_um, -pixel_um * np.stack([traces["buried"], traces["outer"]])


def box_samples(x, height, pitch):
    pixel = x[1]-x[0]
    starts = np.arange(-LENGTH_UM/2, LENGTH_UM/2, pitch)
    left = np.maximum(starts[:, None], x-pixel/2)
    right = np.minimum(starts[:, None]+pitch, x+pixel/2)
    weight = np.maximum(0, right-left)/pitch
    np.testing.assert_allclose(weight.sum(axis=1), 1, rtol=0, atol=1e-12)
    return height@weight.T


def detrend(lines):
    x = np.arange(lines.shape[-1], dtype=float)
    x -= x.mean()
    slope = lines@x / (x@x)
    return lines - lines.mean(axis=-1, keepdims=True) - slope[..., None]*x


def measure(image, section, pitch, lateral=4, vertical=3):
    height = box_samples(*edges(image, section, lateral, vertical), pitch)
    residual = detrend(height)
    buried, outer = np.sqrt(np.square(residual).mean(axis=1))
    return dict(detrended_height_um=residual.tolist(), buried_rms_um=float(buried),
                outer_rms_um=float(outer), outer_to_buried_rms=float(outer/buried),
                deepest_point_offset_um=int((residual[1].argmin()-residual[0].argmin())*pitch))


def proxy_distribution():
    with np.load(GROUND) as source:
        bare = source["plain_relief_um"].astype(float)
    primed = prepare(bare)
    width = LENGTH_UM // 50
    levels = (.05, .5, .95)
    proxy = {}
    for name, axis in (("rows", 1), ("columns", 0)):
        inner, outer = (detrend(sliding_window_view(z, width, axis=axis)).std(axis=-1)
                        for z in (bare, primed))
        ratios = outer / inner
        proxy[name] = dict(window_count=int(inner.size), buried_rms_um=np.quantile(inner, levels).tolist(),
                           outer_rms_um=np.quantile(outer, levels).tolist(),
                           outer_to_buried_rms=np.quantile(ratios, levels).tolist(),
                           fraction_retaining_at_least_90_percent=float((ratios >= .90).mean()))
    return proxy


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    images = scan(args.pdf)
    measured = {}
    for name, spec in SECTIONS.items():
        by_pitch = {}
        for pitch in (25, 50):
            current = measure(images[name], spec, pitch)
            alternatives = [measure(images[name], spec, pitch, side, height)
                            for side, height in ((3, 2), (6, 4))]
            variants = (current, *alternatives)
            ratios = [result["outer_to_buried_rms"] for result in variants]
            offsets = [result["deepest_point_offset_um"] for result in variants]
            current["edge_detector_ratio_range"] = [min(ratios), max(ratios)]
            current["edge_detector_deepest_point_offset_range_um"] = [min(offsets), max(offsets)]
            by_pitch[pitch] = current
        measured[name] = dict(raster_sha256=spec["sha256"], bar_endpoints_px=spec["bar_endpoints_px"],
                              pitch_um=by_pitch)
    result = dict(source=SOURCE, pdf_sha256=hashlib.sha256(args.pdf.read_bytes()).hexdigest(),
                  section="Table 2, SEM backscatter, acrylic grounds on linen",
                  region_length_um=LENGTH_UM, pair_order=("buried primer interface", "exposed primer"),
                  registered_sections=measured, modeled_cotton=proxy_distribution(),
                  proxy_quantiles=(.05, .50, .95), proxy_pitch_um=50)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, allow_nan=False)+"\n")


if __name__ == "__main__":
    main()
