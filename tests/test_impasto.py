"""Physical invariants and round trips on small, fully simulated panels."""

from __future__ import annotations

import copy
from hashlib import sha256
import json
from math import fsum, isfinite, sqrt
from pathlib import Path
import os
import subprocess
import tempfile
import unittest
from zipfile import ZipFile

from bristle_paint import AreaLight, Impasto, Plate, create, pigments
from bristle_paint.impasto import HEADS


class OilFilm(unittest.TestCase):
    def check_volume(self, p):
        stats = p.stats()
        self.assertLess(abs(stats["balance_error"]), max(0.000001, stats["supplied"] * 0.00001))
        self.assertAlmostEqual(stats["held"], sum(stats["brushes"].values()), places=6)
        for plane in ("wet_um", "top_um", "dry_um", "colorant_um", "yield_integral"):
            self.assertTrue(all(isfinite(v) and v >= 0 for v in p.surface(plane)), plane)
        surface = stats["surfaces"][p.current] if "surfaces" in stats else stats
        self.assertAlmostEqual(surface["wet"], fsum(p.surface("wet_um")) * p.pitch_um**2 / 1e9, places=6)

    def test_wrist_turns_independently_and_timing_changes_the_film(self):
        from bristle_paint.impasto import _gesture

        path = [(4, 17), (70, 17)]
        angle = [350, 10, 25, 52, 80]
        timing = [0, 0.36, 0.58, 0.76, 0.89, 0.94, 0.97, 0.99, 1]
        moves = _gesture(path, 200, 0.73, 0, 0, angle, timing)
        self.assertEqual([row[0] for row in moves], [200 * t for t in timing])
        self.assertAlmostEqual(moves[1][4] % 360, 0)
        self.assertEqual([v[4] for v in moves[::2]], angle)
        with Impasto(78, 35, brushes={"h": 21}) as film:
            with self.assertRaises(ValueError):
                film.stroke(*path, brush="h", color="#ff7711", timing=[0, 0.6, 0.4, 1], angle=angle)
            with self.assertRaises(ValueError):
                film.stroke(*path, brush="h", angle=angle, turn=7)
            self.assertEqual(film.revision, 0)
            film.stroke(*path, brush="h", color=["#ff7711", "#321654"], timing=timing, angle=angle)
            angle[0] = 123
            timing[1] = 0.01
            journal = film.journal()
            with Impasto.replay(journal) as again:
                self.assertEqual(film.surface("wet_um"), again.surface("wet_um"))
                self.check_volume(again)
            del journal["actions"][0]["timing"]
            with Impasto.replay(journal) as even:
                self.assertNotEqual(film.surface("wet_um"), even.surface("wet_um"))

    def test_all_heads_cross_pick_up_reuse_and_displace(self):
        for palette in ("studio", "revigo"):
            with (
                self.subTest(palette=palette),
                Impasto(154, 137, brushes={head: (29, head) for head in HEADS}, palette=palette) as p,
            ):
                colors = ({"red": 1, "yellow": 2}, "#235466") if palette == "studio" else ("lead", "prussian")
                for i, head in enumerate(HEADS):
                    p.stroke(
                        (-15, 10 + i * 16),
                        (68, 77),
                        (170, 110 - i * 14),
                        brush=head,
                        color=colors,
                        body=162,
                        pressure=(0.3, 0.81, 0.73, 0.18),
                        turn=(18, -32),
                        lean=(-0.5, 0.1),
                        medium=0.2,
                    )
                    p.wipe(head, 0.35)
                    p.stroke((140, 32), (60, 94), (54, 140), brush=head)
                    self.check_volume(p)
                self.assertGreater(p.stats()["picked_up"], 0)
                self.assertGreater(p.stats()["displaced"], 0)
                for head in HEADS:
                    p.wipe(head)
                self.assertEqual(p.stats()["held"], 0)
                self.check_volume(p)

    def test_flick_drops_leave_brush_and_cross_edge(self):
        with Impasto(
            156,
            130,
            pitch_um=79,
            palette="revigo",
            seed=301,
            brushes={"tip": 71, "knife": (42, "blade")},
            board=(51, 37),
        ) as p:
            p.stroke((11, 53), (84, 77), (128, 58), color="prussian", body=121)
            p.wipe()
            p.dip(("vermilion", "lead"), body=172, folds=2)
            before, bed = p.stats(), p.surface()
            with self.assertRaises(ValueError):
                p.flick(75, 40, brush="knife")
            with self.assertRaises(ValueError):
                p.flick(45, 69, pulse_ms=0)
            for speed in (0.0, 0.5, 5.0, 8.0):
                with p.trial():
                    count = p.flick(64, 66, speed_m_s=speed, height_mm=3, tilt=33, spread=19)
                    now = p.stats()
                    self.check_volume(p)
                    self.assertEqual(now["supplied"], before["supplied"])
                    if speed <= 0.5:
                        self.assertEqual(count, 0)
                        self.assertEqual(now, before)
                    else:
                        self.assertGreater(count, 0)
                        self.assertGreater(now["wet"], before["wet"])
                        if speed == 5:
                            small = now["held"]
                        else:
                            self.assertLess(now["held"], small)
                            final = now, p.surface()
                self.assertEqual(before, p.stats())
                self.assertEqual(bed, p.surface())
            p.flick(64, 66, speed_m_s=8, height_mm=3, tilt=33, spread=19)
            self.assertEqual((p.stats(), p.surface()), final)
            before = p.stats()
            p.select("board")
            p.flick(-300, 10, speed_m_s=7, height_mm=2)
            now = p.stats()
            self.assertGreater(now["missed"], before["missed"])
            self.assertEqual(now["wet"], before["wet"])
            self.check_volume(p)
            p.select("canvas")
            p.stroke((121, 91), (67, 69), (14, 15))
            self.check_volume(p)
            with Impasto.replay(p.journal()) as q:
                self.assertEqual(p.stats(), q.stats())
                self.assertEqual(p.surface(), q.surface())
                self.assertEqual(p.surface("vermilion"), q.surface("vermilion"))
            with p.detail((53, 38, 52, 58), scale=2, halo_um=820) as plate:
                self.assertGreater(max(plate.surface("free_surface_um")), 20)

    def test_thin_grids_and_partial_charges(self):
        for w, h in ((1, 21), (23, 1), (1, 1)):
            with Impasto(w, h, tooth=0, brushes={"b": 7}, pitch_um=12) as p:
                p.dip("#e33731", span=(0, 0.46))
                p.dip("#00265c", span=(0.46, 1))
                p.stroke((-1, -1), (w + 1, h + 1), pressure=0.8)
                p.settle()
                self.check_volume(p)
                with p.plate() as relief:
                    self.assertEqual(len(relief.pixels(tilt=74, aa=2)[2]), w * h * 3)

    def test_arrest_and_mass_across_yield_stresses(self):
        def fraction(yield_pa):
            with Impasto(132, 72, tooth=0.3, steps=0, palette="revigo", grind_um=0, brushes={"hog": 32}) as p:
                p.stroke(
                    (8, 35),
                    (32, 36),
                    (123, 32),
                    pressure=(0.25, 0.82, 0.3),
                    color=dict(zinc=2, vermilion=1),
                    body=180,
                    yield_pa=yield_pa,
                )

                def energy():
                    a = p.surface()
                    return sqrt(fsum((a[i] - a[i - p.width]) ** 2 for i in range(p.width, len(a))))

                before = energy()
                wet = p.surface("wet_um")
                p.settle(0)
                self.assertEqual(wet, p.surface("wet_um"))
                p.settle(0.4, 16)
                self.check_volume(p)
                return energy() / before

        self.assertLess(fraction(24), 0.7)
        self.assertGreater(fraction(4000), 0.75)

    def test_subnormal_thinning_never_turns_exposed_ground_black(self):
        # The pressure solve can leave a virtually empty meniscus on
        # bare linen. Squaring that depth used to contaminate adjacent
        # columns with a nonfinite lateral mean free path.
        with Impasto(325, 175, pitch_um=32, paper="#c5b899", brushes={"h186": 186}, seed=35, steps=4) as p:
            p.stroke(
                (-42, 132),
                (191, 64),
                (362, 20),
                pressure=(0.65, 0.84, 0.43),
                turn=(-5, 16, 9),
                lean=-0.2,
                body=57,
                yield_pa=95,
                medium=0.11,
                color=("#ddeac5", "#dae5f6"),
                amount=0.88,
            )
            p.dry()
            p.stroke((30, 90), (140, 50), (295, 133), color="#f9e2ae", body=139)
            with p.plate() as s:
                for channel in ("red", "green", "blue"):
                    self.assertTrue(all(isfinite(v) and v > 0.05 for v in s.surface(channel)))

    def test_granulation_reassigns_real_constituents_and_preserves_totals(self):
        def sample(grind):
            with Impasto(
                99, 75, pitch_um=13, tooth=0, grind_um=grind, palette="revigo", brushes={"f": 39}
            ) as p:
                p.stroke((-8, 34), (75, 37), (117, 46), pressure=0.74, color={"viridian": 0.9, "lead": 0.6})
                self.check_volume(p)
                return list(map(p.surface, ("wet_um", "viridian", "lead", "yield_integral")))

        flat = sample(0)
        grain = sample(8)
        for a, b in zip(flat, grain, strict=True):
            self.assertNotEqual(a, b)
            self.assertAlmostEqual(fsum(a) / fsum(b), 1, places=6)
        for h, v, z in zip(*grain[:3], strict=True):
            self.assertGreaterEqual(h + 0.0001, 0.25 * (v + z))

    def test_dry_interface_retains_color_and_depth_and_blocks_a_scrape(self):
        with Impasto(147, 99, palette="revigo", brushes={"h": 35, "steel": (61, "blade")}) as p:
            p.stroke((5, 19), (145, 84), brush="h", color=("vermilion", "lead"))
            before = p.surface()
            with p.plate(spectral=True) as s:
                reflectance = s.spectrum(72, 48)
            p.dry()
            self.assertEqual(max(p.surface("wet_um")), 0)
            self.assertEqual(before, p.surface())
            with p.plate(spectral=True) as s:
                for u, v in zip(reflectance, s.spectrum(72, 48), strict=True):
                    self.assertLess(abs(u - v), 4 / 65535)
            p.stroke((99, 12), (68, 88), brush="steel", pressure=0.94)
            self.assertEqual(before, p.surface())
            self.assertEqual(p.stats()["brushes"]["steel"], 0)
            self.check_volume(p)

    def test_spectrum_of_layer_matches_independent_finite_slab(self):
        with Impasto(191, 93, palette="revigo", tooth=0, grind_um=0, lateral=0, brushes={"b": 49}) as p:
            recipe = {"lead": 7, "eosin_wax": 8}
            p.stroke((10, 51), (160, 45), color=recipe, pressure=0.8, medium=0.33, body=92)
            h = p.surface("wet_um")
            with p.plate(spectral=True) as plate:
                for x, y in ((94, 45), (160, 48), (34, 36)):
                    depth = h[y * p.width + x]
                    self.assertGreater(depth, 0)
                    expected = pigments.spectrum(recipe, body=depth, paper="#ddd0b6", medium=0.33)
                    actual = plate.spectrum(x, y)
                    self.assertLess(max(abs(a - b) for a, b in zip(expected, actual, strict=True)), 0.00003)

    def test_lateral_exchange_is_spectral_and_read_only(self):
        with Impasto(174, 92, palette="revigo", pitch_um=18, brushes={"b": 60}) as p:
            p.stroke((8, 41), (169, 38), pressure=0.7, color=("lead", "cobalt"))
            inventory = p.stats()
            with (
                p.plate(spectral=True, lateral=0) as isolated,
                p.plate(spectral=True, lateral=0.55) as coupled,
            ):
                self.assertEqual(isolated.surface(), coupled.surface())
                self.assertNotEqual(isolated.pixels(samples=0), coupled.pixels(samples=0))
                self.assertEqual(isolated.spectrum(0, 90), coupled.spectrum(0, 90))
            self.assertEqual(p.stats(), inventory)

    def test_shear_recovery_and_time_on_the_board(self):
        options = dict(
            board=(35, 31),
            thixotropy=0.91,
            recovery_s=1.3,
            steps=0,
            grind_um=0,
            brushes={"flat": 37, "point": (27, "filbert")},
            viscosity_pa_s=38,
        )
        with Impasto(113, 71, **options) as panel:
            panel.stroke((0, 33), (123, 36), pressure=0.75, color="#da4717", body=260, yield_pa=1750)
            source = panel.surface("wet_um")
            i = source.index(max(source))
            broken = panel.surface("structure")[i]
            self.assertLess(broken, 0.5)
            with panel.fork() as waited:
                waited.select("board")
                waited.settle(8.0)
                waited.select("canvas")
                self.assertEqual(waited.surface("wet_um"), source)
                self.assertGreater(waited.surface("structure")[i], 0.99)
                self.assertGreater(waited.surface("yield_pa")[i], panel.surface("yield_pa")[i])
                for p in panel, waited:
                    p.stroke((60, 2), (61, 69), brush="point", shear=0.52, pressure=0.42, feed=0)
                    self.check_volume(p)
                self.assertGreater(panel.stats()["picked_up"], waited.stats()["picked_up"])

    def test_native_dispersion_reciprocity_and_visibility(self):
        source = Path(__file__).parent / "fixtures/impasto_invariants.cpp"
        with tempfile.TemporaryDirectory() as tmp:
            binary = Path(tmp) / "invariants"
            subprocess.run(
                [
                    os.environ.get("CXX", "c++"),
                    "-std=c++17",
                    "-ffp-contract=off",
                    "-O3",
                    "-pthread",
                    str(source),
                    "-o",
                    str(binary),
                ],
                check=True,
            )
            subprocess.run([str(binary)], check=True)

    def test_partial_mixtures_have_ordered_depth_and_replay(self):
        for palette, tube, mix in [
            ("studio", "red", {"red": 3, "white": 2}),
            ("revigo", "lead", {"lead": 5, "viridian": 4}),
        ]:
            with self.subTest(palette=palette), Impasto(239, 93, palette=palette, brushes={"h": 37}) as p:
                with p.fork() as q:
                    for panel, count in [(p, 1), (q, 16)]:
                        panel.stroke((12, 38), (116, 50), (214, 39), color=mix, folds=count, pressure=0.69)
                        panel.stroke((180, 64), (119, 59), (51, 65), turn=-16)
                        self.check_volume(panel)
                    self.assertNotEqual(p.surface(tube), q.surface(tube))
                    self.assertAlmostEqual(p.stats()["supplied"], q.stats()["supplied"], places=6)
                p.dip(["#a88b5b", "#743214"], parts=[2, 3], folds=3, span=(0.17, 0.93))
                p.stroke((152, 28), (57, 69), turn=44)
                self.check_volume(p)
                with Impasto.replay(p.journal()) as r:
                    self.assertEqual(p.surface(tube), r.surface(tube))
                    self.assertEqual(p.stats(), r.stats())
                for options in [
                    dict(folds=-1),
                    dict(parts=[1]),
                    dict(folds=2, parts=[0]),
                    dict(folds=0, parts=[1, 2]),
                    dict(folds=17),
                ]:
                    with self.assertRaises(ValueError):
                        p.dip(mix, **options)


