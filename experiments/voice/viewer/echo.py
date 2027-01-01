"""Two last touches, half a millimetre apart.

Open a completed take, preserve the spent blade across a cold restart and
try the same tiny lay in two places on the bare iris. No further dip.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import json
from pathlib import Path
import tempfile

import numpy as np
from bristle_paint import Impasto
from bristle_paint.engine import png

from ..easel import archive
from . import HERE, echo_path, load
from .order import inventory


def compare(panel, scene, out):
    step = panel.scale*panel.pitch_um
    blade = scene.get("blade", "steel")
    initial = inventory(panel, blade, "white").sum()
    supplied = panel.stats()["supplied"]
    if initial <= 0:
        raise ValueError("No white left on the edge")
    rows = []
    spec = scene.get("echo") or json.loads((HERE/"scene.json").read_text())["echo"]
    for name in ("in", "out"):
        with panel.fork() as p:
            a, b = echo_path(spec, step, name)
            x, y = (a[0]+b[0])/2, a[1]
            moved = p.lay(a, b, brush=blade, ms=spec["ms"])
            if moved <= 0 or p.stats()["supplied"] != supplied:
                raise AssertionError("Unexpected new supply or no transfer")
            left = inventory(p, blade, "white").sum()
            box = tuple(v*p.scale for v in (331, 329, 60, 45))
            plane = np.asarray(p.surface("white", crop=box)).reshape(box[3], box[2])
            total = plane.sum(dtype=float)
            volume = total*p.pitch_um**2*1e-6
            if abs(volume+left-initial) > 1e-5:
                raise AssertionError("White volume does not match the blade")
            j, i = np.mgrid[:box[3], :box[2]]
            cx = float(((i+.5+box[0])*plane).sum()/total*p.pitch_um)
            cy = float(((j+.5+box[1])*plane).sum()/total*p.pitch_um)
            rows.append(dict(placement=name, x=x, y=y, moved_nL=1000*moved, white_nL=volume,
                             retained_white_nL=left, centroid_x_um=cx, centroid_y_um=cy,
                             peak_um=float(plane.max())))
            print(rows[-1], flush=True)
            archive(p, out/(name+".json.gz"))
            for site, box, size, aa in [
                ("eye", (290, 300, 146, 105), (876, 630), 1),
                ("face", (122, 213, 390, 468), (720, 864), 2),
                ("room", (0, 0, 800, 1000), (768, 960), 2),
            ]:
                frame = p.pixels(crop=tuple(v*p.scale for v in box), size=size, lateral=0, aa=aa,
                                 samples=scene.get("day_samples", 5), **scene["lamp"])
                (out/f"{name}-{site}.png").write_bytes(png(frame))
    with (out/"dabs.csv").open("w", newline="") as log:
        writer = csv.DictWriter(log, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--take", type=Path, default=HERE.parent/"film")
    cli.add_argument("--journal", type=Path, help="Optional wet checkpoint of the original panel")
    cli.add_argument("--out", type=Path, default=Path("work/voice/echo"))
    cli.add_argument("--fast-restart", action="store_true")
    args = cli.parse_args()
    if args.out.exists():
        cli.error("Choose a new output directory")
    args.out.mkdir(parents=True)
    scene = json.loads((args.take/"scene.json").read_bytes())
    transferred = args.take/"transferred.json.gz"
    with tempfile.TemporaryDirectory(dir=args.out) as work:
        path = Path(work)/"after.wet"
        with load(args.journal or transferred) as p:
            if args.journal:
                p.resume(json.loads(gzip.decompress(transferred.read_bytes())))
            before = p.filaments(scene.get("blade", "steel"))
            p.checkpoint(path, compress=not args.fast_restart)
        with Impasto.restore(path) as opened:
            if opened.filaments(scene.get("blade", "steel")) != before:
                raise AssertionError("Charge changed on restart")
            compare(opened, scene, args.out)
