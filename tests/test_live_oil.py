"""Live edits on a single, consistently measured film."""

import json
from math import fsum
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from bristle_paint import Impasto


def held(p, brush, tube):
    return fsum(
        f.core_ul + f.bead_ul + f.foot_ul + f.bridge_ul for f in p.filaments(brush, tube=tube)
    )


def volume(p, tube):
    return fsum(p.surface(tube)) * p.pitch_um**2 / 1e9


class Edge(unittest.TestCase):
    def test_buried_color_resume_on_loaded_edge(self):
        with Impasto(
            48, 37, pitch_um=90, scale=3, seed=193, tooth=0.3, steps=2,
            brushes={"ground": 12, "point": (3, "round"), "steel": (12, "blade")}
        ) as p:
            p.stroke((2, 11), (40, 9), color={"blue": 1}, brush="ground", pressure=0.7)
            p.dry()
            before = p.field()
            p.stroke((15, 10), (20, 10), color={"white": 1}, brush="point", body=370)
            glint = p.field()
            supply = p.stats()["supplied"]
            white = volume(p, "white")
            self.assertGreater(white, 0.0)
            with p.fork() as q, TemporaryDirectory() as d:
                rect = q.dirty_rect()
                with q.trial():
                    lifted = q.skim((11, 10), (25, 10), brush="steel")
                    self.assertGreater(lifted, 0)
                    self.assertEqual(q.field(), before)
                    self.assertAlmostEqual(white, held(q, "steel", "white"), places=8)
                self.assertEqual(rect, q.dirty_rect())
                self.assertEqual(q.stats(), p.stats())
                self.assertEqual(q.filaments("steel"), p.filaments("steel"))
                self.assertEqual(q.field(), glint)
                self.assertEqual(lifted, q.skim((11, 10), (25, 10), brush="steel"))
                save = Path(d) / "held.json"
                q.save(save)
                with Impasto.load(save) as r, p.fork() as s:
                    s.resume(json.loads(save.read_text()))
                    lay = dict(start=(37, 32), end=(32, 27), brush="steel", pressure=0.7, lean=0.3)
                    placed = q.lay(**lay)
                    self.assertGreater(placed, 0)
                    self.assertLess(placed, lifted)
                    for other in (r, s):
                        self.assertEqual(other.lay(**lay), placed)
                        self.assertEqual(other.stats(), q.stats())
                        self.assertEqual(other.field(), q.field())
                        self.assertEqual(other.filaments("steel"), q.filaments("steel"))
                    self.assertEqual(supply, q.stats()["supplied"])
                    self.assertAlmostEqual(white, volume(q, "white") + held(q, "steel", "white"), places=7)
                    self.assertLess(abs(q.stats()["balance_error"]), 1e-6)
                    q.wipe("steel")
                    self.assertEqual(0, q.lay(**lay))
                    self.assertIsNone(q.dirty_rect())
            self.assertEqual(p.field(), glint)

    def test_order_and_board(self):
        with Impasto(
            55, 40, pitch_um=100, scale=2, steps=0, board=(46, 24), tooth=0, grind_um=0,
            brushes={"b": (7, "blade"), "k": (3, "blade")}
        ) as p:
            p.select("board")
            for x, tube in ((9, "blue"), (21, "red")):
                p.wipe("b")
                p.stroke((x, 1), (x, 21), brush="b", color={tube: 1}, body=130, pressure=0.9)
            moved = p.skim((-16, 11), (53, 11), brush="k")
            self.assertAlmostEqual(moved, p.stats()["brushes"]["k"], places=8)
            p.select("canvas")
            p.lay((1, 33), (53, 33), brush="k")
            # Red was the last gathered. It reaches the fresh mark first.
            def centroid(tube):
                row = p.surface(tube)
                return fsum(v * (j % p.width) for j, v in enumerate(row)) / fsum(row)

            self.assertLess(centroid("red") + 5, centroid("blue"))
            self.assertLess(abs(p.stats()["balance_error"]), 1e-6)
            with Impasto.replay(p.journal()) as q:
                self.assertEqual(p.field(), q.field())
                self.assertEqual(p.stats(), q.stats())

    def test_partial_coverage_clearance_and_angles(self):
        with Impasto(
            36, 32, pitch_um=90, scale=1, steps=0, brushes={"base": (13, "blade"), "k": (2.5, "blade")}
        ) as p:
            p.stroke((2, 15), (33, 15), color={"red": 1}, brush="base", pressure=0.8, body=200)
            original = p.surface("wet_um")
            before = p.field()
            supplied = p.stats()["supplied"]
            with p.trial():
                p.skim((10.75, 15), (19.5, 15), brush="k", clearance_um=11)
                for i, h in enumerate(p.surface("wet_um")):
                    y, x = divmod(i, p.width)
                    fx = max(0, min(x + 1, 19.5) - max(x, 10.75))
                    fy = max(0, min(y + 1, 16.25) - max(y, 13.75))
                    expected = original[i] - fx * fy * max(0, original[i] - 11)
                    self.assertAlmostEqual(h, expected, delta=0.0001)
            for dx, dy in ((13, -4), (-2, 10), (0, 8), (-12, -6), (5, 5), (9.3, 13.2)):
                a, b = (18.2 - dx, 15.1 - dy), (18.2 + dx, 15.1 + dy)
                with p.trial():
                    q = p.skim(a, b, brush="k")
                    self.assertGreater(q, 0)
                    expected = p.surface("wet_um")
                    self.assertAlmostEqual(p.stats()["brushes"]["k"], q, places=8)
                    rect = p.dirty_rect()
                    after = p.field()
                    x, y, w, h = rect
                    patch = p.field(rect)
                    self.assertEqual(p.surface(crop=rect), patch[4::5])
                    rebuilt = before[:]
                    for j in range(h):
                        i = ((y + j) * p.width + x) * 5
                        rebuilt[i : i + 5 * w] = patch[j * w * 5 : (j + 1) * w * 5]
                    self.assertEqual(rebuilt, after)
                    # The same blade can return to a normal loaded stroke.
                    p.stroke((14, 27), (26, 25), brush="k", pressure=0.8)
                    self.assertLess(p.stats()["brushes"]["k"], q)
                    self.assertEqual(p.stats()["supplied"], supplied)
                with p.trial():
                    self.assertAlmostEqual(q, p.skim(b, a, brush="k"), places=9)
                    self.assertEqual(expected, p.surface("wet_um"))
            with self.assertRaises(ValueError):
                p.skim(a, a, brush="k")
            with self.assertRaises(ValueError):
                p.lay(a, b, brush="k", pressure=2)
            self.assertEqual(before, p.field())


