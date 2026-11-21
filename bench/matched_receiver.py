"""Predict red contact breadth with a wider flat carrying the same initial paint volume."""
import argparse
import copy
import json
from pathlib import Path

import numpy as np
from PIL import Image
from receiver_width import (COLOR, Engine, NATIVE_ID, OUT, Pair, experiment, measure,
                            optical_blue, pair_docs, read, save, smudges)


def full_red(doc):
    with Engine(doc) as brush:
        brush.apply(doc["actions"][2])
        return brush.stats()["supplied"]


def wider(original, relative):
    doc = copy.deepcopy(original)
    doc["brushes"]["receiver"] *= relative
    doc["actions"][2]["amount"] = full_red(original)/full_red(doc)
    return doc


def render(doc, pair):
    with Engine(doc) as b:
        load, donor, red, crossing = doc["actions"]
        b.apply(load)
        b.apply(donor)
        base = experiment.registered_frame(b, pair, 2)
        b.apply(red)
        inventory = b.stats()["brushes"]["receiver"]["load"]
        b.apply(crossing)
        final = experiment.registered_frame(b, pair, 2)
        stats = b.stats()
        assert abs(stats["balance_error"]) < 4e-6*stats["supplied"]
    return base, final, inventory


def run(raw):
    smudges.ARCHIVE = raw
    widths = json.loads((OUT/"receiver-width.json").read_text())
    eligible = widths["paired_marks"]
    development = [r for r in widths["rows"] if r["mark"] in eligible and r["mark"]%2]
    # This is a retrospective diagnostic on previously examined oils. Use only
    # untouched red-entry widths from the odd marks to set the single multiplier.
    ratio = np.median([r["entry"]["scan"]["0.1"]["width"]/r["entry"]["engine"]["0.1"]["width"] for r in development])
    reg = json.loads((OUT/"scan-flanks.json").read_text())["rows"]
    rows = []
    fit = experiment.fitted()
    with experiment.archive() as z:
        for mark in eligible:
            p = Pair(z, mark, fit["source_widths"])
            _, original = pair_docs(p,fit,2)
            revised = wider(original,ratio)
            donor, old, v0 = render(original,p)
            donor2, new, v1 = render(revised,p)
            assert abs(v1-v0) < 1e-6*v0 and np.array_equal(donor,donor2)
            photo_dir = COLOR/"evidence/loaded-crossings/photographs"
            native_dir = OUT/"rework/2x"
            photo = json.loads((photo_dir/f"{mark:02}.json").read_text())
            chips = json.loads((native_dir/f"{mark:02}.json").read_text())
            before_scan = read(z,p.name+"_before.png","RGB",p.size)
            shift = next(r for r in reg if r["mark"] == mark)["registration"]["fits"]["pooled"]["shift_xy"]
            reading = measure(p, {"scan":(before_scan,p.photo,photo),"original":(donor,old,chips),
                                  "wider":(donor,new,chips)},shift)
            reference = experiment.arrays(photo_dir/f"{mark:02}.npz")
            current = experiment.arrays(native_dir/f"{mark:02}.npz")
            endpoints = [np.asarray(chips[k]) for k in ("paper","receiver","donor")]
            sampled = smudges.sample(optical_blue(new.astype(float),*endpoints),p.wake_xy)
            for band, lo, hi in (("near",.125,1.), ("far",1.,2.)):
                mask, _ = experiment.clean_window(reference,{"original":current},lo,hi,.04)
                truth = np.clip(reference["wake"][mask],0,1)
                assert np.isfinite(sampled[mask]).all()
                blue = {k:np.clip(a[mask],0,1) for k,a in (("original",current["wake"]),("wider",sampled))}
                reading[band] = dict(scan_blue=float(truth.mean()), **{k: dict(blue=float(v.mean()),mae=float(abs(v-truth).mean())) for k,v in blue.items()})
            rows.append(dict(mark=mark,red_volume_native=[v0,v1],load_fraction=revised["actions"][2]["amount"],**reading))
            if mark in (14,23):
                with Image.open(native_dir/f"{mark}-crossing.png") as saved:
                    assert np.array_equal(old,np.asarray(saved))
                Image.fromarray(new.astype("uint8")).save(OUT/f"wide-receiver-{mark}.png")
                if mark==14:
                    save(OUT/"wide-receiver-14.json",revised)
    held = [r for r in rows if r["mark"] % 2 == 0]
    scores = {}
    for mode in ("original","wider"):
        scores[mode] = dict(width_mae={region:float(np.mean([abs(r[region][mode]["0.1"]["width"]-r[region]["scan"]["0.1"]["width"]) for r in held]))
                                      for region in ("entry","crossing")},
                            blue_mae={band:float(np.mean([r[band][mode]["mae"] for r in held])) for band in ("near","far")})
    save(OUT/"matched-receiver.json",dict(kernel=NATIVE_ID, width_multiplier=float(ratio),
         development_marks=[r["mark"] for r in development], test_marks=[r["mark"] for r in held],
         test_scores=scores, rows=rows))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("archive", type=Path)
    run(p.parse_args().archive)