class Records(unittest.TestCase):
    def test_crop_and_whole_canvas_refinement_preserve_physical_edges(self):
        with Impasto(67, 56, pitch_um=140, steps=1, palette="revigo", brushes={"b": 14}) as p:
            p.stroke((-30, 28), (24, 38), (86, 41), color=("cobalt", "lead"), pressure=0.73)
            p.dry()
            p.stroke((18, 76), (13, 16), (45, -19), pressure=0.58, color="vermilion")
            before = p.stats()
            with p.plate((4, 6, 43, 29)) as cut, p.plate() as full:
                heights = full.surface()
                self.assertEqual(
                    list(cut.surface()), [heights[i * 67 + j] for i in range(6, 35) for j in range(4, 47)]
                )
            with p.detail((0, 0, 67, 56), scale=2) as q, Impasto.replay(p.journal(), scale=2) as fine:
                with fine.plate(spectral=True) as ref:
                    self.assertEqual(q.pitch_um, 70)
                    self.assertEqual(q.surface(), ref.surface())
                    self.assertEqual(q.pixels(samples=0), ref.pixels(samples=0))
            self.assertEqual(p.stats(), before)
        with Impasto.refine(p.journal(), (2, 4, 31, 25), scale=1, at=1) as q:
            self.assertEqual((q.width, q.height), (31, 25))
        for box, s in [((-1, 5, 5, 9), 3), ((0, 3, 5, 54), 3), ((17, 8, 5, 8), 1.5)]:
            with self.assertRaises(ValueError):
                p.detail(box, scale=s)

    def test_incoming_brush_preserves_palette_and_exterior_pickups(self):
        with Impasto(
            124, 48, pitch_um=119, steps=2, brushes={"f": 18, "k": (17, "blade")}, board=(53, 48)
        ) as p:
            p.select("board")
            p.stroke((18, 4), (23, 41), brush="k", color="#045898", body=520, pressure=0.52)
            p.stroke((7, 20), (34, 18), brush="f", pressure=0.82, feed=0, scoop=1)
            p.select("canvas")
            p.stroke((3, 40), (5, 7), brush="k", pressure=0.41, color="#c33b21", body=271)
            p.stroke((2, 18), (96, 29), (128, 12), pressure=0.65, brush="f")
            p.select("board")
            box = (55, 9, 44, 32)
            with p.detail(box, scale=3) as q, Impasto.replay(p.journal(), scale=3) as fine:
                fine.select("canvas")
                with fine.plate(tuple(v * 3 for v in box)) as ref:
                    rgb = q.pixels(samples=0)[2]
                    target = ref.pixels(samples=0)[2]
                    self.assertGreater(max(q.surface()), 24)
                    self.assertLess(min(rgb[::3]), 150)
                    self.assertLess(fsum(abs(a - b) for a, b in zip(rgb, target, strict=True)) / len(rgb), 20)
            self.assertEqual(p.current, "board")

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)

    def test_equivalent_pose_sampling_and_v1_replay(self):
        def motion(p, turn, timing):
            p.stroke((10, 20), (88, 20), pressure=0.75, color="#aa1122", ms=200, turn=turn, timing=timing)
            return p.surface("wet_um"), p.stats()["held"]

        with Impasto(100, 40, brushes={"b": 17}) as a, a.fork() as b:
            ref = motion(a, [33, -21], None)
            self.assertEqual(ref, motion(b, [33, 6, -21], [i / 100 for i in range(101)]))
            with a.detail((0, 0, 100, 40), scale=2) as x, b.detail((0, 0, 100, 40), scale=2) as y:
                self.assertEqual(x.surface(), y.surface())
            earlier = dict(b.journal(), format="bristle-impasto-v1")
            with Impasto.replay(earlier) as old, old.fork() as branch:
                self.assertEqual(branch.journal(), earlier)
                self.assertNotEqual(old.surface("wet_um"), ref[0])

    def test_zero_drop_flick_retains_local_pickup(self):
        with Impasto(
            100, 60, brushes={"b": 14, "k": (18, "blade")}, tooth=0, steps=0, grind_um=0
        ) as p:
            p.stroke((16, 6), (16, 54), brush="k", pressure=0.8, body=500, color="#cc1122")
            p.stroke((4, 30), (30, 30), brush="b", pressure=0.85, feed=0, scoop=1)
            self.assertEqual(p.flick(40, 25, brush="b", speed_m_s=0), 0)
            p.stroke((54, 30), (90, 30), brush="b", pressure=0.7)
            with p.detail((0, 0, 100, 60), scale=4) as tile, Impasto.replay(p.journal(), scale=4) as full:
                with full.plate() as reference:
                    self.assertEqual(tile.surface(), reference.surface())

    def test_flick_debits_fine_brush(self):
        with Impasto(64, 48, brushes={"b": 12}, steps=0) as p:
            p._nest((0, 0, 64, 48), 3, 0)
            p.dip("#abcdef", body=400)
            before = p.stats()["held"], p._tile.stats()["held"]
            self.assertGreater(p.flick(32, 24, speed_m_s=10), 0)
            loss = before[0] - p.stats()["held"]
            self.assertGreater(loss, 0)
            self.assertAlmostEqual(loss, before[1] - p._tile.stats()["held"], delta=loss * 0.001)

    def test_plate_range_checked_before_replace(self):
        path = self.path / "tall.plate"
        # Keep the original four-pass fixture. The finite-width toes of
        # the new brush make lower peaks on this half-micron grid.
        for version, passes in (("bristle-impasto-v2", 4), ("bristle-impasto-v3", 6), ("bristle-impasto-v4", 6)):
            with (
                self.subTest(version=version),
                Impasto(10, 6, scale=20, pitch_um=10, steps=0, tooth=0, brushes={"b": 4}, _format=version) as p,
            ):
                with p.plate() as initial:
                    initial.save(path)
                before = path.read_bytes()
                for _ in range(passes):
                    p.stroke((1, 3), (9, 3), body=2000, color="#ff1100", pressure=1, feed=3, shear=0)
                with p.plate() as s, self.assertRaisesRegex(ValueError, "invalid material"):
                    self.assertGreater(max(s.surface("elevation")), 1e5)
                    s.save(path)
                self.assertEqual(path.read_bytes(), before)

    def test_cropped_optical_fields_match_across_tiles(self):
        with Impasto(189, 162, brushes={"b": 16}, pitch_um=30) as p:
            p.stroke((3, 6), (178, 157), color="#1459aa", body=240)
            for lateral in (0, 0.32):
                with p.plate(lateral=lateral, spectral=True) as full:
                    for box in [(124, 127, 21, 20), (13, 11, 176, 151)]:
                        x, y, w, h = box
                        with p.plate(box, lateral=lateral, spectral=True) as cut:
                            for field in ("red", "green", "blue", "alpha", "elevation"):
                                a = full.surface(field)
                                expected = [
                                    a[j * p.width + i] for j in range(y, y + h) for i in range(x, x + w)
                                ]
                                self.assertEqual(list(cut.surface(field)), expected)
                            for i, j in [(0, 0), (12, 10), (w - 1, h - 1)]:
                                self.assertEqual(cut.spectrum(i, j), full.spectrum(x + i, y + j))

    def test_editable_history_partial_replay_and_physical_resampling(self):
        with Impasto(103, 95, palette="revigo", brushes={"point": (14, "round")}) as p:
            p.dip("minium", span=(0, 0.5))
            recipe = {"viridian": 1, "lead": 0.5}
            p.stroke((6, 45), (50, 52), (100, 38), color=(recipe, "#274966"))
            recipe["lead"] = 1000
            partial = p.surface()
            p.wipe("point", 0.5)
            p.brush("flat", 21)
            p.settle(0.13)
            p.dry()
            p.stroke((85, 6), (55, 88), color="emerald")
            self.assertEqual(p.revision, 6)
            path = self.path / "record.json"
            p.save(path)
            with Impasto.load(path, at=2) as q:
                self.assertEqual(partial, q.surface())
            with Impasto.load(path) as q:
                self.assertEqual(p.surface(), q.surface())
                self.assertEqual(p.stats(), q.stats())
            journal = p.journal()
            self.assertTrue(isinstance(journal["actions"][1]["color"][1], dict))
            journal["actions"][1]["color"][0]["lead"] = 4
            self.assertEqual(p.journal()["actions"][1]["color"][0]["lead"], 0.5)
            with Impasto.replay(journal, scale=2, at=2) as q:
                self.assertEqual(2 * p.width, q.width)
                self.assertEqual(p.pitch_um, q.pitch_um * 2)
                self.assertGreater(max(q.surface()), 0)

    def test_branch_preserves_buried_coats_and_charged_brush(self):
        with Impasto(112, 128, board=(85, 84), brushes={"h": 24}) as p:
            p.select("board")
            p.stroke((6, 34), (70, 41), color="#55a165", body=320)
            p.wipe()
            p.stroke((76, 41), (4, 38), pressure=0.9, feed=0, scoop=1)
            p.select("canvas")
            for i in range(4):
                p.stroke((7 + i * 13, 9), (68 + i * 11, 93), (23, 66 + i * 4), pressure=0.72)
            with p.fork() as q:
                self.assertEqual(p.journal(), q.journal())
                self.assertEqual(p.stats(), q.stats())
                q.stroke((48, 15), (39, 97))
                self.assertNotEqual(p.surface(), q.surface())
                p.stroke((48, 15), (39, 97))
                self.assertEqual(p.surface(), q.surface())
                q.select("board")
                q.dry()
                p.select("board")
                self.assertGreater(max(p.surface("wet_um")), 0)

    def test_scooped_board_material_crosses_panels_without_new_supply(self):
        with Impasto(
            159,
            114,
            board=(92, 87),
            pitch_um=47,
            palette="revigo",
            brushes={"blade": (46, "blade"), "tip": (24, "filbert")},
        ) as p:
            p.select("board")
            self.assertEqual((p.width, p.height), (92, 87))
            p.stroke((12, 28), (71, 22), brush="blade", color="minium", body=460)
            p.stroke((8, 68), (83, 61), brush="blade", color="cobalt", body=411)
            before = p.stats()
            p.stroke((29, 13), (47, 47), (34, 82), pressure=0.87, brush="tip", scoop=1, feed=0, shear=2.0)
            now = p.stats()
            self.assertGreater(now["brushes"]["tip"], 0.01)
            self.assertAlmostEqual(before["wet"] - now["wet"], now["brushes"]["tip"], places=5)
            p.select("canvas")
            self.assertEqual(max(p.surface("wet_um")), 0)
            p.stroke((14, 16), (82, 56), (148, 37), pressure=0.78, brush="tip")
            final = p.stats()
            self.assertEqual(before["supplied"], final["supplied"])
            self.assertGreater(final["surfaces"]["canvas"]["wet"], 0)
            self.assertLess(abs(final["balance_error"]), 0.00001)
            self.assertGreater(max(p.surface("minium")), 0)
            self.assertGreater(max(p.surface("cobalt")), 0)
            with Impasto.replay(p.journal()) as q:
                self.assertEqual(final, q.stats())
                self.assertEqual(p.surface(), q.surface())
                p.select("board")
                q.select("board")
                self.assertEqual(p.surface(), q.surface())

    def test_archive_and_frozen_oblique_or_spectral_observations(self):
        for palette in ("studio", "revigo"):
            with self.subTest(palette=palette), Impasto(162, 128, palette=palette, brushes={"b": 52}) as p:
                p.stroke((34, 22), (51, 119), color="#cf2040", body=220)
                p.stroke((113, 58), (20, 84), color="#f4d787")
                s = p.plate(spectral=True)
                p.dry()
            with s:
                path = self.path / "test.plate"
                s.save(path)
                with Plate.load(path) as q:
                    self.assertEqual(s.surface(), q.surface())
                    self.assertEqual(s.surface("alpha"), q.surface("alpha"))
                    self.assertEqual(s.spectrum(60, 78), q.spectrum(60, 78))
                    self.assertNotEqual(q.pixels(illuminant=2700), q.pixels())
                    self.assertNotEqual(q.pixels(azimuth=0), q.pixels(azimuth=180))
                    for options in (
                        dict(samples=0),
                        dict(tilt=58, bearing=104, aa=2, illuminant=3320),
                        dict(illuminant=[0.5] * 13 + [1] * 18, crop=(36, 31, 55, 41), size=(63, 47)),
                    ):
                        self.assertEqual(s.pixels(**options), q.pixels(**options))
            with self.assertRaises(RuntimeError):
                s.pixels()

    def test_area_emitters_diffusion_and_lens_sampling(self):
        with Impasto(87, 74, tooth=0.4, pitch_um=17, brushes={"b": 24}, palette="revigo") as p:
            p.stroke((-3, 1), (62, 73), color=("cochineal", "lead"), pressure=0.82, body=225)
            with p.plate(spectral=True) as s:
                self.assertTrue(s.scattering)
                lengths = s.surface("red_length_um")
                self.assertGreater(max(lengths), 0)
                self.assertNotEqual(lengths, s.surface("green_length_um"))
                lamps = [
                    AreaLight(264, 23, 400, 158, 192, panes=(2, 3), bar_mm=11, illuminant=3000),
                    AreaLight(86, 42, 216, 97, 28, power=0.3, illuminant=8000),
                ]
                settings = dict(
                    lights=lamps,
                    tilt=41,
                    bearing=87,
                    camera_mm=41,
                    aperture_mm=1.8,
                    samples=13,
                    seed=89,
                    bounces=2,
                    size=(68, 46),
                )
                a = s.pixels(**settings)
                self.assertNotEqual(a, s.pixels(**settings, subsurface=0))
                self.assertNotEqual(a, s.pixels(**dict(settings, seed=91)))
                self.assertNotEqual(a, s.pixels(**dict(settings, bounces=0)))
                s.save(self.path / "studio.plate")
                with Plate.load(self.path / "studio.plate") as copy:
                    self.assertEqual(copy.pixels(**settings), a)
                    self.assertEqual(copy.surface("red_length_um"), lengths)
            p.dry()
            with p.plate() as s:
                self.assertEqual(s.surface("red_length_um"), lengths)
                with self.assertRaises(ValueError):
                    s.pixels(lights=lamps)
                with self.assertRaises(ValueError):
                    s.pixels(lights=[AreaLight(width_mm=20, panes=(3, 2), bar_mm=14)])
                with self.assertRaises(ValueError):
                    s.pixels(lights=[], aperture_mm=2.0)

    def test_window_normalization_on_uniform_card(self):
        with Impasto(8, 9, paper="#707070", tooth=0) as p, p.plate() as s:

            def expose(lights):
                return list(s.pixels(lights=lights, gloss=0, fill=0, samples=256, bounces=0, size=(1, 1))[2])

            base = expose([AreaLight(elevation=88, width_mm=1, height_mm=1)])
            test = expose([AreaLight(elevation=79, panes=(2, 3), bar_mm=22)])
            self.assertTrue(all(abs(x - y) <= 1 for x, y in zip(base, test, strict=True)))
            self.assertTrue(all(104 < value < 120 for value in base))
            self.assertEqual(expose([]), [0, 0, 0])

    def test_corrupt_and_unsafe_inputs(self):
        with Impasto(18, 20) as p:
            with self.assertRaises(TypeError):
                copy.copy(p)
            with self.assertRaises(TypeError):
                p.brushes["flat"] = 17
            with self.assertRaises(AttributeError):
                p.width = 19
            with self.assertRaises(ValueError):
                p.stroke((1, 2), (3, 4), color="#123456", shear=float("nan"))
            self.assertEqual(p.revision, 0)
            self.assertEqual(p.stats()["supplied"], 0)
            with p.plate() as s:
                with self.assertRaises(ValueError):
                    s.pixels(illuminant=6500)
                with self.assertRaises(ValueError):
                    s.pixels(tilt=90)
                path = self.path / "good.plate"
                s.save(path)
            bad = self.path / "bad.plate"
            with ZipFile(path) as source, ZipFile(bad, "w") as dest:
                for item in source.namelist():
                    data = source.read(item)
                    dest.writestr(item, b"\xff" * len(data) if item == "elevation.f32" else data)
            with self.assertRaises(ValueError):
                Plate.load(bad)
            invalid = p.journal()
            invalid["actions"].append({"op": "close"})
            with self.assertRaises(ValueError):
                Impasto.replay(invalid)

    def test_legacy_journal_without_modifying_it(self):
        path = self.path / "old.sqlite"
        with create(path, 102, 85, brushes={"flat": 17}) as p:
            p.stroke((5, 5), (98, 76), color="#352127")
            before = p.revision
            rect = (4, 4, 73, 62)
            with p.plate(rect) as s:
                self.assertFalse(s.spectral)
                self.assertEqual(s.pixels(samples=0), p._session.engine.pixels(rect, albedo=True))
                self.assertEqual(p.revision, before)
                with self.assertRaises(ValueError):
                    s.save(path)


