"""Check shared dispatch, retention and restart when contact families overlap."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

from test_relief_replay import ROOT, cli

sys.path.insert(0, str(ROOT / "engine"))
from fixtures.blade_profiles import Engine, document


def crossing():
    study = document("card")
    study["brush_profiles"] = {"flat": "firm-sparse-v1"}
    study["tools"].update({
        "edge": dict(kind="knife", profile="compliant_edge", width=24, depth=14, capacity=115),
        "pad": dict(kind="pad", width=26, depth=17, capacity=90),
        "sponge": dict(kind="sponge", width=26, depth=17, capacity=90, pattern_seed=29),
    })
    study["actions"] = [
        dict(op="load", tool="blade", color="#c79457", tracer=1),
        dict(op="stroke", tool="blade", points=[[0,22,45,.84,90],[375,112,43,.87,90]]),
        dict(op="load", brush="flat", color="#3f6479", amount=.7, tracer=.3),
        dict(op="stroke", brush="flat", points=[[0,38,59,.76,14],[260,91,41,.75,24],[306,101,41,0,18]]),
        dict(op="load", tool="sponge", color="#597047", amount=.43),
        dict(op="stroke", tool="sponge", points=[[0,42,43,.64,0],[230,89,46,.71,20]]),
        dict(op="stroke", tool="pad", points=[[0,49,44,.84,90],[230,80,44,.9,90]]),
        dict(op="stroke", tool="edge", points=[[0,85,45,.98,84,-.93],[220,52,44,.98,79,-.93]]),
    ]
    return study


class ToolFamilies(unittest.TestCase):
    def test_crossing_switches_tools_and_preserves_native_material(self):
        study = crossing()
        strokes = {}
        with Engine(study) as engine:
            for action in study["actions"]:
                engine.apply(action)
                stats = engine.stats()
                self.assertAlmostEqual(stats["balance_error"], 0., delta=.001)
                if action["op"] == "stroke":
                    strokes[action.get("tool", "flat")] = stats["last_stroke"]
            tracer = stats["tracer"]
            held_donor = sum(tracer["on_brushes"].values()) + sum(tracer["on_tools"].values())
            self.assertAlmostEqual(tracer["supplied"], tracer["wiped"] + held_donor +
                                   engine.lib.bp_canvas_donor(engine.handle), delta=.001)

        self.assertGreater(strokes["blade"]["deposited"], 0)
        self.assertGreater(strokes["flat"]["picked_up"], 0)
        self.assertGreater(strokes["sponge"]["deposited"], 0)
        self.assertGreater(strokes["sponge"]["picked_up"], 0)
        self.assertGreater(strokes["pad"]["picked_up"], strokes["pad"]["deposited"])
        self.assertGreater(strokes["edge"]["displaced_volume"], 0)

        with TemporaryDirectory() as folder:
            folder = Path(folder)
            source, journal = folder / "crossing.json", folder / "crossing.sqlite"
            source.write_text(json.dumps(study))
            quit_request = '{"op":"quit"}\n'
            # Inventory forces reconstruction even when a preview is cached.
            inventory = '{"op":"inventory","tool":"pad"}\n'
            first = cli("serve", journal, "--study", source, "--checkpoint-mib", 16,
                        commands=inventory + '{"op":"checkpoint"}\n' + quit_request)
            reopened = cli("serve", journal, "--checkpoint-mib", 16, commands=inventory + quit_request)
            before = json.loads(first.stdout.splitlines()[1])
            after = json.loads(reopened.stdout.splitlines()[1])
            self.assertEqual(after.pop("checkpoint_status")["status"], "restored")
            before.pop("checkpoint_status", None)
            self.assertEqual(before, after)
            self.assertGreater(after["load"], 0)

            for original, dest, flags in ((source, "study", ()), (journal, "journal", ("--journal",))):
                cli("relief-replay", "capture", original, folder / dest, *flags, "--every-ms", 55)
            for name in ("manifest.json", "fields.bin"):
                self.assertEqual((folder / "study" / name).read_bytes(), (folder / "journal" / name).read_bytes())
            manifest = json.loads((folder / "journal" / "manifest.json").read_text())
            for revision in (2, 4, 6, 7, 8):
                states = [frame for frame in manifest["frames"] if frame["revision"] == revision]
                for field in ("albedo_sha256", "surface_sha256"):
                    self.assertGreater(len({state[field] for state in states}), 2)


if __name__ == "__main__":
    unittest.main()
