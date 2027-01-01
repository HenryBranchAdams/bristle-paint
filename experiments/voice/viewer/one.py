"""A catchlight from one charged hair. Compete direct and split pulls."""

from __future__ import annotations

import argparse
import csv
from dataclasses import dataclass
import json
from pathlib import Path

import numpy as np
from bristle_paint.engine import png

from ..easel import archive
from . import HERE, load
from .order import inventory


@dataclass(frozen=True)
class Pull:
    name: str
    tine: int
    x: float
    body: int
    strength: int
    pressure: tuple
    turn: float
    lean: float
    shear: float
    tack: float
    ms: int
    reach: float = 1


# The occupied hair is on a different sheet in each of the last two.
# The long pull asks the toe to carry oil past a strong change of pressure.
PULLS = [
    Pull("hand", 7, 365, 329, 580, (.21,.41,.17), 11, .31, .22, .37, 93),
    Pull("stop", 7, 365, 438, 735, (.24,.72,.11), -3, .15, .17, .72, 105),
    Pull("press", 7, 365.5, 544, 610, (.44,.82,.34), 5, .4, .37, .33, 130),
    Pull("wire", 7, 365, 510, 980, (.54,.39,.18), 14, .64, .09, .83, 72),
    Pull("long", 7, 365, 395, 570, (.51,.62,.14), 13, .49, .13, .67, 161, 1.28),
    Pull("middle", 15, 364, 479, 770, (.27,.57,.15), 17, .18, .29, .55, 108),
    Pull("heel", 24, 364.5, 385, 880, (.51,.43,.11), 9, .2, .19, .64, 135),
]


def single(q, pull):
    """White enters one tine, once. The neighbours start empty."""
    tool = "north-light"
    q.wipe(tool)
    q.comb(tool)
    u = np.array([.5*(1+t.across) for t in q.filaments(tool)])
    x = u[pull.tine]
    d = .35*min(x, 1-x, np.abs(x-np.delete(u, pull.tine)).min())
    q.dip({"white": 1}, brush=tool, span=(float(x-d), float(x+d)),
          body=pull.body, yield_pa=pull.strength)
    dose = inventory(q, tool)
    if list(np.flatnonzero(dose > 1e-9)) != [pull.tine]:
        raise AssertionError("Charge escaped its intended filament")
    x, r = pull.x, pull.reach
    q.stroke((x+1, 352-5*r), (x, 350), (x-2, 352+5*r), brush=tool,
             pressure=pull.pressure, turn=pull.turn, lean=pull.lean,
             shear=pull.shear, tack=pull.tack, ms=pull.ms)
    return float(dose.sum())


def part(q, tool, centre):
    """A second tool may part the passage but contributes no new paint."""
    if tool == "alone":
        return
    x, y = centre
    if tool == "steel":
        q.skim((x+1,y-4), (x-1,y+4), brush="nick", clearance_um=57)
        return
    brush, pressure, shear, scoop = {
        "part": ("r1.5", .18, .14, .33),
        "return": ("r2", .34, .3, .71),
        "comb": ("h5", .25, .24, .42),
        "splay": ("s8", .33, .42, .54),
    }[tool]
    q.wipe(brush)
    q.comb(brush)
    points = [(x+1.5,y-5), (x,y), (x-1.1,y+4)]
    if tool == "return":
        points.reverse()
    q.stroke(*points, brush=brush, pressure=(.04,pressure,.05),
             shear=shear, scoop=scoop, feed=0, tack=.26, ms=93)


def profile(q, box):
    """Trace a wet trough with shoulders 52–182 µm apart on the 13 µm grid."""
    z = np.asarray(q.surface("white", crop=box)).reshape(box[3],box[2])
    y, x = np.mgrid[:box[3],:box[2]]
    volume = z.sum(dtype=float)
    if volume == 0:
        return 0., 0., 0., 0., 0., 0.
    cx, cy = [float(((u+i+.5)*z).sum()/volume/q.scale) for u,i in ((x,box[0]),(y,box[1]))]
    trough = np.zeros_like(z)
    for gap in range(2,8):
        depth = np.minimum(z[:, :-2*gap],z[:, 2*gap:])-z[:, gap:-gap]
        np.maximum(trough[:,gap:-gap], depth, out=trough[:,gap:-gap])
    # Follow the trough up to one lateral cell per successive row.
    last = np.zeros(box[2])
    run = 0.
    for row in trough:
        last = (row>10)*(1+np.maximum.reduce([last,np.r_[0,last[:-1]],np.r_[last[1:],0]]))
        run = max(run, float(last.max()))
    return cx, cy, volume*q.pitch_um**2*1e-6, float(z.max()), run*q.pitch_um, float(trough.max())


