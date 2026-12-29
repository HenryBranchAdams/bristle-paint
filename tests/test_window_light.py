"""The studio window illuminates the same paint, including at cropped edges."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from bristle_paint import create, resume
from bristle_paint.engine import ENGINE_ID, Engine, default_surface_light, window_light
from bristle_paint.film_view import turned_light
from bristle_paint.material_grid import regrid
from bristle_paint.painting import open_painting, render, studio_document, validate_saved_setup


def study():
    doc = studio_document(dict(canvas=dict(width=108, height=64, paper="#807463"), brushes={"flat": 34}))
    doc["canvas"]["light"] = window_light()
    doc["actions"] = [
        dict(op="load", color="#291831", amount=1),
        dict(op="stroke", points=[[0, 8, 39, .8, 79], [280, 98, 26, .75, 96]]),
    ]
    return doc


class WindowLight(unittest.TestCase):
    def test_ground_has_tooth_only_when_lit_and_reacts_to_the_lamp(self):
        with Engine(study()) as e:
            blank = e.pixels(albedo=True)
            lamp = window_light()
            self.assertNotEqual(blank, e.pixels())
            self.assertEqual(blank, e.pixels(light=dict(lamp, ground_gain=0)))
            self.assertEqual(blank, e.pixels(light=default_surface_light(oil=True)))
            self.assertEqual(e.pixels(), e.pixels(light=turned_light(lamp, 360)))
            self.assertNotEqual(e.pixels(), e.pixels(light=turned_light(lamp, 180)))
            self.assertEqual(lamp, window_light())

    def test_crops_match_full_print_across_scan_and_canvas_boundaries(self):
        doc = regrid(study(), 8)
        with Engine(doc) as e:
            for action in doc["actions"]:
                e.apply(action)
            lamp = turned_light(window_light(), 117)
            width, height, full = e.pixels(light=lamp)
            for x, y, w, h in [(0, 0, 1, 1), (1, 1, 1, height-2), (3, 13, 51, 41),
                               (width-57, height-25, 57, 25)]:
                crop = (x, y, w, h)
                patch = b"".join(full[3*(j*width+x):3*(j*width+x+w)] for j in range(y, y+h))
                self.assertEqual(e.pixels(crop, light=lamp)[2], patch)
                self.assertEqual(e.illuminate(e.pixels(crop, albedo=True)[2], lamp, crop), patch)

    def test_extreme_angles_keep_flat_paint_neutral_and_preserve_channel_order(self):
        doc = study()
        with Engine(doc) as e:
            lamp = dict(window_light(), ground_gain=0)
            del lamp["cast_shadow"]
            # Test lighting in isolation with a known pigment under every ridge.
            red = bytes((254, 24, 3)) * (e.width * e.height)
            for angle in (0, 90):
                self.assertEqual(red, e.illuminate(red, dict(lamp, elevation_deg=angle)))
            for action in doc["actions"]:
                e.apply(action)
            for angle in (0, .01, 89.99, 90):
                light = dict(lamp, elevation_deg=angle, slope_gain=32, wet_depth_um=.01)
                lit = e.illuminate(red, light)
                self.assertNotEqual(lit, red)
                self.assertTrue(all(r >= g >= b for r, g, b in zip(lit[::3], lit[1::3], lit[2::3])))
                self.assertGreater(min(lit[::3]), 0)
                self.assertLess(max(lit[2::3]), 255)

    def test_clear_oil_can_change_reflections_without_recoloring_the_paint(self):
        doc = study()
        with Engine(doc) as e:
            for action in doc["actions"]:
                e.apply(action)
            e.apply(dict(op="wait", seconds=600))
            pigment = e.pixels(albedo=True)
            heights = e.surface("amount")
            dry = e.pixels()
            e.glaze_stroke([(5, 38), (99, 26)], width_px=22, thickness_um=9)
            self.assertEqual(pigment, e.pixels(albedo=True))
            self.assertEqual(heights, e.surface("amount"))
            self.assertNotEqual(dry, e.pixels())

    def test_gloss_ages_while_the_print_leaves_paint_untouched(self):
        doc = study()
        with Engine(doc) as e:
            for action in doc["actions"]:
                e.apply(action)
            raw = e.pixels(albedo=True)
            fields = {key: e.surface(key) for key in ("amount", "wetness", "roughness", "ground_um")}
            stats = e.stats()
            lamp = window_light()
            del lamp["cast_shadow"]
            wet = e.pixels(light=lamp)
            self.assertEqual(raw, e.pixels(light=dict(lamp, ambient=1)))
            self.assertEqual(raw, e.pixels(light=dict(lamp, slope_gain=0)))
            self.assertEqual(wet[2], e.illuminate(raw[2], lamp))
            self.assertEqual(stats, e.stats())
            for key, values in fields.items():
                self.assertEqual(values, e.surface(key))
            self.assertIsNotNone(e.oil_roughness())
            e.apply(dict(op="wait", seconds=300))
            set_print = e.pixels(light=lamp)
            self.assertNotEqual(wet, set_print)
            self.assertEqual(raw, e.pixels(albedo=True))
            self.assertEqual(fields["amount"], e.surface("amount"))
            self.assertGreater(sum(e.surface("roughness")), sum(fields["roughness"]))

    def test_clock_and_saved_engine_must_support_the_lamp(self):
        doc = study()
        validate_saved_setup(doc, ENGINE_ID)
        previous = "1071cff784fd157aed836c6ad1c343d4b9372419cb28a6eb5e1c3a31e26ffee0"
        with self.assertRaisesRegex(ValueError, "oil-relief-v3"):
            validate_saved_setup(doc, previous)
        doc["wet_rework"]["drying_clock"] = "deposition"
        with self.assertRaisesRegex(ValueError, "oil drying clock"):
            Engine(doc)
        doc["canvas"]["light"] = default_surface_light()
        with Engine(doc) as e, self.assertRaisesRegex(ValueError, "oil drying clock"):
            e.pixels(light=window_light())

    def test_saved_lamp_and_print_override_agree_without_rewriting_the_journal(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            for saved in (False, True):
                journal = root / f"{saved}.sqlite"
                with create(journal, 96, 64, brushes={"flat": 28}, window_light=saved) as panel:
                    panel.stroke((12, 20), (74, 42), color="#932717")
                    panel.glaze((14, 31), (85, 25), color="#ffda24", width=19)
                    panel.render(root/"print.png", window_light=True, light_turn=90)
                    panel.render(root/"saved.png", light_turn=90)
                study_file = open_painting(journal).document
                lamp = window_light() if saved else default_surface_light(oil=True)
                self.assertEqual(study_file["canvas"]["light"], lamp)
                render(study_file, root/"replay.png", window_light=True, light_turn=90)
                with resume(journal) as panel:
                    panel.render(root/"again.png", light_turn=90)
                self.assertEqual((root/"print.png").read_bytes(), (root/"replay.png").read_bytes())
                self.assertEqual((root/"again.png").read_bytes(), (root/"saved.png").read_bytes())
                self.assertEqual(saved, (root/"again.png").read_bytes() == (root/"print.png").read_bytes())
