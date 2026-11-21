"""Archive matched material-space fixtures and render them through either native release."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
PREVIOUS = ROOT.parent / "flat-oil-microrelief"
SOURCES = {
    "loaded-pull": PREVIOUS / "agent/studies/pressure-ramp.json",
    "dry-tail": ROOT.parent / "bristle-paint-v4/studies/dry-pull.json",
    "wet-crossing": ROOT.parent / "bristle-paint-v4/studies/wet-crossing-canvas.json",
}
SCALE = 2


def sha(data):
    return hashlib.sha256(data).hexdigest()


def save(path, data):
    path.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n")


def fixtures():
    manifest = {}
    for name, source in SOURCES.items():
        doc = json.loads(source.read_text())
        canvas = doc["canvas"]
        assert canvas.get("pixels_per_unit", 1) == 1
        canvas["width"] *= SCALE
        canvas["height"] *= SCALE
        canvas["pixels_per_unit"] = SCALE
        doc["brushes"] = {brush: width * SCALE for brush, width in doc["brushes"].items()}
        for action in doc["actions"]:
            for point in action.get("points", ()):
                point[1] *= SCALE
                point[2] *= SCALE
        doc["footprint"] = "cell_integral"
        target = ROOT / "studies" / (name + ".json")
        save(target, doc)
        manifest[name] = dict(source=str(source.relative_to(ROOT.parent)), source_sha256=sha(source.read_bytes()),
                              study_sha256=sha(target.read_bytes()), pixels_per_unit=SCALE)
    save(ROOT / "studies/manifest.json", manifest)


def render(version, directory=None):
    base = PREVIOUS if version == "baseline" else ROOT
    sys.path.insert(0, str(base / "agent"))
    import engine
    assert engine.ROOT == base / "agent"
    out = directory or ROOT / "evidence" / version
    out.mkdir(parents=True, exist_ok=True)
    manifest = json.loads((ROOT / "studies/manifest.json").read_text())
    summary = {}
    for name in SOURCES:
        path = ROOT / "studies" / (name + ".json")
        digest = sha(path.read_bytes())
        if digest != manifest[name]["study_sha256"]:
            raise ValueError("updated swatch input " + name)
        doc = json.loads(path.read_text())
        with engine.Engine(doc) as e:
            bare = engine.png(e.pixels())
            (out / (name + "-ground.png")).write_bytes(bare)
            for i, action in enumerate(doc["actions"]):
                if name == "wet-crossing" and i == len(doc["actions"]) - 1:
                    (out / (name + "-underpaint.png")).write_bytes(engine.png(e.pixels()))
                e.apply(action)
            result = engine.png(e.pixels())
            (out / (name + ".png")).write_bytes(result)
            shape = (e.height, e.width)
            amount = np.asarray(e.surface("amount"), dtype="<f4").reshape(shape)
            mobile = np.asarray(e.surface("mobile"), dtype="<f4").reshape(shape)
            np.savez_compressed(out / (name + ".npz"), amount=amount, mobile=mobile)
            stats = e.stats()
        inventory = sum(brush["load"] for brush in stats["brushes"].values())
        on_surface = float(amount.sum(dtype=float) / SCALE**2)
        balance = stats["supplied"] - stats["wiped"] - inventory - on_surface
        assert abs(balance) < max(.01, 4e-6 * stats["supplied"]), (name, balance)
        summary[name] = dict(study_sha256=digest, ground_sha256=sha(bare), image_sha256=sha(result),
                             supplied=stats["supplied"], on_surface=on_surface, on_brushes=inventory,
                             balance_error=balance, stats=stats)
    save(out / "receipt.json", dict(kernel=engine.NATIVE_ID, engine=engine.ENGINE_ID, marks=summary))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["prepare", "baseline", "revised"])
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.action == "prepare":
        fixtures()
    else:
        render(args.action, args.out)
