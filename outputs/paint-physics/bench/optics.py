"""Check measured backing pairs, the associated fitted coefficients, and the engine's body coat."""
import argparse
from collections import defaultdict
import csv
import hashlib
import json
from pathlib import Path

import numpy as np
from coupons import Engine, plane, read_study


def arrays(path, delimiter=","):
    with path.open(newline="") as stream:
        return list(csv.reader(stream, delimiter=delimiter))


def verify(path, digest):
    if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
        raise ValueError(f"the bytes of {path} differ from the published file")


def drawdowns(csv_file, wave_file, fits_file, out):
    verify(csv_file, "bf784d0a36a626024ae4ea1e4b971cea58c396cd8c8f05a564b4238de8f48fb6")
    verify(wave_file, "be14e4461c111c8d95232676ff090dbc0f629ee030414d30a5fbfdd4c2671462")
    verify(fits_file, "ba87acc659a603326bb52f1581f66ebeef59fed5ce9c47f158c19b39d2abda3f")
    header, *rows = arrays(csv_file)
    spectral_bands = np.asarray(header[3:], dtype=float)
    fitted_bands = np.loadtxt(wave_file)
    if not np.allclose(spectral_bands, fitted_bands, atol=.006):
        raise ValueError("the measurement and model wavelengths differ")
    visible = np.arange(400, 701)
    pairs = defaultdict(dict)
    for name, ratio, backing, *samples in rows:
        group = pairs[name, float(ratio)]
        if backing in group:
            raise ValueError("duplicate backing for a sample")
        group[backing] = np.interp(visible, spectral_bands, np.asarray(samples, dtype=float))
    with (out / "backing-pairs.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(("pigment", "ratio_pigment_to_white", "mean_white_minus_black", "mean_absolute_difference"))
        for (name, ratio), group in pairs.items():
            difference = group["white"] - group["black"]
            w.writerow((name, ratio, difference.mean(), np.abs(difference).mean()))
    with (out / "white-pigment-spectra.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(("pigment", "backing", "wavelength_nm", "reflectance"))
        for name in ("Titanium white", "Chalk white"):
            for backing, spectrum in pairs[name, 1.0].items():
                w.writerows((name, backing, nm, r) for nm, r in zip(visible, spectrum))
    fit_audit = {}
    for name, *coefficients in arrays(fits_file, delimiter="\t"):
        k, s = np.asarray(coefficients, dtype=float).reshape(2, len(fitted_bands))
        mask = (fitted_bands >= 400) & (fitted_bands <= 700)
        fit_audit[name] = dict(negative_k=int((k < 0).sum()), negative_s=int((s < 0).sum()),
                               visible_negative_k=int((k[mask] < 0).sum()),
                               visible_negative_s=int((s[mask] < 0).sum()))
    return dict(measured_rows=len(rows), complete_pairs=len(pairs), wavelength_bands=len(spectral_bands),
                wavelength_endpoints_nm=spectral_bands[[0, -1]].tolist(), coefficient_audit=fit_audit)


def body_coat():
    films, inventory = {}, None
    for color in ("#edece7", "#dfded7"):
        images, blanks = [], []
        for paper in ("#303030", "#d0d0d0"):
            doc = read_study("straight-and-crossing")
            doc["canvas"]["paper"] = paper
            with Engine(doc) as eng:
                def appearance():
                    return np.frombuffer(eng.pixels()[2], dtype=np.uint8).reshape(eng.height, eng.width, 3).astype(float)
                blanks.append(appearance())
                eng.apply(dict(doc["actions"][0], color=color))
                eng.apply(doc["actions"][1])
                images.append(appearance())
                depth = plane(eng, "amount")
                if inventory is not None:
                    assert np.array_equal(inventory, depth)
                inventory = depth
                last = eng.stats()["last_stroke"]
                assert last["pickup_film_deposited"] == 0 and last["lift_film_deposited"] == 0
        mask = (.35 <= inventory) & (inventory <= .45)
        visible = (images[1][mask] - images[0][mask]) / (blanks[1][mask] - blanks[0][mask])
        films[color] = float(np.median(visible))
    return dict(light_ground="#d0d0d0", dark_ground="#303030", selected_cells=int(mask.sum()),
                amount_interval=[.35, .45], median_ground_contrast_fraction_rgb=films)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("measurements", "wavelengths", "fits", "output"):
        p.add_argument(name, type=Path)
    a = p.parse_args()
    a.output.mkdir(parents=True, exist_ok=True)
    result = dict(delft=drawdowns(a.measurements, a.wavelengths, a.fits, a.output), engine=body_coat())
    (a.output / "optics-results.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
