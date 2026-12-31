from bristle_paint import Plate, AreaLight
from PIL import Image
from pathlib import Path
from time import perf_counter
import numpy as np
import sys

root = Path("work/impasto/trial")
root.mkdir(parents=True, exist_ok=True)
with Plate.load(root / (sys.argv[1] + ".plate")) as p:
    print(p.width, p.height, p.pitch_um, p.scattering)
    imgs = []
    for n in [0, 1, 3]:
        t = perf_counter()
        w, h, rgb = p.pixels(
            crop=(131, 64, 390, 284),
            size=(738, 540),
            tilt=30,
            bearing=79,
            lights=[AreaLight(182, 13, 790, 82, 54, illuminant=4100)],
            gloss=0.58,
            fill=0.21,
            exposure=-0.36,
            samples=int(sys.argv[3]),
            subsurface=n,
        )
        a = np.frombuffer(rgb, np.uint8).astype(float).reshape(h, w, 3)
        if n == 0:
            base = a
        print(
            n,
            round(perf_counter() - t, 2),
            np.round(a.mean((0, 1)), 2),
            "difference",
            np.round(np.percentile(np.abs(a - base), [10, 50, 90, 99, 100]), 1),
            flush=True,
        )
        img = Image.frombytes("RGB", (w, h), rgb)
        img.save(root / (sys.argv[2] + "-" + str(n) + ".png"))
        imgs.append(a)
    delta = imgs[1] - imgs[0]
    col = np.concatenate([imgs[0], imgs[1], np.clip(128 + 4 * delta, 0, 255)], axis=1)
    Image.fromarray(col.astype(np.uint8)).resize((1296, 316), Image.Resampling.LANCZOS).save(
        root / (sys.argv[2] + "-diff.png")
    )
