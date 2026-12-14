"""Exercise capability discovery through the public CLI and live protocol."""
import gzip
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from test_relief_replay import ROOT, cli


class Capabilities(unittest.TestCase):
    def test_catalog_and_errors(self):
        catalog = json.loads(cli("capabilities").stdout)
        self.assertIsNone(catalog["saved_journal"])
        self.assertTrue((ROOT / catalog["guide"]).is_file())
        self.assertIn(catalog["guide"], cli("capabilities", "--help").stdout)
        serve_help = cli("serve", "--help").stdout
        self.assertIn('"op":"capabilities"', serve_help)
        self.assertIn("discover request", " ".join(serve_help.split()))
        fresh = catalog["fresh_study"]
        self.assertEqual(fresh["format"], "bristle-paint/2")
        self.assertCountEqual(fresh["tool_kinds"], ["knife", "pad", "sponge", "brayer"])
        self.assertCountEqual(fresh["knife_profiles"], ["card", "compliant_edge"])
        # The native engine uses this order to identify the tuft.
        self.assertEqual(fresh["brush_heads"], [
            "round-v1", "filbert-v1", "rake-v1", "fan-v1", "liner-v1", "oil-flat-v1",
            "oil-flat-v2", "oil-flat-v3", "round-v2", "mop-v1", "round-v3", "oil-flat-v4",
        ])
        self.assertEqual(fresh["brush_blend"], {"op": "capabilities", "configuration": "setup", "field": "brush_blend"})
        self.assertEqual(fresh["brush_tint"], {"op": "capabilities", "configuration": "setup", "field": "brush_tint"})
        self.assertCountEqual(fresh["brush_profiles"], ["firm-sparse-v1", "compliant-dense-v1"])
        with TemporaryDirectory() as temp:
            journal = Path(temp) / "absent.sqlite"
            missing = cli("capabilities", journal, check=False)
            self.assertEqual(missing.returncode, 1)
            self.assertIn("unable to open database", missing.stderr)
            self.assertFalse(journal.exists())
            journal.write_text("not a journal")
            invalid = cli("capabilities", journal, check=False)
            self.assertEqual(invalid.returncode, 1)
            self.assertIn("not a database", invalid.stderr)
            self.assertEqual(journal.read_text(), "not a journal")

    def test_oil_and_guarded_partial_charge(self):
        requests = [
            dict(op="load", id="load", if_revision=0, brush="flat", color="#cb945f",
                 amount=.5, tip_fraction=1, range=[0, .5]),
            dict(op="wipe", id="wipe", if_revision=1, brush="flat", fraction=.35, range=[0, .25]),
            dict(op="stroke", id="stroke", if_revision=2, brush="flat", preview=False,
                 points=[[0, 70, 100, 0, 75, -.4], [45, 80, 100, .35, 75, -.4],
                         [215, 150, 102, .32, 75, -.4], [260, 164, 104, 0, 75, -.4]]),
            dict(op="inventory", brush="flat", bins=8),
            dict(op="observe", crop=[45, 55, 155, 90], paint_summary=True),
        ]
        trial = "".join(json.dumps(request) + "\n" for request in requests)
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            journal = folder / "oil.sqlite"
            created = cli("serve", journal, "--oil-fast", "--context", commands=(
                '{"op":"capabilities"}\n'
                '{"op":"capabilities","preview":true}\n'
                '{"op":"quit"}\n'
            ))
            context, live, bad, _ = map(json.loads, created.stdout.splitlines())
            self.assertTrue(live.pop("ok"))
            self.assertFalse(bad["ok"])
            self.assertNotIn("fresh_study", context)
            self.assertEqual(context["revision"], 0)
            self.assertEqual(list(folder.iterdir()), [journal])
            before = journal.read_bytes()
            self.assertEqual(json.loads(cli("capabilities", journal).stdout), live)
            self.assertEqual(journal.read_bytes(), before)
            self.assertEqual(list(folder.iterdir()), [journal])
            setup = live["saved_journal"]
            load = json.loads(cli("capabilities", journal, "--operation", "load").stdout)
            self.assertIn("volume_mm3", load["volume_dose"])
            self.assertNotIn("calibrated_dose", load)
            self.assertEqual(setup["default_brush"], "flat")
            self.assertEqual(setup["brushes"], {
                "flat": {"width": context["brushes_px"]["flat"], "profile": None},
            })
            self.assertEqual(setup["tools"], {})
            self.assertEqual(setup["cell_pitch_um"], context["canvas"]["cell_pitch_um"])

            run = cli("serve", journal, "--context", commands=trial)
            replies = [json.loads(line) for line in run.stdout.splitlines()]
            self.assertTrue(all(r["ok"] for r in replies), replies)
            self.assertGreater(replies[3]["last_stroke"]["deposited"], 0)
            self.assertEqual(replies[-1]["revision"], 3)
            self.assertEqual(json.loads(cli("capabilities", journal).stdout), live)
            reopened = cli("serve", journal, "--context", commands=trial.splitlines()[-2] + "\n")
            self.assertEqual(json.loads(reopened.stdout.splitlines()[-1]), replies[-2])

    def test_new_agent_can_run_the_discovered_examples(self):
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            study, journal = folder / "small.json", folder / "paint.sqlite"
            study.write_text(json.dumps(dict(format="bristle-paint/2", canvas=dict(width=73, height=41),
                                            brushes={"small": 8}, actions=[])))

            def serve(*requests, options=()):
                lines = "".join(json.dumps(item) + "\n" for item in requests)
                return [json.loads(line) for line in cli("serve", journal, *options, commands=lines).stdout.splitlines()]

            ready, = serve(options=("--study", study))
            _, catalog = serve(ready["discover"])
            self.assertEqual(catalog["saved_journal"]["canvas_px"], [73, 41])
            self.assertNotIn("capture-relief", catalog["painting_operations"])
            _, *cards = serve(*(dict(catalog["describe"], operation=name) for name in catalog["painting_operations"]))
            self.assertTrue(all(c["ok"] for c in cards))
            self.assertNotIn("volume_dose", next(c for c in cards if c["operation"] == "load"))
            stroke = next(c for c in cards if c["operation"] == "stroke")
            self.assertEqual(json.loads(cli("capabilities", journal, "--operation", "stroke").stdout),
                             {k: v for k, v in stroke.items() if k != "ok"})
            self.assertTrue(all(0 <= x < 73 and 0 <= y < 41 for _, x, y, *_ in stroke["example"]["points"]))
            _, *results = serve(*(c["example"] for c in cards if "example" in c))
            self.assertTrue(all(row["ok"] for row in results), results)
            _, error = serve(dict(catalog["describe"], operation="missing"))
            self.assertFalse(error["ok"])
            self.assertIn("preview-stroke", error["error"])

    def test_configured_study_and_archived_kernel(self):
        kit = {
            "canvas": {"width": 240, "height": 150},
            "brushes": {"flat": 60},
            "brush_profiles": {"flat": "firm-sparse-v1"},
            "tools": {
                "blade": dict(kind="knife", profile="card", width=48, depth=28, capacity=150),
                "lift": dict(kind="pad", pickup_allocation="proportional", width=38, depth=22, capacity=95),
                "dab": dict(kind="sponge", pattern_seed=29, width=38, depth=22, capacity=95),
            },
        }
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            source, journal = folder / "alt.json", folder / "alt.sqlite"
            source.write_text(json.dumps(kit))
            requests = [
                dict(op="load", id="blade", if_revision=0, tool="blade", color="#cb945f"),
                dict(op="stroke", id="plane", if_revision=1, tool="blade",
                     points=[[0, 110, 90, .84, 90], [300, 190, 90, .84, 90]], preview=False),
                dict(op="load", id="pad-load", if_revision=2, tool="lift", color="#cb945f"),
                dict(op="stroke", id="lift", if_revision=2, tool="lift",
                     points=[[0, 150, 90, .73, 90]], preview=False),
                dict(op="stroke", id="dab", if_revision=3, tool="dab",
                     points=[[0, 170, 90, .85, 90]], preview=False),
            ]
            result = cli("serve", journal, "--setup", source, "--context",
                         commands="".join(json.dumps(request) + "\n" for request in requests))
            replies = [json.loads(line) for line in result.stdout.splitlines()]
            self.assertEqual([row["ok"] for row in replies], [True, True, True, False, True, True])
            self.assertIn("acquires its load from the canvas", replies[3]["error"])
            self.assertGreater(replies[2]["last_stroke"]["deposited"], 0)
            self.assertGreater(replies[4]["last_stroke"]["picked_up"], 0)
            self.assertGreater(replies[5]["last_stroke"]["picked_up"], 0)
            catalog = json.loads(cli("capabilities", journal).stdout)
            setup = catalog["saved_journal"]
            self.assertEqual(setup["brushes"]["flat"]["profile"], "firm-sparse-v1")
            self.assertEqual(set(setup["tools"]), {"blade", "lift", "dab"})
            self.assertEqual(setup["tools"]["blade"]["profile"], "card")
            self.assertEqual(setup["tools"]["lift"]["pickup_allocation"], "proportional")
            self.assertEqual(setup["tools"]["dab"]["pattern_seed"], 29)

            fixture = ROOT / "tests/fixtures/pre-sponge-blade-profiles.sqlite.gz"
            archive = folder / "archived.sqlite"
            archived_bytes = gzip.decompress(fixture.read_bytes())
            archive.write_bytes(archived_bytes)
            legacy = json.loads(cli("capabilities", archive).stdout)
            self.assertEqual(legacy["fresh_study"], catalog["fresh_study"])
            self.assertNotEqual(legacy["saved_journal"]["engine"], setup["engine"])
            self.assertEqual(archive.read_bytes(), archived_bytes)
