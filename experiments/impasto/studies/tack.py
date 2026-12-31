from bristle_paint import Impasto
import numpy as np
from PIL import Image
from pathlib import Path
from time import perf_counter
import sys, os

d = Path("work/impasto/trial")
d.mkdir(parents=True, exist_ok=True)
name = sys.argv[1]
scale = int(sys.argv[2]) if len(sys.argv) > 2 else 1
t = perf_counter()
W, H = 463, 305
pitch = float(os.getenv("PITCH", "14"))
p = Impasto(
    W,
    H,
    paper="#968164",
    tooth=0.69,
    scale=scale,
    pitch_um=pitch,
    palette="revigo",
    brushes={"g": 365, "a": (91, "blade"), "b": (108, "hog"), "c": (64, "blade"), "d": (86, "round")},
)
p.stroke(
    (-154, 246),
    (88, 182),
    (568, 90),
    brush="g",
    color=({"prussian": 0.08, "lead": 1}, "viridian", {"lead": 1, "emerald": 0.7}),
    folds=2,
    parts=(1, 0.6, 0.45),
    body=122,
    pressure=0.76,
)
p.dry()
frames = []
for v in map(float, sys.argv[3:] or [0, 0.6, 1, 1.6]):
    with p.fork() as q:

        def m(b, col, *pts, **kw):
            q.stroke(*pts, brush=b, color=col, tack=v, **kw)

        m(
            "a",
            {"lead": 1, "chrome": 1.7},
            (37, 90),
            (162, 51),
            (247, 72),
            turn=(-29, -1, 17),
            pressure=(0.7, 0.89, 0.73),
            lean=-0.19,
            yield_pa=400,
            body=235,
        )
        m(
            "b",
            ("vermilion", "lead"),
            (6, 238),
            (166, 194),
            (226, 210),
            pressure=(0.48, 0.83, 0.59),
            turn=(-24, 15),
            lean=0.22,
            yield_pa=515,
            body=214,
        )
        m(
            "d",
            "zinc",
            (421, 146),
            (370, 193),
            (322, 241),
            pressure=(0.31, 0.91, 0.68),
            turn=-29,
            yield_pa=340,
            body=321,
        )
        m(
            "c",
            ("lead", "chrome"),
            (362, 45),
            (381, 71),
            (338, 95),
            body=310,
            pressure=(0.45, 0.81, 0.37),
            lean=0.06,
            turn=(20, 64),
            yield_pa=605,
        )
        s = q.stats()
        print(v, *[round(s[k], 7) for k in ("wet", "picked_up", "displaced", "balance_error")], flush=True)
        h = np.asarray(q.surface()).reshape(H * scale, W * scale)
        print(
            "peak",
            np.round(
                [
                    h[: 143 * scale, : 270 * scale].max(),
                    h[: 143 * scale, 270 * scale :].max(),
                    h[143 * scale :, : 270 * scale].max(),
                    h[143 * scale :, 270 * scale :].max(),
                ],
                1,
            ),
            round(perf_counter() - t, 2),
            flush=True,
        )
        a = q.plate(spectral=True)
        if os.getenv("KEEP"):
            a.save(d / (name + "-" + str(v) + ".plate"))
        np.save(d / (name + "-" + str(v) + ".npy"), h)
        w, h, b = a.pixels(azimuth=235, elevation=26, fill=0.36, gloss=0.68, radius=14, samples=12)
        img = Image.frombytes("RGB", (w, h), b)
        img.save(d / (name + "-" + str(v) + ".png"), compress_level=1)
        frames.append(img.resize((W, H), Image.Resampling.LANCZOS))
        a.close()
sheet = Image.new("RGB", (2 * W, H * ((len(frames) + 1) // 2)))
for i, a in enumerate(frames):
    sheet.paste(a, (W * (i % 2), H * (i // 2)))
sheet.save(d / (name + ".png"))
p.close()
