"""Relight native oil without changing its color or material state."""
import ctypes as ct
import base64
import json
import math
import struct
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from test_brush_heads import Engine, coupon, dab
from test_relief_replay import cli
from bristle_paint.engine import DAY, default_surface_light, png
from bristle_paint.painting import (PRE_CAST_SHADOW_ENGINE, PRE_DEFAULT_FINISH_ENGINE, Session, new_session,
                                    studio_document, validate_saved_setup)
from bristle_paint.replay_ground import registration


LAMP = {"model": "oil-relief-v1", "azimuth_deg": 275.6875, "elevation_deg": 59.75,
        "ambient": .39, "slope_gain": 2.08, "wet_depth_um": 11.27}
SHADOW = dict(azimuth_deg=230, azimuth_halfwidth_deg=0, elevation_low_deg=2.2,
              elevation_high_deg=11, direct_fraction=.63, bias_um=0)


class SurfaceSheen(unittest.TestCase):
    def test_same_stroke_loses_shine_before_it_stops_moving(self):
        doc = studio_document(dict(canvas=dict(width=106, height=64, paper="#736751"), brushes={"flat": 38},
                                   wet_rework=dict(pickup_layers="surface", drying_clock="oil")))
        lamp = default_surface_light(oil=True)
        self.assertEqual(doc["canvas"]["light"], lamp)
        with self.assertRaisesRegex(ValueError, "oil drying"):
            Engine(dict(doc, wet_rework=dict(doc["wet_rework"], drying_clock="deposition")))
        with Engine(doc) as e:
            blank = e.pixels(albedo=True)
            self.assertEqual(e.pixels(), blank)
            self.assertFalse(any(e.surface("wetness")))
            e.apply(dict(op="load", color="#3c3751", amount=1))
            e.apply(dict(op="stroke", points=[[0, 10, 36, .75, 73], [240, 96, 25, .82, 98]]))
            heights = e.surface("amount")
            paint = e.pixels(albedo=True)
            tip = heights.index(max(heights))
            early = e.pixels()
            self.assertGreater(e.surface("wetness")[tip], .99)
            rough = e.surface("roughness")[tip]
            self.assertEqual(e.pixels(light=dict(LAMP, model="oil-relief-v2", ambient=1)), paint)
            self.assertEqual(e.pixels((9, 8, 72, 28))[2],
                             b"".join(early[2][3*(106*y+9):3*(106*y+81)] for y in range(8, 36)))
            e.apply(dict(op="wait", seconds=300))
            matte = e.pixels()
            self.assertNotEqual(early, matte)
            self.assertGreater(e.surface("roughness")[tip], rough)
            self.assertGreater(e.surface("wetness")[tip], .99)
            self.assertGreater(sum(e.surface("mobile")), .999 * sum(heights))
            e.apply(dict(op="wait", seconds=6 * DAY))
            self.assertFalse(any(e.surface("wetness")))
            self.assertFalse(any(e.surface("mobile")))
            self.assertNotEqual(early, e.pixels())
            self.assertEqual(heights, e.surface("amount"))
            self.assertEqual(paint, e.pixels(albedo=True))
        with self.assertRaisesRegex(ValueError, "oil-relief-v2"):
            validate_saved_setup(doc, "44005f6435c9e67ff890f3aea8109981afab1885163af7f0d49f09218fb47093")


