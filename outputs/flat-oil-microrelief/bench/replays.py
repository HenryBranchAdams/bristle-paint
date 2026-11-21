"""Replay a registered crossing or the A–F suite on the current headless engine."""
import argparse
import json
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
PREVIOUS = ROOT.parent / "flat-oil-footprint"
sys.path.insert(0,str(ROOT/"agent"))
import engine
sys.path.insert(1,str(PREVIOUS/"bench"))
from interchange import GROUND, coupons, prepare, save, settings
from ground_bandwidth import filter_ground
import series

EVIDENCE = ROOT/"evidence"
assert coupons.Engine is engine.Engine and engine.ROOT == ROOT/"agent"


def apply_mode(doc, mode):
    doc["footprint"] = "cell_integral"
    ground = doc["canvas"].get("ground_map")
    if ground is not None:
        ground["contact_sampling"] = mode
    return doc


def crossing(scale, mode, ground):
    out = EVIDENCE/"crossing"
    out.mkdir(parents=True, exist_ok=True)
    coupons.SETTINGS = settings("graph","faces")
    with np.load(GROUND/"evidence/cotton-grounds.npz") as source:
        tile = source["plain_relief_um"]
    if ground != "cotton":
        tile = filter_ground(tile.astype(float),ground)
    doc = apply_mode(prepare(scale,coupons.atlas(tile,3),"cell_integral"),mode)
    history, fields = [], {}
    side = 75*scale
    with engine.Engine(doc) as brush:
        for action in doc["actions"]:
            brush.apply(action)
            if action["op"] != "stroke":
                continue
            history.append(coupons.audit(brush))
            if len(history) >= 2:
                fields[f"hairs_{len(history)}"] = np.asarray(brush.hair_states("flat")).reshape(-1,len(engine.HAIR_FIELDS))
            if len(history) == 4:
                donor = coupons.plane(brush,"tracer")
                fields.update(first=donor[:,side:2*side].astype("<f4"), second=donor[:,2*side:3*side].astype("<f4"))
    stem = out/f"{ground}-{mode}-{scale}x"
    np.savez_compressed(stem.with_suffix(".npz"),**fields)
    save(stem.with_suffix(".json"), dict(kernel=engine.NATIVE_ID,ground=ground,mode=mode,scale=scale,stage_ledgers=history))


def suite(scale, mode, group):
    original = coupons.document
    def document(*args,**kwargs):
        return apply_mode(original(*args,**kwargs),mode)
    coupons.document = document
    try:
        folder = EVIDENCE/"gestures"/mode
        partial = folder/f"landings-{scale}x.partial.json"
        if group == "landings" and partial.is_file():
            result = json.loads(partial.read_text())
            coupons.SETTINGS = settings("graph","faces")
            if (result["kernel"],result["settings"],result["scale"]) != (engine.NATIVE_ID,coupons.SETTINGS,scale):
                raise ValueError("landing checkpoint belongs to a different trial")
            with np.load(GROUND/"evidence/cotton-grounds.npz") as source:
                bed = source["plain_relief_um"]
            for case in ("wet","skim","absent","wipe","set"):
                if case not in result["cases"]:
                    result["cases"][case] = coupons.two_landings(bed,scale,case)
                    save(partial,result)
            save(folder/f"landings-{scale}x.json",result)
            partial.unlink()
        else:
            series.run(folder,group,scale,"graph","faces")
    finally:
        coupons.document = original


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("case",choices=["crossing","pulls","landings","rest","depletion"])
    p.add_argument("scale",type=int,choices=[1,2,4])
    p.add_argument("mode",choices=["cell","source_tip","source_area"])
    p.add_argument("ground",nargs="?",default="cotton",choices=["cotton","smoothed","flat"])
    args = p.parse_args()
    if args.case == "crossing":
        crossing(args.scale,args.mode,args.ground)
    else:
        suite(args.scale,args.mode,args.case)