class Windows(unittest.TestCase):
    def test_dirty_passes_cross_both_ways(self):
        tools = {"b": (9, "filbert"), "s": (4, "blade"), "cold": 18}
        with Impasto(93, 57, pitch_um=111, scale=3, brushes=tools, steps=3, board=(21, 16)) as p:
            p.stroke((18, 16), (66, 28), color={"blue": 1}, brush="cold", body=115)
            p.stroke((9, 37), (47, 13), color={"yellow": 1}, brush="b", body=104)
            a = p.window((20, 11, 25, 29))
            b = p.window((38, 18, 34, 30))
            p.select("board")
            with self.assertRaises(RuntimeError):
                a.skim((2, 6), (15, 16), brush="s")
            p.select("canvas")
            with p.fork() as ref:
                # Begin outside one window. Cross a second with the same
                # tuft and return from the opposite side without dipping.
                a.stroke((-15, 9), (17, 7), (51, 13), brush="b", pressure=0.72, scoop=0.67)
                ref.stroke((5, 20), (37, 18), (71, 24), brush="b", pressure=0.72, scoop=0.67)
                self.assertEqual(p.filaments("b"), ref.filaments("b"))
                self.assertGreater(held(p, "b", "blue"), 0)
                self.assertEqual(a.probe((19, 10)), b.probe((1, 3)))
                self.assertEqual(a.field(), ref.field(a.cells))
                b.stroke((42, 7), (8, 4), (-18, 14), brush="b", pressure=0.78)
                ref.stroke((80, 25), (46, 22), (20, 32), brush="b", pressure=0.78)
                self.assertEqual(a.surface("blue"), ref.surface("blue", crop=a.cells))
                self.assertGreater(a.skim((30, 14), (10, 8), brush="s", clearance_um=7), 0)
                ref.skim((50, 25), (30, 19), brush="s", clearance_um=7)
                self.assertGreater(b.lay((-3, 7), (18, 22), brush="s", lean=-0.24), 0)
                ref.lay((35, 25), (56, 40), brush="s", lean=-0.24)
                # The next stroke physically encounters the displaced film.
                b.stroke((29, 7), (-5, 19), brush="b", feed=0, scoop=1, pressure=0.8)
                ref.stroke((67, 25), (33, 37), brush="b", feed=0, scoop=1, pressure=0.8)
                self.assertEqual(p.stats(), ref.stats())
                self.assertEqual(p.journal(), ref.journal())
                self.assertEqual(p.field(), ref.field())
                self.assertEqual(p.filaments("b"), ref.filaments("b"))
                for azimuth in (25, 205):
                    light = dict(azimuth=azimuth, elevation=7, samples=2, size=(89, 71))
                    self.assertEqual(a.pixels(**light), ref.pixels(crop=a.cells, **light))
                self.assertEqual(p.stats(), ref.stats())
                self.assertEqual(p.journal(), ref.journal())

    def test_silhouette_beyond_crop_and_reversible_lighting(self):
        with Impasto(
            120, 60, pitch_um=35, brushes={"b": (9, "blade")}, tooth=0, grind_um=0, lateral=0
        ) as p:
            patch = p.window((52, 15, 26, 31))
            lamp = dict(azimuth=180, elevation=4, radius=0, fill=0.08, samples=1)
            blank = patch.pixels(**lamp)
            with p.trial():
                # The ridge is entirely to the left of this flat patch.
                patch.stroke((-18, -10), (-18, 39), brush="b", color="#ffc377", pressure=0.8, body=500)
                self.assertEqual(max(patch.surface()), 0)
                self.assertNotEqual(blank, patch.pixels(**lamp))
                with p.plate(patch.cells) as isolated:
                    self.assertEqual(blank, isolated.pixels(**lamp))
                with p.plate() as whole:
                    for azimuth in (0, 180):
                        lighting = dict(lamp, azimuth=azimuth)
                        self.assertEqual(patch.pixels(**lighting), whole.pixels(crop=patch.cells, **lighting))
                    zoom = p.window((44.125, 14.75, 17.125, 9.875))
                    self.assertEqual(zoom.cells, (44, 14, 18, 11))
                    self.assertEqual(
                        zoom.pixels(size=(133, 78), **lamp),
                        whole.pixels(size=(133, 78), crop=(44.125, 14.75, 17.125, 9.875), **lamp),
                    )
            self.assertEqual(blank, patch.pixels(**lamp))

    def test_pages_and_recycled_strata(self):
        with Impasto(
            384, 256, pitch_um=72, scale=2, brushes={"b": 21, "k": (12, "blade")}, lateral=0
        ) as p:
            self.assertEqual(p.storage()["wet_pages"], 0)
            p.stroke((11, 21), (42, 66), color="#e34d34")
            p.dry()
            cold = p.storage()
            self.assertEqual(cold["wet_pages"], 0)
            self.assertGreater(cold["fixed_pages"], 0)
            for c in ("#ff414c", "#0c002a", "#1e8564"):
                p.stroke((31, 14), (40, 53), color=c, body=173, pressure=0.81)
            p.skim((27, 29), (39, 31), brush="k")
            p.stroke((251, 207), (313, 199), color="#11a789")
            before = p.storage()
            self.assertGreater(before["layer_pages"], 0)
            self.assertLess(before["wet_pages"] * before["page_cells"], p.width * p.height / 2)
            original, stats = p.field(), p.stats()
            with p.fork() as q:
                shared = q.storage()
                for group in ("fixed", "wet", "layer"):
                    self.assertEqual(before[group + "_pages"], shared["shared_" + group + "_pages"])
                with q.trial():
                    q.skim((29, 27), (44, 41), brush="k")
                    q.lay((29, 28), (44, 44), brush="k")
                    q.stroke((31, 42), (33, 9), brush="b")
                    self.assertNotEqual(q.field(), original)
                self.assertEqual(q.stats(), stats)
                self.assertEqual(q.field(), original)
                self.assertEqual(q.storage()["shared_bytes"], shared["shared_bytes"])
                q.skim((29, 27), (44, 41), brush="k")
                self.assertLess(q.storage()["shared_wet_pages"], shared["shared_wet_pages"])
                self.assertGreater(q.storage()["shared_wet_pages"], 0)
                q.dry()
                self.assertEqual(q.storage()["layer_pages"], 0)
                self.assertEqual(q.storage()["wet_pages"], 0)
                self.assertEqual(p.field(), original)
            self.assertEqual(p.storage()["shared_bytes"], 0)
            self.assertEqual(p.stats(), stats)


