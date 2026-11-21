"""Compare internal brush equilibration through repeated pulls and a wet crossing."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from flick_loading import stocks
from lift_gesture_replay import receiver_actions
from second_pull import image_at, metrics, study
from support_handoff import check_ledger
from wet_tile import Engine, NATIVE_ID, ROOT, save

OUT = ROOT / "outputs/paint-physics/evidence/feed-retention"
STOCK = .16
SLOW = .64


def rate(brush, seconds, name="flat"):
    brush.lib.bp_set_brush_feed(brush.handle, brush.brushes[name], 1., seconds)


def prefix(brush):
    digest = hashlib.sha256(brush.hair_states("flat"))
    for plane in ("amount", "tracer", "mobile"):
        digest.update(brush.surface(plane))
    return digest.hexdigest()


def pull_series(doc, paint, first, later, rest, loads=None):
    state = []
    images = []
    unit_um = doc["canvas"]["ground_map"]["paint_unit_um"]
    with Engine(doc) as brush:
        for load in loads or doc["actions"][:1]:
            brush.apply(load)
        start = prefix(brush)
        for i, stroke in enumerate(doc["actions"][1:]):
            rate(brush, first if i == 0 else later)
            if i == 1 and rest:
                brush.apply({"op": "wait", "seconds": rest})
            area = (0, 100*i, 300, 100)
            blank = image_at(brush, area)
            entry = stocks(brush).sum(axis=0)
            brush.apply(stroke)
            rgb = image_at(brush, area)
            depth = np.asarray(brush.surface("amount", area)).reshape(100, 300)*unit_um
            roi = depth[40:61, 76:208]
            stats = brush.stats()
            held, error = check_ledger(brush)
            assert abs(held-stats["brushes"]["flat"]["load"]) < .003
            state.append(dict(pull=i+1, entry_stores=entry.tolist(), exit_stores=stocks(brush).sum(axis=0).tolist(),
                deposit=stats["last_stroke"]["deposited"], balance=error,
                lateral_rms_um=float(np.std(roi,axis=0).mean()),
                depth_p10_p50_p90_um=np.percentile(roi,[10,50,90]).tolist(),
                **metrics(rgb, blank, paint, depth)))
            images.append(Image.fromarray(rgb))
            if i == 0:
                after_first = prefix(brush)
    return dict(first_seconds=first,later_seconds=later,rest_seconds=rest,start=start,
                first_lift=after_first,states=state), images


def lanes():
    rows = []
    controls = json.loads((OUT.parent/"first-wetting/blue-lanes.json").read_text())["rows"]
    plate = Image.new("RGB", (900, 4*120), "#faf8f4")
    draw = ImageDraw.Draw(plate)
    for charge in (.2, .86):
        doc, paint = study(charge)
        for first, later, rest in [(STOCK,STOCK,0),(SLOW,SLOW,0),(2.56,2.56,0),
                                   (SLOW,STOCK,0),(STOCK,SLOW,0),
                                   (STOCK,STOCK,.64),(SLOW,SLOW,.64)]:
            result, images = pull_series(doc, paint, first, later, rest)
            result["charge"] = charge
            matches = [r for r in rows if r["charge"] == charge]
            if matches:
                assert result["start"] == matches[0]["start"]
            for r in matches:
                if first == r["first_seconds"]:
                    assert result["first_lift"] == r["first_lift"]
            if first == later == STOCK and rest == 0:
                for state in result["states"]:
                    old = next(r for r in controls if r["support"]=="prepared" and r["charge"]==charge
                               and r["model"]=="recommended" and r["pull"]==state["pull"])
                    assert all(old[k]==state[k] for k in ("blue_rich","ground_like"))
            if first == later and first in (STOCK,SLOW) and rest == 0:
                line = int(charge == .86)*2 + int(first == SLOW)
                for col, index in enumerate((0,1,3)):
                    pos = (300*col,120*line)
                    draw.text(pos, f"{charge:.0%} charge, {first:.2f} s, pull {index+1}",fill="black")
                    plate.paste(images[index],(pos[0],pos[1]+16))
            rows.append(result)
    save(OUT/"pulls.json",dict(kernel=NATIVE_ID,rows=rows,store_order=["tip","belly","exterior","between hairs"]))
    plate.save(OUT/"Successive-pulls.png")


def wet():
    doc = json.loads((ROOT/"studies/artist-flat.json").read_text())
    load, vertical, wipe, red, cross = doc["actions"][:5]
    rows = []
    for donor_seconds, receiver_seconds in ((STOCK,STOCK),(STOCK,SLOW),(SLOW,STOCK),(SLOW,SLOW)):
        with Engine(doc) as brush:
            rate(brush,donor_seconds)
            for action in (load,vertical,wipe,red):
                brush.apply(action)
            before = prefix(brush)
            rate(brush,receiver_seconds)
            steps = []
            for i, action in enumerate((cross,*receiver_actions(doc))):
                brush.apply(action)
                state = brush.stats()
                held, error = check_ledger(brush)
                tag = state["tracer"]
                if i:
                    assert tag["last_picked_up"] == 0
                steps.append(dict(deposit=state["last_stroke"]["deposited"],picked=tag["last_picked_up"],
                                  tagged_deposit=tag["last_deposited"],tagged_on_brush=held,error=error,
                                  displaced=state["last_stroke"]["displaced_volume"]))
            rows.append(dict(donor_seconds=donor_seconds,receiver_seconds=receiver_seconds,
                             before=before,steps=steps))
    assert rows[0]["before"] == rows[1]["before"] and rows[2]["before"] == rows[3]["before"]
    save(OUT/"crossing-and-prints.json",dict(kernel=NATIVE_ID,rows=rows))


def scans(archive):
    from flick_section_crossings import main
    def configure(brush,name):
        rate(brush,float(name),"receiver")
    main(archive,arms=[(str(t),4,0.) for t in (STOCK,SLOW,2.56)],
         configure_receiver=configure,destination=OUT)
    rows = json.loads((OUT/"loaded-crossings.json").read_text())["rows"]
    previous = json.loads((OUT.parent/"first-wetting/loaded-crossings.json").read_text())["rows"]
    for r in rows:
        if r["law"] == str(STOCK):
            assert dict(r,law="endpoint") == next(p for p in previous if p["law"]=="endpoint" and p["mark"]==r["mark"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scans",type=Path)
    args = parser.parse_args()
    OUT.mkdir(parents=True,exist_ok=True)
    if args.scans:
        scans(args.scans)
    else:
        lanes()
        wet()
