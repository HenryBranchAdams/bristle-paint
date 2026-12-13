"""Serial and parallel native observation produce byte-identical output."""
import ctypes as ct
import os
import unittest
from unittest.mock import patch

from test_brush_heads import Engine, coupon, dab
from test_oil_relief_lighting import LAMP, SHADOW
from bristle_paint.painting import PRE_OPTICAL_MODULE_ENGINE, PRE_RENDER_ROWS_ENGINE, validate_saved_setup


class ParallelRender(unittest.TestCase):
    def test_cropped_parallel_observation_is_byte_exact(self):
        doc = coupon(scale=1)
        doc["canvas"].update(width=1048, height=518, paper="#617480")
        crop = (7, 5, 533, 497)  # Uneven four-way partition, nonzero origin.
        doc["canvas"]["ground_map"]["pitch_mm"] = [209.6, 103.6]
        doc["brush_heads"] = {"stamp": "oil-flat-v3"}
        doc["oil_film_response"] = "layered-coverage-v1"
        with Engine(doc) as engine:
            for previous in (PRE_RENDER_ROWS_ENGINE, PRE_OPTICAL_MODULE_ENGINE):
                validate_saved_setup(engine.config, previous)
            for x, y in [(90, 62), (220, 170), (350, 277), (482, 435)]:
                for action in dab("stamp", x, y, 90):
                    engine.apply(action)

            def outputs(threads):
                with patch.dict(os.environ, {"BRISTLE_RENDER_THREADS": threads}):
                    albedo = engine.pixels(crop, albedo=True)[2]
                    raw = (ct.c_uint8 * len(albedo))()
                    engine.lib.bp_image(engine.handle, raw, *crop)
                    lambert = engine.illuminate(albedo, dict(ambient=.4, azimuth_deg=40, elevation_deg=19), crop)
                    oil = engine.illuminate(albedo, dict(LAMP, cast_shadow=SHADOW), crop)
                    height = (ct.c_float * (engine.width * engine.height))()
                    engine.lib.bp_render_surface(engine.handle, height, 40., .5)
                    planes = {key: engine.surface(key, crop).tobytes() for key in (
                        "amount", "mobile", "tooth", "tracer", "bound", "bound_tracer",
                        "ground_um", "free_surface_um", "firm_surface_um")}
                    return albedo, bytes(raw), lambert, oil, bytes(height), planes

            serial = outputs("1")
            self.assertNotEqual(serial[0], serial[3])
            self.assertEqual(serial, outputs("4"))
            self.assertEqual(serial, outputs("8"))
