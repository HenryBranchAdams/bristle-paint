from bristle_paint import Plate, AreaLight as A
from pathlib import Path
from time import perf_counter
from PIL import Image
import sys, os, numpy as np

d = Path("work/impasto/trial")
d.mkdir(parents=True, exist_ok=True)
prefix = sys.argv[1]
start = perf_counter()
with Plate.load(d / (prefix + ".plate")) as p:

    def proof(label, tilt, bearing, lights, fill, gloss, exposure, camera=None, aperture=0, crop=None):
        if len(sys.argv) > 2 and label not in sys.argv[2:]:
            return
        if crop is None:
            x, y, w, h = 0, 0, p.width, p.height
        else:
            x, y, w, h = [round(v * k) for v, k in zip(crop, [p.width, p.height, p.width, p.height])]
        size = int(os.getenv("LONG", "908"))
        pitch = p.pitch_um
        f = np.asarray(p.surface()).reshape(p.height, p.width)
        focus = float(f[y : y + h, x : x + w].mean())
        ratio = size / w
        aa = max(1, min(3, int(os.getenv("AA", 1))))
        opt = dict(
            size=(size, round(size * h / w)),
            samples=int(os.getenv("SAMPLES", "48")),
            crop=(x, y, w, h),
            aa=aa,
            tilt=tilt,
            bearing=bearing,
            gloss=gloss,
            fill=fill,
            exposure=exposure,
            camera_mm=camera,
            aperture_mm=aperture,
            focus_um=focus,
            bounces=int(os.getenv("BOUNCE", "1")),
        )
        if lights is not None:
            opt["lights"] = lights
        else:
            opt["samples"] = 0
        w, h, b = p.pixels(**opt)
        Image.frombytes("RGB", (w, h), b).save(
            d / (os.getenv("OUT", prefix) + "-" + label + ".png"), compress_level=1
        )
        print(label, round(perf_counter() - start, 3), flush=True)

    proof(
        "gold",
        44,
        82,
        [A(196, 26, 431, 162, 201, illuminant=4380), A(269, 56, 690, 512, 366, illuminant=8100, power=0.38)],
        0.32,
        0.54,
        -0.31,
        137,
        1.24,
        (0.16, 0.26, 0.663, 0.47),
    )
    proof(
        "drift",
        58,
        111,
        [
            A(222, 28, 490, 187, 370, illuminant=5880, panes=(2, 4), bar_mm=12),
            A(0, 35, 431, 81, 79, illuminant=4030, power=0.18),
        ],
        0.35,
        0.49,
        -0.15,
        121,
        1.0,
        (0.232, 0.265, 0.52, 0.374),
    )
    proof("a", 0, 90, None, 0.45, 0.5, 0)
    proof("d", 27, 92, [A(226, 37, 482, 306, 310, illuminant=5320, panes=(2, 3), bar_mm=17)], 0.41, 0.57, 0.04)
    proof(
        "r",
        49,
        92,
        [A(200, 19, 540, 131, 165, illuminant=4600), A(345, 38, 730, 410, 605, illuminant=8200, power=0.245)],
        0.27,
        0.58,
        -0.32,
    )
    proof(
        "s",
        58,
        75,
        [A(232, 34, 510, 265, 273, illuminant=5910, panes=(2, 3), bar_mm=24)],
        0.42,
        0.87,
        -0.02,
        62,
        1.0,
        (0.17, 0.18, 0.57, 0.52),
    )
    proof(
        "h",
        61,
        82,
        [A(272, 11, 390, 160, 98, illuminant=5450)],
        0.27,
        0.53,
        -0.62,
        59,
        1.1,
        (0.2, 0.32, 0.55, 0.46),
    )
