"""Physical tests which do not score rendered pixels."""

import json
from math import fsum
from pathlib import Path
from statistics import mean
from tempfile import TemporaryDirectory
import unittest

from bristle_paint import Impasto


def spread(xs):
    return max(xs) - min(xs)


def crossing(seed, scale):
    with Impasto(
        56, 42, pitch_um=120, paper="#374559", seed=seed, scale=scale,
        brushes={"flat": 11, "cross": (8, "filbert")}, tooth=0, grind_um=0, steps=5,
    ) as p:
        p.stroke((8, 13), (47, 26), color="#9c241a", brush="flat",
                 pressure=.68, body=180, ms=130)
        first = p.stats()
        p.stroke((39, 8), (19, 36), color="#fff1b8", brush="cross",
                 pressure=.66, body=113, ms=122)
        last = p.stats()
        return (
            100 * last["wet"] / last["supplied"],
            100 * first["wet"] / first["supplied"],
            last["supplied"],
            100 * last["picked_up"] / last["supplied"],
            last["brushes"]["flat"], last["brushes"]["cross"], abs(last["balance_error"]),
        )


class Convergence(unittest.TestCase):
    def test_crossing_by_seed_and_in_aggregate(self):
        means = [[] for _ in range(5)]
        for seed in (8741, 2971, 57, 389, 993, 223, 438, 807):
            with self.subTest(seed=seed):
                views = [crossing(seed, s) for s in (1, 2, 4, 8, 15)]
                wet, first, supply, pickup, flat, cross, error = zip(*views)
                for terms, x in zip(means, wet):
                    terms.append(x)
                self.assertLess(max(error), 8.e-6)
                self.assertLess(spread(supply), 5.e-6)
                self.assertLess(spread(first), .01)
                self.assertLess(spread(wet), .15)
                self.assertLess(spread(pickup), .25)
                self.assertLess(spread(flat), .0001)
                self.assertLess(spread(cross), .005)
        self.assertLess(spread(tuple(map(mean, means))), .1)
        # A crossing that deposits no oil is also perfectly invariant.
        self.assertAlmostEqual(mean(means[-1]), 39.4, delta=.2)

    def test_starved_scumbles_on_wet_blue(self):
        # A trace of warm oil may pick up a hundred times its own volume.
        # Keep the denominator, old blue and spatial residuals separate.
        from contextlib import redirect_stdout
        from io import StringIO

        from experiments.voice.metrology import samples
        from experiments.voice.scumbles import compare

        limits = {
            # supplied nL, first red+white nL, excursion, L1 on panel and in transverse gate, nL
            683037362: (.20334, .02926, .0015, .012, .0024),
            1711725430: (13.995, 1.6232, .065, .43, .034),
        }
        found = set()
        for trial in samples(182770, 63):
            if trial.seed not in limits:
                continue
            found.add(trial.seed)
            with self.subTest(seed=trial.seed), redirect_stdout(StringIO()):
                supplied, left, excursion, l1, strip = limits[trial.seed]
                rows = list(compare(trial, [1, 2, 4, 8, 15]))
                self.assertAlmostEqual(rows[0]["supply_nl"], supplied, delta=.001)
                self.assertAlmostEqual(rows[0]["charge_nl"], left, delta=excursion / 10)
                self.assertLess(spread([q["charge_nl"] for q in rows]), excursion)
                self.assertLess(spread([q["held_nl"] for q in rows]), 1.9)
                for row in rows:
                    self.assertLess(abs(row["balance_nl"]), .002)
                    self.assertLess(row["charge_l1_nl"], l1)
                    self.assertLess(row["strip_l1_nl"], strip)
                    self.assertGreater(row["carried_nl"], .55 * left)
                    self.assertGreater(row["excavated_nl"], 20)
                    self.assertLess(row["excavated_nl"], 22.2)
                    self.assertLess(row["excavated_l1_nl"], 8)
                    self.assertLess(row["return_blue_l1_nl"], 13.5)
        self.assertEqual(found, set(limits))

    def test_bridge_colour_survives_combing_and_reload(self):
        with Impasto(
            120, 55, pitch_um=120, paper="#645949", brushes={"flat": 15, "cold": 13},
            seed=103, scale=3, tooth=.4, steps=4, grind_um=2,
        ) as p, TemporaryDirectory() as tmp:
            p.stroke((25, 3), (24, 24), brush="cold", pressure=.8, color={"blue": 1}, body=184)
            p.stroke((4, 15), (31, 15), pressure=.53, amount=.35,
                     color={"yellow": 1, "white": 1}, body=88, ms=103, shear=2)
            before = p.filaments(tube="blue")
            self.assertGreater(fsum(t.bridge_ul for t in before), 0.)
            held = p.stats()["brushes"]["flat"]
            storage = Path(tmp) / "tuft.wet"
            p.checkpoint(storage)
            with Impasto.restore(storage) as separated, p.fork() as check:
                self.assertEqual(separated.filaments(tube="blue"), before)
                for q in (separated, check):
                    q.comb()
                    self.assertAlmostEqual(q.stats()["brushes"]["flat"], held, delta=1e-6)
                    self.assertEqual(fsum(t.bridge_ul for t in q.filaments()), 0.)
                for q in (p, separated, check):
                    q.stroke((4, 40), (45, 40), (69, 39), (114, 40),
                             pressure=(.31, .42, .55, .7, .65, .39), turn=(0, 0, 3, 67, 25, 0), ms=350)
                    self.assertLess(abs(q.stats()["balance_error"]), 1e-5)
                self.assertEqual(check.surface("blue"), separated.surface("blue"))
                self.assertEqual(check.filaments(), separated.filaments())

                def tail(q):
                    area = (72 * q.scale, 29 * q.scale, 48 * q.scale, 26 * q.scale)
                    return fsum(q.surface("blue", crop=area)) * q.pitch_um ** 2 / 1e6

                self.assertGreater(tail(p), .5)
                self.assertGreater(abs(tail(p) - tail(separated)), .1)

    def test_station_and_swept_histories_keep_their_contact_law(self):
        results = []
        for version in ("bristle-impasto-v3", "bristle-impasto-v4"):
            with Impasto(38, 23, pitch_um=86, scale=3, seed=899,
                         brushes={"flat": 8}, _format=version) as p, TemporaryDirectory() as tmp:
                p.stroke((2, 5), (33, 14), color={"red": 1}, pressure=.73)
                p.stroke((15, 2), (17, 22), color={"blue": 1}, pressure=.64)
                with Impasto.replay(p.journal()) as q:
                    self.assertEqual(q.field(), p.field())
                path = Path(tmp) / "panel.wet"
                p.checkpoint(path)
                with Impasto.restore(path) as q:
                    for work in (p, q):
                        work.stroke((13, 21), (7, 2), pressure=.62)
                    self.assertEqual(json.dumps(q.journal(), sort_keys=True), json.dumps(p.journal(), sort_keys=True))
                    self.assertEqual(q.surface("red"), p.surface("red"))
                    self.assertEqual(q.filaments(), p.filaments())
                results.append(p.surface("red"))
        self.assertNotEqual(*results)

