"""Fit the measured 100 µm drawdowns. Pass --check for out-of-sample predictions.

Input CC0 data by Geldof, Proaño Gaibor, Kirchner and Ligterink (2018)
https://doi.org/10.1186/s40494-018-0181-6. See SOURCE for the original files.
The fit is Bristle's. Effective mixing factors are not measured densities.
"""

import argparse
from hashlib import sha256
import json
from pathlib import Path

import numpy as np
from scipy import sparse
from scipy.sparse.linalg import spsolve

SOURCE = "https://github.com/fligt/revigo-spectra/tree/f09ed729f0826f0161b70ecb125fe597b31ea297/data"
ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "tests/fixtures/revigo"
OUTPUT = ROOT / "bristle_paint/materials/revigo.json"
# Name in the mixture table, Bristle name, weak prior for K and S times
# film thickness. Opaque drawdowns can constrain K/S much better than K or S.
PAINTS = {
    "Eosin": ("eosin", 3, 0.03),
    "Cochineal": ("cochineal", 3, 0.08),
    "Minium": ("minium", 4, 11),
    "Vermillion": ("vermilion", 6, 15),
    "ZincWhite": ("zinc", 0.13, 22),
    "BoneBlack": ("bone", 32, 1),
    "LeadWhite": ("lead", 0.06, 20),
    "ViridianGreen": ("viridian", 4, 0.4),
    "EmeraldGreen": ("emerald", 3, 3),
    "UltramarineBlue": ("ultramarine", 2, 1),
    "CobaltBlue": ("cobalt", 4, 1),
    "PrussianBlue": ("prussian", 12, 0.6),
    "ChromeYellow": ("chrome", 1, 4),
    "ChromeYellowOtero": ("chrome_otero", 1, 4),
    "BariumSulphate": ("barytes", 0.02, 1),
    "CalciumCarbonate": ("chalk", 0.02, 2),
    "Eosin1Wax": ("eosin_wax", 3, 0.1),
    "Eosin2PbWax": ("eosin_lead", 3, 0.1),
    "ZincWhiteLinseed": ("zinc_linseed", 0.15, 15),
    "ChromeYellowPoppyseed": ("chrome_poppy", 1, 4),
}
N = len(PAINTS)


def measurements():
    spectra = {}
    for line in (DATA / "revigo.txt").read_text().splitlines()[1:]:
        name, *v = line.split()
        spectra[name] = np.array(v, float) / 100
    keys = []
    fractions = []
    data = []
    for line in (DATA / "mixtures.txt").read_text().splitlines():
        key, pair = line.split()
        if key == "12E":
            continue  # A recipe without a spectrum in this release.
        pigments, weights = (part.split("-") for part in pair.split("|"))
        mix = np.zeros(N)
        for name, weight in zip(pigments, weights, strict=True):
            mix[list(PAINTS).index(name)] = float(weight)
        keys.append(key)
        fractions.append(mix / sum(mix))
        data.append([spectra[key + "_" + col] for col in ["b", "w", "ob", "ow"]])
    return np.array(keys), np.array(fractions), np.array(data)


def bare(ground):
    # Inverse Saunderson correction for the integrating sphere (SCI).
    return np.clip((ground - 0.04) / (0.47 + 0.49 * ground), 0, 1)


def slab(k, s, g):
    t = np.sqrt(k * (k + 2 * s))
    u = np.tanh(t) / t
    x = k * u
    y = s * u
    denom = 1 + x + (1 - g) * y
    r = (g * (1 - x) + (1 - g) * y) / denom
    return r, t, u, denom


def measured(r):
    return 0.04 + 0.4896 * r / (1 - 0.49 * r)


def predict(params, m, rows):
    ks, factors = params
    weights = m * factors
    weights /= weights.sum(axis=1, keepdims=True)
    k, s = ks
    r = slab((weights @ k)[:, None, :], (weights @ s)[:, None, :], bare(rows[:, :2]))[0]
    return measured(r)


