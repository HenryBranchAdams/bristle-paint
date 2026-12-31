from bristle_paint import Impasto
from bristle_paint.impasto import HEADS
from pathlib import Path
from random import Random
from hashlib import sha256
from time import perf_counter
import sys
from itertools import islice

r = Random(7168)
t = perf_counter()


def stamp(q):
    digest = sha256()
    for k in ["wet_um", "top_um", "structure", "yield_integral", "colorant_um", "cobalt", "lead"]:
        digest.update(q.surface(k))
    with q.plate(spectral=True) as l:
        for key in ("red", "green", "blue", "alpha", "green_length_um"):
            digest.update(l.surface(key))
    return digest.hexdigest()


def sweep(q):
    for j in range(r.randint(1, 5)):
        b = r.choice(HEADS)
        if r.random() < 0.3:
            q.wipe(b, r.random())
        if r.random() < 0.4:
            q.dip(("zinc", "lead", "cobalt"), brush=b, folds=r.randint(0, 5), span=(r.random() * 0.2, 0.9))
        pts = [(r.uniform(-15, q.width + 16), r.uniform(-7, q.height + 6)) for i in range(r.randint(2, 5))]
        cols = r.choice([None, {"viridian": 0.35, "lead": 1}, ("lead", "chrome", "cochineal")])
        q.stroke(
            *pts,
            brush=b,
            color=cols,
            pressure=(r.random(), 0.93, r.random()),
            turn=r.uniform(-81, 96),
            tack=r.uniform(0, 2),
            shear=r.uniform(0, 2.1),
            scoop=0.4,
            folds=None if cols is None else r.randint(1, 5),
        )
    if r.random() < 0.25:
        q.settle(0.32, 4)


def test(palette="revigo"):
    with Impasto(
        113, 89, brushes={h: (r.uniform(11, 38), h) for h in HEADS}, pitch_um=43, board=(83, 73), palette=palette
    ) as p:
        for j in range(14):
            sweep(p)
            if j in (2, 8, 10):
                p.select("board" if p.current == "canvas" else "canvas")
            if j == 5:
                p.dry()
            rec = (p.stats(), p.journal(), stamp(p))
            with p.fork() as q:
                for i in range(3):
                    with p.trial() as a:
                        sweep(a)
                    now = p.stats(), p.journal(), stamp(p)
                    assert rec == now, (j, i, [x == y for x, y in zip(rec, now)])
                state = r.getstate()
                sweep(p)
                r.setstate(state)
                sweep(q)
                assert p.stats() == q.stats(), (p.stats(), q.stats())
                assert stamp(p) == stamp(q)
            print(j, p.revision, round(perf_counter() - t, 2), p.stats()["balance_error"], flush=True)


test()
