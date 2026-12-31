from pathlib import Path
from bristle_paint import Impasto
from PIL import Image
import numpy as np
from time import perf_counter
import sys, os
from scipy.ndimage import gaussian_filter, map_coordinates

d = Path("work/impasto/trial")
d.mkdir(parents=True, exist_ok=True)
tag = sys.argv[1]
start = perf_counter()


def run(a, head="hog", n=4, count=8, slip=1.0, sweep=0.0, skew=0.0, lock=False, scale=1, seed=83917):
    L = 426
    B = 96
    W = L + 154
    H = round(B * 2 + L * abs(np.sin(np.deg2rad(a))))
    out = []
    metrics = []
    with Impasto(
        W, H, pitch_um=120, scale=scale, steps=n, grind_um=0, tooth=0, seed=seed, brushes={"hog": (B, head)}
    ) as p:
        for i in range(count):
            c = np.cos(np.deg2rad(a))
            s = np.sin(np.deg2rad(a))
            u = np.array([c, s])
            v = np.array([-s, c])
            b = a + (i % 3 - 1) * skew
            q = np.array([np.cos(np.deg2rad(b)), np.sin(np.deg2rad(b))])
            mid = np.array([W / 2, H / 2]) + sweep * v * (i % 2)
            p.stroke(
                tuple((mid - q * L * 0.5).tolist()),
                tuple((mid + q * L * 0.5).tolist()),
                pressure=0.67,
                brush="hog",
                body=150,
                color="#ac8776",
                shear=slip,
            )
            if lock:
                p.dry()
            X = np.arange(288 * scale)
            Y = np.arange(88 * scale)
            pt = (
                np.array([W / 2, H / 2])[:, None, None] * scale
                - 0.5
                + u[:, None, None] * (X[None, None, :] - 144 * scale)
                + v[:, None, None] * (Y[None, :, None] - 44 * scale)
            )
            z = map_coordinates(np.asarray(p.surface()).reshape(p.height, p.width), pt[::-1], order=3)
            z0 = z - gaussian_filter(z, (0, 5.5 * scale))
            z1 = z - gaussian_filter(z, (5.5 * scale, 0))
            w = np.hanning(z.shape[-1])
            q = np.mean(np.abs(np.fft.rfft(w * z0)) ** 2, axis=0)
            k = np.argmax(q[6:]) + 6
            metrics.append((z.mean(), z0.std(), z1.std(), len(w) / k / scale, q[k] / q.sum()))
            u, v = np.gradient(z)
            out.append(np.clip((123 + 105 * np.tanh((0.47 * u + v) * 0.083 * scale)), 0, 255).astype("uint8"))
    print(a, head, n, "time", round(perf_counter() - start, 2))
    for i, q in enumerate(metrics):
        print(" ", i, np.round(q, 2))
    return np.vstack(out), np.array(metrics)


angles = [float(x) for x in os.getenv("ANGLES", "0 5 16.85 30").split()]
images = []
meta = []
for a in angles:
    im, m = run(
        a,
        head=os.getenv("HEAD", "hog"),
        n=int(os.getenv("STEPS", 4)),
        slip=float(os.getenv("SHEAR", 1)),
        sweep=float(os.getenv("SHIFT", 0)),
        skew=float(os.getenv("SKEW", 0)),
        lock=bool(os.getenv("DRY")),
        scale=int(os.getenv("SCALE", 1)),
    )
    images.append(im)
    meta.append(m)
    Image.fromarray(np.hstack(images)).save(d / f"{tag}.png")
np.save(d / f"{tag}.npy", np.stack(meta))
