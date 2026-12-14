"""Verify the bounded brayer through native fields and the public journal."""
from contextlib import closing
import json
from io import BytesIO
from math import fsum, nextafter, tau
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from test_relief_replay import cli

from fixtures.blade_profiles import document
from bristle_paint.engine import Engine, config_of
from bristle_paint.material_grid import regrid
from bristle_paint.restart import capture_paint_state, restore_paint_state


ROLLER = "roller"
CHECKPOINT_BUDGET = ("--checkpoint-mib", 32)


def setup():
    doc = document("card", 260, 188)
    doc["tools"]["blade"].update(width=15, depth=8)
    doc["tools"][ROLLER] = dict(kind="brayer", width=40, capacity=240,
                                rolling=dict(version=1, radius_px=64 / tau, sectors=64, compliance_um=100))
    return doc


def roll(x0, x1, y, pressure=.64, ms=700):
    return dict(op="stroke", tool=ROLLER, points=[[0, x0, y, pressure, 90], [ms, x1, y, pressure, 90]])


def inventory():
    return dict(op="inventory", tool=ROLLER)


def mark():
    return dict(op="load", tool=ROLLER, color="#8c362b", amount=.9, sectors=[8, 16], tracer=1)


def lift():
    return dict(op="stroke", tool=ROLLER, points=[[0,154,31,0,90], [130,24,83,0,90]])


def serve(journal, *actions, options=()):
    lines = "".join(json.dumps(item) + "\n" for item in actions)
    return [json.loads(line) for line in cli("serve", journal, *options, commands=lines).stdout.splitlines()]


