"""Follow the four real native brush stores, then change only the time taken to release the load."""
import argparse
import copy
import hashlib
import json

import numpy as np

from lift_photometry import (ACROSS, DEST, DESIGN, OLD, OUT, PAD, PROTOCOL, Pair, archive, arrays,
                             engine, fitted, locations, make_original, normalize, rgb_samples, save, smudges)


STORES = ("tip", "belly", "skin", "pocket")
EVENT = np.dtype([(k, "=f8") for k in engine.TRANSFER_FLOATS] + [(k, "=i4") for k in engine.TRANSFER_INTS])


def run_mark(study, pair, factor):
    doc = copy.deepcopy(study)
    stroke = doc["actions"][-1]
    points = stroke["points"]
    peak = max(p[3] for p in points)
    pivot = next(p[0] for p in reversed(points) if p[3] == peak)
    for p in points:
        if p[0] > pivot:
            p[0] = pivot + factor * (p[0] - pivot)
    poses = np.asarray(points)
    distance = np.r_[0., np.cumsum(np.linalg.norm(np.diff(poses[:, 1:3], axis=0), axis=1))]
    fractions = np.array([.25, .5, .75, .91, 1.])
    boundaries = np.interp(fractions * distance[-1], distance, poses[:, 0])
    exchange = np.zeros((len(fractions), 2))
    total = np.zeros((len(engine.TRANSFER_KINDS), 2))
    chosen = {}
    def events(block):
        records = np.frombuffer(block, dtype=EVENT)
        if factor == 1.:
            intervals = np.searchsorted(boundaries[:-1], records["ms"], side="left")
            for k, mask in enumerate((records["kind"] == 0, records["kind"] != 0)):
                exchange[:, k] += np.bincount(intervals[mask], weights=records["volume"][mask],
                                              minlength=len(fractions))
        release = records[records["ms"] > pivot + 1e-7]
        for c,key in enumerate(("volume","donor")):
            total[:,c] += np.bincount(release["kind"], weights=release[key], minlength=len(total))
    with engine.Engine(doc) as brush:
        for a in doc["actions"][:-1]:
            brush.apply(a)
        initial = brush.stats()["brushes"]["receiver"]["load"]
        def observe(ms):
            if abs(ms - pivot) < .00001 or abs(ms - points[-1][0]) < .00001:
                label = "start" if abs(ms - pivot) < .00001 else "end"
                hair = np.asarray(brush.hair_states("receiver"), dtype=float).reshape(-1, len(engine.HAIR_FIELDS))
                down = hair[:, engine.HAIR_FIELDS.index("contact")] > 0
                chosen[label] = dict(pressed_or_wet=int(down.sum()), hairs=len(down),
                    state_sha256=hashlib.sha256(hair.astype("<f4").tobytes()).hexdigest())
                for name in STORES:
                    stock = hair[:,engine.HAIR_FIELDS.index(name)]
                    tag = hair[:,engine.HAIR_FIELDS.index(name + "_donor")]
                    chosen[label][name] = dict(total=float(stock.sum()), donor=float(tag.sum()),
                                              on_contacting_hairs=float(stock[down].sum()))
        brush.apply(stroke, observer=observe, interval_ms=pivot, transfer_sink=events)
        assert set(chosen) == {"start", "end"}, (pair.index, factor, pivot, chosen.keys())
        image = smudges.raster(brush, [PAD, PAD, *pair.size], 2)
    for c,key in enumerate(("total","donor")):
        delta = sum(chosen["start"][name][key] - chosen["end"][name][key] for name in STORES)
        np.testing.assert_allclose(total[1:,c].sum() - total[0,c], delta, atol=.002, rtol=5e-6)
    ref = json.loads((OUT / f"contact/2x/{pair.index:02d}.json").read_text())
    ground = np.array(ref["paper"])
    strength = min(np.max(abs(np.array(ref[k]) - ground)) for k in ("receiver","donor"))
    real = arrays(OLD / f"photographs/{pair.index:02d}.npz")
    t,xy = locations(pair.paths[1], ACROSS)
    progress = t * pair.paths[1][2] / pair.paths[1][1][-1]
    valid = (real["foundation"] < .01) & (real["before"] < .04)
    valid &= ((progress >= .91) & (progress < 1))[:,None] & (abs(ACROSS) < .3)
    contrast = normalize(rgb_samples(image,xy),ground,strength)
    valid &= np.isfinite(contrast)
    row = dict(mark=pair.index, duration_factor=factor, lift_duration_ms=points[-1][0]-pivot,
                fixed_prefix_ends_ms=pivot, stores=chosen, deposited_during_lift=float(total[1:,0].sum()),
                deposited_donor_during_lift=float(total[1:,1].sum()), picked_during_lift=float(total[0,0]),
                transfer_channels=dict(zip(engine.TRANSFER_KINDS,total.tolist())),
                faint_end=float((contrast[valid] < DESIGN["gap_cutoff"]).mean()))
    if factor == 1.:
        returned = initial + np.cumsum(exchange[:, 0] - exchange[:, 1])
        end_stock = sum(chosen["end"][name]["total"] for name in STORES)
        np.testing.assert_allclose(returned[-1], end_stock, atol=.003, rtol=5e-6)
        row["initial_receiver_stock"] = initial
        row["travel"] = [dict(path_fraction=float(f), elapsed_ms=float(ms), pickup_in_segment=float(pickup),
                              printed_in_segment=float(printed), remaining=float(stock),
                              fraction_of_initial=float(stock / initial))
                         for f, ms, (pickup, printed), stock in zip(fractions, boundaries, exchange, returned)]
    return row


def run(raw):
    if raw:
        smudges.ARCHIVE = raw
    fit = fitted()
    rows=[]
    with archive() as source:
        for i in PROTOCOL["ids"]:
            p = Pair(source, i, fit["source_widths"])
            d = dict(make_original(p.size, p.paths, fit, 2), wet_exchange="film_split")
            samples = [run_mark(d,p,factor) for factor in (1., .25, 4.)]
            assert len({item["stores"]["start"]["state_sha256"] for item in samples}) == 1
            rows.extend(samples)
    means=[]
    for factor in (1., .25, 4.):
        pool = [r for r in rows if r["duration_factor"] == factor]
        mean = lambda name: float(np.mean([r[name] for r in pool]))
        stages={}
        for stage in ("start","end"):
            stages[stage]={name:float(np.mean([r["stores"][stage][name]["total"] for r in pool])) for name in STORES}
        means.append(dict(factor=factor, faint_end=mean("faint_end"), deposited=mean("deposited_during_lift"),
                          donor_deposited=mean("deposited_donor_during_lift"), stores=stages))
    save(DEST/"lift-inventories.json", dict(kernel=engine.NATIVE_ID,scale=2,
         interpretation="Same positions, pressure, angles, initial stock and exact state at the last full-pressure pose. Vary only subsequent elapsed times. Actual physical timing and load are unknown.",
         means=means, records=rows))
    print(means, flush=True)


if __name__ == "__main__":
    from pathlib import Path
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive",type=Path)
    run(parser.parse_args().archive)
