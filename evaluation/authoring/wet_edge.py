"""Compare ways to preserve a thin teal oil passage over wet charcoal."""
import argparse
import json
from pathlib import Path
from statistics import median
import sys

MODES = ("baseline", "lighter-touch", "more-load", "pressure-release", "glaze", "glaze-lift", "lift-only", "loaded-tip")
PRESSURE = [[0, .65], [.68, .65], [.88, .42], [1, .05]]


def specimen(curved):
    if curved:
        return ([[55, 213], [182, 174], [292, 91], [414, 83], [573, 117]],
                [[84, 123], [186, 106], [286, 112], [395, 140], [551, 185]],
                (246, 103, 55, 33), (441, 147, 70, 46))
    return ([[76, 148], [564, 89]], [[95, 104], [546, 143]],
            (274, 117, 88, 17), (459, 125, 67, 26))


def run(output, curved, mode, donor=True):
    from engine import Engine, png
    from paint import apply_setup, expand_stroke_path, oil_starter

    bed, top, overlap, landing = specimen(curved)
    base = {
        "canvas": {"width": 640, "height": 400, "paper": "#f3f1ed"},
        "brushes": {"bed": 120, "veil": 46},
        "brush_heads": {"bed": "oil-flat-v3", "veil": "filbert-v1"},
        "brush_profiles": {"bed": "compliant-dense-v1", "veil": "compliant-dense-v1"},
    }
    # serve derives the physical brush support for named contact profiles.
    if mode in ("pressure-release", "glaze", "glaze-lift"):
        base["brush_tint"] = {"veil": "pressure-release-v1"}

    def stroke(brush, points, pressure):
        return expand_stroke_path({"op": "stroke", "brush": brush, "path": {
            "smooth" if curved else "polyline": points, "duration_ms": 920, "pressure": pressure}})

    document = oil_starter()
    apply_setup(document, base)
    with Engine(document) as eng:
        if donor:
            eng.apply({"op": "load", "brush": "bed", "color": "#3d3d3d", "amount": .95, "tracer": 1.})
            eng.apply(stroke("bed", bed, .8))
        old_landing = sum(eng.surface("tracer", landing))
        charge = {"op": "load", "brush": "veil", "color": "#61c9c2",
                  "amount": .72 if mode == "more-load" else .43}
        if mode == "loaded-tip":
            charge.update(tip_fraction=.82, coat_fraction=.12)
        eng.apply(charge)
        pressure = [[t, p * (.58 if mode == "lighter-touch" else 1)] for t, p in PRESSURE]
        if mode == "glaze":
            pressure = [[0, .37], [.96, .37], [1, .05]]
        elif mode in ("glaze-lift", "lift-only"):
            pressure = [[0, .5], [.86, .5], [.98, .42], [1, .05]]
        eng.apply(stroke("veil", top, pressure))
        stats = eng.stats()
        def measure(roi):
            rgb = eng.pixels(roi, albedo=True)[2]
            return {"median_green": median(rgb[1::3]),
                    "median_teal_chroma": median(g - r for r, g in zip(rgb[::3], rgb[1::3])),
                    "paint": sum(eng.surface("amount", roi)),
                    "donor_tracer": sum(eng.surface("tracer", roi))}
        result = {"overlap": measure(overlap), "landing": measure(landing),
                  "initial_landing_tracer": old_landing, "balance_error": stats["balance_error"],
                  "last_stroke": stats["last_stroke"]}
        (output / (mode + ("" if donor else "-no-donor") + ".png")).write_bytes(png(eng.pixels(albedo=True)))
        return result


def gate(results):
    baseline, candidate = (results[mode] for mode in ("baseline", "pressure-release"))
    for arm in (baseline, candidate):
        if any(abs(case["balance_error"]) > .01 for case in arm.values()):
            raise RuntimeError("Material balance outside 0.01 internal paint units")
    for field in ("overlap", "landing"):
        if baseline["blank"][field] != candidate["blank"][field]:
            raise RuntimeError(f"Brush behavior changed on clean ground: {field}")
    before, after = baseline["wet"], candidate["wet"]
    if before["last_stroke"]["picked_up"] <= 0 or after["last_stroke"]["picked_up"] != 0:
        raise RuntimeError("Expected physical pickup only in the baseline")
    if after["overlap"]["median_teal_chroma"] - before["overlap"]["median_teal_chroma"] < 8:
        raise RuntimeError("Crossing failed to preserve enough native teal")
    def transferred(case):
        return case["landing"]["donor_tracer"] - case["initial_landing_tracer"]
    if transferred(before) <= 0 or transferred(after) > .05 * transferred(before):
        raise RuntimeError("Expected at least 95% less downstream donor carry")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--curved", action="store_true")
    parser.add_argument("--modes", nargs="+", choices=MODES)
    parser.add_argument("--check", action="store_true", help="Require the frozen wet-edge regression gates.")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    sys.path.insert(0, str(args.repo.resolve() / "engine"))
    modes = args.modes or (("baseline", "pressure-release") if args.check else MODES)
    if args.check and not {"baseline", "pressure-release"} <= set(modes):
        parser.error("--check requires baseline and pressure-release")
    data = {mode: {key: run(args.output, args.curved, mode, donor)
                   for key, donor in (("wet", True), ("blank", False))} for mode in modes}
    (args.output / "measurements.json").write_text(json.dumps(data, indent=2) + "\n")
    if args.check:
        gate(data)
    for mode, r in data.items():
        print(mode, {key: {k: v for k, v in row["overlap"].items() if k != "donor_tracer"}
                     for key, row in r.items()}, "pickup", r["wet"]["last_stroke"]["picked_up"],
              "new downstream donor", r["wet"]["landing"]["donor_tracer"] -
              r["wet"]["initial_landing_tracer"], flush=True)


if __name__ == "__main__":
    main()
