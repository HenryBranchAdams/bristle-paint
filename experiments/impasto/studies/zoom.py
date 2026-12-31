from bristle_paint import Impasto
from time import perf_counter
from pathlib import Path
from PIL import Image
import numpy as np
import sys

path = Path("work/impasto/trial")
path.mkdir(parents=True, exist_ok=True)
name = sys.argv[1]
ratio = int(sys.argv[2]) if len(sys.argv) > 2 else 4
pilot = int(sys.argv[3]) if len(sys.argv) > 3 else 1
halo = int(sys.argv[4]) if len(sys.argv) > 4 else 1000


def make(mode):
    p = Impasto(
        262,
        154,
        pitch_um=113,
        paper="#b58762",
        brushes={"flat": 21, "fan": (14, "filbert"), "d": (11, "blade")},
        board=(85, 78),
        seed=872,
        scale=pilot,
    )
    if mode == "contained":
        p.stroke((110, 72), (131, 90), (152, 68), color=("#bd5814", "#fef1de"), body=109)
        p.stroke((150, 88), (136, 63), (112, 62), color="#14587d", body=53, brush="fan")
        p.stroke((145, 55), (131, 82), (111, 88), pressure=0.66, feed=0, brush="d")
        return p
    p.stroke((118, 99), (88, 73), (170, 49), color="#22302f", body=52)
    p.dry()
    p.stroke((20, 52), (106, 58), (188, 73), (236, 44), color=("#037065", "#38689e", "#9bdbe0"), body=119)
    p.wipe()
    p.stroke((207, 30), (203, 86), color="#c72f21", body=380)
    p.stroke((58, 20), (69, 62), (74, 85), color="#ecad00", body=230)
    p.stroke((215, 52), (108, 73), (54, 55), (111, 80), (217, 72), pressure=0.78, shear=1.5, brush="fan")
    p.stroke(
        (219, 99),
        (153, 87),
        (66, 111),
        pressure=(0.43, 0.54, 0.73, 0.42),
        color=("#f7e9c5", "#c35c13"),
        body=71,
        brush="d",
    )
    p.select("board")
    p.wipe()
    p.stroke((32, 10), (21, 61), color="#c45221", body=596)
    p.stroke((57, 69), (46, 21), color="#f4e1c4", body=611)
    p.wipe()
    p.stroke((18, 22), (63, 42), (21, 46), pressure=0.8, feed=0, scoop=1)
    p.select("canvas")
    p.stroke((148, 128), (139, 85), (169, 72), (204, 49), pressure=0.44)
    p.settle(0.28, 3)
    return p


def show(label, r):
    f = path / (name + "-" + label + ".png")
    w, h, b = r.pixels(samples=3, elevation=28, fill=0.51, gloss=0.53, azimuth=232)
    Image.frombytes("RGB", (w, h), b).save(f)
    rgb = np.frombuffer(r.pixels(samples=0)[2], np.uint8).reshape(h, w, 3)
    z = np.asarray(r.surface()).reshape(h, w)
    return rgb.astype(float), z


def score(x, y):
    d = np.abs(x - y)
    return tuple(np.round([d.mean(), (d**2).mean() ** 0.5, np.quantile(d, 0.99), np.max(d)], 4).tolist())


box = (80, 27, 108, 97)
for m in ("contained", "exchange"):
    start = perf_counter()
    with make(m) as p:
        print(m, "pilot", round(perf_counter() - start, 3))
        with p.plate(tuple(i * pilot for i in box)) as old:
            c, z0 = show(m + "-coarse", old)
        t = perf_counter()
        with p.detail(box, scale=ratio, halo_um=halo) as q:
            print("detail", round(perf_counter() - t, 3))
            b, z = show(m + "-nest", q)
        t = perf_counter()
        with Impasto.replay(p.journal(), scale=ratio) as a:
            with a.plate(tuple(i * ratio for i in box)) as r:
                print("full", round(perf_counter() - t, 3))
                y, f = show(m + "-full", r)
        print("RGB8", score(b, y), "height", score(z, f), "full max", f.max(), "tile max", z.max())

        def low(g):
            return g.reshape(box[3], ratio, box[2], ratio, *g.shape[2:]).mean(axis=(1, 3))

        print("block", score(low(b), low(y)), score(low(z), low(f)))
        if pilot == 1:
            print("coarse", score(c, low(y)), score(z0, low(f)))
