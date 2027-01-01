"""Physical resampling tests. Compare cell integrals, not rendered pictures."""

from __future__ import annotations

import argparse
import csv
from dataclasses import dataclass
from functools import lru_cache
from math import cos, sin, radians
from pathlib import Path
from random import Random
from statistics import mean

import numpy as np
from scipy.sparse import csr_matrix

from bristle_paint import Impasto
from bristle_paint.impasto import _FORMAT, _V2

SEEDS = (8741, 2971, 57, 389, 993, 223, 438, 807)
SCALES = (1, 2, 4, 8, 15)


def crossing(scale, seed, version=_FORMAT):
    with Impasto(
        56, 42, pitch_um=120, paper="#374559",
        brushes={"flat": 11, "cross": (8, "filbert")},
        seed=seed, scale=scale, tooth=0, grind_um=0, steps=5, _format=version,
    ) as p:
        p.stroke((8, 13), (47, 26), color="#9c241a", brush="flat",
                 pressure=.68, body=180, ms=130)
        first = p.stats()
        p.stroke((39, 8), (19, 36), color="#fff1b8", brush="cross",
                 pressure=.66, body=113, ms=122)
        s = p.stats()
        return dict(
            wet_pct=100 * s["wet"] / s["supplied"],
            first_pct=100 * first["wet"] / first["supplied"],
            pickup_pct=100 * s["picked_up"] / s["supplied"],
            first_tool_ul=s["brushes"]["flat"], second_tool_ul=s["brushes"]["cross"],
            balance_ul=s["balance_error"], supply_ul=s["supplied"],
        )


@lru_cache(maxsize=48)
def restrict(n, m):
    """Conservative 1-D cell average operator, m input cells to n output cells."""
    a = np.arange(n + 1) * m
    b = np.arange(m + 1) * n
    return csr_matrix(np.maximum(0, np.minimum(a[1:, None], b[None, 1:])
                                 - np.maximum(a[:-1, None], b[None, :-1])) / m)


def average(z, shape):
    y, x = shape
    return (restrict(x, z.shape[1]) @ (restrict(y, z.shape[0]) @ z).T).T


@dataclass(frozen=True)
class Trial:
    seed: int
    kind: str
    width: float
    body: float
    amount: float
    speed: float
    angle: float
    dx: float
    dy: float
    ground: float
    tooth: float
    pressure: float
    skew: float
    lean: float

    def run(self, scale, version, observe=None):
        """Cross a known one-tube ground, turn back dirty at a different angle."""
        a = radians(self.angle)
        u, v = cos(a), sin(a)

        def at(x, y):
            return 28 + self.dx + u * x - v * y, 26 + self.dy + v * x + u * y

        with Impasto(56, 52, pitch_um=120, paper="#494137",
                     brushes={"test": (self.width, self.kind), "bed": (9, "hog")},
                     scale=scale, seed=self.seed, tooth=self.tooth, grind_um=0,
                     _format=version) as p:
            def volume(tube):
                return np.sum(p.surface(tube), dtype=np.float64) * p.pitch_um**2 / 1e9

            if self.ground:
                p.stroke(at(-1, -19), at(1, 15), brush="bed", color={"blue": 1},
                         pressure=.74, body=self.ground, ms=105)
            if observe:
                observe(p)
            old = p.stats()
            p.stroke(at(-20, 1), at(0, -1.1), at(19, -2), brush="test",
                     pressure=(.39, self.pressure, .67, .25), turn=self.skew, lean=self.lean,
                     color=[{"red": 1}, {"white": 1}], body=self.body, amount=self.amount,
                     ms=4710 / self.speed)
            first = p.stats()
            if observe:
                observe(p)
            blue = old["wet"] - volume("blue")
            z = np.array(p.surface("wet_um")).reshape(p.height, p.width)
            red = np.array(p.surface("red")).reshape(z.shape)
            # One cross-section through the first pull, away from the wet crossing.
            rows, cols = np.indices(z.shape)
            x = (cols + .5) / scale - 28 - self.dx
            y = (rows + .5) / scale - 26 - self.dy
            profile = (abs(x * u + y * v + 11) < 1.5) & (abs(y * u - x * v) < 10)
            p.stroke(at(18, 10), at(3, 9), at(-16, 12), brush="test",
                     turn=(-18, 24), pressure=(.23, .81, .63), ms=4210 / self.speed)
            last = p.stats()
            if observe:
                observe(p)
            large = first["supplied"] - old["supplied"]
            if large <= 0:
                raise ValueError("empty challenge load")
            assert abs(last["balance_error"]) < 1e-5 * last["supplied"] + 1e-8
            pigment = sum(map(volume, ("blue", "red", "white")))
            assert abs(pigment - last["wet"]) < 1e-5 * last["wet"] + 1e-8
            return dict(
                wet_pct=100 * first["wet"] / first["supplied"],
                net_pct=100 * (first["wet"] - old["wet"]) / large,
                second_pct=100 * (last["wet"] - first["wet"]) / large,
                pickup_ul=first["picked_up"] - old["picked_up"], blue_ul=blue,
                blue_after_ul=old["wet"] - volume("blue"),
                held_ul=last["brushes"]["test"], supply_ul=large,
                peak_um=float(z[profile].max()), balance_ul=last["balance_error"],
            ), (z, red, profile)


