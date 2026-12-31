"""Gesture notation for Half a Name and The Other Earring. Lengths use the panel pitch."""
from __future__ import annotations

import gzip
from math import dist
from pathlib import Path
from random import Random
import resource
import time

from bristle_paint import Impasto
from PIL import Image

OUT = Path('work/voice/rival')
HEAD = dict(h='hog', f='filbert', b='badger', s='scumble', k='blade', r='round', m='mop')
STROKE = (.29, .79, .63, .16)
PULL = (.62, .78, .77, .52)
CUT = (.13, .62, .72, .75)
FLICK = (.71, .69, .38, .04)
LIFT = (.36, .68, .26, .03)
TOUCH = (.48, .78, .60)
DAY = dict(azimuth=306, elevation=51, radius=18, fill=.62, gloss=.23, samples=5)
RAKE = dict(azimuth=219, elevation=12, radius=6, fill=.46, gloss=.42, samples=7)
REVERSE = dict(RAKE, azimuth=39)


def paint(o):
    if o is None or isinstance(o, dict):
        return o
    colors = ['#' + part.lstrip('#') for part in o.split()]
    return colors if len(colors) > 1 else colors[0]


def pairs(path):
    if isinstance(path, str):
        path = tuple(map(float, path.replace(',', ' ').split()))
    if isinstance(path[0], (tuple, list)):
        return path
    return list(zip(*[iter(path)] * 2, strict=True))


class Hand:
    w, h = 720, 900

    def __init__(self, *, scale=1, pitch=62.5, tooth=.46, steps=3, seed=4579, chroma='9f9e8b',
                 grind=3.6, engine=3):
        OUT.mkdir(parents=True, exist_ok=True)
        self.seed = seed
        self.r = Random(seed)
        self.p = Impasto(self.w, self.h, pitch_um=pitch, scale=scale, paper='#'+chroma,
                         brushes={'h28':28}, steps=steps, lateral=0, tooth=tooth,
                         grind_um=grind, seed=seed, _format=f'bristle-impasto-v{engine}')
        self.start = time.perf_counter()
        self.count = 0
        self.scale = scale

    def __enter__(self):
        return self

    def __exit__(self,*args):
        self.p.close()

    def progress(self, name=None):
        print(name or '  ',self.count, 'strokes,', round(time.perf_counter()-self.start,2),
              's', resource.getrusage(resource.RUSAGE_SELF).ru_maxrss//1024,'MiB', flush=True)

    def tool(self, size):
        if isinstance(size, (int, float)):
            size='h'+str(size)
        if size not in self.p.brushes:
            self.p.brush(size, float(size[1:]), HEAD[size[0]])
        return size

    def mark(self, brush, color, xy, *, p=STROKE, d=105, a=.94, f=1, s=.58, t=0, l=0,
             y=252, m=0, tack=0, ms=None, folds=None, angle=None, clean=True):
        name = self.tool(brush)
        path = pairs(xy)
        if color and clean:
            self.p.wipe(name)
        if ms is None:
            ms = 28+sum(dist(x,z) for x,z in zip(path, path[1:]))*.91
        args = dict(pressure=p, feed=f, shear=s, turn=t, lean=l, tack=tack, ms=ms, angle=angle)
        if color:
            args.update(color=paint(color), body=d, amount=a, yield_pa=y, medium=m, folds=folds)
        self.p.stroke(*path, brush=name, **args)
        self.count += 1

    def batch(self, marks, **base):
        for brush, color, xy, *extra in marks:
            params = dict(base)
            if extra:
                params.update(extra[0])
            self.mark(brush,color,xy,**params)

    def exhibit(self, name, *, save=False, box=None, size=None, lamp=None, hires=False):
        if save:
            self.p.save(OUT/(name+'.json'))
        if box is not None:
            box = tuple(int(v*self.scale) for v in box)
        with self.p.plate(box, lateral=.19 if hires else 0) as plate:
            w,h,data=plate.pixels(size=size, **(lamp or DAY))
            Image.frombytes('RGB',(w,h),data).save(OUT/(name+'.png'),compress_level=2)
        self.progress(name)

    def archive(self, dest):
        data = self.p.journal()
        import json
        dest.write_bytes(gzip.compress(json.dumps(data,separators=(',',':'),allow_nan=False).encode(),mtime=0))
