import base64
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from fixtures.oil import studio_study
from test_relief_replay import cli

from bristle_paint.engine import DAY, default_surface_light


def exchange(journal, *requests, options=()):
    commands = "".join(json.dumps(r) + "\n" for r in requests)
    output = cli("serve", journal, "--context", *options, commands=commands)
    return [json.loads(line) for line in output.stdout.splitlines()]


class PainterSetup(unittest.TestCase):
    def test_new_winton_panel_and_previously_saved_kit_use_their_own_oils(self):
        from bristle_paint.painting import oil_starter
        from bristle_paint.studio_setup import apply_setup
        kit = {"palette": "winton-v1", "canvas": {"width": 64, "height": 48}}
        with TemporaryDirectory() as folder:
            source, old, new = (Path(folder) / name for name in ("old.json", "old.sqlite", "new.sqlite"))
            previous = oil_starter()
            apply_setup(previous, kit)
            previous["canvas"]["light"] = default_surface_light()
            source.write_text(json.dumps(previous))
            initial, = exchange(old, options=("--study", source))
            saved, = exchange(old, options=("--setup", json.dumps(kit)))
            self.assertEqual(saved["revision_id"], initial["revision_id"])
            self.assertEqual(saved["settings"]["open_seconds"], 60)
            created, = exchange(new, options=("--setup", json.dumps(kit)))
            self.assertEqual(created["settings"]["open_seconds"], DAY)
            cli("export", new, Path(folder) / "new.json")
            doc = json.loads((Path(folder) / "new.json").read_bytes())
            self.assertEqual(doc["wet_exchange"], "sliding_film")
            self.assertEqual(doc["wet_rework"]["pickup_layers"], "surface")
            self.assertEqual(doc["wet_rework"]["drying_clock"], "oil")
            self.assertEqual(doc["coat_extinction"], "finite-oil-v1")
            conflict = dict(kit, coat_extinction="uniform-rgb-v1")
            rejected = cli("serve", new, "--setup", json.dumps(conflict), commands="", check=False)
            self.assertNotEqual(rejected.returncode, 0)

    def test_blank_studios_save_the_default_lamp_and_keep_their_chosen_brushes(self):
        custom = {"canvas": {"width": 20, "height": 16}, "brushes": {"flat": 8, "point": 4},
                  "brush_heads": {"flat": "oil-flat-v3", "point": "round-v1"},
                  "oil_film_response": "layered-coverage-v1"}
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            for name, options in (("plain", ()), ("fast", ("--oil-fast",)), ("leveling", ("--oil",)),
                                  ("custom", ("--setup", json.dumps(custom)))):
                with self.subTest(studio=name):
                    journal, study = folder / f"{name}.sqlite", folder / f"{name}.json"
                    created, = exchange(journal, options=options)
                    cli("export", journal, study)
                    saved = json.loads(study.read_bytes())
                    self.assertEqual(saved["canvas"]["light"], default_surface_light(oil=name in ("plain", "fast")))
                    kit = custom if name == "custom" else {"brushes": {"flat": 60}}
                    for key in ("brushes", "brush_heads", "oil_film_response"):
                        self.assertEqual(saved.get(key), kit.get(key))
                    reopened, = exchange(journal, options=options)
                    self.assertEqual(reopened["revision_id"], created["revision_id"])

    def test_explicit_setup_reopens_a_journal_without_a_saved_lamp(self):
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            setup = json.dumps({"canvas": {"width": 16, "height": 16}, "brushes": {"fine": 8},
                                "brush_heads": {"fine": "oil-flat-v3"}, "oil_film_response": "layered-coverage-v1"})
            exchange(folder / "new.sqlite", options=("--setup", setup))
            study = folder / "previous.json"
            cli("export", folder / "new.sqlite", study)
            document = json.loads(study.read_bytes())
            del document["canvas"]["light"]
            study.write_text(json.dumps(document))
            previous = folder / "previous.sqlite"
            created, = exchange(previous, options=("--study", study))
            reopened, = exchange(previous, options=("--setup", setup))
            self.assertEqual(reopened["revision_id"], created["revision_id"])
            cli("export", previous, study)
            self.assertEqual(json.loads(study.read_bytes()), document)
            changed = dict(json.loads(setup), brush_heads={"fine": "oil-flat-v2"})
            self.assertNotEqual(cli("serve", previous, "--setup", json.dumps(changed), check=False).returncode, 0)

    def test_panel_preserves_scan_pitch_and_kit_and_resumes(self):
        setup = dict(canvas=dict(width=30, height=18, paper="#374440", origin=[597, 298]),
                     brushes={"wash":70,"detail":8}, brush_profiles={"wash":"compliant-dense-v1"},
                     tools={"blade":dict(kind="knife", width=12, depth=6, capacity=8)})
        source = studio_study()["canvas"]["ground_map"]
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            path, config, study = folder/"paint.sqlite", folder/"kit.json", folder/"export.json"
            config.write_text(json.dumps(setup))
            start, = exchange(path, options=("--setup", config))
            self.assertEqual(start["revision"], 0)
            self.assertEqual(start["canvas"]["width"], 30)
            self.assertEqual(start["canvas"]["canvas_mm"], [1.5, .9])
            self.assertEqual(json.loads(cli("capabilities", path).stdout)["saved_journal"]["canvas_mm"], [1.5, .9])
            self.assertEqual(start["brushes_px"], setup["brushes"])
            self.assertEqual(exchange(path, options=("--setup", json.dumps(setup)))[0], start)
            self.assertEqual(exchange(path)[0], start)
            mismatch = cli("serve", path, "--setup", "{}", check=False)
            self.assertNotEqual(mismatch.returncode, 0)
            self.assertIn("Reopen without creation options to resume", mismatch.stderr)
            self.assertIn("choose a new journal path for this setup", mismatch.stderr)
            self.assertEqual(exchange(path)[0], start)
            cli("export", path, study)
            doc = json.loads(study.read_bytes())
            self.assertEqual(doc["actions"], [])
            self.assertEqual(doc["canvas"]["paper"], "#374440")
            self.assertIn("blade", doc["tools"])
            self.assertEqual(doc["brush_profiles"], setup["brush_profiles"])
            ground = doc["canvas"]["ground_map"]
            self.assertEqual(ground["pitch_mm"], source["pitch_mm"])
            self.assertEqual((ground["width"],ground["height"]), (30,18))
            old = base64.b64decode(source["height_um_f32le"])
            new = base64.b64decode(ground["height_um_f32le"])
            for y, sy in enumerate([298,299,299,298]):
                for x, sx in enumerate([597,598,599,599,598]):
                    i, j = 4*(y*30+x), 4*(sy*600+sx)
                    self.assertEqual(new[i:i+4], old[j:j+4])
            for invalid in ({"canvas":{"height":4096,"width":4096}}, {"canvas":{"origin":[0,True]}},
                            {"canvas":{"ground_map":{}}}, {"brush_profiles":{"unknown":"firm-sparse-v1"}}):
                other = folder/"invalid.sqlite"
                self.assertNotEqual(cli("serve", other, "--setup",json.dumps(invalid),check=False).returncode, 0)
                self.assertFalse(other.exists())

    def test_spatial_stroke_previews_and_saves_the_same_timed_gesture(self):
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            direct, trial, exported = folder/"direct.sqlite", folder/"trial.sqlite", folder/"saved.json"
            setup = json.dumps({"canvas":{"width":96,"height":48},"brushes":{"flat":10}})
            load = dict(op="load", id="color", color="#dd7251")
            _, loaded, viewed = exchange(direct, dict(load, preview=False),
                                         dict(load, preview=[5, 4, 9, 8]), options=("--setup",setup))
            self.assertNotIn("image", loaded)
            self.assertTrue(viewed["repeated"])
            self.assertEqual(loaded["revision_id"], viewed["revision_id"])
            self.assertTrue(Path(viewed["image"]).is_file())
            cli("fork", direct, 1, trial)
            path = dict(polyline=[[12,22],[40,22],[68,22]], duration_ms=200, pressure=[[0,.2],[.5,.7],[1,0]])
            stroke = dict(op="stroke",path=path)
            _, saved, repeated = exchange(direct, dict(stroke,id="across"), dict(stroke,id="across"))
            self.assertEqual(saved["revision"], 2)
            self.assertEqual(repeated["revision_id"], saved["revision_id"])
            _, preview = exchange(trial, dict(op="preview-stroke",actions=[stroke]))
            _, kept = exchange(trial,preview["keep"])
            self.assertEqual(kept["revision_id"], saved["revision_id"])
            cli("export", trial, exported)
            self.assertEqual(json.loads(exported.read_bytes())["actions"][-1], dict(op="stroke", points=[
                [0,12,22,.2,90,0], [100,40,22,.7,90,0], [200,68,22,0,90,0]]))
            cubic = dict(cubic=[[9,17],[24,4],[61,8],[74,32]], duration_ms=320, pressure=.5, ferrule_deg=48)
            _, both, invalid, ok = exchange(trial, dict(stroke,id="bad",points=[]),
                                            dict(op="stroke",id="bad",path=dict(path,pressure=True)),
                                            dict(op="stroke",id="curve",path=cubic))
            self.assertFalse(both["ok"])
            self.assertFalse(invalid["ok"])
            self.assertEqual(ok["revision"], 3)
            cli("export", trial, exported)
            points = json.loads(exported.read_bytes())["actions"][-1]["points"]
            self.assertGreater(len(points), 3)
            self.assertEqual([points[0],points[-1]], [[0,9,17,.5,48,0], [320,74,32,.5,48,0]])
            _, resampled = exchange(trial, dict(op="resample", stroke=dict(stroke, path=cubic), hz=60))
            self.assertTrue(resampled["ok"])
