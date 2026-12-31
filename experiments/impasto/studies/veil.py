from bristle_paint import Impasto
from PIL import Image
from pathlib import Path
from time import perf_counter
import numpy as np, sys

p = Path("work/impasto/trial")
p.mkdir(parents=True, exist_ok=True)
out = sys.argv[1]
t = perf_counter()
scale = int(sys.argv[2]) if len(sys.argv) > 2 else 1
w, h = 370, 264
objects = []


def rinse(a, side, c, how):
    g = a.stroke
    for i, (key, loc) in enumerate(side):
        g(*loc, brush="ground", color=key, amount=0.83, pressure=0.76, body=55, medium=0.2, yield_pa=118)
        a.wipe("ground")


def seal(a, opts):
    passes = [
        ((-33, 125), (174, 136), (409, 120)),
        ((410, 154), (197, 132), (-33, 163)),
        ((-22, 61), (196, 98), (410, 70)),
        ((387, 217), (177, 191), (-29, 138)),
        ((88, 203), (151, 125), (227, 43)),
        ((69, 67), (144, 122), (250, 175)),
    ]
    for path in passes[: opts[0]]:
        a.stroke(*path, pressure=(0.21, opts[1], 0.37), brush=opts[2], shear=opts[3])


with Impasto(
    w,
    h,
    pitch_um=202,
    palette="revigo",
    scale=scale,
    paper="#ac9b88",
    tooth=0.67,
    brushes={"ground": (147, "hog"), "f": (141, "badger"), "h": (139, "badger"), "s": (139, "badger")},
) as bg:
    rinse(
        bg,
        [
            (("#fcc064", "#ffe7ad"), ((276, -82), (304, 126), (245, 379))),
            ("#fac568", ((362, 338), (346, 84), (347, -76))),
            (("#212844", "#45365c"), ((22, -63), (40, 199), (74, 387))),
            (("#515376", "#514e68"), ((141, 318), (131, 130), (136, -66))),
        ],
        None,
        None,
    )
    for opts in [
        (0, 0, "f", 1),
        (1, 0.51, "f", 1),
        (4, 0.45, "f", 1),
        (6, 0.78, "f", 2),
        (6, 0.42, "h", 0.53),
        (6, 0.54, "s", 1),
    ]:
        with bg.fork() as a:
            seal(a, opts)
            with a.plate() as s:
                W, H, rgb = s.pixels(samples=5, elevation=51, fill=0.5, gloss=0.41)
                im = Image.frombytes("RGB", (W, H), rgb)
                objects.append(im.resize((w, h), Image.Resampling.LANCZOS))
                pix = np.frombuffer(rgb, np.uint8).reshape(H, W, 3)
            s = a.stats()
            print(
                opts,
                round(perf_counter() - t, 2),
                [round(s[k], 3) for k in ("wet", "held", "picked_up")],
                s["balance_error"],
                pix[H // 2 - 5 : H // 2 + 5, 50 * scale : 330 * scale, 0]
                .reshape(10, -1, 20 * scale)
                .mean((0, 2))
                .round(0)
                .astype(int),
                flush=True,
            )
im = Image.new("RGB", (w * 2, h * 3))
for i, o in enumerate(objects):
    im.paste(o, (i % 2 * w, i // 2 * h))
im.save(p / (out + ".png"))
