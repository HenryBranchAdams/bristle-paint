"""The native view, texture ZIP and film export share their lamp; backing assays stay diffuse."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

from test_brush_heads import Engine, coupon, dab
from test_relief_replay import ROOT, cli
from bristle_paint.engine import default_surface_light, png
from bristle_paint.film_view import FilmView

PAD = (30, 30, 40, 35)
FILL = dict(azimuth_deg=0, elevation_deg=60, ambient=1)
PALETTE = ROOT / "tests/fixtures/film-palette.json"


def blue_dab():
    doc = coupon()
    doc["actions"] = dab("stamp", 50, 45, 35, color="#0e48f6")
    return doc


class OilViewExports(unittest.TestCase):
    def test_texture_selects_current_saved_and_explicit_lamps(self):
        saved = dict(azimuth_deg=179, elevation_deg=16, ambient=.25)
        with TemporaryDirectory() as temp:
            root = Path(temp)
            native_material = {}
            for format_version, authored, override, expected in (
                    (2, None, False, default_surface_light()), (2, saved, False, saved),
                    (2, saved, True, FILL), (1, None, False, dict(azimuth_deg=180, elevation_deg=25, ambient=.4))):
                with self.subTest(version=format_version, authored=authored, override=override):
                    doc = blue_dab()
                    doc["format"] = f"bristle-paint/{format_version}"
                    if authored is not None:
                        doc["canvas"]["light"] = authored
                    study = root / "study.json"
                    study.write_text(json.dumps(doc))
                    bundle = root / f"texture-{format_version}-{bool(authored)}-{override}.zip"
                    opts = ("--light", 0, 60, 1) if override else ()
                    cli("texture-replay", study, bundle, "--crop", *PAD, *opts)
                    with ZipFile(bundle) as replay, Engine(doc) as engine:
                        manifest = json.loads(replay.read("manifest.json"))
                        self.assertEqual(manifest["light"], expected)
                        for action in doc["actions"]:
                            engine.apply(action)
                        last = manifest["frames"][-1]["folder"]
                        albedo = replay.read(last + "/albedo.png")
                        height = replay.read(last + "/free_surface_um.npy")
                        directional = replay.read(last + "/directional.png")
                        self.assertEqual(albedo, png(engine.pixels(PAD, albedo=True)))
                        self.assertEqual(directional, png(engine.pixels(PAD, light=expected)))
                        if format_version == 2:
                            self.assertEqual((albedo, height), native_material.setdefault("v2", (albedo, height)))
                        if override:
                            self.assertEqual(directional, albedo)
                        if format_version == 2 and authored is None:
                            self.assertNotEqual(directional, albedo)

    def test_appearance_and_transfer_report_the_lamp_used_for_the_image(self):
        doc = blue_dab()
        with TemporaryDirectory() as temp:
            root = Path(temp)
            study = root / "study.json"
            study.write_text(json.dumps(doc))
            cli("render", study, root / "mark.png")
            for command in ("measure", "trace"):
                archive = root / f"{command}.zip"
                cli(command, study, archive)
                with ZipFile(archive) as files:
                    self.assertEqual(json.loads(files.read("metadata.json"))["light"], default_surface_light())
                    self.assertEqual(files.read("appearance.png"), (root / "mark.png").read_bytes())

    def test_public_film_render_illuminates_diffuse_film_once(self):
        for mapped in (True, False):
            doc = blue_dab()
            if not mapped:
                del doc["canvas"]["ground_map"]
            with self.subTest(mapped=mapped), TemporaryDirectory() as temp, Engine(doc) as engine:
                root = Path(temp)
                source, out = root / "mark.json", root / "film.png"
                source.write_text(json.dumps(doc))
                cli("render", source, out, "--film-palette", PALETTE)
                film = FilmView(engine, PALETTE, doc["actions"], diffuse_crop=engine.rectangle())
                for action in doc["actions"]:
                    engine.apply(action)
                (w, h, diffuse), _ = film.diffuse_reading()
                actual = out.read_bytes()
                self.assertNotEqual(actual, png((w, h, diffuse)))
                self.assertEqual(actual, png((w, h, engine.illuminate(diffuse, default_surface_light()))))
                cli("render", source, out, "--film-palette", PALETTE, "--light-turn", 92)
                lamp = default_surface_light()
                lamp["azimuth_deg"] += 92
                lamp["cast_shadow"]["azimuth_deg"] += 92
                self.assertEqual(out.read_bytes(), png((w, h, engine.illuminate(diffuse, lamp))))
                self.assertNotEqual(out.read_bytes(), actual)

    def test_native_and_film_backing_assays_ignore_the_view_lamp(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            for opts in ((), ("--film-palette", PALETTE)):
                reference = None
                for i, lamp in enumerate((None, FILL)):
                    doc = blue_dab()
                    if lamp is not None:
                        doc["canvas"]["light"] = lamp
                    study = root / "study.json"
                    study.write_text(json.dumps(doc))
                    output = root / f"backing-{bool(opts)}-{i}.zip"
                    cli("backings", study, output, "--crop", *PAD, *opts)
                    with ZipFile(output) as files:
                        metadata = json.loads(files.read("metadata.json"))
                        self.assertEqual(metadata["illumination"], "Uniform diffuse fill for backing measurements")
                        fields = {n: files.read(n) for n in files.namelist() if n != "metadata.json"}
                        self.assertNotEqual(fields["light-bare.png"], fields["light-coated.png"])
                        if reference is None:
                            reference = fields
                        else:
                            self.assertEqual(reference, fields)


if __name__ == "__main__":
    unittest.main()