class OilReliefLighting(unittest.TestCase):
    def test_sparse_one_step_shadow_matches_direct_rays_at_tile_boundary(self):
        width, height = 83, 71
        # At a 45° lamp and 1 µm pitch the mask loses 0.7 µm per step.
        # A single 1.35 µm point can darken its immediate neighbors only.
        z = (ct.c_float * (width * height))(*([-10.] * (width * height)))
        z[16 * width + 16] += 1.35
        with Engine(coupon()) as engine:
            def shade(angle, x, y, w, h):
                rgb = (ct.c_uint8 * (w * h * 3))()
                ct.memset(rgb, 200, len(rgb))
                self.assertEqual(engine.lib.bp_cast_shadow(
                    z, width, height, rgb, x, y, w, h, 1., angle, 0., 45., 55., .7, 0.), 1)
                return bytes(rgb)

            for angle, x, y in ((0, 15, 16), (90, 16, 15), (180, 17, 16), (270, 16, 17)):
                direct = shade(angle, x, y, 1, 1)
                self.assertLess(direct[0], 200)
                full = shade(angle, 0, 0, width, height)
                pixel = 3 * (y * width + x)
                self.assertEqual(full[pixel:pixel + 3], direct)
                self.assertEqual(full.count(200), len(full) - 3)

    def test_restored_history_preserves_material_backing_and_trace_archives(self):
        doc = coupon(scale=1)
        crop = [16, 13, 17, 15]
        requests = (
            (dict(op="measure", crop=crop), "measurement", "revision_id", "appearance.png"),
            (dict(op="measure", crop=crop, layers=True), "measurement", "revision_id", "appearance.png"),
            (dict(op="backings", at=2, crop=crop), "measurement", "original_revision_id", "dark-coated.png"),
            (dict(op="trace", crop=crop), "trace", "revision_id", "appearance.png"),
        )
        with TemporaryDirectory() as folder:
            journal = Path(folder) / "oil.sqlite"
            new_session(journal, doc)
            blank = journal.read_bytes()
            def archives(color, x):
                journal.write_bytes(blank)
                load, stroke = dab("stamp", x, 20, 90, color)
                rest = dict(op="wait", seconds=.2)
                files = []
                with closing(Session(journal)) as writer, closing(Session(journal)) as reader, Engine(doc) as engine:
                    writer.handle(dict(load, id="charge"))
                    mark = writer.handle(dict(stroke, id="mark", preview=False))
                    rested = writer.handle(dict(rest, id="rest"))
                    engine.apply(load)
                    engine.apply(stroke)
                    stroke_pixels = png(engine.pixels(crop))
                    engine.apply(rest)
                    for request, result_key, meta_key, image_key in requests:
                        measuring = request["op"] == "measure"
                        digest = (rested if measuring else mark)["revision_id"]
                        reading = reader.handle(request)
                        self.assertEqual(reading["revision_id"], digest)
                        path = Path(reading[result_key])
                        with ZipFile(path) as archive:
                            self.assertEqual(json.loads(archive.read("metadata.json"))[meta_key], digest)
                            pixels = archive.read(image_key)
                            if image_key == "appearance.png":
                                self.assertEqual(pixels, png(engine.pixels(crop)) if measuring else stroke_pixels)
                            if measuring:
                                depth = engine.surface("amount", crop)
                                self.assertTrue(archive.read("amount.npy").endswith(struct.pack(f"<{len(depth)}f", *depth)))
                        files.append((path, path.read_bytes(), pixels))
                return files

            for original, restored in zip(archives("#425d62", 24), archives("#b33225", 22)):
                old_path, old_archive, old_pixels = original
                self.assertNotEqual(restored[0], old_path)
                self.assertNotEqual(restored[2], old_pixels)
                self.assertEqual(old_path.read_bytes(), old_archive)

    def test_historical_stroke_preview_uses_current_finish_and_exact_journal_history(self):
        doc = coupon()
        with TemporaryDirectory() as folder:
            journal = Path(folder) / "oil.sqlite"
            new_session(journal, doc)
            blank = journal.read_bytes()
            load, stroke = dab("stamp", 42, 42, 90)
            request = dict(stroke, id="mark")
            with closing(Session(journal)) as writer:
                writer.handle(dict(load, id="charge"))
                previous = Path(writer.handle(request)["image"])
                previous_pixels = previous.read_bytes()

            # Restore the painter's own backup at the same path and lay down another color.
            journal.write_bytes(blank)
            red = dict(load, color="#b33225")
            with closing(Session(journal)) as writer:
                writer.handle(dict(red, id="charge"))
                writer.handle(dict(request, preview=False))
                writer.handle(dict(op="wait", seconds=.2, id="rest"))
                # An earlier Python finish could have used the same compiled kernel.
                with patch("bristle_paint.painting.ENGINE_ID", PRE_DEFAULT_FINISH_ENGINE):
                    obsolete, _ = writer.preview_path(2, None, 1, None)
                obsolete.parent.mkdir(parents=True, exist_ok=True)
                obsolete.write_bytes(previous_pixels)

            with closing(Session(journal)) as reader, Engine(doc) as reference:
                reference.apply(red)
                reference.apply(stroke)
                retry = reader.handle(request)
                self.assertTrue(retry["repeated"])
                current = Path(retry["image"])
                self.assertEqual(current.read_bytes(), png(reference.pixels()))
                self.assertNotEqual(current, obsolete)
                self.assertNotEqual(current, previous)
                self.assertEqual(previous.read_bytes(), previous_pixels)

    def test_studio_weave_and_paint_have_independent_height(self):
        gain = default_surface_light()["ground_gain"]
        self.assertEqual(gain, registration()["ground_relief_fraction"])
        doc = coupon()
        ground = doc["canvas"]["ground_map"]
        ground.update(width=2, height=2, pitch_mm=[5, 4.5],
                      height_um_f32le=base64.b64encode(struct.pack("<4f", -80, 80, 80, -80)).decode())
        with Engine(doc) as engine:
            for action in dab("stamp", 46, 42, 90) * 3:
                engine.apply(action)
            color = engine.pixels(albedo=True)
            base = engine.surface("ground_um")
            full = engine.surface("free_surface_um")
            self.assertGreater(max(base) - min(base), 100)
            self.assertGreater(max(h - g for h, g in zip(full, base)), 0)
            display = (ct.c_float * len(full))()
            for fraction in (0., gain, 1.):
                engine.lib.bp_render_surface(engine.handle, display, ground["paint_unit_um"], fraction)
                error = max(abs(view - (h - g + fraction*g)) for view, h, g in zip(display, full, base))
                self.assertLess(error, .0001)
            engine.pixels()
            self.assertEqual(engine.surface("free_surface_um"), full)
            self.assertEqual(engine.pixels(albedo=True), color)

    def test_default_finish_relights_a_deposit_on_mapped_and_unmapped_support(self):
        for mapped in (False, True):
            with self.subTest(mapped=mapped):
                doc = coupon()
                if not mapped:
                    del doc["canvas"]["ground_map"]
                with Engine(doc) as engine:
                    for action in dab("stamp", 46, 42, 90) * 3:
                        engine.apply(action)
                    pigment = engine.pixels(albedo=True)
                    depth = engine.surface("amount")
                    finish = engine.pixels()
                    self.assertEqual(finish, engine.pixels(light=default_surface_light()))
                    self.assertNotEqual(finish, pigment)
                    x, y, w, h = 33, 31, 25, 30
                    full_width, _, rgb = finish
                    expected = b"".join(rgb[3*(row*full_width+x):3*(row*full_width+x+w)]
                                        for row in range(y, y+h))
                    self.assertEqual(engine.pixels((x, y, w, h))[2], expected)
                    self.assertEqual(engine.surface("amount"), depth)
                    self.assertEqual(engine.pixels(albedo=True), pigment)

    def test_existing_journal_can_relight_but_cannot_claim_a_stored_cast_shadow(self):
        doc = coupon()
        doc["canvas"]["light"] = LAMP
        validate_saved_setup(doc, PRE_CAST_SHADOW_ENGINE)
        doc["canvas"]["light"] = dict(LAMP, cast_shadow=SHADOW)
        validate_saved_setup(doc, PRE_DEFAULT_FINISH_ENGINE)
        with self.assertRaisesRegex(ValueError, "cast_shadow unavailable"):
            validate_saved_setup(doc, PRE_CAST_SHADOW_ENGINE)

    def test_shadow_sweep_matches_direct_rays_across_tile_and_canvas_edges(self):
        width, height = 39, 35
        # Diagonal ridges, a dark trough and a high point at the boundary.
        z = (ct.c_float * (width * height))(*[
            90 if (x, y) == (0, 17) else (18 if x == y else -43 if x + y == 35 else -19)
            for y in range(height) for x in range(width)
        ])
        with Engine(coupon()) as engine:
            def shade(angle, spread, start, rows):
                rgb = (ct.c_uint8 * (width * rows * 3))()
                ct.memset(rgb, 200, len(rgb))
                self.assertEqual(engine.lib.bp_cast_shadow(
                    z, width, height, rgb, 0, start, width, rows, 8., angle, spread, 12., 37., .7, .3), 1)
                return bytes(rgb)

            for angle, spread in ((0, 0), (45, 0), (135, 0), (225, 0), (315, 0), (359, 20), (90, 180)):
                # A single row traces every ray, including casters outside the crop.
                reference = b"".join(shade(angle, spread, y, 1) for y in range(height))
                self.assertLess(min(reference), 200)
                self.assertEqual(max(reference), 200)
                self.assertEqual(shade(angle, spread, 0, height), reference, (angle, spread))

    def test_shadow_bands_include_casters_across_both_boundaries(self):
        width, height = 401, 317
        # Ridges on both sides of each row boundary, with a negative datum
        # and a partial tile at each edge of the panel.
        z = (ct.c_float * (width * height))(*[
            42 - x % 7 if y in (94, 97, 190, 193) else -19
            for y in range(height) for x in range(width)
        ])
        with Engine(coupon()) as engine:
            def shade(angle, start, rows):
                rgb = (ct.c_uint8 * (width * rows * 3))()
                ct.memset(rgb, 200, len(rgb))
                self.assertEqual(engine.lib.bp_cast_shadow(
                    z, width, height, rgb, 0, start, width, rows, 8., angle, 15., 32., 58., .7, .3), 1)
                return bytes(rgb)

            for angle in (90, 225, 270):
                full = shade(angle, 0, height)
                for y in (93, 188):
                    # The small crop uses direct rays instead of the parallel sweep.
                    expected = shade(angle, y, 7)
                    self.assertLess(min(expected), 200)
                    self.assertEqual(full[y*width*3:(y+7)*width*3], expected, (angle, y))

    def test_raised_edge_blocks_the_expected_fraction_of_the_source_beyond_the_crop(self):
        # The receiver looks 100 pixels across a level surface to a 20 µm step.
        # At 1 µm per pixel its horizon slope is exactly 0.2. A negative datum
        # makes the answer depend on physical height differences.
        with Engine(coupon()) as engine:
            height = (ct.c_float * 150)(*([-40] * 120 + [-20] * 30))
            rgb = (ct.c_uint8 * 3)(255, 255, 255)
            ok = engine.lib.bp_cast_shadow(height, 150, 1, rgb, 20, 0, 1, 1, 1.,
                                           0., 0., 5., 15., .8, 0.)
            self.assertEqual(ok, 1)
            bottom, top = (math.sin(math.radians(a)) ** 2 for a in (5, 15))
            blocked = (.2 ** 2 / (1 + .2 ** 2) - bottom) / (top - bottom)
            expected = round(255 * (1.055 * (1 - .8 * blocked) ** (1 / 2.4) - .055))
            self.assertEqual(list(rgb), [expected] * 3)

    def test_cast_shadow_changes_bare_receivers_and_preserves_material(self):
        doc = coupon()
        doc["canvas"]["paper"] = "#ffffff"
        lamp = dict(LAMP, cast_shadow=dict(SHADOW, azimuth_halfwidth_deg=12))
        with Engine(doc) as engine:
            blank = engine.pixels(albedo=True)[2]
            self.assertEqual(engine.pixels(light=lamp)[2], blank)
            for action in dab("stamp", 42, 42, 90) * 3:
                engine.apply(action)
            heights = engine.surface("free_surface_um")
            amount = engine.surface("amount")
            width, _, color = engine.pixels(albedo=True)
            reference = engine.pixels(light=LAMP)[2]
            lit = engine.pixels(light=lamp)[2]
            bare = [i for i, v in enumerate(amount) if v == 0 and lit[3*i:3*i+3] != reference[3*i:3*i+3]]
            self.assertTrue(bare)
            y, x = divmod(bare[len(bare)//2], width)
            self.assertEqual(engine.pixels((x, y, 1, 1), light=lamp)[2], lit[(y*width+x)*3:(y*width+x+1)*3])
            for source in (dict(SHADOW, direct_fraction=0), dict(SHADOW, elevation_low_deg=90, elevation_high_deg=90)):
                self.assertEqual(engine.pixels(light=dict(LAMP, cast_shadow=source))[2], reference)
            self.assertEqual(color, engine.pixels(albedo=True)[2])
            self.assertEqual(amount, engine.surface("amount"))
            self.assertEqual(heights, engine.surface("free_surface_um"))

    def test_full_circle_is_azimuth_invariant_even_beside_an_asymmetric_step(self):
        with Engine(coupon()) as engine:
            heights = (ct.c_float * (33 * 33))(*([0.] * 20 + [1000.] * 13) * 33)
            values = []
            for azimuth in (0., 12.75, 135., 180.):
                rgb = (ct.c_uint8 * 3)(255, 255, 255)
                engine.lib.bp_cast_shadow(heights, 33, 33, rgb, 18, 16, 1, 1, 100.,
                                          azimuth, 180., 2., 11., .7, 0.)
                values.append(bytes(rgb))
            self.assertEqual(len(set(values)), 1)
            self.assertLess(values[0][0], 255)

    def test_relight_is_crop_consistent_and_leaves_native_fields_unchanged(self):
        document = coupon()
        document["brush_heads"] = {"stamp": "round-v1"}
        document["canvas"]["paper"] = "#ffffff"
        document["canvas"]["light"] = LAMP
        with Engine(document) as engine:
            white = engine.pixels(albedo=True)[2]
            self.assertEqual(white, engine.pixels()[2])
            self.assertEqual(set(white), {255})
            for action in dab("stamp", 40, 42, 90):
                engine.apply(action)
            width, _, unlit = engine.pixels(albedo=True)
            height = engine.surface("free_surface_um")
            first = engine.pixels()[2]
            second = engine.pixels(light=dict(LAMP, azimuth_deg=95.6875))[2]
            self.assertNotEqual(first, second)
            self.assertNotEqual(first, unlit)
            self.assertEqual(engine.pixels(albedo=True)[2], unlit)
            self.assertEqual(engine.surface("free_surface_um"), height)
            self.assertEqual(engine.pixels()[2], first)
            x, y, w, h = (30, 33, 20, 20)
            expected = b"".join(first[3*(row*width+x):3*(row*width+x+w)] for row in range(y, y+h))
            self.assertEqual(engine.pixels((x, y, w, h))[2], expected)

    def test_saved_lamp_survives_cold_journal_export_and_render(self):
        for lamp in (LAMP, dict(LAMP, cast_shadow=SHADOW)):
            with self.subTest(lamp=lamp):
                doc = coupon()
                doc["canvas"]["light"] = lamp
                doc["actions"] = dab("stamp", 42, 42, 90)
                with TemporaryDirectory() as temp:
                    root = Path(temp)
                    source, restored = root / "source.json", root / "restored.json"
                    journal = root / "stroke.sqlite"
                    source.write_text(json.dumps(doc))
                    cli("serve", journal, "--study", source, "--checkpoint-mib", 0, commands='{"op":"quit"}\n')
                    cli("export", journal, restored)
                    self.assertEqual(json.loads(restored.read_text())["canvas"]["light"], doc["canvas"]["light"])
                    for label, path in (("source", source), ("restored", restored)):
                        cli("render", path, root / (label + ".png"))
                    self.assertEqual((root / "source.png").read_bytes(), (root / "restored.png").read_bytes())


if __name__ == "__main__":
    unittest.main()
