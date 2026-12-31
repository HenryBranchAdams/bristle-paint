import numpy as np
from scipy.ndimage import uniform_filter as uf, gaussian_filter as gf
from pathlib import Path
from subprocess import run
import sys
from PIL import Image

p = Path("work/impasto")
p.mkdir(parents=True, exist_ok=True)


def measure(n):
    src = p / "refs" / f"fgp{n}.png"
    b = run(
        ["ffmpeg", "-v", "error", "-i", str(src), "-f", "rawvideo", "-pix_fmt", "rgb48le", "-"],
        capture_output=True,
        check=True,
    ).stdout
    a = np.frombuffer(b, "<u2").reshape(3001, 2401, 3)
    return a[:, :, 0].astype(np.float32) / 65535 * 500 - 200


def render(a, name):
    y, x = np.gradient(a, 50)
    s = (0.68 * x + 0.59 * y + 0.4) / np.sqrt(x * x + y * y + 1)
    img = np.stack([s, s, s], axis=-1)
    img = Image.fromarray((np.sqrt(np.clip(img * 0.81 + 0.102, 0, 1)) * 255).astype(np.uint8))
    img.save(p / "trial" / f"{name}-tilt.png", compress_level=1)
    img.thumbnail((900, 735))
    img.save(p / "trial" / f"{name}-thumb.png")


def analyze(a, n, display=True, corr=True):
    if corr:
        a = np.clip(a - uf(a, size=201), -200, 300)
    if display:
        render(a, n)
    print(
        n,
        a.shape,
        "coarse, 0.25-0.75mm, 0.05-0.25mm, slope, 99%, slope after 0.07mm smoothing, curvature, skew, anisotropy, correlation",
    )

    def rms(x):
        return np.sqrt((x * x).mean((-1, -2)))

    k = 100
    h, w = a.shape[0] // k, a.shape[1] // k

    def patch(a):
        return a[: h * k, : w * k].reshape(h, k, w, k).transpose(0, 2, 1, 3).reshape(-1, k, k)

    a = patch(a)
    y, x = np.gradient(a, 50, axis=(-2, -1))
    g = np.hypot(x, y)
    med = gf(a, (0, 5, 5))
    lo = gf(a, (0, 15, 15))
    q = gf(a, (0, 1.4, 1.4))
    qy, qx = np.gradient(q, 50, axis=(-2, -1))
    b = a - a.mean((-1, -2), keepdims=True)
    lap = np.diff(a, n=2, axis=-1)[:, 1:-1] + np.diff(a, n=2, axis=-2)[:, :, 1:-1]

    def mean(a):
        return a.mean((-1, -2))

    aniso = np.hypot(mean(x * x - y * y), mean(2 * x * y)) / np.maximum(1e-6, mean(g * g))
    cc = (mean(x[:, :, 1:] * x[:, :, :-1]) + mean(y[:, 1:, :] * y[:, :-1])) / np.maximum(1e-6, mean(g * g))
    v = [
        rms(b),
        rms(med - lo),
        rms(a - med),
        rms(g),
        np.percentile(g, 99, axis=(1, 2)),
        rms(np.hypot(qx, qy)),
        rms(lap),
        mean(b**3) / np.maximum(rms(b) ** 3, 0.01),
        aniso,
        cc,
    ]
    for row in np.percentile(np.array(v), [10, 50, 90], axis=1):
        print(" ".join(f"{f:6.2f}" for f in row))


if __name__ == "__main__":
    for n in sys.argv[1:]:
        if n.isdigit():
            analyze(measure(n), "real" + n, corr=False)
        elif n == "old":
            a = np.load(p / "old/control.npz")
            analyze(a["free_surface_um"], n)
            analyze(a["ground_um"], "primed")
        elif n == "control":
            import control
            from bristle_paint.impasto import Impasto

            kit = {"hog": 138, "cat": (95, "filbert"), "fine": (32, "round")}
            with Impasto(control.w, control.h, paper=control.paper, brushes=kit) as panel:
                control.paint(panel)
                analyze(np.array(panel.surface()).reshape(panel.height, panel.width), "sim")
                analyze(np.array(panel.surface("ground_um")).reshape(panel.height, panel.width), "linen")
        else:
            analyze(np.load(p / "trial" / f"{n}.npy"), n)
