from bristle_paint.impasto import Impasto
from pathlib import Path
from random import Random
from time import perf_counter
import sys, os
from PIL import Image
from math import *


def pts(p):
    if isinstance(p, str):
        p = [float(i) for i in p.replace(",", " ").split()]
    return list(zip(*[iter(p)] * 2))


class Easel:
    def __init__(self, w, h, *, paper, pitch=215, tooth=0.80, seed=89451):
        self.w = w
        self.h = h
        self.scale = int(sys.argv[2]) if len(sys.argv) > 2 else 1
        self.out = Path("work/impasto/trial") / sys.argv[1]
        self.out.parent.mkdir(parents=True, exist_ok=True)
        self.t = perf_counter()
        self.p = Impasto(
            w,
            h,
            grind_um=float(os.getenv("GRIND", "6")),
            lateral=float(os.getenv("LAT", ".32")),
            palette=os.getenv("PALETTE", "studio"),
            paper="#" + paper,
            board=(338, 181),
            brushes={"hog": 39},
            pitch_um=pitch,
            tooth=tooth,
            scale=self.scale,
            steps=int(os.getenv("FLOW", "4")),
            seed=seed,
        )
        self.R = Random(1220)
        self.strokes = 0
        self.loads = 0
        self.name = None

    def mark(
        self, size, c, *v, P=None, t=0, l=0, b=None, d=None, m=0, shear=1, feed=1, y=230, angle=None, clean=None
    ):
        head = "h"
        if isinstance(size, str):
            head = size[0]
            width = float(size[1:])
        else:
            width = size
        name = head + str(width)
        if name not in self.p.brushes:
            self.p.brush(
                name,
                width,
                {"h": "hog", "f": "filbert", "r": "round", "k": "blade", "m": "mop", "s": "scumble"}[head],
            )
        if isinstance(c, str):
            if c.startswith("!"):
                c = c[1:]
                clean = 1
            c = tuple("#" + k for k in c.split()) if c else None
        if c:
            self.loads += 1
        if clean:
            self.p.wipe(name, clean)
        pairs = pts(v if len(v) > 1 else v[0])
        if P is None:
            P = (0.41, 0.76, 0.68, 0.27)
        kw = dict(brush=name, pressure=P, turn=t, lean=l, shear=shear, feed=feed, angle=angle)
        if c:
            kw.update(color=c, amount=d if d is not None else 0.88, body=b if b else 96, medium=m, yield_pa=y)
        self.p.stroke(*pairs, **kw)
        self.strokes += 1
        self.name = name

    def batch(self, size, group, **kw):
        for row in group:
            c, *a = row
            options = kw.copy()
            if isinstance(a[-1], dict):
                options.update(a.pop())
            self.mark(size, c, *a, **options)

    def dry(self):
        self.p.dry()

    def show(self, label, crop=None, **options):
        path = str(self.out) + "-" + label + ".png"
        print(label, self.strokes, self.loads, round(perf_counter() - self.t, 2), flush=True)
        if "proof" in sys.argv and label != "proof":
            return
        params = dict(azimuth=235, elevation=55, gloss=0.32, fill=0.58, radius=21, samples=7)
        params.update(options)
        if crop:
            params["crop"] = tuple(x * self.scale for x in crop)
        if label == "proof":
            self.p.save(str(self.out) + "-journal.json")
        with self.p.plate() as plate:
            w, h, rgb = plate.pixels(**params)
            image = Image.frombytes("RGB", (w, h), rgb)
            image.save(path, compress_level=2)
            if self.scale > 1 and not crop:
                image.resize((self.w, self.h), Image.Resampling.LANCZOS).save(
                    str(self.out) + "-" + label + "s.png"
                )
        if label in sys.argv and label != "proof":
            raise SystemExit