def estimate(m, rows, *, weighted=True):
    """Joint robust least squares in log coefficients. Couple the bands
    by one mixing factor per paint and a first-order spectral penalty.
    """
    prior = np.log([v[1:] for v in PAINTS.values()]).T.ravel()
    nd = N * 2
    n = 31 * nd + N
    x = np.r_[np.tile(prior, 31), np.zeros(N)]
    origin = x.copy()
    ground = bare(rows[:, :2].transpose(2, 0, 1))
    obs = rows[:, 2:].transpose(2, 0, 1)
    weight = (0.16 + obs) ** (-0.4)
    ridge = sparse.diags(np.r_[np.full(n - N, 0.004), np.full(N, 0.065 if weighted else 1e5)])
    difference = sparse.diags(
        np.ones((2, 30 * nd)) * np.array([[0.032], [-0.032]]), (0, nd), shape=(30 * nd, n)
    )
    penalty = (difference.T @ difference + ridge.T @ ridge).tocsc()

    def evaluate(x, deriv=True):
        ka, sa = np.split(np.exp(x[:-N].reshape(31, nd)), 2, axis=1)
        v = m * np.exp(x[-N:])
        v /= v.sum(axis=-1, keepdims=True)
        a = (ka @ v.T)[:, :, None]
        b = (sa @ v.T)[:, :, None]
        r, t, u, denom = slab(a, b, ground)
        residual = weight * (measured(r) - obs)
        # Pseudo-Huber loss limits the influence of outlier drawdowns.
        scale = 0.04
        tv = np.sqrt(1 + (residual / scale) ** 2)
        cost = scale**2 * (tv - 1).sum() + 0.5 * (
            np.sum((difference @ x) ** 2) + np.sum((ridge @ (x - origin)) ** 2)
        )
        if not deriv:
            return cost
        rt = (1 - np.tanh(t) ** 2 - u) / (t * t)
        dx = -(ground + r) / denom
        dy = (1 - ground) * (1 - r) / denom
        dp = (a * dx + b * dy) * rt
        fac = 0.4896 / (1 - 0.49 * r) ** 2 * weight / np.sqrt(tv)
        k = fac * (u * dx + (a + b) * dp)
        s = fac * (u * dy + a * dp)
        dka = k[:, :, :, None] * v[None, :, None, :] * ka[:, None, None, :]
        dsa = s[:, :, :, None] * v[None, :, None, :] * sa[:, None, None, :]
        dc = dka + dsa - (k * a + s * b)[:, :, :, None] * v[None, :, None, :]
        # Assemble the normal equations in independent spectral blocks,
        # with an extra border for the shared weights.
        jac = np.concatenate((dka, dsa, dc), axis=-1).reshape(31, -1, nd + N)
        correction = (residual / np.sqrt(tv)).reshape(31, -1, 1)
        jt = jac.transpose(0, 2, 1)
        hessian = jt @ jac
        grad = (jt @ correction)[:, :, 0]
        gradient = (
            np.r_[grad[:, :nd].ravel(), grad[:, nd:].sum(axis=0)] + penalty @ x - ridge.T @ (ridge @ origin)
        )
        diagonal = sparse.block_diag([sparse.coo_matrix(e) for e in hessian[:, :nd, :nd]])
        border = sparse.csr_matrix(hessian[:, :nd, nd:].reshape(-1, N))
        shared = sparse.csr_matrix(hessian[:, nd:, nd:].sum(axis=0))
        system = sparse.bmat([[diagonal, border], [border.T, shared]], format="csc")
        return cost, gradient, system + penalty

    damping = 0.002
    for _ in range(46):
        cost, gradient, system = evaluate(x)
        for _ in range(9):
            dx = spsolve(system + sparse.diags([damping] * n), -gradient)
            proposed = x + np.clip(dx, -1.3, 1.3)
            proposed[-N:] = np.clip(proposed[-N:], -1.7, 1.7)
            gain = cost - evaluate(proposed, False)
            if gain > 0:
                x = proposed
                damping = max(1e-9, damping * 0.45)
                break
            damping *= 5.0
        if gain < cost * 1e-7:
            break
    ks = np.exp(x[:-N].reshape(31, 2, N)).transpose(1, 2, 0)
    return ks, np.exp(x[-N:])


def check(keys, m, rows):
    mixed = np.where((m > 0).sum(axis=1) > 1)[0]
    for weighted in [False, True]:
        expected = rows[mixed, 2:]
        prediction = np.zeros_like(rows[:, 2:])
        for i in range(5):
            train = np.ones(len(keys), bool)
            train[mixed[i::5]] = False
            params = estimate(m[train], rows[train], weighted=weighted)
            prediction[~train] = predict(params, m[~train], rows[~train])
        errors = prediction[mixed] - expected
        mae = np.abs(errors).mean(axis=(1, 2))
        delta = np.abs(np.diff(errors, axis=1)).mean()
        print(
            "fitted weights" if weighted else "equal weights",
            f"{len(mixed)} mixtures  MAE {mae.mean():.6f}  substrate contrast MAE {delta:.6f}",
            f"worst {keys[mixed[mae.argmax()]]} {mae.max():.6f}",
        )


def export(ks, factors):
    def vector(v):
        return [float(f"{x:.8g}") for x in v]

    paints = {}
    for (name, (label, _, _)), factor, k, s in zip(PAINTS.items(), factors, *ks, strict=True):
        paints[label] = dict(sample=name, factor=round(factor, 8), K=vector(k / 100), S=vector(s / 100))
    return dict(
        source=SOURCE,
        article="https://doi.org/10.1186/s40494-018-0181-6",
        credit="Geldof, Proaño Gaibor, Kirchner and Ligterink (2018). CC0 measurements. Bristle fit.",
        inputs={f.name: sha256(f.read_bytes()).hexdigest() for f in sorted(DATA.glob("*.txt"))},
        drawdown_um=100,
        wavelengths_nm=list(range(400, 701, 10)),
        units="per micrometre",
        paints=paints,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    keys, m, rows = measurements()
    if args.check:
        check(keys, m, rows)
    else:
        OUTPUT.write_text(
            json.dumps(export(*estimate(m, rows)), ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
