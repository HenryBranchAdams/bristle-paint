"""Reverse the cut across a wet glint. Measure what comes off the blade.

Run both directions on pristine forks of the same sitting. Reverse the lay
as a separate control. The source and destination scene files also work
with the interactive viewer and the native film.
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import numpy as np
from bristle_paint.engine import png

from ..easel import archive
from . import HERE, load


def inventory(panel, blade, tube=None):
    # Each slot can contain several ordered strata. Filaments report
    # aggregate amounts per slot. These totals alone cannot predict colour.
    lanes = panel.filaments(blade, tube=tube)
    return np.array([sum(t[3:7]) * 1000 for t in lanes])


def comparison(panel, out, proof=True):
    scenes = {d: json.loads((HERE/"order"/(d+".json")).read_text()) for d in ("east", "west")}
    east, west = scenes.values()
    if dict(east, skim=east["skim"][::-1]) != west:
        raise ValueError("Control scenes must differ only in the direction of the cut")
    blade = "steel"
    if panel.stats()["brushes"][blade] > 1e-9:
        raise ValueError("Start with a clean blade")
    if panel.journal()["setup"]["brushes"][blade] != [east["blade_width"], "blade"]:
        raise ValueError("Width differs from the control scene")
    k = panel.pitch_um**2 * 1e-6
    scale = panel.scale
    start = panel.stats()["supplied"]
    out.mkdir(parents=True)

    def box(place):
        x, y = np.mean(east[place], axis=0)
        return tuple(int(v*scale) for v in (x-32, y-24, 64, 48))

    def expose(p, name, place):
        if proof:
            for angle in (203, 23):
                light = dict(east["rake"], azimuth=angle, samples=9)
                image = p.pixels(crop=box(place), size=(448, 336), lateral=0, **light)
                (out/f"{name}-{angle}.png").write_bytes(png(image))

    def tracer(p, place):
        return np.sum(p.surface("white", crop=box(place)), dtype=float)*k

    eye, cuff = tracer(panel, "skim"), tracer(panel, "lay")
    records = []
    cut = {}
    expose(panel, "glint", "skim")
    for direction, scene in scenes.items():
        with panel.fork() as q:
            total = 1000*q.skim(*scene["skim"], brush=blade, clearance_um=scene["clearance_um"])
            load_nl, white_nl = inventory(q, blade), inventory(q, blade, "white")
            lifted = white_nl.sum()
            field = np.array(q.field(box("skim"), lateral=0))
            pigments = np.stack([np.asarray(q.surface(name, crop=box("skim")))
                                 for name in ("red", "yellow", "blue", "umber", "white")])
            cut[direction] = field, pigments, load_nl, white_nl
            if abs(lifted+tracer(q, "skim")-eye)>1e-3:
                raise AssertionError("White unaccounted for after skim")
            expose(q, "cut-"+direction, "skim")
            archive(q, out/f"charged-{direction}.json.gz")
            for reverse in (False, True):
                with q.fork() as r:
                    path = scene["lay"][::-1] if reverse else scene["lay"]
                    laid = 1000*r.lay(*path, brush=blade)
                    white = tracer(r, "lay")-cuff
                    rest = inventory(r, blade, "white").sum()
                    if abs(lifted-white-rest)>1e-3 or r.stats()["supplied"] != start:
                        raise AssertionError("Supply changed or white unaccounted for after lay")
                    if not reverse:
                        archive(r, out/f"laid-{direction}.json.gz")
                        expose(r, "laid-"+direction, "lay")
                    records.append(dict(cut=direction, lay="reverse" if reverse else "forward",
                                        lifted_nL=total, lifted_white_nL=lifted, laid_nL=laid,
                                        laid_white_nL=white, retained_white_nL=rest))
                    print(direction, records[-1]["lay"], f"lifted {total:.6f} nL, of which {lifted:.6f} white",
                          f"· laid {laid:.6f} nL, of which {white:.6f} white", flush=True)
    (a, pa, m, u), (b, pb, n, v) = cut.values()
    print("Max difference across the two cuts")
    print("  RGB, roughness and elevation field", abs(a-b).max())
    print("  Wet tube thicknesses", abs(pa-pb).max(), "µm")
    print("  Matched blade lanes, all oil", abs(m-n[::-1]).max(), "nL")
    print("  Matched blade lanes, white", abs(u-v[::-1]).max(), "nL")
    with (out/"inventory.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=records[0].keys(), lineterminator="\n")
        writer.writeheader()
        writer.writerows(records)
    return records


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=Path("work/voice/order"))
    cli.add_argument("--journal", type=Path, default=HERE/"order/Thread.json.gz")
    cli.add_argument("--no-proof", action="store_true")
    args = cli.parse_args()
    if args.out.exists():
        cli.error("Choose a new output directory")
    with load(args.journal) as panel:
        comparison(panel, args.out, proof=not args.no_proof)
