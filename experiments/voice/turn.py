"""Predict a late cool thread when the ferrule turns across the pull.

Use a straight pull, a turn, and a turn after combing the same dirty
brush. The comb empties the bridges but does not prevent new contacts.
"""

from pathlib import Path

import numpy as np

from bristle_paint import Impasto


def load(scale=6):
    p = Impasto(120, 55, pitch_um=120, paper="#645949", brushes={"flat": 15, "cold": 13},
                seed=103, scale=scale, tooth=.4, steps=4, grind_um=2)
    p.stroke((25, 3), (24, 24), brush="cold", pressure=.8, color={"blue": 1}, body=184)
    p.stroke((4, 15), (31, 15), pressure=.53, amount=.35, color={"yellow": 1, "white": 1},
             body=88, ms=103, shear=2)
    return p


def pull(p, turn=True):
    p.stroke((4, 40), (45, 40), (69, 39), (114, 40), pressure=(.31, .42, .55, .7, .65, .39),
             turn=(0, 0, 3, 67, 25, 0) if turn else 0, ms=350)


def cargo(p):
    t = p.filaments(tube="blue")
    return np.sum([x[3:7] for x in t], axis=0), sum(x.ruptures for x in t)


def tail(p):
    blue = np.array(p.surface("blue")).reshape(p.height, p.width)
    return 1e-6 * p.pitch_um**2 * blue[29 * p.scale :, 72 * p.scale :].sum(dtype=np.float64)


def main():
    out = Path("work/voice/turn")
    out.mkdir(parents=True, exist_ok=True)
    with load() as source:
        held = cargo(source)[0].sum()
        for name in ("straight", "turn", "comb"):
            with source.fork() as p:
                if name == "comb":
                    p.comb()
                start, count = cargo(p)
                np.testing.assert_allclose(start.sum(), held, atol=1e-7)
                pull(p, name != "straight")
                end, total = cargo(p)
                print(f"{name:9s}  {total-count:2d} splits, {start[3]*1000:.2f} → {end[3]*1000:.2f} nL "
                      f"in bridges, {tail(p):.3f} nL blue in the last 5.76 mm")
                p.save(out / (name + ".json"))
                with p.plate(lateral=0) as plate:
                    plate.render(out / (name + ".png"), size=(1440, 660), samples=6, radius=12,
                                 elevation=50, fill=.6, gloss=.39)


if __name__ == "__main__":
    main()
