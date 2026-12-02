"""Reopen the directional wet Blend verification journals and score their receiver strips."""

import argparse
from contextlib import closing
import gzip
from hashlib import sha256
import json
from pathlib import Path
import sys
from zipfile import ZipFile

import numpy as np

from score_oil_flat import Stroke, WHITE_TO_PIGMENT, read_rgb, score, verify


ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "evaluation/evidence/rebelle-blend"
PREFIX_ACTIONS = 5
FIELDS = ("post-layer.png", "post-finished.png", "cross-layer.png", "cross-finished.png")


def sample(directory, region):
    encoded = {}
    images = {name: read_rgb(directory / name, encoded, unlit=True) for name in FIELDS}
    a, b = ((255 - images[name]) @ WHITE_TO_PIGMENT / int(WHITE_TO_PIGMENT @ WHITE_TO_PIGMENT)
            for name in ("post-layer.png", "cross-layer.png"))
    x, y, w, h = region
    subset = np.s_[y:y+h, x:x+w]
    mask = (a[subset] < .12) & (b[subset] >= .12)
    change = images["cross-finished.png"][subset].astype(np.int16) - images["post-finished.png"][subset]
    # Every registered probe is vertical. Transpose to sample texture across travel.
    stroke = Stroke(mask.T, (b[subset] - a[subset]).T, True, change.transpose(1, 0, 2), encoded)
    rows = np.maximum(b[subset] - a[subset], 0.)[2:-2].sum(axis=1)
    mean = rows.mean()
    band = float(np.sqrt(np.mean(np.diff(rows, n=2)**2)) / mean) if mean else 0.
    return stroke, float(np.maximum(a - b, 0.).sum()), band


def unpack_reference(archive, name, repeat, receipt, directory):
    directory.mkdir(parents=True)
    for field, expected in receipt.items():
        raw = archive.read(f"{name}/run-{repeat}/{field}")
        if sha256(raw).hexdigest() != expected:
            raise ValueError(f"Reference image changed for {name} repeat {repeat}: {field}")
        (directory / field).write_bytes(raw)


def journal_fields(recipe, version, points, folder):
    from engine import png
    from paint import Session, new_session

    recipe["brush_blend"]["recipient"]["version"] = version
    recipe["actions"][PREFIX_ACTIONS]["points"] = points
    folder.mkdir(parents=True)
    for phase, actions in (("post", recipe["actions"][:PREFIX_ACTIONS]), ("cross", recipe["actions"])):
        journal = folder / f"{phase}.sqlite"
        new_session(journal, dict(recipe, actions=actions))
        with closing(Session(journal, read_only=True, checkpoint_budget=0)) as session:
            session.sync()
            engine = session.engine
            (folder / f"{phase}-layer.png").write_bytes(png(engine.pixels(albedo=True)))
            (folder / f"{phase}-finished.png").write_bytes(png(engine.pixels()))
            for field in ("amount", "free_surface_um", "tracer"):
                plane = np.asarray(engine.surface(field), dtype="<f4").reshape(engine.height, engine.width)
                np.save(folder / f"{phase}-{field}.npy", plane, allow_pickle=False)
    return {item.name: sha256(item.read_bytes()).hexdigest() for item in sorted(folder.iterdir())
            if item.suffix in (".png", ".npy")}


def run(output, released_only, fixtures=FIXTURES):
    from engine import ENGINE_ID, NATIVE_ID

    plan = json.loads((fixtures / "cases.json").read_bytes())
    raw_recipe = gzip.decompress((FIXTURES / "recipe.json.gz").read_bytes())
    output.mkdir(parents=True)
    result = {"engine": ENGINE_ID, "native": NATIVE_ID, "cases": {}}
    with ZipFile(fixtures / "native.zip") as archive:
        for name, case in plan["cases"].items():
            refs = []
            for repeat, receipt in case["repeats"].items():
                native = output / name / f"rebelle-{repeat}"
                unpack_reference(archive, name, repeat, receipt, native)
                refs.append(sample(native, case["receiver"]))
            repeat = score(refs[0][0], refs[1][0])
            row = result["cases"][name] = {"repeat": repeat, "native_band": [band for _, _, band in refs],
                                           "models": {}}
            for version in (2,) if released_only else (2, 3):
                candidate = output / name / f"v{version}"
                fields = journal_fields(json.loads(raw_recipe), version, case["poses"], candidate)
                stroke, simulated_loss, simulated_band = sample(candidate, case["receiver"])
                comparisons = [score(reference, stroke) for reference, _, _ in refs]
                row["models"][f"v{version}"] = {"scores": comparisons, "gates": [verify(repeat, v) for v in comparisons],
                                                "donor_abs_error": [abs(loss-simulated_loss) for _, loss, _ in refs],
                                                "band_abs_error": [abs(band-simulated_band) for _, _, band in refs],
                                                "fields": fields}
    (output / "comparison.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--engine-root", type=Path, default=ROOT)
    parser.add_argument("--dispersion", action="store_true", help="compare the separate dispersion holdout")
    parser.add_argument("--released-only", action="store_true")
    args = parser.parse_args()
    sys.path.insert(0, str(args.engine_root.resolve() / "engine"))
    run(args.output, args.released_only, FIXTURES / "dispersion" if args.dispersion else FIXTURES)


if __name__ == "__main__":
    main()
