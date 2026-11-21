"""Register the three illustration paths to Bizarro's 60 Hz, direction-following brush."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile

import numpy as np
from PIL import Image

from loaded_reference import OUT, PAD, PROTOCOL, ROOT, save


def document(native):
    canvas = native["canvas"]
    actions = []
    for action in native["actions"]:
        if action["op"] == "load":
            actions.append(dict(op="load", mode="paint", width_px=2*native["brushes"][action["brush"]],
                                color=action["color"], spread=.8, depletion=.85))
        else:
            points = np.asarray(action["points"])
            last = max(1, round(points[-1, 0] * .06))
            times = np.minimum(np.arange(last + 1) / .06, points[-1, 0])
            times[-1] = points[-1, 0]
            x, y, pressure = [np.interp(times, points[:, 0], channel) for channel in points[:, 1:4].T]
            actions.append(dict(op="stroke", points=[[i, 2*x[i], 2*y[i], pressure[i]] for i in range(last + 1)]))
    return dict(format="brush-study/1", width=2*canvas["width"], height=2*canvas["height"],
                seed=native["seed"], lift_policy="keep", actions=actions)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["prepare", "render"])
    args = parser.parse_args()
    folder = OUT / "bizarro"
    folder.mkdir(parents=True, exist_ok=True)
    for index in PROTOCOL["first_registration_examples"]:
        path = folder / f"{index:02d}.json"
        if args.action == "prepare":
            native = json.loads((OUT / "studies" / path.name).read_text())
            save(path, document(native))
            continue
        runner = ROOT.parent / "brush-tool/paint.cjs"
        cache = ROOT.parents[1] / "work/fresh-package-cache"
        env = dict(os.environ, BRUSHES_CACHE=str(cache))
        with tempfile.TemporaryDirectory(prefix="blue-crossing-brushes-") as temp:
            target = Path(temp) / "render"
            subprocess.run(["node", str(runner), str(path), str(target)], env=env, check=True)
            doc = json.loads(path.read_text())
            box = (2*PAD, 2*PAD, doc["width"]-2*PAD, doc["height"]-2*PAD)
            for revision, what in [(2, "donor"), (4, "crossing")]:
                step = target / f"{revision:04d}"
                im = Image.open(step / "painting.png").convert("RGB").crop(box)
                im.resize((im.width//2, im.height//2), Image.Resampling.BOX).save(folder / f"{index:02d}-{what}.png")
                (folder / f"{index:02d}-{what}-receipt.json").write_bytes((step / "receipt.json").read_bytes())
            (folder / f"{index:02d}-runtime.json").write_bytes((target / "runtime.json").read_bytes())


if __name__ == "__main__":
    main()
