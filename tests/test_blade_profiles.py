"""Compare the optional blade profiles on the native paint state."""
import gzip
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

from test_relief_replay import cli, ROOT

sys.path.insert(0, str(ROOT / "bench"))
from blade_profiles import Engine, SLOPE, document, heights, load, panel, run, stroke
from paint import BLADE_PROFILE_ENGINE, PRE_CAST_SHADOW_ENGINE, PRE_SETTLING_FLAT_ENGINE, session_binding, session_engine, validate_saved_setup


class BladeProfiles(unittest.TestCase):
    def test_directional_knife_v3_uses_the_configured_depth(self):
        def painted_width(depth):
            study = document("oil_smooth")
            study["tools"]["blade"].update(depth=depth, profile_version=3)
            with Engine(study) as engine:
                engine.apply(load("blade", "#425d62"))
                engine.apply(stroke("blade", [[0, 38, 54, .63, 0], [200, 96, 54, .63, 0],
                                              [250, 108, 54, 0, 0]]))
                amount = engine.surface("amount")
                rows = [i // engine.width for i, value in enumerate(amount)
                        if value > .01 and 48 <= i % engine.width <= 90]
                return max(rows) - min(rows)

        self.assertGreater(painted_width(22), painted_width(8))

    def test_profile_history_keeps_the_previous_flat_release_readable(self):
        flat = {"canvas": {}, "brush_heads": {"flat": "oil-flat-v3"}, "oil_film_response": "finite"}
        validate_saved_setup(flat, PRE_CAST_SHADOW_ENGINE)
        with self.assertRaisesRegex(ValueError, "oil_film_response"):
            validate_saved_setup(flat, PRE_SETTLING_FLAT_ENGINE)
        with self.assertRaisesRegex(ValueError, "oil_smooth"):
            validate_saved_setup({"canvas": {}, "tools": {"knife": {"profile": "oil_smooth"}}}, PRE_CAST_SHADOW_ENGINE)

    def test_shadow_and_experimental_knife_have_independent_journal_history(self):
        from paint import (PRE_DEFAULT_FINISH_ENGINE, STABLE_RELEASE_ENGINE,
                           REPLAY_PERFORMANCE_ENGINE, EXPERIMENTAL_OIL_TOOLS_ENGINE,
                           OIL_SMOOTH_V1_STUDY_ENGINE, OIL_SMOOTH_V2_STUDY_ENGINE)
        from test_oil_relief_lighting import LAMP, SHADOW

        for owner, shadows, highest_version in (
                (PRE_CAST_SHADOW_ENGINE, False, 0), (PRE_DEFAULT_FINISH_ENGINE, True, 0),
                (STABLE_RELEASE_ENGINE, True, 0), (REPLAY_PERFORMANCE_ENGINE, True, 0),
                (EXPERIMENTAL_OIL_TOOLS_ENGINE, True, 3),
                (OIL_SMOOTH_V1_STUDY_ENGINE, False, 1), (OIL_SMOOTH_V2_STUDY_ENGINE, False, 2)):
            for cast in (False, True):
                for version in (0, 1, 2, 3):
                    lamp = dict(LAMP, cast_shadow=SHADOW) if cast else LAMP
                    knives = {"knife": {"kind": "knife", "profile": "oil_smooth", "profile_version": version}}
                    config = {"canvas": {"ground_map": {}, "light": lamp}, "tools": knives if version else {}}
                    with self.subTest(owner=owner, cast=cast, version=version):
                        if (not cast or shadows) and version <= highest_version:
                            validate_saved_setup(config, owner)
                        else:
                            with self.assertRaisesRegex(ValueError, "unavailable in its saved kernel"):
                                validate_saved_setup(config, owner)

    def test_reopen_and_continue_the_original_compliant_journal(self):
        fixture = ROOT / "tests/fixtures/pre-sponge-blade-profiles.sqlite.gz"
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            original, branch = folder / "original.sqlite", folder / "branch.sqlite"
            original.write_bytes(gzip.decompress(fixture.read_bytes()))
            saved = json.loads(cli("context", original, "--action", 28).stdout)
            self.assertEqual(saved["history_engine"], BLADE_PROFILE_ENGINE)
            self.assertEqual(saved["revision"], 28)
            self.assertEqual(saved["settings"]["tools"]["blade"]["profile"], "compliant_edge")
            cli("fork", original, 27, branch)
            prefix = json.loads(cli("context", branch).stdout)
            request = dict(saved["selected_action"]["action"], id="replay-final-wipe",
                           if_revision_id=prefix["revision_id"])
            result = cli("serve", branch, "--context",
                         commands=json.dumps(request) + '\n{"op":"quit"}\n')
            receipt = json.loads(result.stdout.splitlines()[1])
            self.assertTrue(receipt["ok"], receipt)
            self.assertEqual(receipt["revision_id"], saved["revision_id"])
            self.assertEqual(receipt["tools"]["blade"]["load"], 0)

    def test_matched_panel(self):
        # Verify the library before the benchmark loads it in this process.
        session_binding()
        with TemporaryDirectory() as temp:
            out = Path(temp)
            run(out)
            measurements = json.loads((out / "measurements.json").read_text())
        rows = measurements["profiles"]
        for profile, controls in measurements["controls"].items():
            for result in controls.values():
                self.assertLess(result["mean_um"], rows[profile]["slope"]["mean_um"])
        knife, card, edge = (rows[p] for p in ("knife", "card", "compliant_edge"))
        for result in rows.values():
            set_coat = result["set"]
            self.assertGreater(max(set_coat["means_um"]) - min(set_coat["means_um"]), 15)
            for field in ("rgb", "height"):
                self.assertEqual(set_coat[field], result["set-probe"][field])
            self.assertEqual(result["set-probe"]["stroke"]["picked_up"], 0)
            self.assertGreater(result["wet"]["stroke"]["picked_up"], 0)
            self.assertGreater(result["wet"]["front_peak_gain_um"], 1)
            self.assertGreater(result["return"]["stroke"]["picked_up"],
                               result["wet"]["stroke"]["picked_up"])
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

    def test_aged_underpaint_support_is_independent_of_action_type(self):
        for profile in ("card", "compliant_edge"):
            doc, labels = panel(profile)
            with self.subTest(profile=profile):
                samples = []
                for delay in (dict(op="wait", seconds=52),
                              stroke("blade", [[0, 130, 20, 0, 90], [52000, 130, 20, 0, 90]])):
                    with session_engine(doc) as engine:
                        for label, action in zip(labels, doc["actions"], strict=True):
                            if label == "set-probe":
                                continue  # Leave both surfaces untouched until the loaded pull.
                            engine.apply(delay if label == "set" else action)
                            if label == "slope":
                                samples.append((engine.stats(), heights(engine, SLOPE)))
                                break
                (wait_stats, wait_height), (hover_stats, hover_height) = samples
                self.assertEqual(wait_stats["time_seconds"], hover_stats["time_seconds"])
                self.assertAlmostEqual(wait_stats["last_stroke"]["deposited"],
                                       hover_stats["last_stroke"]["deposited"], delta=.0001)
                self.assertLess(max(abs(a - b) for a, b in zip(wait_height, hover_height, strict=True)), .0001)

    def test_explicit_profile_validation_and_journal_replay(self):
        doc, _ = panel("compliant_edge")
        for fields in (dict(profile="other"), dict(profile_version=2), dict(profile_flex_um=99), dict(kind="pad")):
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
