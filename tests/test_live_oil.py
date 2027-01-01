"""Live edits on a single, consistently measured film."""

import json
import os
import sys
from math import fsum
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile, ZIP_STORED

from bristle_paint import Impasto
from bristle_paint.plate import Plate


def held(p, brush, tube):
    return fsum(
        f.core_ul + f.bead_ul + f.foot_ul + f.bridge_ul for f in p.filaments(brush, tube=tube)
    )


def volume(p, tube):
    return fsum(p.surface(tube)) * p.pitch_um**2 / 1e9


class Edge(unittest.TestCase):
    def test_observe_without_restarting_steel(self):
        with Impasto(
            117, 96, pitch_um=40, scale=2, steps=3,
            brushes={"p": 9, "k": (5, "blade")},
        ) as p:
            p.stroke((51, 60), (89, 62), color={"white": 1}, brush="p", pressure=.65)
            with p.fork() as q:
                for op, y in (("skim", 60), ("lay", 75)):
                    frames = []

                    def witness(index, frames=frames):
                        self.assertEqual(index, len(frames) + 1)
                        self.assertLess(abs(q.stats()["balance_error"]), 1e-6)
                        self.assertEqual(len(q.field()), 5 * q.width * q.height)
                        self.assertEqual(len(q.surface("white")), q.width * q.height)
                        with q.plate(crop=(10, 10, 12, 12)):
                            pass
                        sun = dict(azimuth=20 if index % 2 else 200, elevation=8, radius=2, fill=.31,
                                   tilt=18, bearing=53, samples=2, size=(96, 82))
                        with q.plate(lateral=0) as whole:
                            self.assertEqual(q.pixels(lateral=0, **sun), whole.pixels(**sun))
                        with self.assertRaises(RuntimeError):
                            q.close()
                        with self.assertRaises(RuntimeError):
                            q.wipe("k")
                        with self.assertRaises(RuntimeError):
                            q.fork()
                        with self.assertRaises(RuntimeError), q.trial():
                            pass
                        frames.append((held(q, "k", "white"), q.dirty_rect(), q._view))

                    options = dict(start=(51, y), end=(89, y + 2), brush="k", pressure=.86)
                    moved = getattr(q, op)(**options, frames=11, observe=witness)
                    self.assertEqual(moved, getattr(p, op)(**options))
                    self.assertEqual(len(frames), 11)
                    self.assertEqual(frames[-1][1], q.dirty_rect())
                    self.assertIs(q._view, frames[-1][2])
                    self.assertEqual(q.pixels(lateral=0, samples=1), p.pixels(lateral=0, samples=1))
                    self.assertNotEqual(frames[0][0], frames[-1][0])
                    stock = [f[0] for f in frames]
                    self.assertEqual(stock, sorted(stock, reverse=(op == "lay")))
                    self.assertEqual(q.journal(), p.journal())
                    self.assertEqual(q.stats(), p.stats())
                    self.assertEqual(q.filaments("k"), p.filaments("k"))
                    self.assertEqual(q.field(), p.field())
                # A failed camera must still leave a replayable gesture.
                with self.assertRaises(ZeroDivisionError):
                    q.skim(**options, frames=5, observe=lambda i: 1 / (i - 2))
                p.skim(**options)
                self.assertIsNone(q._view)
                self.assertEqual(q.field(), p.field())
                self.assertEqual(q.journal(), p.journal())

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
    def test_observe_replay_and_cancel(self):
        opened = []

        class Observable(Impasto):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, **kwargs)
                opened.append(self)

        with Impasto(39, 34, pitch_um=75, brushes={"p": 8, "k": (6, "blade")}) as p:
            p.stroke((4, 13), (35, 21), brush="p", color={"white": 1})
            p.skim((15, 11), (16, 24), brush="k")
            p.lay((25, 29), (33, 28), brush="k")
            source = p.journal()
            counts = []

            def cancel(index):
                counts.append(index)
                if index == 2:
                    raise InterruptedError("cancel")

            with self.assertRaises(InterruptedError):
                Observable.replay(source, observe=cancel)
            self.assertEqual(counts, [1, 2])
            with self.assertRaises(RuntimeError):
                opened[0].field()
            counts.clear()
            with Impasto.replay(source, at=2, observe=counts.append) as q:
                self.assertEqual(counts, [1, 2])
                q.resume(source)
                self.assertEqual(q.stats(), p.stats())
                self.assertEqual(q.field(), p.field())
            counts.clear()
            with Impasto.replay(source, observe=counts.append) as q:
                self.assertEqual(counts, [1, 2, 3])
                self.assertEqual(q.journal(), p.journal())
                self.assertEqual(q.field(), p.field())

    def test_comb_immediately_after_reopen(self):
        with Impasto(37, 27, scale=2, pitch_um=90, brushes={"h": 14}) as p, TemporaryDirectory() as d:
            p.stroke((2, 10), (27, 17), color="#ffffff", pressure=0.6)
            self.assertGreater(sum(t.bridge_ul for t in p.filaments()), 0)
            path = Path(d) / "wet.wet"
            p.checkpoint(path)
            with Impasto.restore(path) as q:
                p.comb()
                q.comb()
                self.assertEqual(p.filaments(), q.filaments())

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
            p.checkpoint(path, compress=False)
            with ZipFile(path) as saved, Impasto.restore(path) as q:
                self.assertTrue(all(f.compress_type == ZIP_STORED for f in saved.infolist()))
                self.assertEqual(p.field(), q.field())
                self.assertEqual(p.stats(), q.stats())
                self.assertEqual(p.filaments("k"), q.filaments("k"))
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


