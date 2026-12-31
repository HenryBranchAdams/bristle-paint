from time import perf_counter
from pathlib import Path
import numpy as np
import sys
from bristle_paint import Plate, AreaLight as A

base = Path("work/impasto/trial")
base.mkdir(parents=True, exist_ok=True)
cases = {
    "window": dict(
        lights=[A(221, 37, 540, 273, 310, panes=(2, 3), bar_mm=16)], fill=0.24, gloss=0.83, tilt=36, bearing=102
    ),
    "sky": dict(
        lights=[A(275, 46, 345, 518, 614, panes=(2, 3), bar_mm=34)], fill=0.27, gloss=0.89, tilt=41, bearing=77
    ),
    "lens": dict(
        lights=[A(212, 37, 460, 305, 275, illuminant=4300, panes=(2, 3), bar_mm=34)],
        fill=0.29,
        gloss=0.88,
        tilt=52,
        bearing=73,
        camera_mm=52,
        aperture_mm=3.6,
    ),
}


def measure(f, tag, spp):
    with Plate.load(base / "gg45-6.plate") as s:
        record = {}
        for k, kw in cases.items():
            for n in spp:
                t = perf_counter()
                w, h, rgb = s.pixels(crop=(98, 65, 490, 284), size=(167, 97), samples=n, bounces=1, seed=tag, **kw)
                sec = perf_counter() - t
                a = np.frombuffer(rgb, np.uint8).reshape(h, w, 3)
                print(f, k, n, tag, "time", round(sec, 4), "mean", round(a.mean(), 3), flush=True)
                record[k + str(n)] = a
        np.savez(base / (f + "-" + str(tag) + ".npz"), **record)


def rms(x):
    return np.mean(x * x) ** 0.5


def compare(models, truth):
    a0 = np.load(base / (truth + "-123.npz"))
    a1 = np.load(base / (truth + "-405.npz"))
    for k in cases:
        x = a0[k + "512"].astype(float)
        y = a1[k + "512"].astype(float)
        ref = (x + y) / 2
        noise = rms(x - y) / 2
        print(k, "ref", round(noise, 2))
        for model in models:
            a = np.load(base / (model + "-12.npz"))
            b = np.load(base / (model + "-44.npz"))
            for n in [16, 64, 256]:
                name = k + str(n)
                if name not in a:
                    continue
                e = a[name].astype(float) - ref
                f = b[name].astype(float) - ref
                print(
                    model,
                    n,
                    "rms",
                    round(np.sqrt(max(0, rms(e) ** 2 - noise**2)), 2),
                    "std",
                    round(rms(e - f) / np.sqrt(2), 2),
                    "p99",
                    round(np.percentile(np.abs(e), 99), 2),
                )


if __name__ == "__main__":
    for arg in sys.argv[2:]:
        if arg == "fast":
            for seed in [12, 44]:
                measure(sys.argv[1], seed, [16, 64, 256])
        elif arg == "ref":
            for seed in [123, 405]:
                measure(sys.argv[1], seed, [512])
        else:
            compare(arg.split(","), sys.argv[1])
