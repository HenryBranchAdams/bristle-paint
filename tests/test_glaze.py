"""A filter tints light on the way to the paint and on the way back."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np

from bristle_paint import create, resume
from bristle_paint.engine import DAY, Engine, dry_time
from bristle_paint.film_view import FilmView
from bristle_paint.oil_optics import extract_optical_fields, shade_oil_ggx
from bristle_paint.material_grid import regrid
from bristle_paint.painting import open_painting, render, studio_document
from bristle_paint.relief_replay import capture
from bristle_paint.journal import Painting


def ground():
    return studio_document({"canvas": {"width": 74, "height": 68, "paper": "#ffffff"}})


def rgb(engine):
    return np.frombuffer(engine.pixels(albedo=True)[2], np.uint8).reshape(engine.height, engine.width, 3)


class GlazeTest(unittest.TestCase):
    def test_clipped_path_matches_the_same_wash_on_a_larger_panel(self):
        # Translate the small canvas into the larger one. Include repeated
        # points, a turn just outside the edge and a second, capped pass.
        path = [(57.25, 42), (57.25, 42), (80, 68), (61, 69), (63, 53)]
        large = studio_document({"canvas": {"width": 120, "height": 104}})
        with Engine(ground()) as small, Engine(large) as big:
            self.assertEqual(small.glaze_stroke([(-20, 6), (-15, 10)], width_px=12), 0)
            self.assertFalse(any(small.surface("glaze_um")))
            for _ in range(2):
                options = dict(width_px=11.5, color_hex="#458f8e", opacity=.4, cap_um=19)
                count = small.glaze_stroke(path, **options)
                big.glaze_stroke([(x+12, y+8) for x, y in path], **options)
                self.assertGreater(count, 0)
                for field in ("glaze_um", "glaze_abs_r", "glaze_abs_g", "glaze_abs_b"):
                    self.assertEqual(small.surface(field), big.surface(field, (12, 8, 74, 68)))

    def test_oil_glazes_set_locally_after_the_paint_beneath_can_no_longer_move(self):
        doc = ground()
        doc.update(open_seconds=DAY, palette="winton-v1", brushes={"flat": 18})
        doc["wet_rework"].update(pickup_layers="surface", drying_clock="oil")
        with Engine(doc) as e:
            e.apply(dict(op="load", color={"red": 1}, amount=1))
            e.apply(dict(op="stroke", points=[[0, 9, 15, .8, 90], [160, 64, 15, .8, 90]]))
            e.apply(dict(op="glaze", thickness_um=15, color="#28185b", opacity=.72))
            spot = (31, 42, 1, 1)
            initial = e.pixels(spot, albedo=True)
            roughness = e.surface("roughness", spot)[0]
            e.apply(dict(op="wait", seconds=4*DAY))
            self.assertGreater(e.surface("roughness", spot)[0], roughness)
            e.apply(dict(op="glaze", thickness_um=10, color="#521533", opacity=.5,
                         points=[[53, 35], [53, 65]], width=12))
            e.apply(dict(op="wait", seconds=DAY))
            self.assertEqual(e.pixels(spot, albedo=True), initial)
            self.assertEqual(e.surface("glaze_um", spot)[0], 0)
            self.assertEqual(e.surface("glaze_um", (53, 42, 1, 1))[0], 25)
            self.assertGreater(e.surface("mobile", (31, 15, 1, 1))[0], 0)
            self.assertEqual(e.surface("glaze_um", (31, 15, 1, 1))[0], 15)
            e.apply(dict(op="load", color={"white": 1}, amount=1))
            e.apply(dict(op="stroke", points=[[0, 31, 30, .8, 0], [160, 31, 58, .8, 0]]))
            self.assertGreater(rgb(e)[42, 31].min(), 190)
            e.apply(dict(op="wait", seconds=5*DAY))
            self.assertFalse(any(e.surface("glaze_um")))

    def test_dry_keeps_the_glazed_color_under_an_opaque_highlight(self):
        with TemporaryDirectory() as folder:
            journal = Path(folder) / "pond.sqlite"
            with create(journal, 74, 68, brushes={"one": (12, "round-v3")}) as panel:
                panel.stroke((6, 30), (66, 30), color="#d59231", pressure=.8)
                panel.glaze((6, 30), (66, 30), width=27, color="#28185b", opacity=.66)
                engine = panel._session.engine
                tinted = rgb(engine)
                height = engine.surface("free_surface_um")
                panel.dry()
                np.testing.assert_allclose(rgb(engine), tinted, atol=1)
                np.testing.assert_allclose(engine.surface("free_surface_um"), height, atol=.0001)
                self.assertFalse(any(engine.surface("glaze_um")))
                self.assertFalse(any(engine.surface("mobile")))
                self.assertLess(tinted[30, 36].max(), 150)
                panel.stroke((36, 5), (36, 62), color="#ffffff", pressure=.8)
                final = rgb(engine)
                self.assertGreater(final[30, 36].min(), 225)
                np.testing.assert_allclose(final[30, 13], tinted[30, 13], atol=1)
            with resume(journal) as panel:
                np.testing.assert_array_equal(rgb(panel._session.engine), final)

    def test_short_wait_cannot_trap_wet_paint_under_a_glaze(self):
        with Engine(ground()) as e:
            e.apply(dict(op="glaze", thickness_um=15, color="#552283", opacity=.38))
            before = e.stats(), e.pixels()
            for seconds, setting in ((0, True), (60, True), (800, 1), (800, "yes")):
                with self.subTest(seconds=seconds, setting=setting), self.assertRaisesRegex(ValueError, "set_glaze"):
                    e.apply(dict(op="wait", seconds=seconds, set_glaze=setting))
                self.assertEqual((e.stats(), e.pixels()), before)
            e.apply(dict(op="wait", seconds=780))
            self.assertEqual(min(e.surface("glaze_um")), 15.)

    def test_each_dried_wash_retains_more_precision_than_a_print(self):
        # A single faint wash is invisible at eight bits. Together they darken the ground.
        with Engine(ground()) as wet, Engine(ground()) as dry:
            for _ in range(24):
                coat = dict(op="glaze", color="#001934", opacity=.001, thickness_um=1)
                wet.apply(coat)
                dry.apply(coat)
                dry.apply(dict(op="wait", seconds=dry_time(dry.config), set_glaze=True))
            self.assertLess(rgb(wet).max(), 253)
            np.testing.assert_allclose(rgb(dry), rgb(wet), atol=1)

    def test_drying_reaches_paint_moved_during_the_wait(self):
        doc = dict(format="bristle-paint/2", canvas=dict(width=42, height=32, paper="#b59855"),
                   brushes={"b": 7}, open_seconds=60, leveling=dict(capillary_rate=.0002, yield_threshold=.0002))
        with Engine(doc) as wet, Engine(doc) as dry:
            for e in (wet, dry):
                e.apply(dict(op="load", color="#d66734", amount=.88))
                e.apply(dict(op="stroke", points=[[0, 8, 21, .8, 68], [174, 35, 10, .56, 123]]))
                e.apply(dict(op="load", color="#34ae96", amount=.83))
                e.apply(dict(op="stroke", points=[[0, 11, 10, .72, 84], [101, 38, 26, .8, 78]]))
                e.apply(dict(op="glaze", thickness_um=14, color="#324d83", opacity=.75))
                e.apply(dict(op="wait", seconds=780, set_glaze=e is dry))
            self.assertFalse(any(dry.surface("mobile")))
            np.testing.assert_allclose(rgb(dry), rgb(wet), atol=1)

    def test_one_pass_has_one_strength_even_over_a_crossing_or_extra_points(self):
        with Engine(ground()) as e:
            e.apply(dict(op="glaze", region=[0, 0, 2, 2], thickness_um=14, color="#84341a", opacity=.4))
            reference = rgb(e)[0, 0].tolist()
            count = e.glaze_stroke([(10, 34), (42, 34), (62, 34), (37, 34), (37, 54)],
                                   width_px=20, color_hex="#84341a", opacity=.4)
            layer = np.asarray(e.surface("glaze_um")).reshape(e.height, e.width)
            self.assertEqual(layer[34, 37], 14)
            self.assertEqual(layer[34, 52], 14)
            self.assertTrue(0 < layer[29, 37] < 14)
            self.assertEqual(layer[24, 37], 0)
            self.assertEqual(count, np.count_nonzero(layer) - 4)
            self.assertEqual(rgb(e)[34, 37].tolist(), reference)

    def test_a_path_can_be_reopened_repainted_and_sampled_at_another_pitch(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            with create(root/"coat.sqlite", 74, 68, paper="#ffffff") as panel:
                self.assertEqual(panel.glaze((6, 30), (62, 30), width=14, color="#ff0000", opacity=.5), 1)
                panel.render(root/"now.png")
                with panel.fork(root/"cool.sqlite") as child:
                    child.glaze((29, 6), (29, 55), width=8, color="#004080")
                    child.render(root/"cool.png")
            with resume(root/"coat.sqlite") as panel:
                panel.render(root/"later.png")
            self.assertEqual((root/"now.png").read_bytes(), (root/"later.png").read_bytes())
            self.assertNotEqual((root/"now.png").read_bytes(), (root/"cool.png").read_bytes())
            doc = open_painting(root/"coat.sqlite").document
            doc["actions"] *= 2
            fine = regrid(doc, 2)
            self.assertEqual(regrid(fine, 1)["actions"], doc["actions"])
            with Engine(doc) as e, Engine(fine) as f:
                for a, b in zip(doc["actions"], fine["actions"]):
                    e.apply(a)
                    f.apply(b)
                self.assertEqual(rgb(e)[30, 29].tolist(), [255, 71, 71])
                np.testing.assert_array_equal(rgb(e), rgb(f)[::2, ::2])

    def test_reject_malformed_paths_before_touching_the_canvas(self):
        stroke = dict(op="glaze", points=[[1, 1], [32, 28]], width=12, thickness_um=14, opacity=.5, color="#823501")
        with Engine(ground()) as e:
            for change in (dict(width=0), dict(width=float("nan")), dict(points=[]), dict(points=[[1, 1]]),
                           dict(points=[[1, 5], [2, 1, 5]]), dict(points=[[1, 5], [3, float("inf")]]),
                           dict(region=[0, 0, 1, 1]), dict(color="oops"), dict(opacity=1.1)):
                with self.subTest(change=change), self.assertRaises(ValueError):
                    e.apply(dict(stroke, **change))
            with self.assertRaises(ValueError):
                e.apply(dict(op="glaze", width=3, thickness_um=9))
            self.assertFalse(any(e.surface("glaze_um")))

    def test_a_two_pigment_proof_includes_the_color_above_the_paint(self):
        from test_oil_view_exports import PALETTE, blue_dab

        doc = blue_dab()
        doc["actions"].append(dict(op="glaze", thickness_um=15, color="#000000", opacity=.5))
        with Engine(doc) as e:
            view = FilmView(e, PALETTE, doc["actions"], diffuse_crop=e.rectangle())
            for action in doc["actions"][:-1]:
                e.apply(action)
            _, before = view.diffuse_reading()
            e.apply(doc["actions"][-1])
            _, after = view.diffuse_reading()
            np.testing.assert_allclose(after, np.asarray(before) / 4, rtol=1e-6)
            dry = dict(op="wait", seconds=780, set_glaze=True)
            with self.assertRaisesRegex(ValueError, "dried glaze"):
                FilmView(e, PALETTE, [*doc["actions"], dry])
        oil = ground()
        oil["wet_rework"].update(pickup_layers="surface", drying_clock="oil")
        oil["open_seconds"] = DAY
        oil["actions"] = [doc["actions"][-1], dict(op="wait", seconds=6*DAY)]
        with Engine(oil) as e:
            view = FilmView(e, PALETTE, oil["actions"], diffuse_crop=e.rectangle())
            for action in oil["actions"]:
                e.apply(action)
            with self.assertRaisesRegex(ValueError, "dried glaze"):
                view.diffuse_reading()
        with Engine(dict(ground(), oil_film_response="layered-coverage-v1")) as film:
            with self.assertRaisesRegex(ValueError, "oil_film_response"):
                film.apply(dict(dry, seconds=dry_time(film.config)))

    def test_successive_filters_combine_in_linear_light_and_preserve_the_paint(self):
        glaze = dict(op="glaze", region=[20, 9, 40, 38], thickness_um=18, color="#ff0000", opacity=.5)
        with Engine(ground()) as e:
            white = rgb(e)
            base = e.surface("free_surface_um")
            e.apply(dict(glaze, thickness_um=0))
            self.assertEqual(max(e.surface("glaze_abs_g")), 0.)
            np.testing.assert_array_equal(rgb(e), white)
            e.apply(glaze)
            first = rgb(e)
            self.assertEqual(first[20, 30].tolist(), [255, 137, 137])
            self.assertEqual(int((first != white).any(axis=2).sum()), 1520)
            self.assertEqual(e.pixels((29, 20, 1, 1))[2], bytes([255, 137, 137]))
            e.apply(glaze)
            self.assertEqual(rgb(e)[20, 30].tolist(), [255, 71, 71])
            self.assertEqual(e.surface("free_surface_um"), base)

    def test_the_coated_color_does_not_pass_through_the_same_filter_twice_more(self):
        with Engine(ground()) as e:
            # Keep the substrate and its tint in both views. Only the longer,
            # oblique part of the path should darken the second one.
            e.apply(dict(op="glaze", thickness_um=18, color="#ff0000", opacity=.5))
            coated = rgb(e)
            fields = extract_optical_fields(e)
            absorbed = shade_oil_ggx(coated, np.zeros(coated.shape[:2]), 0, 50, **fields)
            straight = shade_oil_ggx(coated, np.zeros(coated.shape[:2]), 0, 50,
                                     roughness=fields["roughness"], glaze_um=fields["glaze_um"])
            self.assertTrue(np.array_equal(absorbed[:, :, 0], straight[:, :, 0]))
            delta = straight[24, 32, 1].item() - absorbed[24, 32, 1].item()
            self.assertGreater(delta, 0)
            self.assertLess(delta, 20)

    def test_glaze_after_the_last_stroke_is_present_in_the_native_capture(self):
        doc = ground()
        doc["actions"] = [dict(op="glaze", region=[12, 6, 48, 52], thickness_um=11, color="#964820", opacity=.5)]
        painting = Painting.from_study(doc, None)
        with TemporaryDirectory() as folder:
            out = Path(folder) / "relief"
            capture(doc, painting.passage(0), out, None, 50)
            frames = json.loads((out / "manifest.json").read_text())["frames"]
            self.assertEqual([f["revision"] for f in frames], [0, 1])
            self.assertNotEqual(frames[0]["albedo_sha256"], frames[1]["albedo_sha256"])
            self.assertEqual(frames[0]["surface_sha256"], frames[1]["surface_sha256"])
            motion = out / "motion"
            render(doc, out / "end.png", motion=motion)
            final = json.loads((motion / "timeline.json").read_text())[-1]
            self.assertEqual(final["revision"], 1)
            self.assertEqual((motion / final["file"]).read_bytes(), (out / "end.png").read_bytes())

    def test_the_same_physical_region_is_coated_on_a_finer_grid(self):
        doc = ground()
        pitch = doc["canvas"]["pixels_per_unit"]
        glaze = dict(op="glaze", region=[11, 5, 13, 22], thickness_um=4)
        doc["actions"] = [glaze, glaze]
        fine = regrid(doc, pitch * 2)
        self.assertEqual([a["region"] for a in fine["actions"]], [[22, 10, 26, 44]] * 2)
        self.assertEqual(regrid(fine, pitch), doc)
        fine["actions"][0]["region"][0] = 23
        with self.assertRaisesRegex(ValueError, "whole cells"):
            regrid(fine, pitch)
