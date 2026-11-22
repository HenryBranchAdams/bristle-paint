"""Fit the pure Geldof oil panels and predict three withheld tints on both backings."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

from backing_probe import layer, over, rms

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "engine"))
from finite_film import Material


SOURCE = "https://doi.org/10.1186/s40494-018-0181-6"
FIGURES = {
    4: ("ea09b03e46174fd2d93864a20c5e4240d5a7db9b4eccee367589cb62bfce82e5", (85, 962, 11, 639)),
    5: ("bd456df7e5c25f709c3648bb13d167ce3a00d7ba420bdd7dd16dc7706d2e0eaa", (86, 1016, 22, 708)),
}
WAVELENGTHS = (660, 670, 680, 685)
CENTRAL_BACKINGS = (.06, .90)
FRACTIONS = np.array([.008, .099, .506])
INTERFACE = (.04, .49)

# Left panels only. Pick visible segments of the measured solid and dashed
# lines between model symbols. Coordinates trace black backing then white.
TRACES = {
    "zinc white": (4, (255, 0, 0),
                   [(800, 177), (820, 178), (857, 183), (890, 187), (913, 188), (945, 191)],
                   [(800, 89), (830, 87), (860, 86), (889, 86), (918, 85), (947, 85)]),
    "cochineal": (5, (255, 0, 0),
                  [(846, 621), (883, 616), (901, 615), (938, 611), (975, 609)],
                  [(846, 598), (876, 584), (908, 566), (938, 550), (969, 532), (1000, 514)]),
    "0.8% cochineal": (5, (246, 154, 62),
                       [(849, 269), (876, 269), (908, 271), (970, 276), (998, 279)],
                       [(846, 136), (876, 127), (908, 120), (938, 115), (970, 112), (1000, 109)]),
    "9.9% cochineal": (5, (40, 78, 91),
                       [(871, 339), (908, 329), (947, 322), (965, 319), (1000, 315)],
                       [(846, 337), (876, 319), (908, 303), (938, 290), (965, 281), (1000, 267)]),
    "50.6% cochineal": (5, (58, 44, 75),
                        [(881, 520), (917, 506), (937, 500), (970, 491), (1005, 483)],
                        [(846, 535), (877, 513), (908, 494), (938, 477), (970, 459), (1000, 443)]),
}


def extract(pdf):
    with TemporaryDirectory() as directory:
        prefix = Path(directory) / "figure"
        subprocess.run(["pdfimages", "-f", "14", "-l", "14", "-j", str(pdf), str(prefix)], check=True)
        images = {}
        for offset, (number, (digest, _)) in enumerate(FIGURES.items()):
            path = prefix.with_name(f"figure-{offset:03}.jpg")
            if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
                raise ValueError(f"unexpected raster for Figure {number}")
            with Image.open(path) as image:
                images[number] = np.asarray(image.convert("RGB"), dtype=float)
    readings, recentered = [], []
    for name, (number, color, *traces) in TRACES.items():
        xmin, xmax, ymin, ymax = FIGURES[number][1]
        columns = np.interp(WAVELENGTHS, (400, 700), (xmin, xmax))
        pair, alt_pair = [], []
        for anchors in traces:
            centers = []
            for x, y in anchors:
                patch = images[number][y-2:y+3, x-2:x+3]
                ink_rows, _ = np.nonzero(np.linalg.norm(patch - color, axis=-1) < 65)
                if not ink_rows.size:
                    raise ValueError(f"{name} trace has no matching ink at {(x, y)}")
                centers.append(y-2+np.median(ink_rows))
            xs, ys = np.asarray(anchors).T
            if not xs[0] <= columns[0] <= columns[-1] <= xs[-1]:
                raise ValueError(f"unbracketed trace in {name}")
            pair.append((ymax - np.interp(columns, xs, ys)) / (ymax - ymin))
            alt_pair.append((ymax - np.interp(columns, xs, centers)) / (ymax - ymin))
        readings.append(pair)
        recentered.append(alt_pair)
    return np.array(readings), np.array(recentered)


def to_meter(diffuse, interface):
    k1, k2 = interface
    return k1 + (1-k1)*(1-k2)*diffuse / (1-k2*diffuse)


def from_meter(measured, interface):
    k1, k2 = interface
    value = measured-k1
    return value / ((1-k1)*(1-k2) + k2*value)


def fit_pure(backings, observed):
    """Invert the two backing measurements for K and S per nominal application."""
    gb, gw = backings
    rb, rw = observed
    r = (rb*gw-rw*gb) / (gw-gb-(rw-rb)*gw*gb)
    t_squared = (rw-r)*(1-r*gw)/gw
    if np.any(r <= 0) or np.any(t_squared <= 0) or np.any(r + np.sqrt(t_squared) >= 1):
        raise ValueError("the assumed backings do not give a passive layer")
    a = (1+r*r-t_squared)/(2*r)
    b = np.sqrt((a-1)*(a+1))
    scatter = np.arcsinh(b*r/np.sqrt(t_squared))/b
    return (a-1)*scatter, scatter


def evaluate(observations, bare, interface):
    # Approximate the paint-to-backing optical contact using two equivalent
    # diffuse backings. The authors do not give bare card spectra for this test.
    backings = from_meter(np.array(bare), interface)
    pure = np.array([fit_pure(backings, from_meter(pair, interface)) for pair in observations[:2]])
    desc = {
        "format": "bristle-finite-paint/1",
        "paints": {name: {"absorption": ks[0], "scattering": ks[1]}
                   for name, ks in zip(("white", "red"), pure)},
        "spectrum_to_linear_srgb": np.zeros((3, len(WAVELENGTHS))),
        "backings": {"black": np.repeat(backings[0], len(WAVELENGTHS)),
                     "white": np.repeat(backings[1], len(WAVELENGTHS))},
    }
    predictions, mixed_coefficients = [], []
    for fraction in (0, 1, *FRACTIONS):
        mix = (1-fraction)*pure[0] + fraction*pure[1]
        diffuse = over(*layer(*mix, 1.), backings[:, None])
        engine = [Material(desc, "red", "white", name) for name in ("black", "white")]
        np.testing.assert_allclose([paint.coat(paint.ground, fraction, 1.) for paint in engine],
                                   diffuse, atol=2e-15, rtol=0)
        mixed_coefficients.append(mix)
        predictions.append(to_meter(diffuse, interface))
    np.testing.assert_allclose(predictions[:2], observations[:2], atol=2e-13, rtol=0)
    predicted = np.array(predictions[2:])
    delta = predicted-observations[2:]
    # Read the withheld marks only after prediction. A common thickness
    # multiplier can compensate an unknown deposit per specimen, but cannot
    # change its spectral coefficients or make separate black and white layers.
    factors = np.geomspace(.25, 4., 2001)
    thickness_check = []
    for mix, observed in zip(mixed_coefficients[2:], observations[2:]):
        response = to_meter(over(*layer(*mix, factors[:, None, None]), backings[:, None]), interface)
        losses = np.square(response-observed).mean(axis=(1, 2))
        best = int(np.argmin(losses))
        thickness_check.append(dict(factor=float(factors[best]), rmse=float(np.sqrt(losses[best]))))
    return dict(coefficients_per_nominal_application=pure.tolist(), withheld_predictions=predicted.tolist(),
                withheld_rmse=rms(delta), withheld_backing_difference_rmse=rms(delta[:, 1]-delta[:, 0]),
                withheld_specimen_rmse=[rms(specimen) for specimen in delta],
                posthoc_thickness_check=thickness_check)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    readings, recentered = extract(args.pdf)
    model_interfaces = {"diffuse_only": (0, 0), "saunderson_sci": INTERFACE}
    results = {}
    for name, interface in model_interfaces.items():
        primary = evaluate(readings, CENTRAL_BACKINGS, interface)
        alternatives = []
        for black in (.045, .06, .08):
            for white in (.85, .90, .95):
                alternative = evaluate(readings, (black, white), interface)
                alternatives.append(dict(assumed_backings=(black, white),
                                         withheld_rmse=alternative["withheld_rmse"],
                                         withheld_backing_difference_rmse=alternative["withheld_backing_difference_rmse"]))
        recentered_result = evaluate(recentered, CENTRAL_BACKINGS, interface)
        results[name] = dict(surface_coefficients=interface, **primary, backing_sensitivity=alternatives,
                             recentered_trace_rmse=recentered_result["withheld_rmse"])
    payload = dict(source=SOURCE, pdf_sha256=hashlib.sha256(args.pdf.read_bytes()).hexdigest(),
                   figure_raster_sha256={number: spec[0] for number, spec in FIGURES.items()},
                   sample="air-dried reconstructed oils on BYK-Gardner chart, measured d/8 SCI",
                   nominal_applicator_um=100, wavelength_nm=WAVELENGTHS, backing_order=("black", "white"),
                   assumed_exterior_backings=CENTRAL_BACKINGS, fit_specimens=list(TRACES)[:2],
                   withheld_specimens=list(TRACES)[2:], withheld_cochineal_fractions=FRACTIONS.tolist(),
                   figure_readings=readings.tolist(), trace_recentering_max_change=float(abs(readings-recentered).max()),
                   thickness_factor_search_range=(.25, 4.), models=results)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=2, allow_nan=False)+"\n")


if __name__ == "__main__":
    main()