class Brayer(unittest.TestCase):
    def assert_ledger(self, engine):
        stats = engine.stats()
        self.assertLess(abs(stats["balance_error"]), 2e-6)
        donor = stats["tracer"]
        held = fsum((*donor["on_brushes"].values(), *donor["on_tools"].values()))
        self.assertAlmostEqual(donor["supplied"], donor["wiped"] + held +
                               engine.lib.bp_canvas_donor(engine.handle), delta=2e-6)

    def test_regrid_preserves_axle_travel_and_charge_per_turn(self):
        doc = setup()
        doc["tools"]["second"] = doc["tools"][ROLLER]
        doc["actions"] = [mark(), roll(24, 154, 83)]
        fine = regrid(doc, 4)
        self.assertEqual(regrid(fine, 2), doc)
        self.assertEqual(fine["tools"][ROLLER], fine["tools"]["second"])
        deposits = []
        for scale, study in enumerate((doc, fine), 1):
            with self.subTest(scale=scale), Engine(study) as engine:
                for action in study["actions"]:
                    engine.apply(action)
                self.assert_ledger(engine)
                self.assertAlmostEqual(engine.wet_tool_inventory(ROLLER)["phase_px"], 2 * scale)
                deposits.append(engine.stats()["last_stroke"]["deposited"])
                printed = [x for x in range(260 * scale)
                           if engine.surface("tracer", (x, 83 * scale, 1, 1))[0] > 0]
                self.assertEqual(printed, [*range(32 * scale, 40 * scale), *range(96 * scale, 104 * scale)])
        self.assertAlmostEqual(*deposits, delta=1e-6)

    def test_regrid_rejects_partial_roller_cells(self):
        doc = setup()
        doc["actions"] = [mark(), roll(24, 154, 83)]
        with self.assertRaisesRegex(ValueError, "brayer"):
            regrid(doc, 1)
        doc["actions"][1] = roll(24, 154, 82)
        doc["actions"][0]["sectors"] = [9, 16]
        with self.assertRaisesRegex(ValueError, "whole"):
            regrid(doc, 1)

    def test_sector_return_charge_lift_and_depletion(self):
        with Engine(setup()) as engine:
            engine.apply(mark())
            loaded = engine.wet_tool_inventory(ROLLER)
            self.assertAlmostEqual(loaded["load"], 27, delta=1e-10)
            engine.apply(roll(24,154,31))
            first = engine.wet_tool_inventory(ROLLER)
            self.assertAlmostEqual(first["phase_px"], 2, delta=1e-10)
            self.assertLess(first["load"], loaded["load"])
            observed = [x for x in range(260) if engine.surface("tracer", (x,31,1,1))[0] > 0]
            self.assertEqual(observed, [*range(32,40), *range(96,104)])
            self.assertAlmostEqual(engine.stats()["last_stroke"]["deposited"], 20.903, delta=.001)
            engine.apply(lift())
            self.assertEqual(first, engine.wet_tool_inventory(ROLLER))
            later = []
            for y in (83,137):
                engine.apply(roll(24,88,y))
                later.append(engine.stats()["tracer"]["last_deposited"])
            self.assertGreater(later[0], later[1])
            self.assertGreater(later[1], 1)
            before_wipe = engine.wet_tool_inventory(ROLLER)
            engine.apply(dict(op="wipe", tool=ROLLER, fraction=.5))
            after_wipe = engine.wet_tool_inventory(ROLLER)
            self.assertAlmostEqual(after_wipe["load"], .5 * before_wipe["load"], delta=1e-10)
            self.assertEqual(after_wipe["phase_px"], before_wipe["phase_px"])
            engine.apply(dict(op="wipe", tool=ROLLER))
            self.assertEqual(engine.wet_tool_inventory(ROLLER)["load"], 0.)
            self.assert_ledger(engine)

    def test_wet_donor_and_set_boundary(self):
        for is_set in (False, True):
            with self.subTest(is_set=is_set), Engine(setup()) as engine:
                engine.apply(dict(op="load", tool="blade", color="#315b86", amount=.9, tracer=1))
                engine.apply(dict(op="stroke", tool="blade",
                                  points=[[0,74,22,.85,0], [370,74,84,.85,0]]))
                engine.apply(dict(op="wipe", tool="blade"))
                if is_set:
                    engine.apply(dict(op="wait", seconds=55))
                original = engine.pixels(albedo=True), engine.surface("free_surface_um"), engine.surface("tracer")
                self.assertEqual(engine.wet_tool_inventory(ROLLER)["load"], 0.)
                engine.apply(roll(18,224,53,.79))
                self.assert_ledger(engine)
                if is_set:
                    self.assertEqual(engine.wet_tool_inventory(ROLLER)["load"], 0.)
                    self.assertEqual(original, (engine.pixels(albedo=True), engine.surface("free_surface_um"),
                                                engine.surface("tracer")))
                else:
                    self.assertGreater(engine.stats()["last_stroke"]["picked_up"], 40.)
                    self.assertGreater(engine.wet_tool_inventory(ROLLER)["donor"], 4.)
                    engine.apply(roll(24,152,131,.79))
                    self.assertGreater(engine.stats()["tracer"]["last_deposited"], 4.)
                    self.assert_ledger(engine)

    def test_subdivision_and_reverse(self):
        with Engine(setup()) as whole, Engine(setup()) as divided:
            action = roll(154,24,83,ms=650)
            start, end = action["points"]
            split = dict(action, points=[start, [100,134,83,.64,90], [480,58,83,.64,90], end])
            for engine, stroke in ((whole,action), (divided,split)):
                engine.apply(mark())
                engine.apply(stroke)
                self.assertAlmostEqual(engine.wet_tool_inventory(ROLLER)["phase_px"], 62, delta=1e-10)
                self.assert_ledger(engine)
            self.assertEqual(whole.pixels(albedo=True), divided.pixels(albedo=True))
            for field in ("amount", "free_surface_um", "tracer"):
                self.assertEqual(whole.surface(field), divided.surface(field))
            self.assertEqual(whole.wet_tool_inventory(ROLLER), divided.wet_tool_inventory(ROLLER))

    def test_fractional_sector_boundaries_and_short_reverse(self):
        action = roll(24.5,154.5,83,ms=650)
        start, end = action["points"]
        # The slight speed change keeps the fractional vertices in the native pose list.
        split = dict(action, points=[start, [4,25.1,83,.64,90], [38,31.7,83,.64,90], end])
        with Engine(setup()) as whole, Engine(setup()) as divided:
            for engine, stroke in ((whole,action), (divided,split)):
                engine.apply(mark())
                engine.apply(stroke)
                tagged = engine.surface("tracer", (0,83,260,1))
                self.assertEqual([x for x, density in enumerate(tagged) if density > 0],
                                 [*range(32,40), *range(96,104)])
            self.assertEqual(whole.pixels(albedo=True), divided.pixels(albedo=True))
            self.assertEqual(whole.wet_tool_inventory(ROLLER), divided.wet_tool_inventory(ROLLER))

        with Engine(setup()) as engine, Engine(setup()) as resumed:
            engine.apply(roll(1,nextafter(1.,0.),83))
            before = engine.wet_tool_inventory(ROLLER)
            self.assertEqual(before["phase_px"], nextafter(64.,0.))
            stream = BytesIO()
            capture_paint_state(engine, stream)
            stream.seek(0)
            restore_paint_state(resumed, stream, False)
            self.assertEqual(resumed.wet_tool_inventory(ROLLER), before)

    def test_contact_columns_stay_exact_on_a_scaled_material_grid(self):
        for scale in (2, 7):
            doc = setup()
            canvas = doc["canvas"]
            ground = canvas["ground_map"]
            canvas["pixels_per_unit"] = scale
            ground["pitch_mm"] = [canvas[dimension] * ground["mm_per_unit"] / (scale * ground[dimension])
                                  for dimension in ("width", "height")]
            with self.subTest(scale=scale), Engine(doc) as engine:
                engine.apply(mark())
                engine.apply(roll(14.5,144.5,83))
                tagged = engine.surface("tracer", (0,83,260,1))
                self.assertEqual([x for x, density in enumerate(tagged) if density > 0],
                                 [*range(22,30), *range(86,94)])
                self.assertEqual(engine.wet_tool_inventory(ROLLER)["phase_px"], 2.)

    def test_public_checkpoint_fork_and_native_capture(self):
        with TemporaryDirectory() as tmp:
            base = Path(tmp)
            study, journal, branch = (base / name for name in ("study.json", "roller.sqlite", "fork.sqlite"))
            study.write_text(json.dumps(setup()))
            opened, kit, charge, first, airborne, saved, held = serve(
                journal, dict(op="capabilities", operation="stroke"),
                dict(mark(), id="charge"), dict(roll(24,154,31), id="first", preview=False),
                dict(lift(), id="lift", preview=False), dict(op="checkpoint"), inventory(),
                options=("--study", study, *CHECKPOINT_BUDGET))
            self.assertTrue(all(row["ok"] for row in (opened, kit, charge, first, airborne, saved, held)))
            self.assertEqual(opened["revision"], 0)
            self.assertEqual(kit["brayers"][ROLLER]["example"]["tool"], ROLLER)
            self.assertEqual(first["tools"][ROLLER], airborne["tools"][ROLLER])
            self.assertEqual(saved["revision"], 3)
            self.assertAlmostEqual(held["phase_px"], 2, delta=1e-10)
            cli("fork", journal, 3, branch)
            continuation = dict(roll(24,88,83), id="receiver", if_revision=3,
                                if_revision_id=airborne["revision_id"], preview=False)
            invalid = dict(roll(24,88,83), id="sideways", if_revision=3, preview=False,
                           points=[[0,24,83,.64,90], [700,88,84,.64,90]])
            ready, rejected, after_rejection, printed = serve(journal, invalid, inventory(), continuation,
                                                               options=CHECKPOINT_BUDGET)
            self.assertEqual(ready["checkpoint_status"], dict(status="restored", revision=3))
            self.assertFalse(rejected["ok"])
            self.assertIn("sideways", rejected["error"])
            after_rejection.pop("checkpoint_status", None)
            self.assertEqual(after_rejection, held)
            self.assertTrue(printed["ok"], printed)
            cold, copied = serve(branch, continuation, options=("--checkpoint-mib", 0))
            self.assertEqual(cold["revision_id"], ready["revision_id"])
            self.assertEqual(copied, printed)

            exported = base / "exported.json"
            cli("export", journal, exported)
            opts = ("--after", 1, "--every-ms", 12)
            from_study, from_journal = (base / kind for kind in ("study-capture", "journal-capture"))
            cli("relief-replay", "capture", exported, from_study, *opts)
            cli("relief-replay", "capture", journal, from_journal, "--journal", *opts)
            for name in ("manifest.json", "fields.bin"):
                self.assertEqual((from_study / name).read_bytes(), (from_journal / name).read_bytes())
            frames = json.loads((from_journal / "manifest.json").read_text())["frames"]
            rolling = [frame for frame in frames if frame["revision"] == 2]
            for field in ("albedo_sha256", "surface_sha256"):
                self.assertGreater(len({frame[field] for frame in rolling}), 3)

            with closing(sqlite3.connect(journal)) as db, db:
                db.execute("UPDATE meta SET engine=?",
                           ("28e24c0514c7b84721c2e193e9bc240f9c57836ce03640a61ee80c90f40d5062",))
            old = cli("capabilities", journal, check=False)
            self.assertEqual(old.returncode, 1)
            self.assertIn("brayer unavailable in its saved kernel", old.stderr)

    def test_public_stroke_preserves_small_contact_and_validates_every_pose(self):
        with TemporaryDirectory() as tmp:
            base = Path(tmp)
            study = base / "study.json"
            study.write_text(json.dumps(setup()))
            active = dict(op="stroke", tool=ROLLER, id="light-contact", preview=False,
                          points=[[0,24,40,0,90], [50,44,40,1e-9,90], [100,64,40,0,90]])
            invalid = dict(op="stroke", tool=ROLLER, id="small-sideways", preview=False,
                           points=[[0,24,40,.65,90], [50,44,40.00000002,.65,90], [100,64,40,.65,90]])
            opened, contact, rejected, retained = serve(base / "roller.sqlite", active, invalid,
                                                       inventory(), options=("--study", study))
            self.assertTrue(opened["ok"])
            self.assertTrue(contact["ok"], contact)
            self.assertEqual(contact["tools"][ROLLER]["phase_px"], 40.)
            self.assertFalse(rejected["ok"])
            self.assertIn("integer y pixel", rejected["error"])
            self.assertEqual(retained["revision_id"], contact["revision_id"])
            self.assertEqual(retained["phase_px"], 40.)

    def test_limits_and_invalid_inputs(self):
        doc = setup()
        self.assertEqual(config_of(doc)["tools"][ROLLER], doc["tools"][ROLLER])
        with self.assertRaisesRegex(ValueError, "without resting leveling"):
            config_of(dict(doc, leveling={}))
        spec = doc["tools"][ROLLER]
        with self.assertRaisesRegex(ValueError, "brayer sectors"):
            config_of(dict(doc, tools={ROLLER:dict(spec, rolling=dict(spec["rolling"], sectors=257))}))
        with Engine(doc) as engine:
            for points in ([[0,24,83,.64,90], [700,24,83,.64,90]],
                           [[0,24,83,.64,90], [700,88,83,.64,89]],
                           [[0,24,83,.64,90], [700,88,83,.64,90,.1]],
                           [[0,24,83.2,.64,90], [700,88,83.2,.64,90]]):
                with self.subTest(points=points), self.assertRaises(ValueError):
                    engine.apply(dict(op="stroke", tool=ROLLER, points=points))


if __name__ == "__main__":
    unittest.main()
