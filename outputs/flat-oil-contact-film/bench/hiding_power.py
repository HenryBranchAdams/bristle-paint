"""Predict reserved dry-film brightness ratios from directly measured thicknesses in NBS T306."""
import csv
from pathlib import Path
import sys
import numpy as np

from lift_photometry import DESIGN, DEST, ROOT, save

sys.path.append(str(ROOT.parent / "paint-physics/bench"))
from backing_probe import layer, over
from cobalt_films import fit_model


DARK, LIGHT = DESIGN["backing_reflectance"]


def srgb(reflectance):
    return np.where(reflectance <= .0031308, 12.92 * reflectance,
                    1.055 * np.maximum(reflectance, 0) ** (1 / 2.4) - .055)


def reflectance(signal):
    return np.where(signal <= .04045, signal / 12.92, ((signal + .055) / 1.055) ** 2.4)


def slab(depth, absorption, scattering, backing):
    """Finite Kubelka–Munk slab, including zero absorption and zero scattering."""
    return over(*layer(absorption, scattering, depth), backing)


def coefficients(opaque, rate):
    # This parameterization recovers the chosen infinite-layer reflectance exactly.
    return rate * (1 - opaque) ** 2, 2 * rate * opaque


def ratio(name, params, depth):
    depth = np.asarray(depth, dtype=float)
    if name == "bruce":
        return depth ** 2 / (depth ** 2 + params[0] ** 2)
    opaque, rate = params
    if name == "two_flux":
        k, s = coefficients(opaque, rate)
        return slab(depth, k, s, DARK) / slab(depth, k, s, LIGHT)
    # Neutral input makes the native film and body attenuations identical in all bands.
    # The multiplier 3.9 is absorbed in the fitted rate. Evaluate continuous sRGB.
    t = np.exp(-rate * depth)
    under = srgb(opaque) * (1 - t)
    white = reflectance(under + srgb(LIGHT) * t)
    return np.divide(reflectance(under + srgb(DARK) * t), white, out=np.ones_like(white), where=white > 0)


def fit(name, x, y):
    if name == "bruce":
        lo, hi = .001, 1e5
        for _ in range(5):
            values = np.geomspace(lo, hi, 65)
            loss = ((ratio(name, [values[:, None]], x) - y) ** 2).mean(axis=1)
            i = int(np.argmin(loss))
            lo, hi = values[max(i - 1, 0)], values[min(i + 1, 64)]
        return [float(values[i])]
    def model(params, depth, unused_ground):
        return ratio(name, params, depth)
    return fit_model(model, x, None, y)


def hiding_depth(law, params):
    lo, hi = 0., 50000.
    assert ratio(law, params, lo) < .98 < ratio(law, params, hi)
    for _ in range(50):
        mid = (lo + hi) / 2
        if ratio(law, params, mid) < .98:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def run():
    with Path(__file__).with_name("bruce-films.csv").open() as stream:
        data = list(csv.DictReader(stream))
    assert len(data) == 48
    laws = ("native_neutral", "two_flux", "bruce")
    records = []
    for paint in dict.fromkeys(r["formulation"] for r in data):
        rows = [r for r in data if r["formulation"] == paint]
        x = np.array([float(r["dry_depth_um"]) for r in rows])
        y = np.array([float(r["brightness_black_over_white"]) for r in rows])
        training = np.unique(x)[1:-1:2]
        held = ~np.isin(x, training)
        target = [y[x == depth].mean() for depth in training]
        assert held.sum() and len(training) >= 2 and min(x) not in training and max(x) not in training
        results = {}
        for law in laws:
            p = fit(law, training, target)
            estimate = ratio(law, p, x[held])
            results[law] = dict(parameters=p, predictions=estimate.tolist(),
                                rmse=float(np.mean((estimate - y[held]) ** 2) ** .5),
                                hiding_depth_98_um=hiding_depth(law, p),
                                extrapolated_bare_ratio=float(ratio(law, p, 0)))
        records.append(dict(formulation=paint, training_depth_um=training.tolist(), held_depth_um=x[held].tolist(),
                            held_observed=y[held].tolist(), results=results))
    means = {law:float(np.mean([r["results"][law]["rmse"] for r in records])) for law in laws}
    save(DEST / "measured-hiding.json", dict(source="https://nvlpubs.nist.gov/nistpubs/nbstechnologic/nbstechnologicpaperT306.pdf",
        pdf_sha256="f81f0153c8a7e87a9fce76e49586329d253de504a32e0f7e29608c1927a0fbd2",
        reference="Table 2, printed p. 182, measured columns only. The third (computed) column was excluded.",
        reflectance_standard="Black 5.3%, white 75% relative to a magnesium carbonate block. Visual photometry on dried coatings.",
        split=DESIGN["physical_split"], observations=len(data), held_readings=sum(len(r["held_observed"]) for r in records),
        parameter_units="Two-parameter models: opaque neutral reflectance and rate per micrometre; Bruce: half-ratio thickness in micrometres.",
        measured_bare_ratio=DARK / LIGHT, mean_of_formulation_rmse=means, records=records,
        limits="Two fitted photometric parameters cannot identify hue or a spectrum. Repeated depths share a specimen group. Wet shrinkage is unknown."))
    print(means, flush=True)


if __name__ == "__main__":
    run()
