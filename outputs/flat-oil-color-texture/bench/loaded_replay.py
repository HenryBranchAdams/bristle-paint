"""Replay reserved red-over-blue oil crossings and a donor-free control with fixed settings."""
import argparse
import hashlib
import json
import sys

import numpy as np
from PIL import Image

from loaded_reference import (FIT, OUT, PAD, PROTOCOL, ROOT, Pair, archive, fitted,
                              optical_blue, pull_contrast, save, sha, smudges)


def gesture(size, paths, fit, scale):
    names = ("donor", "receiver")
    actions = []
    for k, path in enumerate(paths):
        color = "#" + "".join(f"{v:02x}" for v in fit["palette_srgb"][k])
        actions.append(dict(op="load", brush=names[k], amount=1., color=color, tracer=int(k == 0)))
        actions.append(smudges.stroke(names[k], path, PAD))
    doc = dict(format="bristle-paint/1", seed=PROTOCOL["seed"], open_seconds=PROTOCOL["open_seconds"],
               canvas=dict(width=size[0] + 2 * PAD, height=size[1] + 2 * PAD,
                           paper="#ffffff", support="primed_canvas"),
               footprint="cell_integral", brushes={name: path[2] for name, path in zip(names, paths)},
               actions=actions)
    return smudges.scale_doc(doc, scale, True)


def plane(e, name, rect, scale):
    w, h = rect[2:]
    high = [v * scale for v in rect]
    native = np.asarray(e.surface(name, high), dtype="f4")
    return native.reshape(h, scale, w, scale).mean(axis=(1, 3), dtype=float)


def run(engine, z, index, scale, version, fit, *, study=None, output=None, color_reference=None):
    p = Pair(z, index, fit["source_widths"])
    doc = gesture(p.size, p.paths, fit, scale) if study is None else study
    rect = [PAD, PAD, *p.size]
    folder = (OUT if output is None else output) / version / f"{scale}x"
    folder.mkdir(parents=True, exist_ok=True)
    with engine.Engine(doc) as e:
        bare = smudges.raster(e, rect, scale)
        for action in doc["actions"][:2]:
            e.apply(action)
        donor = smudges.raster(e, rect, scale)
        prior = plane(e, "amount", rect, scale)
        for action in doc["actions"][2:]:
            e.apply(action)
        final = smudges.raster(e, rect, scale)
        amount = plane(e, "amount", rect, scale)
        tag = plane(e, "tracer", rect, scale)
        stats = e.stats()
        tag_balance = (stats["tracer"]["supplied"] - stats["tracer"]["wiped"] -
                       sum(stats["tracer"]["on_brushes"].values()) -
                       np.sum(e.surface("tracer"), dtype=float) / scale**2)
        assert abs(tag_balance) < 4e-6 * stats["tracer"]["supplied"]
        assert abs(stats["balance_error"]) < 4e-6 * stats["supplied"]
    # The receiver follows the same path over an uncharged donor pass.
    with engine.Engine(doc) as e:
        for action in doc["actions"][1:]:
            e.apply(action)
        isolated = smudges.raster(e, rect, scale)
        assert np.max(e.surface("tracer")) == 0
    paper = np.median(bare.reshape(-1, 3), axis=0)
    blue, red = p.colors(isolated, donor, np.asarray(fit["palette_srgb"][1], float))
    if color_reference is not None:
        paper, blue, red = (np.asarray(color_reference[key], float) for key in ("paper","donor","receiver"))
    signal = optical_blue(final, paper, red, blue)
    negative = optical_blue(isolated, paper, red, blue)
    pre_contrast = pull_contrast(donor, paper, blue)
    coords = p.wake_xy
    np.savez_compressed(folder / f"{index:02d}.npz",
                        wake=smudges.sample(signal, coords).astype("f4"),
                        no_donor=smudges.sample(negative, coords).astype("f4"),
                        prior=smudges.sample(prior, coords).astype("f4"),
                        amount=smudges.sample(amount, coords).astype("f4"),
                        tracer=smudges.sample(tag, coords).astype("f4"),
                        pull=smudges.sample(pre_contrast, p.pull_xy).astype("f4"))
    study_bytes = (json.dumps(doc, separators=(",", ":"), sort_keys=True) + "\n").encode()
    save(folder / f"{index:02d}.json", dict(
        id=index, kernel=engine.NATIVE_ID, fit_sha256=sha(FIT), study_sha256=hashlib.sha256(study_bytes).hexdigest(),
        scale=scale, receiver=red.tolist(), donor=blue.tolist(), paper=paper.tolist(), ledger=stats,
        donor_balance_error=float(tag_balance), donor_free_control_tracer=0))
    if index in PROTOCOL["first_registration_examples"]:
        if version == "after" and scale == 1:
            output = OUT / "studies"
            output.mkdir(exist_ok=True)
            (output / f"{index:02d}.json").write_bytes(study_bytes)
        if scale == 2:
            Image.fromarray(final.astype("uint8")).save(folder / f"{index:02d}-crossing.png")
            Image.fromarray(donor.astype("uint8")).save(folder / f"{index:02d}-donor.png")
    return final, donor


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("version", choices=["before", "after"])
    parser.add_argument("--scales", type=int, nargs="+", choices=[1, 2, 4], required=True)
    args = parser.parse_args()
    release = ROOT if args.version == "after" else ROOT.parent / "flat-oil-microrelief"
    sys.path.insert(0, str(release / "agent"))
    import engine
    assert engine.NATIVE_ID == PROTOCOL["versions"][args.version] and engine.ROOT == release / "agent"
    fit = fitted()
    with archive() as z:
        for scale in args.scales:
            indices = fit["reserved_ids"] if scale < 4 else PROTOCOL["first_registration_examples"]
            for index in indices:
                run(engine, z, index, scale, args.version, fit)
            print(f"{args.version} {scale}x completed {len(indices)} reserved pairs and their controls", flush=True)


if __name__ == "__main__":
    main()
