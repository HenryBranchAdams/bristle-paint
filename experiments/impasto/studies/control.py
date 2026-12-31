from pathlib import Path
from time import perf_counter
import tempfile
import numpy as np
from bristle_paint import create

out = Path("work/impasto/old")
out.mkdir(parents=True, exist_ok=True)
w, h = 976, 696
brushes = {"hog": (138, "oil-flat-v4"), "cat": (95, "filbert-v1"), "fine": (32, "round-v3")}
paper = "#c3ad90"
strokes = [
    ("hog", ("#284444", "#435855"), 0.89, (0.48, 0.82, 0.77, 0.38), [(90, 120), (380, 85), (663, 114), (905, 97)]),
    (
        "cat",
        ("#fbc34c", "#c05425"),
        1.0,
        (0.39, 0.64, 0.81, 0.55, 0.17),
        [(71, 350), (205, 234), (477, 158), (720, 209), (852, 176)],
    ),
    ("hog", None, None, (0.53, 0.67, 0.1), [(935, 278), (721, 329), (525, 327), (425, 340)]),
    (
        "fine",
        "#fff1cd",
        0.84,
        (0.45, 0.78, 0.85, 0.61, 0.02),
        [(268, 379), (359, 114), (510, 65), (600, 251), (556, 343)],
    ),
    ("cat", None, None, (0.69, 0.59, 0.27, 0.3), [(312, 349), (195, 388), (183, 497), (301, 532), (519, 448)]),
    ("hog", ("#314d59", "#005860"), 0.2, (0.12, 0.3, 0.28, 0.1), [(880, 403), (536, 504), (152, 612)]),
    ("hog", "#fdf1b3", 0.95, (0.57, 0.8, 0.81, 0.49), [(512, 593), (689, 553), (883, 571)]),
]


def paint(p):
    for b, c, a, r, pts in strokes:
        t = perf_counter()
        p.stroke(*pts, brush=b, color=c, amount=a, pressure=r)
        print(b, c, round(perf_counter() - t, 3), flush=True)


if __name__ == "__main__":
    with (
        tempfile.TemporaryDirectory() as temp,
        create(Path(temp) / "control.sqlite", w, h, brushes=brushes, paper=paper) as p,
    ):
        paint(p)
        p.render(out / "control.png")
        p.render(out / "win.png", window_light=True)
        e = p._session.engine
        albedo = np.frombuffer(e.pixels(albedo=True)[2], np.uint8).reshape(h, w, 3)
        data = {
            k: np.array(e.surface(k), np.float32).reshape(h, w)
            for k in ("free_surface_um", "roughness", "ground_um", "amount", "wetness")
        }
        for k, v in data.items():
            print(k, np.percentile(v, [0, 10, 50, 80, 90, 99, 99.9, 100]))
        np.savez(out / "control.npz", **data, albedo=albedo)
