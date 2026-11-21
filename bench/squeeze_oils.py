"""Test surface squeeze on the previously registered RealBrush crossings at fixed dose."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

from live_squeeze import OUT
from matched_receiver import (COLOR, NATIVE_ID, OUT as PRIOR, Pair, experiment, measure,
                              optical_blue, pair_docs, read, render, save, smudges, wider)


def compare(raw,pressure=False,gap=False,sliding=False,layered=False,pressure_layers=False,channel_kernel=None):
    pressure_layers=pressure_layers or channel_kernel is not None
    layered=layered or pressure_layers
    sliding=sliding or layered
    gap=gap or sliding
    destination=OUT.parent/"pressure-rim" if pressure else OUT
    modes=(("previous",None),("zero",0),("squeeze",.25))
    if pressure:
        modes+=(("pressure",.25),)
    if gap:
        from ground_coupon import GROUND, on_ground
        with np.load(GROUND) as data:
            relief=data["plain_relief_um"]
        destination=OUT.parent/("sliding-gap" if sliding else "moving-gap")
        if layered:
            destination=OUT.parent/("layered-flow" if pressure_layers else "layered-slide")
        destination.mkdir(exist_ok=True,parents=True)
        modes=(("gap" if sliding else "pressure",.25),("sliding-gap" if sliding else "gap",.25))
        if layered:
            modes=(("layered-slide" if pressure_layers else "sliding-gap",.25),("layered-flow" if pressure_layers else "layered-slide",.25))
    if channel_kernel is not None:
        destination=OUT.parent/"channel-flow"
        destination.mkdir(exist_ok=True,parents=True)
        modes=(("layered-flow",.25),("channel-flow",.25))
    smudges.ARCHIVE = raw
    protocol = json.loads((PRIOR / "matched-receiver.json").read_text())
    registrations = json.loads((PRIOR / "scan-flanks.json").read_text())["rows"]
    shifts = {r["mark"]: r["registration"]["fits"]["pooled"]["shift_xy"] for r in registrations
              if "pooled" in r["registration"]["fits"]}
    fit = experiment.fitted()
    photos = COLOR / "evidence/loaded-crossings/photographs"
    archive = PRIOR / "rework/2x"
    rows = []
    with experiment.archive() as source:
        for mark in protocol["development_marks"] + protocol["test_marks"]:
            pair = Pair(source, mark, fit["source_widths"])
            _, original = pair_docs(pair, fit, 2)
            doc = wider(original, protocol["width_multiplier"])
            if gap:
                doc=on_ground(doc,relief,"cotton")
            chips = json.loads((archive / f"{mark:02}.json").read_text())
            photo_chips = json.loads((photos / f"{mark:02}.json").read_text())
            paper, red, blue = (np.array(chips[k]) for k in ("paper","receiver","donor"))
            reference = experiment.arrays(photos / f"{mark:02}.npz")
            fixed = experiment.arrays(archive / f"{mark:02}.npz")
            scan_base = read(source, pair.name + "_before.png", "RGB", pair.size)
            views = {"scan": (scan_base, pair.photo, photo_chips)}
            bands = {}
            for name,depth in modes:
                if depth is not None:
                    doc["wet_rework"] = dict(doc["wet_rework"], squeeze_depth={"by_brush":{"receiver":depth}})
                if name in ("pressure","gap","sliding-gap","layered-slide","layered-flow"):
                    doc["wet_rework"]["squeeze_routing"]=name
                if channel_kernel is not None:
                    doc["wet_rework"]["squeeze_routing"]="layered-flow"
                    channel_kernel.trial_cutoff(.2 if name=="channel-flow" else -1.)
                base, frame, load = render(doc, pair)
                if name == modes[0][0]:
                    source_base, source_load = base, load
                    if not gap and mark in (14,23):
                        with Image.open(PRIOR / f"wide-receiver-{mark}.png") as im:
                            assert np.array_equal(frame, im)
                assert np.array_equal(base, source_base) and load == source_load
                views[name] = (base, frame, chips)
                wake = smudges.sample(optical_blue(frame.astype(float), paper, red, blue), pair.wake_xy)
                for band, lo, hi in (("near",.125,1.), ("far",1.,2.)):
                    mask, _ = experiment.clean_window(reference, {"original":fixed}, lo, hi, .04)
                    truth = np.clip(reference["wake"][mask],0,1)
                    predicted = np.clip(wake[mask],0,1)
                    assert np.isfinite(predicted).all()
                    bands.setdefault(band, {"observed":float(truth.mean())})[name] = {
                        "blue":float(predicted.mean()), "mae":float(abs(predicted-truth).mean())}
                if mark==14 and name==modes[-1][0]:
                    Image.fromarray(frame.astype("uint8")).save(destination / "crossing-14.png")
            widths = measure(pair, views, shifts[mark])
            rows.append(dict(mark=mark, load=load, **bands, **widths))
    comparison = [r for r in rows if r["mark"] in protocol["test_marks"]]
    scores = {}
    for name,_ in modes:
        scores[name] = {key:float(np.mean([r[key][name]["mae"] for r in comparison])) for key in ("near","far")}
        for key in ("entry","crossing"):
            scores[name][key] = float(np.mean([abs(r[key][name]["0.1"]["width"]-r[key]["scan"]["0.1"]["width"]) for r in comparison]))
    receipt=dict(kernel=NATIVE_ID,comparison_marks=protocol["test_marks"],scores=scores,rows=rows)
    if channel_kernel is not None:
        receipt.update(experimental_solver="bench/channel_gap.hpp",minimum_hydraulic_depth=.2)
    save(destination/"scanned-oils.json",receipt)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("archive",type=Path)
    p.add_argument("--pressure",action="store_true")
    p.add_argument("--gap",action="store_true")
    p.add_argument("--sliding",action="store_true")
    p.add_argument("--layered",action="store_true")
    p.add_argument("--pressure-layers",action="store_true")
    p.add_argument("--channels",action="store_true",help="compare the experimental hydraulic bench with uniform conductance")
    args=p.parse_args()
    if args.channels:
        import ctypes
        from channel_flow import test_kernel
        with test_kernel() as lib:
            lib.trial_cutoff.argtypes=[ctypes.c_double]
            lib.trial_cutoff.restype=None
            compare(args.archive,channel_kernel=lib)
    else:
        compare(args.archive,args.pressure,args.gap,args.sliding,args.layered,args.pressure_layers)
