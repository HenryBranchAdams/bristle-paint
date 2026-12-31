from bristle_paint import Impasto, AreaLight
from pathlib import Path
import sys, os, time
import numpy as np
from PIL import Image

folder = Path(__file__).parent
out = Path("work/impasto/trial")
out.mkdir(parents=True, exist_ok=True)
name = sys.argv[1]
zoom = int(sys.argv[2])
palette = os.getenv("MODEL", "studio")
kick = float(os.getenv("KICK", 8))
tilt = float(os.getenv("TILT", 47))
vis = float(os.getenv("VISC", 34))
W, H = 550, 350
T = time.monotonic()
with Impasto(
    W,
    H,
    pitch_um=47,
    scale=zoom,
    seed=43782,
    paper="#19202c",
    tooth=0.81,
    grind_um=6,
    brushes={"tip": 197, "k": 197},
    palette=palette,
    viscosity_pa_s=vis,
    steps=int(os.getenv("STEPS", 4)),
) as p:
    for x in () if os.getenv("SKIP") else (kick - 4, kick - 2, kick, kick + 2):
        with p.trial():
            p.dip(["#bf3323", "#dd6722", "#ffd065", "#e6fbe9"], body=191, yield_pa=175)
            n = p.flick(220, 152, tilt=tilt, bearing=9, height_mm=3.6, spread=12, speed_m_s=x)
            g = p.stats()
            print(
                x,
                n,
                *("%.7g" % g[s] for s in ("wet", "missed", "balance_error", "supplied", "held")),
                max(p.surface("wet_um")),
                flush=True,
            )
    p.dip(["#bf3323", "#dd6722", "#ffd065", "#e6fbe9"], body=191, yield_pa=175)
    n = p.flick(215, 152, tilt=tilt, bearing=9, height_mm=3.6, spread=12, speed_m_s=kick)
    if os.getenv("SECOND", "0") == "1":
        p.dip(["#fdc288", "#7e94c9", "#2a7561"], brush="k", body=167, yield_pa=207, folds=2)
        p.flick(339, 143, brush="k", tilt=34, bearing=173, height_mm=4.4, spread=14, speed_m_s=8.4)
    p.save(out / (name + ".json"))
    print(p.stats(), time.monotonic() - T)
    with p.plate() as art:
        art.render(out / (name + ".png"), elevation=26, azimuth=287, radius=15, gloss=0.46, samples=11)
        art.save(out / (name + ".plate"))
    im = Image.open(out / (name + ".png"))
    im.thumbnail((1320, 900))
    im.save(out / (name + "-sm.png"))
    print(time.monotonic() - T)
