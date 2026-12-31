from bristle_paint import Impasto
from pathlib import Path
from math import sin, cos, ceil, pi, radians, degrees
from scipy.ndimage import gaussian_filter as blur, map_coordinates
from scipy.signal import find_peaks
import numpy as np
from time import perf_counter
import os, sys, json
from PIL import Image

d = Path("work/impasto/trial")
d.mkdir(parents=True, exist_ok=True)


def run(
    head,
    angle,
    n,
    substrate,
    pitch=120,
    scale=1,
    tooth=0.0,
    seed=89451,
    f=0,
    tack=0.0,
    press=0.68,
    load=132,
    grind=0,
    along=0.0,
    lat=0.0,
    turn=0.0,
    pts=2,
):
    u = np.array([cos(radians(angle)), sin(radians(angle))])
    v = np.array([-u[1], u[0]])
    W = 6800 / pitch
    L = 51600 / pitch
    hw = np.ceil(np.abs(u) * (0.57 * L) + np.abs(v) * 0.91 * W + 4).astype(int)
    origin = hw - u * (0.5 * L) + v * lat + u * along
    with Impasto(
        int(2 * hw[0]),
        int(2 * hw[1]),
        pitch_um=pitch,
        scale=scale,
        tooth=tooth,
        seed=seed,
        grind_um=grind,
        brushes={"b": (W, head), "l": (1.34 * W, "blade")},
        steps=n,
    ) as p:

        def q(a, b=0):
            return tuple((origin + a * u + b * v).tolist())

        if substrate:
            for k in range(abs(substrate)):
                p.stroke(
                    q(-W, (0.5 - k) * 2),
                    q(L + W, 0.1),
                    brush="l",
                    pressure=0.54,
                    body=152,
                    color="#2f6545",
                    turn=0,
                )
            if substrate < 0:
                p.dry()
        pre = np.asarray(p.surface()).reshape(p.height, p.width)
        path = [q(x) for x in np.linspace(0, L, pts)]
        p.stroke(*path, brush="b", color="#dfe0db", body=load, pressure=press, turn=turn, tack=tack)
        z = np.asarray(p.surface()).reshape(p.height, p.width)
        X = round(0.625 * L * scale)
        Y = round(0.96 * W * scale)
        x = np.arange(X) + round(L * 0.21 * scale)
        y = np.arange(Y) - Y * 0.5 + 0.23
        grid = (
            (origin[:, None, None] * scale - 0.5)
            + (u[:, None, None] * x[None, None, :])
            + (v[:, None, None] * y[None, :, None])
        )

        def sample(a, order=3):
            return map_coordinates(a, grid[::-1], order=order, mode="nearest")

        stats = p.stats()
        return sample(z), sample(pre), stats


def analyze(z, pitch=120):
    n = z.shape[1]
    edge = round(z.shape[0] * 0.18)
    a = z[edge:-edge].astype(float)
    a = a - blur(a, (0, 880 / pitch))
    window = np.hanning(n)[None, :]
    s = np.abs(np.fft.rfft(a * window, axis=-1)) ** 2
    y = np.arange(len(s))
    q = s.mean(axis=0)
    q[:5] = 0
    peaks = find_peaks(q, distance=2)[0]
    peak = peaks[np.argmax(q[peaks])] if len(peaks) else 1
    f = np.arange(q.size) / n
    df = q[peak - 1 : peak + 2].sum() / max(1e-9, q.sum())
    ratios = []
    for slope in (1, 2, 3):
        ref = (360 / pitch) * slope
        m = f > 1.0 / ref
        ratios.append(np.sqrt(q[m].sum() / max(1e-9, q.sum())))
    auto = (a[:, 1:] - a[:, :-1]).std()
    return [float(v) for v in (np.median(z), a.std(), auto, s.std(), 1 / f[peak], df, *ratios)]


if __name__ == "__main__":
    tag = sys.argv[1]
    t = perf_counter()
    env = json.loads(os.getenv("TESTS", "{}"))
    heads = env.pop("heads", ["hog", "filbert", "scumble", "mop", "blade"])
    angles = env.pop("angles", [0, 1, 4.5, 9.7, 13.2, 17, 23, 29, 37, 45])
    steps = env.pop("steps", [0, 5])
    setup = env.pop("ground", [0, 1])
    pitch = env.pop("pitch", 120)
    rows = {}
    log = (d / (tag + ".txt")).open("w")
    for head in heads:
        for substrate in setup:
            for n in steps:
                name = f"{head}-{substrate}-{n}"
                data = []
                sheet = []
                for angle in angles:
                    z, pre, stats = run(head, angle, n, substrate, pitch=pitch, **env)
                    data.append(z)
                    dx, dy = np.gradient(z)
                    bright = (128 + 91 * np.tanh((dx * 0.69 + dy) / (pitch / env.get("scale", 1)) * 3.85)).astype(
                        "uint8"
                    )
                    sheet.append(bright)
                    row = analyze(z, pitch / env.get("scale", 1))
                    rows[f"{name}-{angle}"] = row
                    print(name, angle, *[round(x, 4) for x in row], file=log)
                Image.fromarray(np.vstack(sheet)).save(d / (tag + "-" + name + ".png"))
                if not os.getenv("LIGHT"):
                    np.savez_compressed(d / (tag + "-" + name + ".npz"), z=np.stack(data))
                print(
                    name,
                    round(perf_counter() - t, 1),
                    np.round(np.array(list(rows.values())[-len(angles) :]).mean(axis=0)[[1, 2, 4, 5, 6, 8]], 3),
                    flush=True,
                )
                log.flush()
    log.close()
    (d / (tag + ".json")).write_text(json.dumps(dict(angles=angles, rows=rows)))