class Pigments(unittest.TestCase):
    def test_committed_data_and_ground_limit(self):
        source = Path(__file__).parent
        data = json.loads((source.parent / "bristle_paint/materials/revigo.json").read_text(encoding="utf-8"))
        for filename, digest in data["inputs"].items():
            self.assertEqual(sha256((source / "fixtures/revigo" / filename).read_bytes()).hexdigest(), digest)
        self.assertEqual(set(data["paints"]), set(pigments.TUBES))
        for tube in pigments.TUBES:
            self.assertEqual(pigments.swatch(tube, medium=1, paper="#2a7184"), "#2a7184")
            s = pigments.spectrum(tube, specular=True)
            self.assertEqual(len(s), 31)
            self.assertTrue(all(0.04 <= r <= 1 for r in s), tube)

    def test_inverse_mixture_sparsity_and_palette_restriction(self):
        for color in ("#34445a", "#8c4239", "#336868", "#635332"):
            recipe = pigments.match(color, cover=0.42)
            self.assertLessEqual(len(recipe), 4)
            self.assertAlmostEqual(sum(recipe.values()), 1)
            match = pigments.swatch(recipe, paper="#ddd0b6")
            self.assertLess(
                max(
                    abs(a - b)
                    for a, b in zip(bytes.fromhex(color[1:]), bytes.fromhex(match[1:]), strict=True)
                ),
                9,
            )
        self.assertEqual(pigments.match("#ffffcc", tubes=("lead",)), {"lead": 1.0})
        with self.assertRaises(ValueError):
            pigments.match("#dddddd", tubes=())
