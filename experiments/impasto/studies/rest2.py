from bristle_paint import Impasto
from PIL import Image
import numpy as np
from pathlib import Path
import sys


def card():
    p = Impasto(
        542,
        319,
        pitch_um=35,
        seed=8947,
        palette="revigo",
        thixotropy=0.95,
        recovery_s=1.45,
        brushes={"flat": 116, "steel": (83, "blade"), "touch": (80, "filbert")},
        paper="#4b5349",
    )
    p.stroke(
        (24, 75),
        (153, 85),
        (397, 101),
        (530, 69),
        color=({"zinc": 0.6, "viridian": 1}, {"prussian": 0.5, "lead": 0.07}),
        body=108,
        yield_pa=112,
        pressure=(0.37, 0.84, 0.69, 0.21),
        turn=(14, -12, 29),
    )
    p.dry()
    p.stroke(
        (-10, 194),
        (139, 202),
        (396, 228),
        (595, 162),
        color=({"zinc": 1.5, "chrome": 1}, "vermilion", {"cochineal": 1, "vermilion": 1}),
        body=313,
        yield_pa=1784,
        pressure=(0.47, 0.81, 0.65, 0.26),
        turn=(5, -33, 18),
        lean=(-0.15, 0.38),
        ms=162,
    )
    return p


def plane(p, what):
    return np.array(p.surface(what)).reshape(p.height, p.width)


def picture(p):
    with p.plate() as s:
        w, h, rgb = s.pixels(azimuth=233, elevation=36, gloss=0.66, fill=0.44, radius=18, samples=13, aa=2)
        return np.frombuffer(rgb, np.uint8).reshape(h, w, 3)


imgs = []
with card() as p:
    base = plane(p, "free_surface_um")
    for sec in [0.0, 0.85, 7.0]:
        with p.fork() as q:
            q.settle(sec, 10)
            measure = plane(q, "structure")
            stress = plane(q, "yield_pa")
            a = picture(q)
            mass = q.stats()["picked_up"]
            q.stroke(
                (76, 47),
                (126, 113),
                (228, 179),
                (322, 232),
                (483, 267),
                brush="touch",
                color=("lead", {"cobalt": 1, "lead": 1.6}),
                body=71,
                pressure=(0.24, 0.54, 0.43, 0.08),
                turn=(-7, 24, 53),
                shear=0.54,
                ms=2460,
            )
            delta = q.stats()["picked_up"] - mass
            mass = q.stats()["picked_up"]
            q.stroke(
                (336, 42),
                (364, 159),
                (418, 299),
                brush="steel",
                pressure=(0.15, 0.93, 0.87),
                turn=(11, 44, 34),
                feed=0,
                scoop=0.9,
                shear=0.3,
                ms=1850,
            )
            b = picture(q)
            print(
                "rest",
                sec,
                "strength",
                np.round(np.percentile(stress[measure > 0], [10, 50, 90]), 2),
                "pickup",
                round(delta, 4),
                round(q.stats()["picked_up"] - mass, 4),
                "volume error",
                q.stats()["balance_error"],
                flush=True,
            )
            imgs.append(np.hstack((a, b)))
Path("work/impasto/trial").mkdir(parents=True, exist_ok=True)
Image.fromarray(np.vstack(imgs)).save("work/impasto/trial/" + sys.argv[1] + ".png")
