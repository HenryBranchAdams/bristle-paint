from bristle_paint import Impasto, Plate
from PIL import Image
from pathlib import Path
import os, sys
import numpy as np
from time import perf_counter
from scipy.ndimage import gaussian_filter as G
from math import *


def card(grind, seed=123):
    p = Impasto(
        356,
        218,
        scale=2,
        pitch_um=18,
        grind_um=grind,
        seed=seed,
        palette="revigo",
        paper="#dcd2b7",
        tooth=0.8,
        brushes={"b": (172, "hog"), "a": (89, "filbert"), "f": (29, "round"), "k": (60, "blade")},
    )
    p.stroke(
        (-25, 117),
        (173, 65),
        (405, 47),
        brush="b",
        pressure=(0.39, 0.84, 0.76),
        body=71,
        color=({"viridian": 1, "lead": 0.3}, {"cobalt": 0.7, "lead": 2}),
        yield_pa=110,
    )
    p.dry()
    p.stroke(
        (50, 241),
        (75, 159),
        (123, 68),
        (198, 6),
        (230, -32),
        brush="a",
        pressure=(0.21, 0.69, 0.8, 0.4),
        body=148,
        color=({"vermilion": 0.7, "lead": 0.1, "cochineal": 0.045}, {"minium": 1, "lead": 0.3}),
        turn=(-14, 17, 12),
        lean=(0.21, -0.35),
    )
    p.stroke(
        (283, 4),
        (235, 98),
        (171, 145),
        (112, 171),
        brush="a",
        pressure=(0.31, 0.54, 0.65, 0.15),
        body=120,
        color=({"ultramarine": 0.84, "emerald": 0.2, "lead": 2}, {"viridian": 0.6, "zinc": 1}),
        turn=(31, -8, 39),
        lean=(-0.1, -0.21),
        shear=0.79,
    )
    p.stroke(
        (245, 96),
        (279, 84),
        (303, 55),
        (329, 27),
        brush="k",
        pressure=(0.15, 0.76, 0.07),
        body=140,
        color=({"zinc": 1, "chrome_otero": 0.17}, "lead"),
        turn=(39, -16),
        lean=(-0.3, 0.2),
    )
    p.stroke(
        (220, 37),
        (214, 53),
        (177, 89),
        brush="f",
        pressure=(0.35, 0.6, 0.27),
        body=184,
        color={"zinc": 1, "vermilion": 0.08},
        shear=0.26,
    )
    return p


base = Path("work/impasto/trial")

base.mkdir(parents=True, exist_ok=True)
if __name__ == "__main__":
    for v in sys.argv[2:]:
        out = str(base / sys.argv[1]) + v
        t = perf_counter()
        p = card(float(v))
        mass = p.stats()
        h, w = p.height, p.width
        with p.plate(spectral=True) as s:
            s.save(out + ".plate")
            stats = {
                key: np.array(p.surface(key)).reshape(h, w)
                for key in ("wet_um", "top_um", "colorant_um", "yield_integral", "lead", "cochineal")
            }
            wet = stats["wet_um"]
            pigment = stats["colorant_um"]
            vol = pigment / (wet + 1.0e-7)
            a = s.pixels(samples=0)
            C = np.frombuffer(a[2], np.uint8).astype(float).reshape(h, w, 3)
            print(
                "sec",
                round(perf_counter() - t, 2),
                "grind",
                v,
                "v",
                mass["supplied"],
                mass["balance_error"],
                np.percentile(vol[wet > 15], [0, 0.1, 2, 50, 98, 99.9, 100]),
                "highpass",
                round((C - G(C, (1.3, 1.3, 0))).std(), 2),
                "mean",
                C.mean(axis=(0, 1)).round(2),
                flush=True,
            )
            np.savez(out + ".npz", **stats)
            for label, kw in [
                ("a", dict(elevation=43, azimuth=231, fill=0.55, gloss=0.66, radius=13, samples=14, aa=2)),
                (
                    "b",
                    dict(
                        crop=(116, 66, 381, 246),
                        size=(912, 588),
                        elevation=31,
                        azimuth=273,
                        tilt=27,
                        bearing=108,
                        fill=0.5,
                        gloss=0.83,
                        samples=19,
                        aa=2,
                    ),
                ),
                ("c", dict(samples=0)),
            ]:
                _, _, a = s.pixels(**kw)
                Image.frombytes("RGB", kw.get("size", (w, h)), a).save(out + "-" + label + ".png")
        p.close()
