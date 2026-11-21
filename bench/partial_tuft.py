"""Move part of one charge across a flat, then follow it through four clean pulls."""
import argparse
import base64
import copy
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile

import numpy as np
from PIL import Image, ImageDraw

from contact_sampling import BASE, OUT, regions, signature, transect_grid
from depletion_tracks import document, optical_tracks
from ground_coupon import GROUND, on_ground
from lift_inputs import rgb_samples
from matched_receiver import Pair, experiment, smudges
from oil_setup import run as artist_sequence
from prepared_ground import prepare
from rework_trials import Engine, ROOT, save


def charges(doc, load, band):
    if band == "uniform":
        return [load]
    if band == "half":
        return [dict(load, amount=load["amount"]*.5)]
    lo, hi = band
    spans = ((0,lo), (lo,hi), (hi,1))
    # Measure the capacity of each part of the very same seeded, empty tuft.
    caps = []
    with Engine(doc) as brush:
        for span in spans:
            brush.apply(dict(load, range=span, amount=1.))
            caps.append(brush.stats()["brushes"][load["brush"]]["load"])
            brush.apply(dict(op="wipe", brush=load["brush"]))
        brush.apply(load)
        target = brush.stats()["brushes"][load["brush"]]["load"]
    reduced = load["amount"] / 2
    shoulder = (target-caps[1]*reduced)/(caps[0]+caps[2])
    if not 0 <= shoulder <= 1:
        raise ValueError("the two shoulders cannot hold this dose")
    actions = [dict(load, range=list(span), amount=amount, mode="topup")
               for span, amount in zip(spans, (shoulder, reduced, shoulder))]
    with Engine(doc) as brush:
        for action in actions:
            brush.apply(action)
        np.testing.assert_allclose(brush.stats()["brushes"][load["brush"]]["load"], target, rtol=1e-6)
    return actions


def fork(base, load_index, band):
    doc = copy.deepcopy(base)
    load = doc["actions"][load_index]
    doc["actions"][load_index:load_index+1] = charges(doc, load, band)
    return doc


def clean_pulls(doc):
    images, ledger = [], []
    with Engine(doc) as brush:
        for action in doc["actions"]:
            brush.apply(action)
            if action["op"] == "stroke":
                width, height, raw = brush.pixels([0, len(images)*100, 600, 100])
                images.append(np.frombuffer(raw, np.uint8).reshape(height,width,3))
                # At 90 degrees the positive ferrule axis points toward higher canvas y.
                lane_y = (len(images)-1)*100
                plane = np.array(brush.surface("amount", [180,lane_y+33,200,34])).reshape(34,200)
                strips = [float(plane[:14].mean()*40), float(plane[-14:].mean()*40)]
                s = brush.stats()
                ledger.append(dict(across_depth_um=strips, deposit=s["last_stroke"]["deposited"], retained=s["brushes"]["flat"]["load"],
                                   balance=s["balance_error"]))
                assert abs(s["balance_error"]) < 4e-6*s["supplied"]
    return images, ledger


