"""Independent profile mechanics, matched paint supply and saved replay."""

from contextlib import closing
import json
from pathlib import Path
import sys
import struct
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from test_relief_replay import ROOT, cli, fields

sys.path.insert(0, str(ROOT / "engine"))
from fixtures.brush_profiles import Engine, PROFILES, panel, run_panel, run_return, reversal, stroke, study
from engine import BRUSH_PROFILES, HAIR_FIELDS, config_of
from painting import Session, new_session, session_binding

FIRM, DENSE = PROFILES[1:]


class BrushProfiles(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        session_binding()

    def test_saved_profile_validation(self):
        doc = study()
        self.assertNotIn("brush_profiles", config_of(doc))
        self.assertEqual(config_of(dict(doc, brush_profiles={"flat": FIRM}))["brush_profiles"],
                         {"flat": FIRM})
        for profiles in ([], {"missing": FIRM}, {"flat": "firm-sparse-v0"}, {"flat": {}}):
            with self.subTest(profiles=profiles), self.assertRaisesRegex(ValueError, "profile"):
                config_of(dict(doc, brush_profiles=profiles))
        with self.assertRaisesRegex(ValueError, "profile"):
            config_of(dict(doc, format="bristle-paint/1", brush_profiles={"flat": FIRM}))

    def test_each_axis_changes_contact_independently(self):
        doc = dict(study(), brush_profiles={"flat": FIRM})
        def tips(params):
            with patch.dict(BRUSH_PROFILES, {FIRM: params}), Engine(doc) as engine:
                samples = []
                engine.apply(stroke((0, 30, 100, .78, 90), (200, 92, 100, .78, 90)),
                             observer=lambda _: samples.append(engine.hair_states("flat")), interval_ms=60)
                packed = samples[2]
                values = list(struct.iter_unpack("=" + "f"*len(HAIR_FIELDS), packed))
                x, y = HAIR_FIELDS.index("x_px"), HAIR_FIELDS.index("y_px")
                contact = [row for row in values if row[HAIR_FIELDS.index("contact")]]
                return len(values), sum(row[x] for row in contact)/len(contact), (
                    max(row[y] for row in contact)-min(row[y] for row in contact))
        base = tips((1, 1, 1))
        firm = tips((.55, 1, 1))
        broad = tips((1, 1.22, 1))
        dense = tips((1, 1, 1.45))
        self.assertEqual(base[0], firm[0])
        self.assertEqual(base[0], broad[0])
        self.assertGreater(firm[1], base[1] + .25)
        self.assertAlmostEqual(firm[2], base[2], places=4)
        self.assertGreater(broad[2], base[2] + 2)
        self.assertGreater(dense[0], base[0])

    def test_matched_load_crossings_and_returns(self):
        capacities, pressure_ranges = [], []
        for profile in PROFILES:
            doc, labels = panel(profile)
            row = run_panel(doc, labels)
            capacities.append(row["capacity"]["internal"])
            stages = row["stages"]
            pressure_ranges.append(stages["pressure"]["sections"])
            for name in ("load-pressure", "load-cross-fresh", "load-cross-set"):
                self.assertAlmostEqual(stages[name]["accessible_tip"], 130, delta=.001)
            self.assertGreater(stages["cross-fresh"]["tagged_pickup"], 10)
            self.assertEqual(stages["cross-set"]["tagged_pickup"], 0)
            for name in ("first-print", "second-print"):
                self.assertGreater(stages[name+"-fresh"]["tagged_deposition"], .2)
                self.assertEqual(stages[name+"-set"]["tagged_deposition"], 0)
            pressed = run_return(reversal(profile, False))
            lifted = run_return(reversal(profile, True))
            pressed_pickup = pressed[1]["return_pickup"]["tagged"]
            lifted_pickup = lifted[1]["return_pickup"]["tagged"]
            self.assertGreater(lifted_pickup, 5 * pressed_pickup)
            self.assertGreater(lifted_pickup, 1)
        self.assertLess(capacities[1], capacities[0])
        self.assertGreater(capacities[2], capacities[0])
        standard, firm, dense = (sections[1] for sections in pressure_ranges)
        self.assertGreater(firm["high_ridge_pixels"], 1.5 * standard["high_ridge_pixels"])
        self.assertGreater(dense["mean_projected_width_px"], standard["mean_projected_width_px"] + 3)
        self.assertLess(dense["high_ridge_pixels"], standard["high_ridge_pixels"])

    def test_profile_journal_checkpoint_and_native_capture(self):
        for profile in (FIRM, DENSE):
            with self.subTest(profile=profile), TemporaryDirectory() as temp:
                folder = Path(temp)
                doc = reversal(profile, True)
                doc["actions"].pop()  # Keep both transferred and retained paint.
                study_path, journal = folder / "study.json", folder / "study.sqlite"
                study_path.write_text(json.dumps(doc))
                new_session(journal, doc)
                with closing(Session(journal, checkpoint_budget=32 * 1024**2)) as session:
                    session.sync()
                    expected = (session.engine.pixels(albedo=True)[2],
                                session.engine.surface("free_surface_um").tobytes(),
                                session.engine.hair_states("flat"), session.digest)
                    session.checkpoint()
                with closing(Session(journal, checkpoint_budget=32 * 1024**2)) as session:
                    session.sync()
                    assert session.checkpoint_status is not None
                    self.assertEqual(session.checkpoint_status["status"], "restored")
                    self.assertEqual(session.config["brush_profiles"], {"flat": profile})
                    self.assertEqual(expected, (session.engine.pixels(albedo=True)[2],
                                                session.engine.surface("free_surface_um").tobytes(),
                                                session.engine.hair_states("flat"), session.digest))
                for source, out, options in ((study_path, "study", ()), (journal, "journal", ("--journal",))):
                    cli("relief-replay", "capture", source, folder / out, "--every-ms", 80, *options)
                for name in ("manifest.json", "fields.bin"):
                    self.assertEqual((folder / "study" / name).read_bytes(),
                                     (folder / "journal" / name).read_bytes())
                capture = folder / "journal"
                manifest = json.loads((capture / "manifest.json").read_bytes())
                with (capture / "fields.bin").open("rb") as stream:
                    rgb, depth = fields(stream, manifest, manifest["frames"][-1])
                self.assertEqual((rgb, depth), expected[:2])


if __name__ == "__main__":
    unittest.main()
