"""Public CLI regression for round-relief-02 with independent synthetic reference packets."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

import numpy as np
from PIL import Image

from oil_flat_journal import Engine
import round_reference as registration
from test_rebelle_bump import packet


ROOT = Path(__file__).resolve().parents[1]
BRISTLE_BASIS = 1320.326717674271
REBELLE_BASIS = 22198.93702290076


def poses(pressure):
    times = (0, 62, 125, 188, 250, 312, 375, 438, 500)
    return [[ms, 50 + i * 25, 130, pressure / 100, 90] for i, ms in enumerate(times)] + [[538, 265, 130, 0, 90]]


def study(pressure):
    return {
        "format": "bristle-paint/2", "seed": 2026, "brushes": {"flat": 40}, "brush_heads": {"flat": "round-v1"},
        "canvas": {"width": 320, "height": 260, "paper": "#ffffff", "pixels_per_unit": 2,
                   "ground_map": {"width": 1, "height": 1, "pitch_mm": [32, 26], "sample_id": "white",
                                  "mm_per_unit": .2, "datum_um": 0, "full_indent_um": 500,
                                  "paint_unit_um": 40, "height_um_f32le": "AAAAAA=="}},
        "actions": [{"op": "load", "brush": "flat", "color": "#425d62", "amount": .86,
                     "tip_fraction": 1, "coat_fraction": .15},
                    {"op": "stroke", "brush": "flat", "points": poses(pressure)}],
    }


def journal_at(directory, doc, name):
    recipe = directory / (name + ".json")
    recipe.write_text(json.dumps(doc))
    journal = directory / (name + ".sqlite")
    subprocess.run([sys.executable, ROOT / "paint.py", "serve", journal, "--study", recipe],
                   input="", text=True, capture_output=True, check=True)
    return journal


def native_stroke(doc):
    with Engine(doc) as engine:
        for action in doc["actions"]:
            engine.apply(action)
        return (np.frombuffer(engine.pixels(albedo=True)[2], np.uint8).reshape(260, 320, 3),
                np.frombuffer(engine.pixels()[2], np.uint8).reshape(260, 320, 3),
                np.asarray(engine.surface("free_surface_um")).reshape(260, 320))


def reference_packet(directory, pressure, run, layer, finished, height):
    directory.mkdir()
    Image.new("RGB", (320, 260), "white").save(directory / "blank.png")
    (directory / "preset-blank.png").write_bytes((directory / "blank.png").read_bytes())
    Image.new("RGBA", (320, 260)).save(directory / "blank-layer.png")
    Image.fromarray(finished).save(directory / "finished.png")
    Image.fromarray(layer).save(directory / "layer-color.png")
    for name, values in (("blank-height.exr", np.zeros_like(height)), ("paint-height.exr", height)):
        (directory / name).write_bytes(packet(values, zip_blocks=range(17))[0])
    case = f"round-p{pressure}"
    ident = f"{case}-run-{run}-one-stroke"
    events = [dict(ms=0, received="Rebelle 8 Pro here")]

    def send(ms, event_type, **fields):
        events.append(dict(ms=ms, sent=dict(event_type=event_type, **fields)))

    def save(ms, label):
        files = {k: {"filename": v} for k, v in registration.SAVES[label].items()}
        send(ms, "SAVE", id=label, **files)

    send(1, "NEW_ARTWORK", width=320, height=260, units="px", dpi=254, paper=registration.PAPER)
    send(2, "SET_PAPER", **registration.PAPER)
    save(3, "paper")
    send(4, "SET_RANDOM_SEED", seed=2026)
    send(5, "SET_BRUSH", tool="OIL_AND_ACRYLIC", preset=registration.FACTORY,
         size_px=40, color=dict(r=66, g=93, b=98))
    save(6, "empty")
    path = poses(pressure)
    for (ms, x, y, p, rotation), kind in zip(path, registration.POINTERS):
        send(ms + 10, kind, pos=dict(x=x, y=y), pressure=p, rotation=rotation)
    save(550, "one-stroke")
    send(551, "BOOKMARK", id=ident)
    events.append(dict(ms=552, received=json.dumps({"id": ident})))
    (directory / "events.json").write_text(json.dumps(events))
    receipt = dict(case=case, run=f"run-{run}", preset=registration.FACTORY,
                   identity=dict(edition_greeting="Rebelle 8 Pro here", version="8.4.1", build="8004001.2",
                                 session_paper="EX00 White Simple.png", session_paper_sha256=registration.PAPER_SHA256),
                   installed_asset=dict(name="Bristle Round", brush_id="AQUARELLE_PAINT_OIL",
                                        installed_sha256=registration.BRUSH_SHA256, loading=.85),
                   blank_rgb={"blank.png": [255]*3, "preset-blank.png": [255]*3}, blank_alpha_positive=0,
                   blank_height_nonzero=0, maximum_send_error_ms=0, actual_send_ms_from_press=[r[0] for r in path],
                   within_timing_tolerance=True, post_save_bookmark_confirmed=True,
                   sha256={p.name: sha256(p.read_bytes()).hexdigest() for p in directory.iterdir()})
    (directory / "capture.json").write_text(json.dumps(receipt))
    return directory


def verify(pressure, first, reserve, journal, output):
    return subprocess.run([sys.executable, ROOT / "evaluation/score_oil_flat.py", "verify-round-journal",
                           "--pressure", str(pressure), first, reserve, journal, output], text=True, capture_output=True)


class RegisteredRoundPressureTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def test_acquisition_quality_before_scoring(self):
        journal = journal_at(self.root, study(65), "round")
        layer = np.zeros((260, 320, 4), dtype=np.uint8)
        layer[120:140, 90:220] = [66, 93, 98, 255]
        finish = np.full((260, 320, 3), 255, dtype=np.uint8)
        finish[120:140, 90:220] = [66, 93, 98]
        height = np.zeros((260, 320), dtype="<f2")
        height[120:140, 90:220] = 1000
        first = reference_packet(self.root / "first", 65, 1, layer, finish, height)
        for case, reason in (("shift-alpha", "unqualified Round repeat positive_alpha"),
                             ("shift-height", "unqualified Round repeat positive_height"),
                             ("negative", "nonnegative native bump"), ("edge", "inside the canvas"),
                             ("opaque-layer", "native RGBA"), ("paper", "paper-only export"),
                             ("empty-finish", "different from its blank"), ("faint-alpha", "visible native paint alpha")):
            with self.subTest(case=case):
                rgba = np.roll(layer, 8, axis=0) if case == "shift-alpha" else layer.copy()
                z = np.roll(height, 8, axis=0) if case == "shift-height" else height.copy()
                if case == "negative":
                    z[130, 130] = -10.
                if case == "edge":
                    z[0, 1] = 10.
                if case == "opaque-layer":
                    rgba = finish
                if case == "faint-alpha":
                    rgba[:, :, 3] = np.minimum(rgba[:, :, 3], 24)
                observation = np.full_like(finish, 255) if case == "empty-finish" else finish
                other = reference_packet(self.root / case, 65, 2, rgba, observation, z)
                if case == "paper":
                    img = other / "preset-blank.png"
                    Image.new("RGB", (320, 260), "#f0f0f0").save(img)
                    receipt = other / "capture.json"
                    record = json.loads(receipt.read_bytes())
                    record["sha256"][img.name] = sha256(img.read_bytes()).hexdigest()
                    receipt.write_text(json.dumps(record))
                output = self.root / "invalid-output"
                check = verify(65, first, other, journal, output)
                self.assertEqual(check.returncode, 2, check.stderr)
                self.assertIn(reason, check.stderr)
                self.assertFalse(output.exists())

    def test_registered_scales_native_sections_and_independent_gates(self):
        for pressure in (52, 65):
            with self.subTest(pressure=pressure):
                folder = self.root / str(pressure)
                folder.mkdir()
                doc = study(pressure)
                journal = journal_at(folder, doc, "round")
                original = journal.read_bytes()
                unlit, finish, native_height = native_stroke(doc)
                bristle_bulk = native_height[:, 90:221].sum(axis=0, dtype=float).mean()
                layer = np.zeros((260, 320, 4), np.uint8)
                height = np.zeros((260, 320), dtype="<f2")
                if pressure == 52:
                    # The two synthetic rows have a five-pixel outer span, with x90 left empty.
                    layer[[128, 132], 91:181] = [66, 93, 98, 255]
                    finish = np.full_like(finish, 255)
                    finish[[128, 132], 91:181] = [66, 93, 98]
                    height[[128, 132], 90:221] = bristle_bulk * REBELLE_BASIS / BRISTLE_BASIS / 2
                else:
                    # Perfect native appearance combined with deliberately excessive vendor bump.
                    layer[:, :, :3] = unlit
                    layer[:, :, 3] = np.where(np.any(unlit != 255, axis=2), 255, 0)
                    height[128:132, 90:221] = 32000
                discovery_height = (height.astype(float) * .9375).astype("<f2")
                first = reference_packet(folder / "first", pressure, 1, layer, finish, discovery_height)
                reserve = reference_packet(folder / "second", pressure, 2, layer, finish, height)
                out = folder / "fields"
                command = verify(pressure, first, reserve, journal, out)
                self.assertEqual(command.returncode, 1, command.stderr)
                result = json.loads(command.stdout)
                self.assertEqual(json.loads((out / "scores.json").read_bytes()), result)
                measured = result["round_pressure"]
                self.assertEqual(measured["pressure_percent"], pressure)
                self.assertEqual(result["verification"]["passed"], pressure == 65)
                self.assertEqual(measured["bulk_gate"]["passed"], pressure == 52)
                self.assertEqual(measured["bristle"]["basis_52"], BRISTLE_BASIS)
                self.assertAlmostEqual(measured["bristle"]["height_integral_fixed_scale"], bristle_bulk / BRISTLE_BASIS)
                np.testing.assert_array_equal(np.load(out / "paint-height-um.npy", allow_pickle=False), native_height)
                for label, expected in (("discovery", discovery_height), ("reserve", height)):
                    raw = expected[:, 90].sum(dtype=float)
                    row = measured[label]
                    self.assertEqual(row["basis_52"], REBELLE_BASIS)
                    self.assertEqual(row["height_integral_native"], raw)
                    self.assertAlmostEqual(row["height_integral_fixed_scale"], raw / REBELLE_BASIS)
                    np.testing.assert_array_equal(row["stations"]["95"]["height_native_by_row"], expected[:, 90])
                repeat = abs(height[:, 90].sum(dtype=float) - discovery_height[:, 90].sum(dtype=float)) / REBELLE_BASIS
                self.assertAlmostEqual(measured["bulk_gate"]["repeat_variation"], repeat)
                self.assertAlmostEqual(measured["bulk_gate"]["allowance"], .05 + repeat)
                station = measured["bristle"]["stations"]["135"]
                self.assertGreater(station["width_px"], 0)
                self.assertTrue(0 < station["mean_fraction_filled"] <= 1)
                self.assertTrue(np.isfinite(station["mean_pigment_projection_in_mask"]))
                np.testing.assert_array_equal(station["height_native_by_row"], native_height[:, 130:141].mean(axis=1, dtype=float))
                if pressure == 52:
                    full = measured["reserve"]["stations"]["95"]
                    self.assertEqual(full["width_px"], 5)
                    self.assertAlmostEqual(full["mean_fraction_filled"], 10 / 11 * 2 / 5)
                    self.assertAlmostEqual(full["mean_pigment_projection_in_mask"], 1)
                    empty = measured["reserve"]["stations"]["215"]
                    self.assertEqual((empty["width_px"], empty["mean_fraction_filled"]), (0, 0))
                    self.assertIsNone(empty["mean_pigment_projection_in_mask"])
                receipt = json.loads((out / "replay.json").read_bytes())
                for label, directory in (("discovery", first), ("reserve", reserve)):
                    evidence = receipt["native_captures"][label]
                    self.assertEqual(evidence["capture_sha256"], sha256((directory / "capture.json").read_bytes()).hexdigest())
                    self.assertEqual(evidence["image_sha256"]["paint-height.exr"], sha256((directory / "paint-height.exr").read_bytes()).hexdigest())
                duplicate = folder / "repeat-output"
                rerun = verify(pressure, first, reserve, journal, duplicate)
                self.assertEqual((rerun.returncode, rerun.stdout), (command.returncode, command.stdout), rerun.stderr)
                for f in out.iterdir():
                    self.assertEqual(f.read_bytes(), (duplicate / f.name).read_bytes(), f.name)
                if pressure == 65:
                    # Keep the matching colors, but replace excessive bump with the quantized native bulk.
                    height[128:132, 90:221] = bristle_bulk * REBELLE_BASIS / BRISTLE_BASIS / 4
                    first = reference_packet(folder / "matching-first", pressure, 1, layer, finish, height)
                    reserve = reference_packet(folder / "matching-second", pressure, 2, layer, finish, height)
                    matched = verify(pressure, first, reserve, journal, folder / "matching")
                    self.assertEqual(matched.returncode, 0, matched.stderr)
                    self.assertTrue(json.loads(matched.stdout)["round_pressure"]["bulk_gate"]["passed"])
                self.assertEqual(journal.read_bytes(), original)

    def test_rejects_mismatched_journal_or_native_run_without_output(self):
        empty = np.zeros((260, 320, 4), np.uint8)
        white = np.full((260, 320, 3), 255, np.uint8)
        height = np.zeros((260, 320), np.float16)
        first = reference_packet(self.root / "first", 52, 1, empty, white, height)
        reserve = reference_packet(self.root / "reserve", 52, 2, empty, white, height)
        for label in ("requested-pressure", "missing-head", "other-head", "vendor-pressure"):
            with self.subTest(label=label):
                doc = study(65 if label == "vendor-pressure" else 52)
                if label == "missing-head":
                    del doc["brush_heads"]
                if label == "other-head":
                    doc["brush_heads"]["flat"] = "oil-flat-v1"
                journal = journal_at(self.root, doc, label)
                before = journal.read_bytes()
                out = self.root / "wrong"
                result = verify(65 if label in ("requested-pressure", "vendor-pressure") else 52,
                                first, reserve, journal, out)
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertIn("run identity" if label == "vendor-pressure" else "registered brush", result.stderr)
                self.assertFalse(out.exists())
                self.assertEqual(journal.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