def audit(q, box, row, dest):
    """Check a real depression in the outer surface as well as white thickness.

    Both shoulders must have more than 10 µm excess in *both* measures.
    Follow one continuous path, allowing one cell of drift per scanline.
    Keep the actual elevations so a bright stripe or a buried colour
    boundary cannot pass for a groove.
    """
    def plane(key):
        return np.asarray(q.surface(key, crop=box)).reshape(box[3], box[2])

    z, white = plane("free_surface_um"), plane("white")
    last = {}
    best = []
    for j in range(len(z)):
        paths = {}
        for d in range(2, 8):
            depth = np.minimum.reduce([
                np.minimum(v[j, :-2*d], v[j, 2*d:]) - v[j, d:-d]
                for v in (z, white)])
            for i in np.flatnonzero(depth > 10) + d:
                if i in paths and paths[i][-1]["depth_um"] >= depth[i-d]:
                    continue
                previous = max((last.get(k, []) for k in (i-1, i, i+1)), key=len)
                profile = dict(x_um=(box[0]+i+.5)*q.pitch_um,
                               y_um=(box[1]+j+.5)*q.pitch_um,
                               half_span_um=d*q.pitch_um, depth_um=depth[i-d])
                for key, plane_um in (("z", z), ("white", white)):
                    for label, index in (("left", i-d), ("floor", i), ("right", i+d)):
                        profile[key+"_"+label+"_um"] = plane_um[j, index]
                paths[i] = previous+[profile]
                if len(paths[i]) > len(best) or (len(paths[i]) == len(best)
                                                 and best[-1]["depth_um"] < depth[i-d]):
                    best = paths[i]
        last = paths
    if not best:
        raise AssertionError("Only a change of white thickness, no depression")
    with (dest/"section.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=best[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(best)
    tag = inventory(q, "north-light", "white")
    nick = inventory(q, "nick", "white").sum()
    deposited = white.sum(dtype=float)*q.pitch_um**2*1e-6
    if abs(tag.sum()+nick+deposited-row["loaded_nL"]) > 1e-4:
        raise AssertionError("White charge did not balance")
    with (dest/"hairs.csv").open("w", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["tine", "row", "across", "before_nL", "after_nL"])
        for i, t in enumerate(q.filaments("north-light")):
            writer.writerow([i, t.row, t.across, row["loaded_nL"] if i == row["tine"] else 0, tag[i]])
    print(row["name"], row["tool"], len(best)*q.pitch_um, "µm contiguous trough in white AND relief",
          np.delete(tag, row["tine"]).sum(), "nL on other hairs", nick, "nL on steel", flush=True)


def compare(panel, scene, out, checkpoint=False):
    with panel.fork() as p:
        _compete(p, scene, out, checkpoint)


def _compete(p, scene, out, checkpoint):
    out.mkdir(parents=True)
    eye = tuple(t*p.scale for t in (346,336,32,32))
    cuff = tuple(t*p.scale for t in (499,825,32,32))

    def signal(q):
        return np.asarray(q.field(eye, lateral=0)).reshape(-1,5)[:,:3]@[.2126,.7152,.0722]

    source = signal(p)
    p.skim(*scene["skim"], brush="steel")
    p.wipe("steel")
    p.brush("nick", .91, "blade")
    bare = signal(p)
    target = float(np.maximum(0,source-bare).sum())
    trials = []

    def try_pull(pull, tool="alone", centre=None):
        with p.fork() as q:
            loaded = single(q, pull)
            part(q, tool, centre)
            x,y,white,peak,run,depth = profile(q, eye)
            shine = float(np.maximum(0,signal(q)-bare).sum())/target
            q.skim(*scene["skim"], brush="steel")
            lifted = float(inventory(q, "steel", "white").sum())
            q.lay(*scene["lay"], brush="steel")
            landed = profile(q, cuff)[2]
            score = (run/25 + min(depth,90)/7 - 23*abs(shine-.9)
                     - 1.4*float(np.hypot(x-361.3, y-351.5)) - .065*abs(peak-144)
                     - 8*(white-lifted) - abs(landed-4.5))
            row = dict(name=pull.name, tool=tool, tine=pull.tine, loaded_nL=loaded,
                       cx=x, cy=y, eye_nL=white, harvested_nL=lifted, cuff_nL=landed,
                       signal=shine, peak_um=peak, trough_um=depth, continuous_um=run,
                       score=score)
            values = (x, y, white, lifted, landed, shine, peak, depth, run, score)
            print(pull.name, tool, *[round(v, 2) for v in values], flush=True)
            trials.append((row, pull, centre))

    for pull in PULLS:
        try_pull(pull)
    direct = max(trials,key=lambda t:t[0]["score"])
    broad = max(trials,key=lambda t:t[0]["signal"])
    for row,pull,_ in (direct,broad) if direct!=broad else (direct,):
        for tool in ("part","return","comb","splay","steel"):
            try_pull(pull,tool,(row["cx"],row["cy"]))
    split = max((t for t in trials if t[0]["tool"]!="alone"),key=lambda t:t[0]["score"])
    with (out/"trials.csv").open("w",newline="") as log:
        writer = csv.DictWriter(log,fieldnames=trials[0][0],lineterminator="\n")
        writer.writeheader()
        writer.writerows(t[0] for t in trials)
    for mode,(row,pull,centre) in (("direct",direct),("split",split)):
        dest = out/mode
        dest.mkdir()
        with p.fork() as q:
            single(q, pull)
            part(q, row["tool"], centre)
            audit(q, eye, row, dest)
            archive(q, dest/"one.json.gz")
            lamp = dict(scene["rake"],elevation=7,radius=2,fill=.43,gloss=.37,exposure=-.16)
            view: dict = dict(scene, title="One hair", journal="one.json.gz", rake=lamp)
            (dest/"scene.json").write_text(json.dumps(view,indent=2)+"\n")
            for name,light in (("left",lamp),("right",dict(lamp,azimuth=23)),("day",view["lamp"])):
                shot = q.pixels(crop=eye,size=(640,640),lateral=0,samples=7,**light)
                (dest/(name+".png")).write_bytes(png(shot))
            frame = q.pixels(size=(768,960),lateral=0,samples=5,aa=2,**view["lamp"])
            (dest/"room.png").write_bytes(png(frame))
            if checkpoint:
                q.checkpoint(dest/"one.wet",compress=False)
            print(mode, row, flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--journal", type=Path)
    cli.add_argument("--out", type=Path, default=Path("work/voice/one"))
    cli.add_argument("--checkpoint", action="store_true")
    args = cli.parse_args()
    scene = json.loads((HERE/"scene.json").read_text())
    if args.out.exists():
        cli.error("Choose a new output directory")
    with load(args.journal or HERE/scene["journal"]) as p:
        compare(p,scene,args.out,args.checkpoint)
