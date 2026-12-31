from bristle_paint import Plate, AreaLight as A
from PIL import Image
from pathlib import Path
import subprocess as sp
import math, sys, time

D = Path("work/impasto")
D.mkdir(parents=True, exist_ok=True)
T = D
t = time.perf_counter()


def save(plate, name, **kw):
    w, h, data = plate.pixels(**kw)
    Image.frombytes("RGB", (w, h), data).save(D / (name + ".png"), compress_level=1)
    print(name, round(time.perf_counter() - t, 2), flush=True)


if "lamp" in sys.argv:
    with Plate.load(D / "Across-the-Bar.plate") as p:
        save(
            p,
            "Bar-Sky",
            lights=[
                A(237, 51, 909, 727, 986, illuminant=5780, panes=(2, 3), bar_mm=49),
                A(40, 39, 1105, 790, 751, illuminant=8900, power=0.28),
            ],
            fill=0.39,
            gloss=0.33,
            samples=24,
            exposure=-0.013,
        )
        save(
            p,
            "Bar-Rake",
            lights=[
                A(193, 18, 889, 337, 316, illuminant=4550),
                A(342, 44, 1130, 720, 770, illuminant=9160, power=0.37),
            ],
            fill=0.36,
            gloss=0.48,
            samples=23,
            exposure=-0.236,
        )
        save(
            p,
            "Bar-Moon",
            lights=[
                A(12, 24, 1111, 352, 393, illuminant=11350),
                A(252, 63, 900, 515, 609, illuminant=4800, power=0.20),
            ],
            fill=0.34,
            gloss=0.5,
            samples=21,
            exposure=-0.163,
        )

# Rebuild the Scales stills and film without requiring the other paintings.
scales_only = "scales" in sys.argv
if scales_only:
    with Image.open(D / "zm62.png") as image:
        image.convert("RGB").save(D / "Scales.jpg", quality=95, subsampling=0, optimize=True)

if "lamp" in sys.argv or scales_only:
    with Plate.load(T / "zm62.plate") as p:
        save(
            p,
            "Scales-Gold",
            lights=[
                A(200, 29, 380, 190, 207, illuminant=4630),
                A(9, 67, 771, 343, 350, illuminant=7950, power=0.31),
            ],
            fill=0.32,
            gloss=0.63,
            samples=61,
            tilt=43,
            bearing=85,
            exposure=-0.27,
            crop=(98, 144, 641, 348),
            size=(1090, 592),
            camera_mm=46,
            aperture_mm=1.08,
        )
if "spin" in sys.argv or scales_only:
    for path, tag, opts in [
        ("foam79", "Crest", dict(crop=(143, 208, 960, 478), size=(1152, 574), tilt=40, bearing=88)),
        ("zm62", "Scales", dict(crop=(72, 136, 691, 356), size=(1036, 534), tilt=39, bearing=93)),
    ]:
        if scales_only and tag != "Scales":
            continue
        with Plate.load(T / (path + ".plate")) as p:
            w, h = opts["size"]
            n = 192
            command = [
                "ffmpeg",
                "-v",
                "error",
                "-y",
                "-f",
                "rawvideo",
                "-pix_fmt",
                "rgb24",
                "-r",
                "24",
                "-s",
                f"{w}x{h}",
                "-i",
                "-",
                "-vcodec",
                "libx264",
                "-threads",
                "3",
                "-preset",
                "fast",
                "-crf",
                "14",
                "-pix_fmt",
                "yuv420p",
                "-movflags",
                "+faststart",
                "-an",
                str(D / (tag + ".mp4")),
            ]
            proc = sp.Popen(command, stdin=sp.PIPE)
            for i in range(n):
                angle = 2 * math.pi * i / n
                elev = 33 - 14 * math.cos(angle * 2 + 0.49)
                opt = dict(
                    azimuth=360 * i / n + 201,
                    elevation=elev,
                    radius=17,
                    gloss=0.59,
                    fill=0.44,
                    exposure=-0.063,
                    samples=9,
                )
                rgb = p.pixels(**opts, **opt)[2]
                if i in (0, 57, 96, 133):
                    im = Image.frombytes("RGB", (w, h), rgb)
                    im.save(T / (tag + str(i) + ".png"))
                proc.stdin.write(rgb)
                if i % 32 == 0:
                    print(tag, i, round(time.perf_counter() - t, 2), flush=True)
            proc.stdin.close()
            assert proc.wait() == 0
    print("finished", round(time.perf_counter() - t, 2))
