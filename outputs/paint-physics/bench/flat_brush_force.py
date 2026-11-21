"""Transfer measured flat-brush force and film fits between Kuge's two experiments."""
import csv
import json
from pathlib import Path

import numpy as np

from score_profile import store


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "sources/flat-brush-force"
OUT = ROOT / "evidence/flat-brush-trials"
N_PER_GF = 0.00980665


def cases():
    props = json.loads((SOURCE / "materials.json").read_text())
    with (SOURCE / "means.csv").open() as file:
        for row in csv.DictReader(file):
            series = props["series"][row["series"]]
            brush = series["brushes"][row["brush"]]
            fluid = series["fluids"][row["fluid"]]
            inputs = dict(brush=brush["parent"], shortened=brush["free_length_mm"] == 33,
                          speed=float(row["speed_cm_s"]) / 100, eta_inf=fluid["viscosity"] / 10,
                          tau=fluid["yield"] / 10, area=brush["contact_area_cm2"] / 10000,
                          precoat=float(row["precoat_um"]), density=fluid["density"],
                          strip_area_mm2=brush["contact_width_cm"] * 10 * props["coupon_length_mm"])
            observed = dict(film_um=float(row["film_um"]), drag_N=float(row["drag_gf"]) * N_PER_GF,
                            normal_N=float(row["normal_gf"]) * N_PER_GF)
            yield row["series"], int(row["run"]), inputs, observed


def viscosity(inp, film_um):
    return (np.sqrt(inp["eta_inf"]) + np.sqrt(inp["tau"] * film_um * 1e-6 / inp["speed"])) ** 2


def shear_force(inp, film_um):
    return inp["area"] * viscosity(inp, film_um) * inp["speed"] / (film_um * 1e-6)


def line(x, y):
    design = np.column_stack((np.ones(len(x)),x))
    coeff, _, rank, _ = np.linalg.lstsq(design,y,rcond=None)
    if rank != 2:
        raise ValueError("at least two distinct development conditions are required")
    return coeff.tolist()


def fit(training):
    models = {}
    for brush in sorted({i["brush"] for _,_,i,_ in training}):
        rows = [(i,o) for _,_,i,o in training if i["brush"] == brush]
        log_eta_v = [np.log(i["eta_inf"] * i["speed"]) for i,_ in rows]
        h = [o["film_um"] for _,o in rows]
        proxy = [shear_force(i,o["film_um"]) for i,o in rows]
        fixed = {m:float(np.mean([o[m] for _,o in rows])) for m in rows[0][1]}
        models[brush] = dict(count=len(rows), log_film=line(log_eta_v,np.log(h)), mean=fixed,
            drag_N=line(proxy,[o["drag_N"] for _,o in rows]),
            normal_N=line(proxy,[o["normal_N"] for _,o in rows]), proxy_range_N=[min(proxy),max(proxy)])
    return models


def forces(model, proxy):
    return {k:model[k][0] + model[k][1] * proxy for k in ("drag_N","normal_N")}


def predict(model, inp, loading):
    intercept, power = model["log_film"]
    h = inp["precoat"]
    for _ in range(100):
        h100 = np.exp(intercept) * (viscosity(inp,h) * inp["speed"]) ** power
        target = min(inp["precoat"], h100) if loading == "cap" else min(inp["precoat"], h100 * inp["precoat"] / 100)
        if abs(target-h) < 1e-10:
            h = float(target)
            break
        h = float(target)
    else:
        raise ValueError("apparent viscosity and film did not converge")
    proxy = shear_force(inp,h)
    return dict(film_um=h, **forces(model,proxy)), proxy


def summarize(rows):
    summary = {}
    for mode in ("training_mean","proportional","cap","observed_film_diagnostic"):
        scores = {}
        for m in rows[0][mode]:
            errors = np.array([r[mode][m]-r["observed"][m] for r in rows])
            scores[m] = dict(mae=float(np.mean(abs(errors))),bias=float(errors.mean()))
        summary[mode] = scores
    return dict(conditions=len(rows), **summary)


def evaluate():
    data = list(cases())
    train = [r for r in data if r[0]=="II"]
    test = [r for r in data if r[0]=="III"]
    assert [r[1] for r in train] == [*range(13,28),*range(32,36)] and [r[1] for r in test] == list(range(1,25))
    models = fit(train)
    scored = []
    for _,idx,inp,obs in test:
        model = models[inp["brush"]]
        group = "shortened_hair" if inp["shortened"] else "same_precoat" if inp["precoat"]==100 else "thinner_precoat"
        prop, proxy = predict(model,inp,"proportional")
        cap, _ = predict(model,inp,"cap")
        wet_mg_per_um = inp["strip_area_mm2"] * inp["density"] / 1000
        row = dict(run=idx,group=group,inputs_si=inp,observed=obs,training_mean=model["mean"],proportional=prop,cap=cap,
                   observed_film_diagnostic=forces(model,shear_force(inp,obs["film_um"])),
                   extrapolated_force=not model["proxy_range_N"][0] <= proxy <= model["proxy_range_N"][1],
                   inferred_wet_mass_mg_from_rounded_film=obs["film_um"]*wet_mg_per_um,
                   predicted_wet_mass_mg=prop["film_um"]*wet_mg_per_um)
        scored.append(row)
    summary = {g:summarize([r for r in scored if r["group"]==g]) for g in ("same_precoat","thinner_precoat","shortened_hair")}
    assert [s["conditions"] for s in summary.values()] == [10,8,6]
    return dict(development_rows=[r[1] for r in train],models=models,groups=summary,held_rows=scored,
                units="SI except film and precoat in µm, density in mg/mm³, strip area in mm²",
                scope="Cross-paper observational benchmark of a repeatedly traversed precoat on scuffed Mylar. Each gravimetric film mean has one equivalent mass. Native stroke replay and artist oil/primed canvas require separate comparisons.")


if __name__ == "__main__":
    store(OUT / "kuge-held-out.json",evaluate())
