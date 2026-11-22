"""Native blade contact and public journal checks."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

from test_relief_replay import cli, ROOT

sys.path.insert(0, str(ROOT / "bench"))
from painting_knife import Engine, crop_summary, panel, return_control, run


class PaintingKnife(unittest.TestCase):
    def test_native_panel(self):
        with TemporaryDirectory() as temp:
            out = Path(temp)
            run(out)
            data = json.loads((out / "measurements.json").read_text())["rows"]

        face, edge = data["face"], data["light-edge"]
        self.assertGreater(edge["painted_pixels"], 0)
        self.assertGreater(face["painted_pixels"], 2 * edge["painted_pixels"])
        self.assertGreater(face["mean_paint_um"], 2 * edge["mean_paint_um"])
        self.assertGreater(edge["stats"]["last_stroke"]["deposited"], 0)

        before, across = data["crossing-red"], data["crossing"]
        self.assertLess(across["mean_paint_um"], before["mean_paint_um"])
        self.assertGreater(across["stats"]["last_stroke"]["picked_up"], 0)
        self.assertGreater(across["ridge_pixels_over_quarter_um"], 0)
        self.assertGreater(across["stats"]["last_stroke"]["displaced_volume"], 0)
        self.assertGreater(across["stats"]["tools"]["knife"]["donor"], 0)
        self.assertLess(across["stats"]["tools"]["knife"]["donor"],
                        across["stats"]["tools"]["knife"]["load"])
        self.assertGreater(data["carry"]["donor"], 0)

        upper, scraped = data["fresh-upper"], data["scrape"]
        self.assertLess(scraped["mean_paint_um"], upper["mean_paint_um"])
        self.assertLess(scraped["rgb_distance_from_set_undercoat"],
                        upper["rgb_distance_from_set_undercoat"])
        self.assertAlmostEqual(upper["donor"], scraped["donor"], delta=.001)
        for key in ("rgb_sha256", "height_sha256"):
            self.assertEqual(data["clean-scrape"][key], data["set-control"][key])

        for name in ("pressed", "lifted"):
            self.assertGreater(data[name]["stats"]["last_stroke"]["picked_up"], 0)
            self.assertGreater(data[name]["receiver"]["donor"], 0)
        self.assertGreater(data["pressed"]["stats"]["last_stroke"]["picked_up"],
                           data["straight"]["stats"]["last_stroke"]["picked_up"])
        for row in data.values():
            self.assertAlmostEqual(row["donor_error"], 0, delta=.001)
            knife = row["stats"]["tools"]["knife"]
            self.assertLessEqual(knife["load"], knife["capacity"])
            self.assertAlmostEqual(row["stats"]["balance_error"], 0, delta=.001)

    def test_study_and_saved_journal_capture_same_native_state(self):
        doc, _ = panel()
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            study = folder / "knife.json"
            study.write_text(json.dumps(doc))
            journal = folder / "knife.sqlite"
            cli("serve", journal, "--study", study, commands='{"op":"quit"}\n')
            study_capture, journal_capture = folder / "study", folder / "journal"
            # Examine both the initial spread and scraping through warm paint.
            cli("relief-replay", "capture", study, study_capture, "--every-ms", 65)
            cli("relief-replay", "capture", journal, journal_capture, "--journal", "--every-ms", 65)
            for name in ("manifest.json", "fields.bin"):
                self.assertEqual((study_capture / name).read_bytes(),
                                 (journal_capture / name).read_bytes())
            frames = json.loads((study_capture / "manifest.json").read_text())["frames"]
            advancing = [frame for frame in frames if frame["phase"] == "stroke"]
            self.assertGreater(len(advancing), 1)

    def test_disk_checkpoint_restores_retained_mixture(self):
        doc = return_control(True)
        doc["actions"] = doc["actions"][:2]
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            study = folder / "return.json"
            study.write_text(json.dumps(doc))
            journal = folder / "return.sqlite"
            inventory = '{"op":"inventory","tool":"knife"}\n'
            quit_action = '{"op":"quit"}\n'
            first = cli("serve", journal, "--study", study, "--checkpoint-mib", 16,
                        commands=inventory + '{"op":"checkpoint"}\n' + quit_action)
            resumed = cli("serve", journal, "--checkpoint-mib", 16,
                          commands=inventory + quit_action)
            initial = json.loads(first.stdout.splitlines()[1])
            restored = json.loads(resumed.stdout.splitlines()[1])
            self.assertEqual(restored.pop("checkpoint_status")["status"], "restored")
            initial.pop("checkpoint_status", None)
            self.assertEqual(initial, restored)
            self.assertGreater(restored["donor"], 0)

    def test_wipe_disposes_recovered_donor_and_stops_carry(self):
        doc = return_control(False)
        receiver = (76, 68, 54, 33)
        with Engine(doc) as eng:
            eng.apply(doc["actions"][0])
            eng.apply(doc["actions"][1])
            eng.apply(doc["actions"][3])
            cleaned = eng.stats()
            self.assertGreater(cleaned["wiped"], 0)
            self.assertGreater(cleaned["tracer"]["wiped"], 0)
            eng.apply(doc["actions"][2])
            self.assertEqual(crop_summary(eng, receiver)["painted_pixels"], 0)
            self.assertEqual(eng.stats()["wiped"], cleaned["wiped"])


if __name__ == "__main__":
    unittest.main()
