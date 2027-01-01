"""How far does one hair's load travel?

After the portrait transfer, re-use the same hog brush on the exposed eye.
Meter each occupied tine independently, following the original three bands.
Change only one white charge to blue. Predict a narrow path in the glint,
some sharing with adjacent tines and a second, displaced trace on the cuff.
Subtract the white control to exclude any blue already in the picture.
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
from .order import inventory


def span90(blue, path, pitch):
    """Distance between the 5th and 95th mass percentiles across the pull.

    Sample cell centres, projected onto the normal of the end-to-end path.
    The result includes both any tuft sharing and subsequent wet movement.
    """
    y, x = np.nonzero(blue > 0)
    if not len(x):
        return 0.
    dx, dy = np.subtract(path[-1], path[0])
    across = (x*dy-y*dx)*pitch/np.hypot(dx, dy)
    order = np.argsort(across)
    amount = np.cumsum(blue[y, x][order], dtype=float)
    first, last = np.searchsorted(amount, amount[-1]*np.array([.05, .95]))
    return float(across[order[last]]-across[order[first]])


def slots(panel, brush, dips):
    # A centred, narrow dip shares no other tine. Across is in [-1,1],
    # whereas the physical limits of a dip are fractions of tuft width.
    u = np.array([.5*(1+t.across) for t in panel.filaments(brush)])
    for i, x in enumerate(u):
        for d in dips:
            if d["span"][0] <= x <= d["span"][1]:
                radius = .35*min(x, 1-x, np.min(np.abs(x-np.delete(u, i))))
                yield i, (float(x-radius), float(x+radius)), d["body"]


def trace(panel, scene, out, *, proof=True):
    blade = scene.get("blade", "steel")
    journal = panel.journal()["actions"]
    stroke = journal[-1].copy()
    brush, points = stroke.pop("brush"), stroke.pop("points")
    if stroke.pop("op") != "stroke" or any(d["op"] != "dip" for d in journal[-4:-1]):
        raise ValueError("Start from the split catchlight in Before the Second Syllable")
    charges = list(slots(panel, brush, journal[-4:-1]))
    scale = panel.scale
    factor = panel.pitch_um**2*1e-6
    out.mkdir(parents=True)

    def box(op):
        x, y = np.mean(scene[op], axis=0)
        return tuple(round(k*scale) for k in (x-16, y-16, 32, 32))

    eye, cuff = box("skim"), box("lay")
    fields, planes = {}, {}

    def expose(q, name, site):
        archive(q, out/f"{name}.json.gz")
        if proof:
            for key in ("lamp", "rake"):
                options = dict(scene[key], samples=7, aa=1)
                frame = q.pixels(crop=site, lateral=0, size=(640, 640), **options)
                (out/f"{name}-{key}.png").write_bytes(png(frame))

    def run(q, mark, name=None):
        for i, span, body in charges:
            recipe = {"blue" if i == mark else "white": 1}
            q.dip(recipe, brush=brush, span=span, body=body, yield_pa=580)
        tag = inventory(q, brush, "blue")
        if list(np.flatnonzero(tag > 1e-9)) != ([] if mark is None else [mark]):
            raise AssertionError("The tracer must start on exactly one hair")
        charge = inventory(q, brush)
        if mark is None:
            fields["charge"] = charge
        np.testing.assert_array_equal(charge, fields["charge"])
        q.stroke(*points, brush=brush, **stroke)

        def read(site):
            return np.asarray(q.surface("blue", crop=site)).sum(dtype=float)*factor

        def field(key, site, path):
            a = np.asarray(q.field(site, lateral=0)).reshape(-1, 5)
            dye = np.asarray(q.surface("blue", crop=site)).reshape(site[3], site[2])
            if mark is None:
                fields[key] = a
                planes[key] = dye
            # At nonzero grind, pigment-specific aggregate sizes can
            # change the relief despite identical volumes at the ferrule.
            alpha, height = np.abs(a[:, 3:] - fields[key][:, 3:]).max(axis=0)
            return span90(dye-planes[key], path, q.pitch_um), float(height), float(alpha)

        eye_span, eye_z, eye_a = field("eye", eye, points)
        if name:
            expose(q, name+"-eye", eye)
        remainder = inventory(q, brush, "blue")
        eye_nl = read(eye)
        q.skim(*scene["skim"], brush=blade)
        taken = inventory(q, blade, "blue").sum()
        q.lay(*scene["lay"], brush=blade)
        cuff_span, cuff_z, cuff_a = field("cuff", cuff, scene["lay"])
        if name:
            expose(q, name+"-cuff", cuff)
        return remainder, dict(loaded=tag.sum(), on_brush=remainder.sum(), eye=eye_nl,
                               taken=taken, left_in_eye=read(eye), landed=read(cuff),
                               on_blade=inventory(q, blade, "blue").sum(),
                               eye_span90_um=eye_span, cuff_span90_um=cuff_span,
                               max_eye_dz_um=eye_z, max_cuff_dz_um=cuff_z, max_dalpha=max(eye_a, cuff_a))

    with panel.fork() as base:
        # Complete the first transfer, then clean both tools. From here
        # every fork begins with the same bare eye and newly painted cuff.
        base.skim(*scene["skim"], brush=blade)
        base.lay(*scene["lay"], brush=blade)
        base.wipe(blade)
        base.wipe(brush)
        with base.fork() as q:
            blank, control = run(q, None, "white")
        rows = []
        for i, _, _ in charges:
            with base.fork() as q:
                tips, amounts = run(q, i)
                delta = {k: float(v-control[k]) for k, v in amounts.items()}
                lost = delta["loaded"]-sum(delta[k] for k in ("left_in_eye", "landed", "on_blade", "on_brush"))
                if abs(lost) > 1e-4:
                    raise AssertionError(f"Missing {lost} nL of the tag")
                hair = q.filaments(brush)[i]
                rows.append(dict(tine=i, row=hair.row, across=hair.across, **delta,
                                 on_other_tines=float(np.delete(tips-blank, i).sum()), error=lost))
        # Report the full series, then show the filament leaving most dye
        # at the destination, selected by volume before rendering any
        # dyed version.
        best = max(rows, key=lambda r: r["landed"])
        with (out/"nanolitres.csv").open("w", newline="") as log:
            writer = csv.DictWriter(log, fieldnames=rows[0], lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
        print(f"{len(rows)} occupied hairs of {len(blank)}. Most blue on the cuff", best, flush=True)
        with base.fork() as q:
            _, repeat = run(q, best["tine"], "blue")
            if any(repeat[k]-control[k] != best[k] for k in repeat):
                raise AssertionError("Repeated transfer changed")
        width, _ = panel.journal()["setup"]["brushes"][blade]
        view = dict(scene, title="One blue hair", journal="blue-eye.json.gz", tube="blue",
                    custom=True, blade_width=width, labels=["Eye", "Cuff"])
        (out/"scene.json").write_text(json.dumps(view, indent=2)+"\n")
        return rows


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--journal", type=Path)
    cli.add_argument("--out", type=Path, default=Path("work/voice/hair"))
    cli.add_argument("--no-proof", action="store_true")
    args = cli.parse_args()
    scene = json.loads((HERE/"scene.json").read_text())
    if args.out.exists():
        cli.error("Choose a new output directory")
    with load(args.journal or HERE/scene["journal"]) as p:
        trace(p, scene, args.out, proof=not args.no_proof)
