import contextlib
from copy import deepcopy
from hashlib import sha256
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import numpy as np
from PIL import Image

import score_oil_flat as oil


def pixels(value):
    return np.full((260, 320, 3), value, dtype=np.uint8)


def capture(path, layer, finish, *, reference=True, blank=None):
    path.mkdir()
    Image.fromarray(layer).save(path / ("layer-color.png" if reference else "unlit.png"))
    Image.fromarray(finish).save(path / "finished.png")
    Image.fromarray(pixels(255) if blank is None else blank).save(path / "blank.png")
    return path


def cli(*args):
    output = io.StringIO()
    with contextlib.redirect_stdout(output):
        status = oil.main([str(arg) for arg in args])
    return status, json.loads(output.getvalue())


class RegisteredOilFlatTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def test_journal_replays_native_fields_and_keeps_measured_failures(self):
        from oil_flat_journal import RAMP

        paint = Path(__file__).resolve().parents[1] / "paint.py"
        recipe = self.root / "study.json"
        journal = self.root / "stroke.sqlite"
        output = self.root / "fields"
        document = {
            "format": "bristle-paint/2", "seed": 2026, "brushes": {"flat": 40},
            "brush_heads": {"flat": "oil-flat-v1"},
            "canvas": {"width": 320, "height": 260, "paper": "#ffffff", "pixels_per_unit": 2,
                       "ground_map": {"width": 1, "height": 1, "pitch_mm": [32, 26],
                                      "sample_id": "white", "mm_per_unit": .2, "datum_um": 0,
                                      "full_indent_um": 500, "paint_unit_um": 40,
                                      "height_um_f32le": "AAAAAA=="}},
            "actions": [{"op": "load", "brush": "flat", "color": "#425d62", "amount": .86,
                         "tip_fraction": 1, "coat_fraction": .15},
                        {"op": "stroke", "brush": "flat", "points": RAMP}],
        }
        recipe.write_text(json.dumps(document))
        subprocess.run([sys.executable, paint, "serve", journal, "--study", recipe], input="",
                       text=True, check=True, capture_output=True)
        ref = capture(self.root / "discovery", pixels(255), pixels(255))
        reserve = capture(self.root / "reserve", pixels(255), pixels(255))
        status, result = cli("verify-journal", ref, reserve, journal, output)
        self.assertEqual(status, 1)
        self.assertEqual(json.loads((output / "scores.json").read_bytes()), result)
        self.assertEqual(cli("verify", ref, reserve, output), (status, result))
        for name, revision in (("blank", "0"), ("finished", "2")):
            native = self.root / f"{name}.png"
            subprocess.run([sys.executable, paint, "render", recipe, native, "--at", revision],
                           check=True, capture_output=True)
            self.assertEqual(native.read_bytes(), (output / native.name).read_bytes())
        height = np.load(output / "paint-height-um.npy", allow_pickle=False)
        self.assertEqual(height.shape, (260, 320))
        self.assertGreater(height.max(), 0)
        receipt = json.loads((output / "replay.json").read_bytes())
        self.assertEqual(receipt["history"]["end_revision"], 2)
        for label, directory in (("discovery", ref), ("reserve", reserve)):
            self.assertEqual(receipt["reference_sha256"][label],
                             {p.name: sha256(p.read_bytes()).hexdigest() for p in directory.iterdir()})
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            oil.main(["verify-journal", str(ref), str(reserve), str(journal), str(output)])

        variants = {"new-pressure": {"stroke": {"points": [*RAMP[:-1], [556, *RAMP[-1][1:]]]}},
                    "other-pigment": {"load": {"donor_color": "#ff0000", "tracer": 1}},
                    "half-brush": {"load": {"range": [0, .5]}},
                    "displacement-off": {"stroke": {"pressure_displacement": False}},
                    "other-seed": {"config": {"seed": 2027}},
                    "other-brush": {"config": {"brush_heads": {"flat": "round-v1"}}},
                    "renamed-brush": {"config": {"brushes": {"flat-alt": 40},
                                                 "brush_heads": {"flat-alt": "oil-flat-v1"}},
                                      "load": {"brush": "flat-alt"}, "stroke": {"brush": "flat-alt"}}}
        for label, override in variants.items():
            with self.subTest(label=label):
                trial = deepcopy(document)
                trial.update(override.get("config", {}))
                for action in trial["actions"]:
                    action.update(override.get(action["op"], {}))
                recipe.write_text(json.dumps(trial))
                other = self.root / f"{label}.sqlite"
                subprocess.run([sys.executable, paint, "serve", other, "--study", recipe], input="",
                               text=True, check=True, capture_output=True)
                with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as exc:
                    oil.main(["verify-journal", str(ref), str(reserve), str(other), str(self.root / "wrong")])
                self.assertEqual(exc.exception.code, 2)
                self.assertFalse((self.root / "wrong").exists())

    def test_composited_projection_and_intersection_over_union(self):
        layer = np.zeros((260, 320, 4), dtype=np.uint8)
        layer[0, :2] = [66, 93, 98, 255]
        reference = capture(self.root / "reference", layer, pixels(255))
        unlit = pixels(255)
        # Projection numerators 10393 and 10394 bracket the 12% cutoff of 10393.68.
        unlit[0, 0] = [250, 218, 233]
        unlit[0, 1] = [253, 230, 217]
        unlit[0, 2] = [66, 93, 98]
        candidate = capture(self.root / "candidate", unlit, pixels(255), reference=False)
        status, result = cli("score", reference, candidate)
        self.assertEqual(status, 0)
        footprint = result["components"]["footprint"]
        self.assertEqual((footprint["intersection_px"], footprint["union_px"]), (1, 3))
        self.assertAlmostEqual(footprint["points"], 40 / 3)
        self.assertEqual(result["components"]["appearance"]["points"], 40)
        self.assertEqual(result["components"]["texture"]["points"], 20)

    def test_signed_blank_changes_and_reference_only_vertical_pairs(self):
        layer = pixels(255)
        layer[:5, 8] = 0
        a = pixels(190)
        b = pixels(140)
        for y in range(5):
            a[y, 8] -= 10 * y
            b[y, 8] += 10 * y
        first = capture(self.root / "a", layer, a, blank=pixels(190))
        second = capture(self.root / "b", pixels(255), b, reference=False, blank=pixels(140))
        _, result = cli("score", first, second)
        self.assertEqual(result["components"]["appearance"]["points"], 0)
        self.assertEqual(result["components"]["texture"]["points"], 20)
        texture = result["components"]["texture"]
        self.assertEqual(texture["valid_pair_counts"], [4, 3, 1])
        self.assertEqual(texture["reference_signature"], [10, 20, 40])
        self.assertEqual(texture["candidate_signature"], [10, 20, 40])

    def test_repeat_uses_first_mask_and_verification_uses_reserve_mask(self):
        b = pixels(255)
        reference = capture(self.root / "first", b, b)
        layer = b.copy()
        layer[:5, 8] = 0
        marked = b.copy()
        marked[3, 8] = 0
        reserve = capture(self.root / "reserve", layer, marked)
        candidate = capture(self.root / "candidate", layer, b, reference=False)
        status, result = cli("verify", reference, reserve, candidate)
        self.assertEqual(status, 1)
        self.assertEqual(result["repeat"]["components"]["texture"]["valid_pair_counts"], [0, 0, 0])
        self.assertEqual(result["heldout"]["components"]["texture"]["valid_pair_counts"], [4, 3, 1])
        self.assertFalse(result["verification"]["components"]["texture"]["passed"])
        for key in ("footprint", "appearance"):
            self.assertTrue(result["verification"]["components"][key]["passed"])
        self.assertEqual(cli("repeat", reference, reserve)[1], result["repeat"])

    def test_all_zero_inputs_and_threshold_at_equality(self):
        blank = pixels(255)
        first = capture(self.root / "first", blank, blank)
        reserve = capture(self.root / "reserve", blank, blank)
        candidate = capture(self.root / "candidate", blank, blank, reference=False)
        status, result = cli("verify", first, reserve, candidate)
        self.assertEqual(status, 0)
        self.assertEqual(result["heldout"]["score"], 100)
        components = {name: {"points": weight * 0.95} for name, weight in oil.WEIGHTS.items()}
        self.assertTrue(oil.verify(result["repeat"], {"components": components})["passed"])
        components["appearance"]["points"] = np.nextafter(38.0, 0).item()
        self.assertFalse(oil.verify(result["repeat"], {"components": components})["passed"])

    def test_reject_unregistered_images_and_reused_reference(self):
        blank = pixels(255)
        ref = capture(self.root / "ref", blank, blank)
        c = capture(self.root / "candidate", blank, blank, reference=False)
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as exc:
            oil.main(["repeat", str(ref), str(ref)])
        self.assertEqual(exc.exception.code, 2)
        for image in (Image.new("RGB", (260, 320)), Image.new("RGBA", oil.SIZE, (0, 0, 0, 80)),
                      Image.new("L", oil.SIZE)):
            with self.subTest(mode=image.mode, size=image.size):
                image.save(c / "finished.png")
                with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as exc:
                    oil.main(["score", str(ref), str(c)])
                self.assertEqual(exc.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