def samples(seed, count):
    rand = Random(seed)
    g = rand.uniform
    for j in range(count):
        yield Trial(
            rand.randrange(2**31), ("hog", "filbert", "round", "mop", "scumble", "blade", "badger")[j % 7],
            g(4.6, 14.2), g(54, 294), g(.26, 1), 10 ** g(.96, 2.45), g(-180, 180),
            g(-.5, .5), g(-.5, .5), 0 if j % 3 == 0 else g(42, 180), g(0, 1.15), g(.45, .95),
            g(-44, 44), g(-.33, .33),
        )


def challenge(trial, version, scales):
    values = []
    for scale in sorted(scales, reverse=True):
        v, (z, red, profile) = trial.run(scale, version)
        if not values:
            ref, pigment = z, red
        d = average(ref, z.shape)
        c = average(pigment, z.shape)
        err = np.abs(z - d)
        v.update(
            **vars(trial), pitch=120 / scale,
            height_l1=err.sum() / d.sum(), red_l1=np.abs(red - c).sum() / max(1e-9, c.sum()),
            profile_l1=err[profile].sum() / max(1e-9, d[profile].sum()),
            profile_peak_error_um=float(z[profile].max() - d[profile].max()),
        )
        values.append(v)
    return values


def write(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as dest:
        writer = csv.DictWriter(dest, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    method = cli.add_mutually_exclusive_group()
    method.add_argument("--legacy", action="store_true")
    method.add_argument("--version", type=int, choices=(2,3,4))
    cli.add_argument("--out", type=Path, default=Path("work/voice/bench"))
    cli.add_argument("--trials", type=int, default=0)
    cli.add_argument("--seed", type=int, default=72153)
    cli.add_argument("--scales", nargs="+", type=int, default=SCALES)
    args = cli.parse_args()
    v = _V2 if args.legacy else _FORMAT
    if args.version is not None:
        v = f"bristle-impasto-v{args.version}"
    rows = []
    if not args.trials:
        for scale in args.scales:
            group = [dict(seed=s, pitch=120 / scale, **crossing(scale, s, v)) for s in SEEDS]
            rows.extend(group)
            print(120 / scale, mean(r["wet_pct"] for r in group), flush=True)
        write(args.out / ("probe-" + v + ".csv"), rows)
    else:
        for trial in samples(args.seed, args.trials):
            group = challenge(trial, v, args.scales)
            rows.extend(group)
            a = np.array([[r[k] for k in ("wet_pct", "net_pct", "second_pct")] for r in group])
            print(trial.kind, trial.seed, np.round(np.ptp(a, axis=0), 3), flush=True)
        write(args.out / (f"challenge-{args.seed}-" + v + ".csv"), rows)


if __name__ == "__main__":
    main()
