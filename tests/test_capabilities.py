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
        self.assertIn('"op":"capabilities"', cli("serve", "--help").stdout)
        fresh = catalog["fresh_study"]
        self.assertEqual(fresh["format"], "bristle-paint/2")
        self.assertCountEqual(fresh["tool_kinds"], ["knife", "pad", "sponge"])
        self.assertCountEqual(fresh["knife_profiles"], ["card", "compliant_edge"])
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

    def test_oil_and_documented_trial(self):
        guide = (ROOT / "Tool-capabilities.md").read_text()
        trial = guide.split("```jsonl\n")[1].split("```")[0]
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
            self.assertEqual(setup["default_brush"], "flat")
            self.assertEqual(setup["brushes"], {
                "flat": {"width": context["brushes_px"]["flat"], "profile": None},
            })
            self.assertEqual(setup["tools"], {})

            run = cli("serve", journal, "--context", commands=trial)
            replies = [json.loads(line) for line in run.stdout.splitlines()]
            self.assertTrue(all(r["ok"] for r in replies), replies)
            self.assertGreater(replies[3]["last_stroke"]["deposited"], 0)
            self.assertEqual(replies[-1]["revision"], 3)
            self.assertEqual(json.loads(cli("capabilities", journal).stdout), live)
            reopened = cli("serve", journal, "--context", commands=trial.splitlines()[-2] + "\n")
            self.assertEqual(json.loads(reopened.stdout.splitlines()[-1]), replies[-2])

    def test_configured_study_and_archived_kernel(self):
        guide = (ROOT / "Tool-capabilities.md").read_text()
        additions = json.loads(guide.split("```json\n")[1].split("```")[0])
        study = json.loads((ROOT / "studies/artist-flat.json").read_text())
        study.update(additions, actions=[])
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            source, journal = folder / "alt.json", folder / "alt.sqlite"
            source.write_text(json.dumps(study))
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
            result = cli("serve", journal, "--study", source, "--context",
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
