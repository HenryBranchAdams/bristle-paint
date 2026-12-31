from control import brushes, paper, w, h, paint, Path, create, tempfile
from bristle_paint import Impasto, Plate
import numpy as np

d = Path("work/impasto")
d.mkdir(parents=True, exist_ok=True)
kit = {"hog": 138, "cat": (95, "filbert"), "fine": (32, "round")}


def inspect(p, label):
    with p.plate() as board:
        print(label, board.pitch_um, board.width, board.height, flush=True)
        assert board.pitch_um == 50
        z = np.asarray(board.surface())
        print(np.round(np.percentile(z, [10, 50, 90, 95, 99, 99.9, 100]), 2), flush=True)
        board.save(d / (label + ".plate"))
        for name, opts in [
            ("Light", dict(azimuth=233, elevation=37, fill=0.46, radius=16, samples=11, gloss=0.56)),
            ("Reverse", dict(azimuth=53, elevation=17, fill=0.51, radius=12, samples=16, gloss=0.49)),
            (
                "Close",
                dict(
                    crop=(281, 96, 344, 207),
                    size=(1204, 725),
                    tilt=41,
                    bearing=92,
                    azimuth=207,
                    elevation=27,
                    radius=19,
                    samples=12,
                    gloss=0.55,
                    fill=0.48,
                ),
            ),
            ("Pigment", dict(samples=0)),
            (
                "Ribbon",
                dict(
                    crop=(279, 295, 315, 190),
                    size=(1204, 725),
                    tilt=53,
                    bearing=85,
                    azimuth=244,
                    elevation=34,
                    radius=18,
                    samples=16,
                    gloss=0.44,
                    fill=0.46,
                ),
            ),
        ]:
            board.render(d / (label + "-" + name + ".png"), **opts)


with (
    tempfile.TemporaryDirectory() as root,
    create(Path(root) / "control.sqlite", w, h, brushes=brushes, paper=paper) as a,
):
    paint(a)
    inspect(a, "Original")
with Impasto(w, h, paper=paper, brushes=kit, pitch_um=50) as b:
    paint(b)
    b.save(d / "Swatch.json")
    print(b.stats(), flush=True)
    inspect(b, "Impasto")