class Counterproof(unittest.TestCase):
    def test_board_bidirectional_and_ghost(self):
        with Impasto(
            107, 58, pitch_um=93, scale=2, board=(45, 44), board_tooth=0.77, board_paper="#ffe7cd",
            brushes={"h": 14, "r": (6, "round")}, steps=3,
        ) as p, TemporaryDirectory() as directory:
            crop = (4, 5, 38, 40)
            p.stroke((7, 11), (18, 28), (30, 7), color={"blue": 1}, pressure=0.72, body=204)
            initial = p.stats()
            image = p.field()
            blue = volume(p, "blue")
            tool = p.filaments("h")
            dry = p.press(crop, gap_um=6000)
            self.assertEqual(dry["to_board"], 0)
            self.assertEqual(image, p.field())
            self.assertIsNone(p.dirty_rect())
            with p.trial():
                light = p.press(crop, at=(3, 3), pressure=0.22)
                self.assertGreater(light["to_board"], 0)
                self.assertGreater(light["contact_mm2"], 0)
                self.assertEqual(light["to_canvas"], 0)
            self.assertEqual(initial, p.stats())
            self.assertEqual(image, p.field())
            p.select("board")
            self.assertEqual(max(p.surface("wet_um")), 0)
            self.assertEqual(p.dirty_rect(), None)
            p.stroke((4, 30), (29, 17), brush="r", color={"red": 1}, body=136)
            red = volume(p, "red")
            p.select("canvas")
            old = p.stats()
            mark = p.press(crop, at=(3, 3), pressure=0.72, peel=47)
            self.assertGreater(mark["to_board"], light["to_board"])
            self.assertGreater(mark["contact_mm2"], light["contact_mm2"])
            self.assertLess(mark["gap_um"], light["gap_um"])
            self.assertGreater(mark["to_canvas"], 0)
            self.assertGreater(mark["squeezed"], 0)
            self.assertGreater(mark["drawn"], 0)
            self.assertEqual(p.filaments("h"), tool)
            after = p.stats()
            self.assertEqual(old["supplied"], after["supplied"])
            self.assertAlmostEqual(after["wet"], old["wet"], places=6)
            increase = after["surfaces"]["board"]["wet"] - old["surfaces"]["board"]["wet"]
            self.assertAlmostEqual(increase, mark["to_board"] - mark["to_canvas"], places=6)
            red2, blue2 = volume(p, "red"), volume(p, "blue")
            self.assertGreater(red2, 0)
            p.select("board")
            self.assertLess(blue2, blue)
            self.assertAlmostEqual(blue, blue2 + volume(p, "blue"), places=6)
            self.assertAlmostEqual(red, red2 + volume(p, "red"), places=6)
            p.select("canvas")
            path = Path(directory) / "print.wet"
            p.checkpoint(path)
            with Impasto.restore(path) as saved, Impasto.replay(p.journal()) as same:
                def ghost(q):
                    return q.press((63, 5, 38, 40), at=(3, 3), peel=127)

                second = ghost(p)
                self.assertGreater(second["to_canvas"], 0)
                self.assertEqual(second["to_board"], 0)
                self.assertLess(second["to_canvas"], mark["to_board"])
                for q in (same, saved):
                    self.assertEqual(ghost(q), second)
                    self.assertEqual(p.stats(), q.stats())
                    self.assertEqual(q.field(), p.field())
                    self.assertEqual(q.pixels(lateral=0, samples=1), p.pixels(lateral=0, samples=1))

    def test_fold_mirrors_and_touches_only_the_registered_regions(self):
        with Impasto(
            74, 64, pitch_um=77, scale=2, brushes={"b": (7, "blade")}, tooth=0.2, lateral=0
        ) as p:
            p.stroke((7, 6), (15, 9), brush="b", color={"yellow": 1}, pressure=0.87, body=200)
            rect = (2, 2, 31, 27)
            target = (38, 33)
            with self.assertRaises(ValueError):
                p.fold(rect, at=(30, 24))
            with self.assertRaises(ValueError):
                p.fold(rect, at=target, axis="z")
            volume0 = p.stats()["wet"]
            original = p.field()
            heights = []
            for axis in ("x", "y"):
                with p.trial():
                    transfer = p.fold(rect, at=target, axis=axis)
                    self.assertEqual(transfer["to_source"], 0)
                    self.assertGreater(transfer["to_target"], 0)
                    self.assertAlmostEqual(volume0, p.stats()["wet"], places=7)
                    image = p.field()
                    for j in range(p.width * p.height):
                        x, y = j % p.width // 2, j // p.width // 2
                        if not ((2 <= x < 33 and 2 <= y < 29) or (38 <= x < 69 and 33 <= y < 60)):
                            self.assertEqual(original[j * 5 : j * 5 + 5], image[j * 5 : j * 5 + 5])
                    dst = p.surface("wet_um", crop=(76, 66, 62, 54))
                    x = fsum((j % 62) * v for j, v in enumerate(dst)) / fsum(dst)
                    y = fsum((j // 62) * v for j, v in enumerate(dst)) / fsum(dst)
                    self.assertEqual(x > 31, axis == "x")
                    self.assertEqual(y > 27, axis == "y")
                    heights.append(dst)
                self.assertEqual(p.field(), original)
            with p.trial():
                p.fold(rect, at=target, axis="y", peel=180)
                self.assertNotEqual(heights[1], p.surface("wet_um", crop=(76, 66, 62, 54)))
            p.fold(rect, at=target)
            with Impasto.replay(p.journal()) as replay:
                self.assertEqual(replay.surface(), p.surface())
                self.assertEqual(replay.stats(), p.stats())


class LargePanel(unittest.TestCase):
    def test_sparse_panel_above_old_limit(self):
        with Impasto(800, 1000, scale=8, pitch_um=52, tooth=0, lateral=0,
                     steps=1, brushes={"s": (3, "round"), "k": (2, "blade")}) as p:
            self.assertEqual((p.width, p.height, p.pitch_um), (6400, 8000, 6.5))
            self.assertEqual(p.storage()["wet_pages"], 0)
            eye = p.window((365, 348, 6, 9))
            cuff = p.window((511, 842, 9, 7))
            eye.stroke((-1, 3.7), (7, 5), color={"white": 1}, brush="s", pressure=.8)
            baseline = eye.field()
            self.assertGreater(eye.skim((3, -1), (3, 11), brush="k"), 0)
            self.assertNotEqual(eye.field(), baseline)
            self.assertGreater(cuff.lay((1, 2), (7, 6), brush="k"), 0)
            self.assertGreater(sum(cuff.surface("white")), 0)
            self.assertLess(p.storage()["wet_pages"], 2000)
        with self.assertRaises(ValueError):
            Impasto(1025, 1024, scale=8, tooth=0)

    def test_spectral_plate_streams_large_members(self):
        # Exercise the ZIP64 threshold on a small real archive.
        with TemporaryDirectory() as scratch, Impasto(41, 32, brushes={"b": 5}) as p:
            p.stroke((7, 13), (31, 24), color="#922344")
            with p.plate(spectral=True) as plate:
                target = Path(scratch) / "spectrum.zip"
                with patch("zipfile.ZIP64_LIMIT", 16000):
                    plate.save(target)
                with ZipFile(target) as archive:
                    stream = archive.getinfo("spectrum.u16")
                    self.assertEqual(stream.file_size, 41 * 32 * 62)
                    self.assertGreaterEqual(stream.extract_version, 45)
                with Plate.load(target) as reopened:
                    self.assertEqual(plate.pixels(illuminant=5100), reopened.pixels(illuminant=5100))


class ColdStorage(unittest.TestCase):
    def test_cold_page_rollback_restart_and_reuse(self):
        """A tube crossing metamer oil, free-list reuse, and a non-full last page."""
        with TemporaryDirectory() as scratch:
            with patch.dict(os.environ, BRISTLE_PAINT_SCRATCH=scratch):
                with Impasto(103, 79, pitch_um=47, tooth=.32, lateral=0,
                             brushes={"b": 15, "k": (11, "blade")}) as p:
                    for color in ("#7b4c21", {"white": .7, "blue": .3}, "#d98a26", "#29293b"):
                        p.stroke((11, 54), (46, 34), (93, 39), color=color,
                                 brush="b", pressure=.77, body=127)
                    expected, chalk = p.field(), p.surface("white")
                    self.assertGreater(sum(chalk), 0)
                    self.assertGreater(p.storage()["layer_pages"], 0)
                    if sys.platform.startswith("linux"):
                        self.assertGreater(p.storage()["scratch_bytes"], 0)
                    with p.trial():
                        p.skim((43, 17), (43, 51), brush="k")
                        p.lay((84, 57), (35, 69), brush="k")
                        p.stroke((42, 43), (52, 35), brush="b", color="#698879")
                        self.assertNotEqual(chalk, p.surface("white"))
                    self.assertEqual(expected, p.field())
                    self.assertEqual(chalk, p.surface("white"))
                    with p.fork() as child:
                        p.dry()
                        self.assertEqual(p.storage()["scratch_bytes"], 0)
                        self.assertEqual(expected, child.field())
                        path = Path(scratch) / "charged.wet"
                        child.checkpoint(path)
                        with Impasto.restore(path) as q:
                            for r in (child, q):
                                r.skim((48, 24), (48, 48), brush="k")
                                r.lay((42, 47), (68, 61), brush="k")
                                r.dry()
                                r.stroke((23, 37), (76, 48), color="#413531", brush="b")
                            self.assertEqual(child.field(), q.field())
                            self.assertEqual(child.stats(), q.stats())
                            journal = child.journal()
                            image = child.field()
            self.assertEqual(list(Path(scratch).iterdir()), [path])
            with patch.dict(os.environ, BRISTLE_PAINT_SCRATCH=""):
                with Impasto.replay(journal) as resident:
                    self.assertEqual(image, resident.field())
                    self.assertEqual(resident.storage()["scratch_bytes"], 0)

    def test_scratch_stripe_does_not_cut_the_drying_or_the_light(self):
        # The final partial page and y=522 cross storage batches.
        with TemporaryDirectory() as scratch:
            with patch.dict(os.environ, BRISTLE_PAINT_SCRATCH=scratch):
                with Impasto(1003, 531, pitch_um=47, tooth=0, lateral=0,
                             brushes={"b": 12}, steps=2) as p:
                    p.stroke((962, 503), (951, 529), color="#851002")
                    p.stroke((928, 522), (999, 524), color="#f9bd31", pressure=.91)
                    full = p.field(lateral=.13)
                    patch_field = p.field((935, 511, 64, 19), lateral=.13)
                    for j in range(19):
                        i = ((511 + j) * 1003 + 935) * 5
                        self.assertEqual(full[i:i + 320], patch_field[j * 320:(j + 1) * 320])
                    p.dry()
                    p.stroke((998, 530), (963, 519), color="#063395")
                    journal = p.journal()
                    field = p.field()
                    del full
            with patch.dict(os.environ, BRISTLE_PAINT_SCRATCH=""):
                with Impasto.replay(journal) as resident:
                    self.assertEqual(field, resident.field())


class SpringKnife(unittest.TestCase):
    def test_rolling_contact_restarts_charged(self):
        with Impasto(
            143, 100, pitch_um=42, scale=2, seed=99, steps=2, lateral=0,
            brushes={"s": (12, "spring"), "flat": 26, "old": (12, "blade")},
        ) as p, TemporaryDirectory() as t:
            p.stroke((8, 28), (135, 32), color={"white": 1}, brush="flat", pressure=.93, body=210)
            initial = volume(p, "white")
            state = p.field()
            start = p.stats()
            pressure = [.28, .99, .87, .52]
            cut = dict(brush="s", pressure=pressure, lean=(.62, -.57), clearance_um=(10, 3, 7))
            with self.assertRaises(ValueError):
                p.skim((1, 2), (3, 4), brush="s", pressure=[1])
            with self.assertRaises(ValueError):
                p.lay((1, 2), (3, 4), brush="s", lean=[0, 2])
            with self.assertRaises(ValueError):
                p.lay((1, 2), (3, 4), brush="old", pressure=pressure)
            with p.trial():
                expected = p.skim((20, 28), (118, 31), **cut)
                goal = p.field()
            self.assertEqual(state, p.field())
            self.assertEqual(p.stats(), start)
            frames = []
            got = p.skim((20, 28), (118, 31), **cut, frames=9, observe=frames.append)
            self.assertEqual(frames, list(range(1, 10)))
            self.assertEqual(expected, got)
            self.assertEqual(goal, p.field())
            self.assertGreater(got, 0)
            self.assertGreater(p.stats()["displaced"], start["displaced"])
            self.assertAlmostEqual(got, held(p, "s", None), places=6)
            self.assertAlmostEqual(initial, volume(p, "white") + held(p, "s", "white"), places=6)
            pressure[0] = 1
            self.assertEqual(p.journal()["actions"][-1]["pressure"][0], .28)
            path = Path(t) / "rolled.wet"
            p.checkpoint(path)
            with Impasto.restore(path) as q:
                for r in (p, q):
                    laid = r.lay((14, 71), (105, 86), brush="s", pressure=(.6, 1, .84), lean=(-.6, .67))
                    self.assertGreater(laid, 0)
                    self.assertEqual(r.stats()["supplied"], start["supplied"])
                    self.assertAlmostEqual(initial, volume(r, "white") + held(r, "s", "white"), places=6)
                self.assertEqual(p.field(), q.field())
                self.assertEqual(p.filaments("s"), q.filaments("s"))
                with Impasto.replay(json.loads(json.dumps(q.journal()))) as replay:
                    self.assertEqual(replay.field(), q.field())
                    self.assertEqual(replay.stats(), q.stats())

    def test_light_knife_rides_the_crests(self):
        with Impasto(
            140, 100, pitch_um=40, scale=2, tooth=.54, lateral=0, steps=2,
            paper="#152a38", seed=629, brushes={"ridge": (6, "filbert")},
        ) as p:
            for i, x in enumerate((19, 33, 47, 57, 72, 89, 105, 121)):
                p.stroke((x + 6, 8), (x - 3, 69), (x - 1, 94), brush="ridge",
                         color="#344355", pressure=(.52, .9, .67), body=218 + 16 * i, ms=124)
            p.dry()
            crop = (58, 20, 164, 156)
            h = p.surface(crop=crop)
            high = sorted(h)[3 * len(h) // 4]
            fractions, stock = [], []
            for head, pressure in (("blade", .22), ("spring", .22), ("spring", .92)):
                with p.fork() as q:
                    q.brush("toe", 82, head)
                    q.dip({"white": 1}, brush="toe", amount=.016, body=105)
                    stock.append(held(q, "toe", "white"))
                    q.lay((70, 10), (70, 88), brush="toe", pressure=pressure, ms=128)
                    trace = q.surface("white", crop=crop)
                    crest = fsum(v for v, z in zip(trace, h, strict=True) if z >= high)
                    fractions.append(crest / fsum(trace))
            self.assertEqual(stock[0], stock[1])
            self.assertEqual(stock[1], stock[2])
            classic, light, hard = fractions
            self.assertGreater(light, .7)
            self.assertGreater(light - classic, .35)
            self.assertGreater(light - hard, .25)
