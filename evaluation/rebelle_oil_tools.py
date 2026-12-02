"""Replay the stationary Flat and directional knife studies on a selected kernel."""

import argparse
from contextlib import closing
from copy import deepcopy
import gzip
from hashlib import sha256
import json
from pathlib import Path
import sys
from zipfile import ZipFile

import numpy as np

from rebelle_bump import decode_bump
from score_oil_flat import read_stroke, score, verify


ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "evaluation/evidence/rebelle-oil-tools"


def unpack_reference(bundle, case, repeat, registration, output):
    output.mkdir(parents=True)
    for name, digest in registration["fields"].items():
        data = bundle.read(f"{case}/run-{repeat}/{name}")
        if sha256(data).hexdigest() != digest:
            raise ValueError(f"Native capture differs from the registration: {case}, run {repeat}, {name}")
        (output / name).write_bytes(data)
    return read_stroke(output, reference=True)


def configurations(case, released_only):
    family = case["family"]
    base = json.loads(gzip.decompress((FIXTURES / f"{family}-recipe.json.gz").read_bytes()))
    base["actions"][1]["points"] = case["poses"]
    if family == "flat":
        base["brushes"]["flat"] = case["diameter_px"]
        for version in (3,) if released_only else (3, 4):
            recipe = deepcopy(base)
            head = f"oil-flat-v{version}"
            recipe["brush_heads"]["flat"] = head
            yield head, recipe
    else:
        for version in (0,) if released_only else (0, 1, 2, 3):
            recipe = deepcopy(base)
            spec = recipe["tools"]["knife"]
            if version:
                spec["profile_version"] = version
            else:
                spec.pop("profile")
                spec.pop("profile_version")
            yield f"oil-smooth-v{version}" if version else "ordinary", recipe


def render(recipe, output):
    from engine import png
    from paint import Session, new_session, session_engine

    output.mkdir(parents=True)
    journal = output / "study.sqlite"
    new_session(journal, recipe)
    with session_engine(recipe) as blank:
        (output / "blank.png").write_bytes(png(blank.pixels()))
    with closing(Session(journal, read_only=True, checkpoint_budget=0)) as session:
        session.sync()
        engine = session.engine
        (output / "unlit.png").write_bytes(png(engine.pixels(albedo=True)))
        (output / "finished.png").write_bytes(png(engine.pixels()))
        for field in ("free_surface_um", "amount", "tracer"):
            plane = np.asarray(engine.surface(field), dtype="<f4").reshape(engine.height, engine.width)
            np.save(output / f"{field}.npy", plane, allow_pickle=False)
        native = {path.name: sha256(path.read_bytes()).hexdigest() for path in sorted(output.iterdir())
                  if path.suffix in (".png", ".npy")}
        return native


def run(output, released_only):
    from engine import ENGINE_ID, NATIVE_ID

    cases = json.loads((FIXTURES / "cases.json").read_bytes())["cases"]
    output.mkdir(parents=True)
    result = {"engine": ENGINE_ID, "native": NATIVE_ID, "cases": {}}
    with ZipFile(FIXTURES / "native.zip") as bundle:
        for name, case in cases.items():
            refs = [unpack_reference(bundle, name, n, pair, output / name / f"rebelle-{n}")
                    for n, pair in case["repeats"].items()]
            depth = [decode_bump((output / name / f"rebelle-{n}" / "paint-height.exr").read_bytes()) for n in case["repeats"]]
            repeat = score(*refs)
            arms = result["cases"][name] = {"repeat": repeat, "repeat_bump_exact": bool(np.array_equal(*depth)), "models": {}}
            for label, recipe in configurations(case, released_only):
                directory = output / name / label
                fields = render(recipe, directory)
                measured = score(refs[1], read_stroke(directory, reference=False))
                arms["models"][label] = {"heldout": measured, "gates": verify(repeat, measured), "fields": fields}
    (output / "comparison.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--engine-root", type=Path, default=ROOT)
    parser.add_argument("--released-only", action="store_true")
    args = parser.parse_args()
    sys.path.insert(0, str(args.engine_root.resolve() / "engine"))
    run(args.output, args.released_only)


if __name__ == "__main__":
    main()
