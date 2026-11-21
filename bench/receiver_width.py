"""Locate the first visible width mismatch on each registered red-over-blue passage."""
import argparse
import json
from pathlib import Path

import numpy as np
from rework_trials import Engine, NATIVE_ID, OUT, save
from rework_oils import experiment, pair_docs
from scan_flanks import COLOR, Pair, locations, optical_blue, read, smudges


def geometry(pair):
    across = np.linspace(-1.65, 1.65, 133)
    t, xy = locations(pair.paths[1], across)
    front = smudges.sample(pair.front.astype(float), xy) >= .5
    back = smudges.sample(pair.back.astype(float), xy) >= .5
    intersects = (front & back).any(axis=1)
    first = t[np.flatnonzero(intersects)[0]]
    entry = (t >= .25) & (t <= first-.125) & ~back.any(axis=1)
    crossing = intersects & (t >= .25) & (t <= t[-1]-.25)
    return across, xy, {"entry":entry, "crossing":crossing}


def red_channel(image, chips):
    paper, red, blue = (np.asarray(chips[k]) for k in ("paper","receiver","donor"))
    return optical_blue(image.astype(float), paper, blue, red)


def measure(pair, views, photo_shift):
    across, xy, regions = geometry(pair)
    diff = {}
    for mode, (before, after, colors) in views.items():
        shift = photo_shift if mode=="scan" else [0,0]
        diff[mode] = smudges.sample(red_channel(after, colors), xy) - smudges.sample(red_channel(before, colors), xy+shift)
    common = np.logical_and.reduce([np.isfinite(values).all(axis=1) for values in diff.values()])
    answer = {}
    for region, mask in regions.items():
        mask = mask & common
        record = dict(sections=int(mask.sum()))
        if mask.sum() >= 4:
            for mode, values in diff.items():
                cuts = {}
                for threshold in (.05, .10, .20):
                    red = values[mask]>threshold
                    count = red.sum(axis=1)
                    width = count*(across[1]-across[0])
                    occupied = count>0
                    centre = (red[occupied]*across).sum(axis=1)/count[occupied]
                    cuts[str(threshold)] = dict(width=float(width.mean()),
                        centre=float(np.mean(centre)) if len(centre) else None,
                        empty=int((~occupied).sum()), clipped=int((red[:,0]|red[:,-1]).sum()))
                record[mode] = cuts
        answer[region] = record
    return answer


def run(raw):
    smudges.ARCHIVE = raw
    registrations = json.loads((OUT/"scan-flanks.json").read_text())["rows"]
    fit = experiment.fitted()
    rows = []
    with experiment.archive() as source:
        for r in registrations:
            mark = r["mark"]
            pair = Pair(source, mark, fit["source_widths"])
            _, doc = pair_docs(pair, fit, 2)
            with Engine(doc) as brush:
                for action in doc["actions"][:2]:
                    brush.apply(action)
                before = experiment.registered_frame(brush, pair, 2)
                for action in doc["actions"][2:]:
                    brush.apply(action)
                final = experiment.registered_frame(brush, pair, 2)
            physical_before = read(source, pair.name+"_before.png", "RGB", pair.size)
            photo = json.loads((COLOR/f"evidence/loaded-crossings/photographs/{mark:02}.json").read_text())
            native = json.loads((OUT/f"rework/2x/{mark:02}.json").read_text())
            alignment = r["registration"]["fits"].get("pooled",{}).get("shift_xy",[0,0])
            measured = measure(pair, {"scan":(physical_before,pair.photo,photo), "engine":(before,final,native)}, alignment)
            rows.append(dict(mark=mark, registration=r["registration"]["status"], **measured))
    same = [r for r in rows if r["registration"]=="interior" and min(r[k]["sections"] for k in ("entry","crossing"))>=4]
    summary = {}
    for k in ("entry","crossing"):
        summary[k] = {mode: {t: float(np.mean([r[k][mode][t]["width"] for r in same])) for t in ("0.05","0.1","0.2")}
                      for mode in ("scan","engine")}
    save(OUT/"receiver-width.json", dict(kernel=NATIVE_ID, rows=rows, paired_marks=[r["mark"] for r in same],
        means=summary, method="Mean width with a visible red-signal increase, divided by the nominal receiver width. Each accepted mark contributes equally. A section spans 3.3 nominal widths. Entry lies entirely off blue."))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("archive",type=Path)
    run(p.parse_args().archive)