def main(archive, photo):
    assert hashlib.sha256(photo.read_bytes()).hexdigest() == "1efd4e277b5f4ae407510dcdbcb9f78fb3f9ef9cfe5245752c5f54b8d46a4a4c"
    OUT.mkdir(parents=True, exist_ok=True)
    starter = json.loads((ROOT/"studies/artist-oil.json").read_text())
    clean = document("stock")
    ground = starter["canvas"]["ground_map"]
    bed = np.frombuffer(base64.b64decode(ground["height_um_f32le"]), "<f4").reshape(300,600)
    clean["canvas"]["ground_map"] = dict(ground, height=400, height_um_f32le=base64.b64encode(np.tile(bed[100:200],(4,1)).tobytes()).decode())
    clean["optical_depth_scale"] = starter["optical_depth_scale"]
    with np.load(GROUND) as source:
        crossing = on_ground(json.loads(BASE.read_text()), prepare(source["plain_relief_um"]), "cotton")
    crossing.update(format="bristle-paint/2", optical_depth_scale=2.)
    with ZipFile(archive) as z:
        pair = Pair(z,14,experiment.fitted()["source_widths"])
        scan = smudges.read_image(z,pair.name+".png","RGB")
        masks = [np.asarray(smudges.read_image(z,pair.name+s,"L")) < 128 for s in ("_frontmask.png","_backmask.png")]
    crop, masks = regions(crossing, scan, *masks)
    path = np.array(crossing["actions"][-1]["points"])
    xy, valid = transect_grid(masks["entry"], (path[-1,1:3]-path[0,1:3])*np.array(scan.size)/crop[2:])
    ref = rgb_samples(np.asarray(scan,dtype=float), xy)
    actions, rows, all_lanes = {}, {}, {}
    frames = [("Physical oil", scan)]
    for label, band in (("uniform","uniform"),("half","half"),("left band",(.25,.45)),("right band",(.55,.75))):
        study = fork(crossing,2,band)
        with Engine(study) as brush:
            for action in study["actions"]:
                brush.apply(action)
                if action["op"] == "load":
                    charge = brush.stats()["brushes"]["receiver"]["load"]
            w,h,raw = brush.pixels(crop)
            frame = Image.frombytes("RGB",(w,h),raw).resize(scan.size,Image.Resampling.BOX)
            pred = rgb_samples(np.array(frame,dtype=float),xy)
            stats = brush.stats()
            assert abs(stats["balance_error"]) < 4e-6*stats["supplied"]
        frames.append((label,frame))
        all_lanes[label], ledger = clean_pulls(fork(clean,0,band))
        rows[label] = dict(charge=charge, red_entry=signature(pred,valid), rgb_mae=float(abs(pred-ref)[valid].mean()),
                           crossing=stats, clean_pulls=ledger, artist=artist_sequence(label,fork(starter,3,band)))
        actions[label] = study["actions"][2:-1]
    paper = Image.open(photo).convert("RGB")
    proof = Image.new("RGB", (650, 175+110*4), "white")
    pen = ImageDraw.Draw(proof)
    pen.text((6,5), "Physical oil / natural bristle on linen / Werner et al. Fig. 12a", fill="black")
    paper.thumbnail((605,140))
    proof.paste(paper, (6,23))
    for i,(label,lanes) in enumerate(all_lanes.items()):
        y = 175+i*110
        pen.text((6,y), f"Second pull from one charge / {label}", fill="black")
        proof.paste(Image.fromarray(lanes[1][13:88]),(6,y+16))
    proof.save(OUT/"Second-pull.png")
    save(OUT/"band-loads.json",dict(crossing_loads=actions,rows=rows,reference=signature(ref,valid),
                                   four_pull_tracks=optical_tracks(all_lanes,photo)))
    plate = Image.new("RGB", (len(frames)*192,405), "white")
    draw = ImageDraw.Draw(plate)
    for i,(label,frame) in enumerate(frames):
        x = i*192+4
        draw.text((x,5), label, fill="black")
        thumb = frame.copy()
        thumb.thumbnail((185,230))
        plate.paste(thumb,(x,23))
        plate.paste(frame.crop((441,177,625,313)),(x,262))
    plate.save(OUT/"Load-distribution.png")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="command", required=True)
    compare = commands.add_parser("compare", help="compare the red oil crossing and natural-bristle linen scans")
    compare.add_argument("archive", type=Path)
    compare.add_argument("werner_fig12a", type=Path)
    write = commands.add_parser("artist", help="export a replayable study from the artist starter")
    write.add_argument("output", type=Path)
    write.add_argument("--band", choices=("left", "right"), default="left")
    args = cli.parse_args()
    if args.command == "artist":
        starter = json.loads((ROOT/"studies/artist-oil.json").read_text())
        band = (.25, .45) if args.band == "left" else (.55, .75)
        save(args.output, fork(starter, 3, band))
    else:
        main(args.archive, args.werner_fig12a)
