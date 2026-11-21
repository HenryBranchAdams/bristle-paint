"""Predict figure 7.8 waviness from early S2 data and independently measured material histories."""
import csv
import json
from pathlib import Path
import numpy as np
from film import evolve

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "evidence"
WAVELENGTH_UM = 3700.  # nominal spiral spacing for both drawdowns


def curves():
    tables = {}
    with (EVIDENCE/"wang-timed-coatings.csv").open() as stream:
        for row in csv.DictReader(stream):
            values = tables.setdefault(row["coating"], {}).setdefault(row["quantity"], [])
            values.append([float(row["seconds_since_application"]), float(row["value"])])
    return {name: {k: np.asarray(v).T for k,v in fields.items()} for name, fields in tables.items()}


def material(data):
    t, wave = data["waviness_um"]
    # Limit evaluation to the shared support of all time-dependent input series.
    start = max(t[0], data["mean_height_um"][0,0], data["viscosity_Pa_s"][0,0])
    end = min(t[-1], data["mean_height_um"][0,-1], data["viscosity_Pa_s"][0,-1])
    keep = (t >= start-.01) & (t <= end+.01)
    t, wave = t[keep], wave[keep]
    timeline = np.unique(np.r_[np.linspace(t[0], t[-1], int(np.ceil((t[-1]-t[0])*4))+1), t])
    h = np.interp(timeline,*data["mean_height_um"])
    eta = np.interp(timeline,*data["viscosity_Pa_s"])
    mobility = (h/h[0])**3 * eta[0]/eta
    clock = np.r_[0., np.cumsum(np.diff(timeline)*.5*(mobility[1:]+mobility[:-1]))]
    return dict(t=t, wave=wave, h0=float(h[0]), eta0=float(eta[0]), clock=np.interp(t,timeline,clock))


def native(m, n, dimensionless_times, threshold=0., wavelength_um=WAVELENGTH_UM):
    """One closed, cell-centered wavelength, with a continuous, initially sinusoidal film."""
    mode = np.cos((np.arange(n)[None,:]+.5)*2*np.pi/n)
    film = 1. + mode * (m["wave"][0] / m["h0"] / abs(mode).mean())
    fields, counters = evolve(np.zeros_like(film), film, dimensionless_times, dx=1/n,
                              ratio=m["h0"]/wavelength_um, rate=1., threshold=threshold)
    heights = fields[:,0,0]*m["h0"]
    drift = float(abs(heights.mean(1)-m["h0"]).max())
    assert drift < 1e-8 and counters[:,3].max() < 1e-12
    return np.mean(abs(heights-heights.mean(1)[:,None]),axis=1), drift


def fit(s2, n=24):
    # Use only the first interval for Newtonian mobility. For the Bingham
    # alternative use the first two intervals and fit one additional threshold.
    ratio = s2["clock"][2]/s2["clock"][1]
    exposure = np.r_[0., np.geomspace(.0004,.012,66)]
    target = s2["wave"][1]
    def trial(y):
        wave, _ = native(s2,n,exposure,y)
        if wave[-1] >= target: return None
        assert np.diff(wave).max() < 1e-8
        first = np.interp(target, wave[::-1], exposure[::-1])
        if first*ratio > exposure[-1]: return None
        return float(first/s2["clock"][1]), float(np.interp(first*ratio, exposure, wave))
    newton, _ = trial(0.)
    lo, hi = 0., 3.
    target2 = s2["wave"][2]
    for _ in range(13):
        middle = .5*(lo+hi)
        result = trial(middle)
        if result is None or result[1] > target2:
            hi = middle
        else:
            lo = middle
    rate, estimate = trial(lo)
    assert abs(estimate-target2) < .01
    return dict(newton_rate_per_s=newton, bingham_rate_per_s=rate, threshold=lo,
                using_s2_waviness_at_s=s2["t"][:3].tolist(), calibration_cells=n)


def evaluate(materials, fit_result, n):
    reference = materials["model_S2"]
    reports = {}
    for name, m in materials.items():
        relative_mobility = (m["h0"]/reference["h0"])**3*(reference["eta0"]/m["eta0"])
        relative_yield = (reference["h0"]/m["h0"])**2
        cases = {}
        for key, clock, rate, threshold in (
            ("fixed_material", m["t"]-m["t"][0],fit_result["newton_rate_per_s"],0.),
            ("measured_material",m["clock"],fit_result["newton_rate_per_s"],0.),
            ("with_yield",m["clock"],fit_result["bingham_rate_per_s"],fit_result["threshold"]*relative_yield)):
            predicted, mass_error = native(m,n,clock*rate*relative_mobility,threshold)
            start = 3 if name == "model_S2" else 1
            cases[key] = dict(predicted_um=predicted.tolist(), mean_film_drift_um=mass_error,
                holdout_mae_um=float(np.mean(abs(predicted[start:]-m["wave"][start:]))))
        reports[name] = dict(time_s=m["t"].tolist(), measured_um=m["wave"].tolist(),
            measured_mobility_clock_s=m["clock"].tolist(), initial_mean_height_um=m["h0"],
            initial_viscosity_Pa_s=m["eta0"], curves=cases)
    return reports


if __name__ == "__main__":
    materials = {name:material(data) for name,data in curves().items()}
    parameters = fit(materials["model_S2"])
    result = dict(figure="Wang thesis 7.8", nominal_wavelength_um=WAVELENGTH_UM, parameters=parameters)
    result["predictions"] = evaluate(materials, parameters, 32)
    # Repeat the same fixed material parameters with twice as many cells per wavelength.
    result["refined"] = evaluate(materials, parameters, 64)
    (EVIDENCE/"timed-coatings.json").write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
