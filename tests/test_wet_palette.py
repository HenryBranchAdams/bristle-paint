"""Pigment proportions survive loading, lifting, a pause and the next stroke."""
from io import BytesIO
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from bristle_paint import create, mix, resume
from bristle_paint.engine import DAY, Engine, FORMAT, png
from bristle_paint.finite_film import Material
from bristle_paint.oil_mixture import calibration, optical_rows
from bristle_paint.painting import open_painting, operation_detail, studio_document, validate_saved_setup
from bristle_paint.restart import capture_paint_state, restore_paint_state


class WetPalette(unittest.TestCase):
    panel = dict(format=FORMAT, canvas=dict(width=32, height=20), brushes={"flat": 12})

    def test_spectral_ground_preserves_the_rgb_cube(self):
        doc = studio_document(dict(canvas=dict(width=12, height=8), palette="winton-v1", coat_extinction="finite-oil-v1"))
        for color in product((0, 128, 255), repeat=3):
            paper = bytes(color)
            doc["canvas"]["paper"] = "#" + paper.hex()
            with Engine(doc) as e:
                self.assertEqual(e.pixels(albedo=True)[2], paper * 96)

    def test_clear_medium_travels_with_the_paint_without_changing_the_load(self):
        for palette, color in ((None, "#143169"), ("winton-v1", {"blue": 1})):
            with self.subTest(palette=palette), TemporaryDirectory() as folder:
                def pull(medium, palette=palette, color=color):
                    path = Path(folder) / f"wash-{medium}.sqlite"
                    with create(path, 126, 56, paper="#eecbaa", palette=palette,
                                brushes={"flat": 25, "pull": 14}) as p:
                        p.stroke((7, 26), (63, 26), color=color, medium=medium, pressure=.82)
                        p.stroke((31, 26), (120, 26), brush="pull", pressure=.82)
                        e = p._session.engine
                        relief = e.surface("free_surface_um")
                        paint = e.pixels(albedo=True)[2]
                        p.dry()
                        self.assertEqual(paint, e.pixels(albedo=True)[2])
                    with resume(path) as p:
                        self.assertEqual(paint, p._session.engine.pixels(albedo=True)[2])
                    return relief, paint

                thick, opaque = pull(0.)
                light, wash = pull(.8)
                clear, blank = pull(1.)
                self.assertEqual(thick, light)
                self.assertEqual(thick, clear)
                self.assertEqual(blank, bytes.fromhex("eecbaa") * (126 * 56))
                for a, b in ((7, 60), (71, 120)):
                    sites = [3*(126*y+x) for y in range(56) for x in range(a, b)]
                    self.assertGreater(sum(opaque[i] < wash[i] < blank[i] for i in sites), 10)

    def test_invalid_dilution_leaves_the_brush_and_journal_alone(self):
        with TemporaryDirectory() as folder, create(Path(folder)/"wash.sqlite", 64, 32) as p:
            for invalid in (-.1, 1.1, True, float("nan")):
                with self.assertRaisesRegex(ValueError, "medium"):
                    p.stroke((7, 26), (63, 26), color="#312048", medium=invalid)
            with self.assertRaisesRegex(ValueError, "medium needs a fresh color"):
                p.stroke((7, 26), (63, 26), medium=.5)
            self.assertEqual(p.revision, 0)

    def test_light_crosses_the_actual_blue_and_yellow_layers_before_and_after_drying(self):
        # The offline film solver uses separate reflection and transmission.
        rows = optical_rows()
        data = dict(format="bristle-finite-paint/1", backings={"white": [1.] * 31},
                    spectrum_to_linear_srgb=calibration()[0]["spectrum_to_linear_srgb"],
                    paints={name: dict(absorption=rows[i::13], scattering=rows[i+5::13])
                            for i, name in ((1, "yellow"), (2, "blue"))})
        doc = studio_document(dict(canvas=dict(width=55, height=40, paper="#ffffff"), brushes={"flat": 14},
                                   palette="winton-v1", coat_extinction="finite-oil-v1",
                                   wet_rework=dict(pickup_layers="surface", drying_clock="oil")))
        film = Material(data, "yellow", "blue", depth_scale=doc["optical_depth_scale"])
        dry = dict(op="wait", seconds=13 * DAY, set_glaze=True)
        with Engine(doc) as e:
            expected = [film.ground] * (e.width * e.height)
            for color, path in (("blue", [(3, 20), (52, 20)]), ("yellow", [(25, 4), (25, 36)])):
                before = e.surface("amount")
                e.apply(dict(op="load", color={color: 1}))
                e.apply(dict(op="stroke", points=[[i*200, x, y, .8, 90 if color == "blue" else 0]
                                                  for i, (x, y) in enumerate(path)]))
                depths = [a-b for a, b in zip(e.surface("amount"), before)]
                self.assertGreater(sum(d > .02 for d in depths), 50)
                expected = [film.coat(g, float(color == "yellow"), max(0., d)) for g, d in zip(expected, depths)]
                reference = b"".join(map(film.rgb, expected))
                wet = e.pixels(albedo=True)[2]
                self.assertLessEqual(max(abs(a-b) for a, b in zip(reference, wet)), 1)
                e.apply(dry)
                self.assertEqual(e.pixels(albedo=True)[2], wet)
            e.apply(dict(op="glaze", color="#675432", thickness_um=8, opacity=.4))
            glazed = e.pixels(albedo=True)
            self.assertNotEqual(glazed[2], wet)
            e.apply(dry)
            self.assertEqual(e.pixels(albedo=True), glazed)
            state = BytesIO()
            tagged = capture_paint_state(e, state)
            with Engine(doc) as copy:
                restore_paint_state(copy, BytesIO(state.getvalue()), tagged)
                self.assertEqual(copy.pixels(albedo=True), glazed)
            with Engine(dict(doc, coat_extinction="uniform-rgb-v1")) as plain:
                with self.assertRaisesRegex(ValueError, "checkpoint"):
                    restore_paint_state(plain, BytesIO(state.getvalue()), tagged)

    def test_finite_oil_requires_pigments_and_ordered_layers(self):
        doc = studio_document(dict(coat_extinction="finite-oil-v1", wet_rework={"drying_clock": "deposition"}))
        with self.assertRaisesRegex(ValueError, "winton"):
            Engine(doc)
        doc["palette"] = "winton-v1"
        with self.assertRaisesRegex(ValueError, "oil_film_response"):
            Engine(dict(doc, oil_film_response="layered-coverage-v1"))
        with self.assertRaisesRegex(ValueError, "buried_optics"):
            Engine(dict(doc, wet_rework={"full_contact_depth": 1}))
        with self.assertRaisesRegex(ValueError, "finite-oil"):
            validate_saved_setup(doc, "8f3a163e224a4fcba0d745d73858aa38776b56248b0d8623f2dcb8535c2fe440")

    def test_volume_in_the_brush_and_weight_on_the_palette_agree(self):
        tubes = calibration()[0]["paints"]
        with Engine(dict(self.panel, palette="winton-v1")) as brush, Engine(self.panel) as rgb:
            for first, second in (("yellow", "blue"), ("umber", "white"), ("red", "blue")):
                codes = {"yellow": "CY", "blue": "CB", "umber": "BU", "white": "TW", "red": "CR"}
                expected = mix(**{key: tubes[codes[key]]["density_g_per_ml"] for key in (first, second)})
                for a, b in ((first, second), (second, first)):
                    brush.apply(dict(op="load", color={a: 1}, amount=.35))
                    brush.apply(dict(op="load", color={b: 1}, amount=.35, mode="topup", tracer=1))
                    self.assertEqual(brush.stats()["brushes"]["flat"]["tip_color"], expected)
                    brush.apply(dict(op="load", color={a: 1}, donor_color={b: 1}, tracer=.5))
                    self.assertEqual(brush.stats()["brushes"]["flat"]["tip_color"], expected)
            saved = BytesIO()
            tagged = capture_paint_state(brush, saved)
            with self.assertRaisesRegex(ValueError, "checkpoint"):
                restore_paint_state(rgb, BytesIO(saved.getvalue()), tagged)
            with self.assertRaises(ValueError):
                rgb.apply(dict(op="load", color={"red": 1}))

    def test_a_blue_brush_picks_up_yellow_and_leaves_green_across_a_gap(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / "wash.sqlite"
            kit = {"flat": (30, "filbert-v1"), "carry": (18, "round-v2"), "dab": (12, "sponge")}
            with create(source, 180, 44, palette="winton-v1", brushes=kit) as p:
                for a, b in ((8, 86), (89, 8)):
                    p.stroke((a, 20), (b, 20), color={"yellow": 1}, pressure=.84)
                p.stroke((36, 20), (101, 20), brush="carry", color={"blue": 1}, amount=.2, pressure=.78)
                with p.fork(root / "copy.sqlite") as copy:
                    copy.stroke((119, 20), (167, 20), brush="carry", pressure=.75)
                    copy.render(root / "live.png")
            with resume(source) as p:
                p.stroke((119, 20), (167, 20), brush="carry", pressure=.75)
                p.render(root / "resumed.png")
                self.assertEqual((root / "live.png").read_bytes(), (root / "resumed.png").read_bytes())
                p.wait(1200)
                pixels = p._session.engine.pixels((119, 10, 48, 20), albedo=True)[2]
                green = sum(g > max(r, b) + 18 for r, g, b in zip(pixels[::3], pixels[1::3], pixels[2::3]))
                self.assertGreater(green, 100)
                p.stroke((9, 6), (58, 6), color=({"white": 2, "red": 1}, {"umber": 1}))
                p.stroke((80, 34), (111, 33), brush="dab", color={"red": 1})
                p.glaze((8, 5), (77, 5), width=3, color="#ead9a7")
                p.render(root / "dry.png")
            doc = open_painting(source).document
            self.assertEqual(doc["palette"], "winton-v1")
            self.assertEqual(doc["actions"][0]["color"], {"yellow": 1})
            with Engine(doc) as check:
                for action in doc["actions"]:
                    check.apply(action)
                self.assertEqual(png(check.pixels()), (root / "dry.png").read_bytes())
                for which in ({"brush": "flat"}, {"tool": "dab"}):
                    load = operation_detail("load", check.config, which)
                    self.assertEqual(load["input_schema"]["properties"]["color"]["type"], "object")
                    example = dict(load["example"])
                    del example["id"]
                    check.apply(example)

    def test_wrong_palette_and_invalid_weights_cannot_change_a_load(self):
        config = dict(self.panel, palette="winton-v1")
        with self.assertRaisesRegex(ValueError, "palette"):
            validate_saved_setup(config, "f2799ea38b36929fba61d4823d1a342efb07a7b30393d38bf09dba5d1e59e320")
        with self.assertRaisesRegex(ValueError, "palette"):
            Engine(dict(config, palette="winton-v2"))
        with Engine(config) as e:
            e.apply(dict(op="load", color={"red": 1}))
            before = e.stats()
            for bad in ("#fea203", {}, {"black": 1}, {"red": 0}, {"red": True}, {"blue": -1},
                        {"red": 10 ** 500}, {"red": "1"}, {"red": float("nan")}, {"red": float("inf")}):
                with self.subTest(recipe=bad), self.assertRaises(ValueError):
                    e.apply(dict(op="load", color={"red": 1}, donor_color=bad, tracer=.5))
                self.assertEqual(e.stats(), before)
