from time import perf_counter as now
from bristle_paint import Plate, AreaLight as A
from PIL import Image
from pathlib import Path
import sys

d = Path("work/impasto/trial")
d.mkdir(parents=True, exist_ok=True)
n = sys.argv[1]
times = []
p = Plate.load(str(d / n) + ".plate")
prefix = sys.argv[2]
print("size", p.width, p.height, p.pitch_um, flush=True)


def shoot(k, **kw):
    if len(sys.argv) > 3 and k not in sys.argv[3:]:
        return
    t = now()
    w, h, rgb = p.pixels(**kw)
    t = now() - t
    name = prefix + "-" + k + ".png"
    print(name, round(t, 3), flush=True)
    a = Image.frombytes("RGB", (w, h), rgb)
    a.save(d / name, compress_level=1)
    if w > 1600:
        a.resize((w // 2, h // 2), Image.Resampling.LANCZOS).save(d / name.replace(".png", "s.png"))


def card(k, lamp, **kw):
    args = dict(crop=(616, 352, 592, 396), size=(970, 646), tilt=46, bearing=98, fill=0.49, gloss=0.67, samples=24)
    args.update(kw)
    shoot(k, lights=lamp, **args)


if n.startswith("c"):
    card("c", [A(271, 31, 650, 382, 382)])
    card("d", [A(271, 31, 650, 382, 382)], samples=96)
    card("flat", [A(271, 31, 650, 382, 382)], bounces=0)
    card(
        "key",
        [A(221, 20, 430, 247, 220, illuminant=5300, panes=(2, 3), bar_mm=18)],
        gloss=1,
        samples=64,
        fill=0.23,
    )
    card(
        "dof",
        [A(211, 37, 510, 304, 312, illuminant=4400), A(351, 29, 600, 175, 302, illuminant=12000, power=0.3)],
        tilt=52,
        gloss=1,
        samples=64,
        fill=0.24,
        camera_mm=52,
        aperture_mm=1.35,
    )
    card(
        "hard",
        [A(196, 14, 870, 167, 166, illuminant=4890)],
        tilt=63,
        bearing=73,
        samples=48,
        gloss=0.61,
        fill=0.32,
    )
    card(
        "sky",
        [A(292, 36, 600, 582, 714, panes=(2, 3), bar_mm=56)],
        tilt=20,
        gloss=0.94,
        fill=0.35,
        samples=32,
        camera_mm=59,
    )
    shoot(
        "all",
        lights=[A(243, 46, 410, 340, 230, panes=(2, 2), bar_mm=26)],
        fill=0.35,
        gloss=0.82,
        size=(936, 648),
        aa=2,
        samples=12,
    )
elif n.startswith("q") or n.startswith("m"):
    shoot("old", azimuth=239, elevation=41, gloss=0.28, radius=22, fill=0.51, samples=9, exposure=0.095)
    shoot(
        "window",
        lights=[A(240, 43, 600, 414, 480, panes=(2, 3), bar_mm=36)],
        fill=0.42,
        gloss=0.33,
        samples=18,
        exposure=0.21,
    )
    shoot(
        "sky",
        lights=[
            A(240, 45, 780, 595, 581, illuminant=5640, panes=(2, 3), bar_mm=31),
            A(331, 48, 860, 650, 800, illuminant=9100, power=0.34),
        ],
        fill=0.29,
        gloss=0.34,
        samples=24,
        exposure=-0.095,
    )
    shoot(
        "rake",
        lights=[
            A(193, 16, 630, 242, 250, illuminant=4200),
            A(342, 47, 730, 650, 660, illuminant=9800, power=0.32),
        ],
        fill=0.38,
        gloss=0.66,
        samples=17,
        exposure=-0.27,
    )
    scale = p.width / 1000
    shoot(
        "macro",
        lights=[A(237, 34, 390, 283, 214, illuminant=5100, panes=(2, 3), bar_mm=26)],
        fill=0.40,
        tilt=36,
        bearing=76,
        gloss=0.68,
        crop=tuple(v * scale for v in (258, 291, 287, 209)),
        size=(861, 627),
        samples=48,
        camera_mm=185,
        aperture_mm=1.6,
    )
p.close()