class Restart(unittest.TestCase):
    def test_wet_checkpoint_preserves_each_layer_and_tool(self):
        with Impasto(
            55, 41, pitch_um=86, scale=2, board=(29, 31), brushes={"h": 13, "k": (6, "blade")}, steps=2
        ) as p, TemporaryDirectory() as d:
            p.stroke((3, 11), (51, 23), color="#321837", body=213)
            p.dry()
            p.stroke((26, 5), (19, 35), brush="h", color={"white": 1}, body=232, tack=0.9)
            p.stroke((13, 15), (31, 22), brush="h", color={"blue": 1}, pressure=0.63)
            p.skim((15, 17), (27, 22), brush="k", pressure=0.77)
            p.select("board")
            p.stroke((4, 15), (24, 20), brush="h", pressure=0.56)
            path = Path(d) / "restart.wet"
            with p.trial(), self.assertRaises(ValueError):
                p.checkpoint(path)
            p.checkpoint(path)
            with Impasto.restore(path) as q:
                self.assertEqual(json.loads(json.dumps(p.journal())), json.loads(json.dumps(q.journal())))
                self.assertEqual(p.field(), q.field())
                self.assertEqual(p.stats(), q.stats())
                self.assertEqual(p.dirty_rect(), q.dirty_rect())
                self.assertEqual(p.filaments("h"), q.filaments("h"))
                self.assertEqual(p.filaments("k"), q.filaments("k"))
                for r in (p, q):
                    r.select("canvas")
                with p.plate(spectral=True) as a, q.plate(spectral=True) as b:
                    for xy in [(47, 18), (38, 39), (2, 65), (19, 21)]:
                        self.assertEqual(a.spectrum(*xy), b.spectrum(*xy))
                    self.assertEqual(a.pixels(illuminant=3800), b.pixels(illuminant=3800))
                for r in (p, q):
                    r.lay((41, 35), (31, 31), brush="k")
                    r.stroke((41, 34), (20, 21), brush="h", pressure=0.85, scoop=0.61)
                    r.skim((16, 15), (33, 22), brush="k")
                    r.settle(0.17, 2)
                self.assertEqual(p.stats(), q.stats())
                self.assertEqual(p.field(), q.field())
                self.assertEqual(p.filaments("k"), q.filaments("k"))
            path.write_bytes(path.read_bytes()[:-87])
            with self.assertRaises(ValueError):
                Impasto.restore(path)
