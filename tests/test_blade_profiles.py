"""Compare the optional blade profiles on the native paint state."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

from test_relief_replay import cli, ROOT

sys.path.insert(0, str(ROOT / "bench"))
from blade_profiles import Engine, panel, run


class BladeProfiles(unittest.TestCase):
    def test_matched_panel(self):
        with TemporaryDirectory() as temp:
            out = Path(temp)
            run(out)
            rows = json.loads((out / "measurements.json").read_text())["profiles"]
        knife, card, edge = (rows[p] for p in ("knife", "card", "compliant_edge"))
        for result in rows.values():
            set_coat = result["set"]
            self.assertGreater(max(set_coat["means_um"]) - min(set_coat["means_um"]), 15)
            for field in ("rgb", "height"):
                self.assertEqual(set_coat[field], result["set-probe"][field])
            self.assertEqual(result["set-probe"]["stroke"]["picked_up"], 0)
            self.assertGreater(result["wet"]["stroke"]["picked_up"], 0)
            self.assertGreater(result["receiver"]["receiver_donor"], 1)
            self.assertEqual(result["discard"]["blade"]["load"], 0)
            for checkpoint in result.values():
                self.assertLessEqual(checkpoint["blade"]["load"], checkpoint["blade"]["capacity"])
                for name in ("total", "tagged"):
                    self.assertAlmostEqual(checkpoint[name]["error"], 0, delta=.001)
        self.assertGreater(card["slope"]["coated_sites"], 1.5 * knife["slope"]["coated_sites"])
        self.assertGreater(card["slope"]["mean_um"], 1.4 * edge["slope"]["mean_um"])
        self.assertLess(max(edge["slope"]["row_means_um"]) - min(edge["slope"]["row_means_um"]), 1)
        self.assertGreater(edge["wet"]["stroke"]["displaced_volume"],
                           1.5 * knife["wet"]["stroke"]["displaced_volume"])

    def test_explicit_profile_validation_and_journal_replay(self):
        doc, _ = panel("compliant_edge")
        for fields in (dict(profile="other"), dict(profile_version=2), dict(kind="pad")):
            broken = dict(doc, tools={"blade": dict(doc["tools"]["blade"], **fields)})
            with self.assertRaises(ValueError):
                Engine(broken)
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            study, journal = folder / "profile.json", folder / "profile.sqlite"
            study.write_text(json.dumps(doc))
            cli("serve", journal, "--study", study, commands='{"op":"quit"}\n')
            for source, capture, options in ((study, "study", ()), (journal, "journal", ("--journal",))):
                cli("relief-replay", "capture", source, folder / capture,
                    *options, "--after", len(doc["actions"]) - 3, "--every-ms", 65)
            for name in ("manifest.json", "fields.bin"):
                self.assertEqual((folder / "study" / name).read_bytes(),
                                 (folder / "journal" / name).read_bytes())
            frames = json.loads((folder / "journal" / "manifest.json").read_text())["frames"]
            self.assertGreater(sum(f["phase"] == "stroke" for f in frames), 4)


if __name__ == "__main__":
    unittest.main()
