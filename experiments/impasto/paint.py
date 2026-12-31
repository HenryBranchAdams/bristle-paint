"""Repaint the two exhibited oils or a single study from the compressed stroke records.

From the repository root, run python -m experiments.impasto.paint swatch
or use bar, salt, crest, cutter or scales. The detailed views replay the
painting to the indicated sitting and run a second simulation inside the crop.
After scales, run python -m experiments.impasto.studies.hang scales to rebuild
the three gallery assets, then python -m experiments.impasto.studies.check_scales
to compare the plate and gold view with their references.
"""

import argparse
import gzip
import json
from pathlib import Path

from bristle_paint import AreaLight, Impasto

ROOT = Path(__file__).resolve().parent
ART = {"bar": "Across-the-Bar", "salt": "Salt-and-Blood", "swatch": "Swatch"}
# subject, revision, brush-space crop, grid samples per unit, margin in µm, working plate
DETAILS = {
    "cutter": ("bar", 10539, (830, 156, 243, 230), 5, 1460, "dc41hq"),
    "crest": ("bar", 18595, (226, 139, 247, 161), 5, 1340, "foam79"),
    "scales": ("salt", None, (376, 352, 28, 21), 30, 1200, "zm62"),
}


def journal(name):
    with gzip.open(ROOT / "journals" / (ART[name] + ".json.gz"), "rt", encoding="utf-8") as f:
        return json.load(f)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("subject", choices=[*ART, *DETAILS])
    cli.add_argument("--out", type=Path, default=Path("work/impasto"))
    cli.add_argument("--scale", type=int, help="Simulation grid samples per drawing unit")
    cli.add_argument("--at", type=int, help="Stop after this many journal actions")
    cli.add_argument("--skip-plate", action="store_true", help="Render without retaining the spectral surface")
    a = cli.parse_args()
    dest = a.out
    dest.mkdir(parents=True, exist_ok=True)
    if a.subject in DETAILS:
        subject, at, crop, scale, halo, stem = DETAILS[a.subject]
        plate = Impasto.refine(
            journal(subject),
            crop,
            scale=a.scale or scale,
            at=at if a.at is None else a.at,
            pilot_scale=1,
            halo_um=halo,
        )
        opts = dict(samples=5, elevation=28, azimuth=216, gloss=0.59, fill=0.50, radius=14)
    else:
        subject = a.subject
        stem = ART[subject]
        with Impasto.replay(journal(subject), at=a.at, scale=a.scale) as film:
            print(f"{film.revision} actions, material balance error {film.stats()['balance_error']:.6g} µL")
            film.save(dest / (stem + ".json"))
            if film.current != "canvas":
                film.select("canvas")
            plate = film.plate(spectral=True)
        opts = {
            "bar": dict(azimuth=238, elevation=53, gloss=0.31, fill=0.55, radius=19, samples=6),
            "salt": dict(
                lights=[AreaLight(240, 43, 600, 414, 480, panes=(2, 3), bar_mm=36)],
                fill=0.42,
                gloss=0.33,
                samples=18,
                exposure=0.21,
            ),
            "swatch": dict(azimuth=233, elevation=37, fill=0.46, radius=16, samples=11, gloss=0.56),
        }[subject]
    with plate:
        print(f"{plate.width} × {plate.height}, grid pitch {plate.pitch_um:g} µm")
        if not a.skip_plate:
            plate.save(dest / (stem + ".plate"))
        plate.render(dest / (stem + ".png"), **opts)
    print(dest / (stem + ".png"))


if __name__ == "__main__":
    main()
