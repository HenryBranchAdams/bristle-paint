"""The physical palette and drawing coordinates of the Voice sittings."""

from __future__ import annotations

from collections import Counter
import gzip
import json
from pathlib import Path
import resource
import time

from bristle_paint import Impasto

HEADS = dict(h="hog", r="round", f="filbert", k="blade", b="badger", m="mop", s="scumble")
LIGHT = dict(azimuth=230, elevation=55, radius=20, fill=.62, gloss=.28, samples=5)
RAKE = dict(azimuth=203, elevation=10, fill=.5, radius=4, gloss=.54, samples=9)
BACK = dict(RAKE, azimuth=23)


def paint(c):
    if isinstance(c, str):
        colors = ["#" + q.lstrip("#") for q in c.split()]
        return colors[0] if len(colors) == 1 else colors
    return c


def pairs(xy):
    if len(xy) == 1:
        return xy[0]
    if isinstance(xy[0], (tuple, list)):
        return xy
    return list(zip(xy[::2], xy[1::2], strict=True))


def archive(panel, path):
    data = json.dumps(panel.journal(), separators=(",", ":"), allow_nan=False).encode()
    Path(path).write_bytes(gzip.compress(data, compresslevel=7, mtime=0))


def reopen(path, **options):
    return Impasto.replay(json.loads(gzip.decompress(Path(path).read_bytes())), **options)


class Easel:
    def __init__(self, scale=1, w=800, h=1000, paper="251f1d", pitch=80, seed=992611,
                 tooth=.27, steps=4, grind=3, **options):
        self.p = Impasto(w, h, pitch_um=pitch, scale=scale, seed=seed, paper="#" + paper, tooth=tooth,
                         steps=steps, lateral=0, grind_um=grind, brushes={"steel": (21, "blade")}, **options)
        self.t = time.perf_counter()
        self.count = 0

    def tool(self, name):
        if isinstance(name, (float, int)):
            name = f"h{name:g}"
        if name not in self.p.brushes:
            self.p.brush(name, float(name[1:]), HEADS[name[0]])
        return name

    def mark(self, tool, c, *xy, p=(.34, .77, .69, .18), b=85, d=1, y=256, m=0, s=.71,
             t=0, a=None, l=0, f=1, tack=0, folds=None, ms=None, timing=None, clean=False, scoop=0):
        name = self.tool(tool)
        if clean:
            self.p.wipe(name)
        load = dict(color=paint(c), amount=d, body=b, medium=m, yield_pa=y, folds=folds) if c else {}
        self.p.stroke(*pairs(xy), brush=name, pressure=p, turn=t, angle=a, lean=l, shear=s, feed=f,
                      scoop=scoop, tack=tack, timing=timing, ms=ms, **load)
        self.count += 1
        return name

    def group(self, tool, marks, **setup):
        for color, *xy in marks:
            options = setup
            if isinstance(xy[-1], dict):
                options = dict(setup, **xy.pop())
            self.mark(tool, color, *xy, **options)

    def proof(self, path, save=True, lighting=LIGHT, **options):
        dest = Path(path)
        dest.parent.mkdir(parents=True, exist_ok=True)
        if save:
            archive(self.p, str(dest) + ".json.gz")
        print("Painted", dest, round(time.perf_counter()-self.t, 2), "s", self.count, "pulls",
              Counter(a["op"] for a in self.p._actions), flush=True)
        with self.p.plate() as plate:
            plate.render(str(dest) + ".png", **dict(lighting, **options))
        print("Exposed", round(time.perf_counter()-self.t, 2), "s",
              resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024, "MiB", flush=True)
