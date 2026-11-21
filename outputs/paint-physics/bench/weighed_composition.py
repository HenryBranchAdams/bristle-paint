"""Recover known binary tube-paint mass fractions using the frozen nine-swatch calibration."""
import csv
import json

import numpy as np

import colorimetry as cie
from oil_mixtures import NAMES, OUT, RELEASE, WAVE, json_file, predict


def main():
    palette = json.loads((RELEASE / "agent/materials/winton-opaque.json").read_text())["paints"]
    with (OUT / "spectra.csv").open(newline="") as stream:
        measured = list(csv.DictReader(stream))
    chips = {row["sample"]: row["measured_chart_srgb"]
             for row in json.loads((OUT / "evaluation.json").read_text())["samples"]}
    # One fixed 0.01 percentage-point grid for every composition. The lookup uses paint names only.
    donor_grid = np.linspace(0, 1, 10001)
    mass = np.column_stack([1 - donor_grid, donor_grid])
    daylight = cie.daylight(WAVE)
    results = []
    for sample in measured:
        fields = sample["recipe_mass_percent"].split()
        if sample["role"] != "reserved" or len(fields) != 4:
            continue
        ingredients = dict(zip(fields[1::2], map(float, fields[::2])))
        receiver, donor = sorted(ingredients, key=NAMES.index)
        k, s = (np.array([palette[name][key] for name in (receiver, donor)])
                for key in ("relative_absorption", "relative_scattering"))
        curve = predict(mass, k, s)
        lab_curve = cie.lab(curve @ daylight.T)
        observed = np.array([float(sample[str(w)]) for w in WAVE])
        chart_rgb = np.array(chips[int(sample["sample"])]) / 255
        chart_lab = cie.lab(cie.srgb_to_xyz(chart_rgb))
        spectral_rmse = np.sqrt(np.mean((curve - observed)**2, axis=1))
        chip_error = cie.delta_e00(lab_curve, chart_lab)
        spectral_index = int(np.argmin(spectral_rmse))
        rgb_index = int(np.argmin(chip_error))
        # A manufactured two-paint specimen must return its mixing fraction at either end of the range.
        for known_index in (1370, 8310):
            assert np.argmin(np.sum((curve - curve[known_index])**2, axis=1)) == known_index
        results.append(dict(sample=int(sample["sample"]), receiver=receiver, donor=donor,
                            weighed_donor_fraction=ingredients[donor]/sum(ingredients.values()),
                            inferred_from_31_bands=float(donor_grid[spectral_index]),
                            inferred_from_daylight_chip=float(donor_grid[rgb_index]),
                            minimum_spectral_rmse=float(spectral_rmse[spectral_index]),
                            minimum_chip_delta_e00=float(chip_error[rgb_index])))
    assert len(results) == 12
    summary = {}
    for method in ("inferred_from_31_bands", "inferred_from_daylight_chip"):
        errors = [100 * abs(row[method] - row["weighed_donor_fraction"]) for row in results]
        summary[method] = dict(mean_absolute_error_percentage_points=float(np.mean(errors)),
                               maximum_absolute_error_percentage_points=max(errors))
    json_file(OUT / "composition-from-color.json", dict(
        purpose="Retrospective inverse check after examining forward color predictions.",
        assumptions="Known pair from the Winton study, homogeneous opaque film. White-tinted ternaries excluded.",
        observation="Unweighted RMS of 31 measured reflectance bands, or CIEDE2000 against the published measured sRGB chip under D65.",
        grid_step_mass_fraction=float(donor_grid[1]), summary=summary, samples=results))
    print(json.dumps(summary))


if __name__ == "__main__":
    main()
