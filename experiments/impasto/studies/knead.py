from bristle_paint import Impasto, AreaLight, Plate
from PIL import Image
from time import perf_counter
from pathlib import Path
import sys, os
import numpy as np

d = Path("work/impasto/trial")
d.mkdir(parents=True, exist_ok=True)
t = perf_counter()
H = 170
folds = [None, 0, 1, 2, 3, 4, 5, 8, 13]
W = 896
n = sys.argv[1]


def test(head, bk=False, scale=1):
    q = Impasto(
        W, H, paper="#947b65", tooth=0.58, scale=scale, pitch_um=36, palette="revigo", brushes={"roll": (98, head)}
    )
    ims = []
    for fm in folds:
        with q.fork() as p:
            colors = ("viridian", "lead", "chrome", "vermilion")
            parts = None if fm is None else (19, 31, 23, 27)
            p.dip(colors, parts=parts, body=130, amount=0.94, folds=fm)
            v = p.stats()["held"]
            p.stroke(
                (33, 113),
                (154, 77),
                (400, 96),
                (620, 67),
                (858, 98),
                turn=(-20, 23, -14),
                lean=(0.15, -0.05, 0.12),
                pressure=(0.42, 0.76, 0.76, 0.46),
                feed=0.9,
            )
            p.stroke((852, 88), (726, 113), (691, 112), pressure=0.61, turn=33, shear=0.42)
            info = p.stats()
            with p.plate(spectral=True) as s:
                w, h, a = s.pixels(azimuth=220, elevation=33, radius=20, gloss=0.62, fill=0.43, samples=6)
                proof = Image.frombytes("RGB", (w, h), a)
                if scale > 1:
                    proof = proof.resize((W, H), Image.Resampling.LANCZOS)
                ims.append(proof)
                if fm == 2 and bk:
                    s.save(d / (n + "-" + head + ".plate"))
                albedo = np.frombuffer(s.pixels(samples=0)[2], np.uint8).astype(float).reshape(h, w, 3)
            wet = np.array(p.surface("wet_um")).reshape(h, w)
            fs = np.asarray([np.array(p.surface(k)).reshape(h, w) for k in colors])
            thick = wet > 137.0
            if not thick.any():
                thick = wet > 65.0
            colors = fs[:, thick] / wet[thick]
            print(
                round(perf_counter() - t, 1),
                head,
                fm,
                "total",
                round(v, 5),
                "wet",
                round(info["wet"], 4),
                "error",
                round(info["balance_error"], 7),
                "sd",
                colors.std(1).round(2),
                albedo[thick].std(0).round(1),
                flush=True,
            )
    im = Image.new("RGB", (W, H * len(folds)))
    for k, a in enumerate(ims):
        im.paste(a, (0, k * H))
    im.save(d / (n + "-" + head + ".png"))
    q.close()


for head in sys.argv[2:]:
    test(head, bool(os.getenv("ARCHIVE", "")), int(os.getenv("SCALE", "1")))
