"""Discover operations and named implements through the public journal interface."""
import gzip
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from test_relief_replay import ROOT, cli


# Public requests accepted by serve, including its outer session-exit handler.
LIVE_OPERATIONS = {
    "capabilities", "context", "checkpoint", "quit", "load", "stroke", "wipe", "wait",
    "preview-stroke", "keep-preview", "inventory", "observe", "set-appearance", "measure", "weigh",
    "trace", "carry", "backings", "capture-relief", "taper", "orient", "turn-lift",
    "shape-lift", "retime", "move-stroke", "set-pressure", "resample",
}


def serve(journal, *requests, options=()):
    lines = "".join(json.dumps(request) + "\n" for request in requests)
    replies = cli("serve", journal, "--context", *options, commands=lines)
    return [json.loads(line) for line in replies.stdout.splitlines()]


class OperationDirectory(unittest.TestCase):
    def test_opening_directory_leads_to_every_public_operation_and_cli_help(self):
        with TemporaryDirectory() as folder:
            journal = Path(folder) / "painting.sqlite"
            ready, = serve(journal)
            _, catalog = serve(journal, ready["discover"])
            directory = catalog["directory"]
            self.assertEqual(directory.keys(), LIVE_OPERATIONS)
            _, *details = serve(journal, *(entry["lookup"] for entry in directory.values()))
            for (name, entry), detail in zip(directory.items(), details, strict=True):
                with self.subTest(name=name):
                    self.assertTrue(entry["purpose"])
                    self.assertIn("prerequisites", entry)
                    self.assertTrue(detail["ok"], detail)
                    self.assertEqual(detail["operation"], name)
            for name in ("all", "serve", "render", "regrid", "film",
                         "fork", "revise-stroke", "revise-strokes", "relief-replay"):
                command = catalog["command_help"][name].split()
                self.assertEqual(command[:2], ["python3", "paint.py"])
                help_text = cli(*command[2:]).stdout
                self.assertIn("usage:", help_text)
                if name == "serve":
                    self.assertIn("--checkpoint-mib", help_text)
                if name == "all":
                    self.assertIn("capabilities", help_text)

    def test_appearance_discovery_requires_a_live_viewer(self):
        with TemporaryDirectory() as folder:
            journal = Path(folder) / "painting.sqlite"
            _, description = serve(journal, dict(op="capabilities", operation="set-appearance"))
            self.assertIn("--live-assets", description["prerequisites"][0])
            self.assertEqual(description["input_schema"]["required"], ["op", "appearance"])
            self.assertEqual(description["reset_example"]["appearance"], {"preset": "soft-light"})
            ready, rejected, head = serve(journal, description["example"], dict(op="context"))
            self.assertFalse(rejected["ok"])
            self.assertEqual(rejected["reason"], "live_viewer_required")
            self.assertEqual(rejected["recover"], dict(op="capabilities", operation="set-appearance"))
            self.assertEqual(head["revision_id"], ready["revision_id"])

    def test_find_a_lifting_tool_and_read_its_retained_paint(self):
        with TemporaryDirectory() as folder:
            journal = Path(folder) / "passage.sqlite"
            kit = Path(folder) / "kit.json"
            kit.write_text(json.dumps(dict(canvas=dict(width=120, height=80), brushes={"wall-flat": 24},
                                           tools={"cloth": dict(kind="pad", width=18, depth=10, capacity=40)})))
            ready, _, _, lift = serve(journal,
                dict(op="load", id="charge", brush="wall-flat", color="#913b29"),
                dict(op="stroke", id="passage", brush="wall-flat", preview=False,
                     points=[[0, 30, 40, .85, 90], [160, 90, 40, .85, 90]]),
                dict(op="stroke", id="lift", tool="cloth", preview=False, points=[[0, 60, 40, .9, 17]]),
                options=("--setup", kit))
            self.assertGreater(lift["last_stroke"]["picked_up"], 0)
            _, catalog = serve(journal, ready["discover"])
            entry = next(item for item in catalog["implements"].values() if "lift" in item["purpose"].lower())
            _, cloth = serve(journal, entry["lookup"])
            self.assertEqual(cloth["family"], "pad")
            self.assertNotIn("load", cloth["operations"])
            _, inventory = serve(journal, cloth["operations"]["inventory"])
            self.assertEqual(json.loads(cli("capabilities", journal, "--operation", "inventory", "--tool", "cloth").stdout),
                             {key: value for key, value in inventory.items() if key != "ok"})
            _, reading = serve(journal, inventory["example"])
            self.assertEqual((reading["tool"], reading["revision"]), ("cloth", 3))
            self.assertAlmostEqual(reading["load"], lift["last_stroke"]["picked_up"], places=5)

    def test_brush_inventory_describes_and_returns_its_bins_and_tip_profile(self):
        with TemporaryDirectory() as folder:
            journal = Path(folder) / "painting.sqlite"
            ready, = serve(journal)
            _, catalog = serve(journal, ready["discover"])
            _, brush = serve(journal, catalog["implements"]["flat"]["lookup"])
            _, detail = serve(journal, brush["operations"]["inventory"])
            schema = detail["input_schema"]
            self.assertEqual(schema["$schema"], "https://json-schema.org/draft/2020-12/schema")
            self.assertEqual(schema["properties"]["brush"]["const"], "flat")
            bins = schema["properties"]["bins"]
            self.assertEqual((bins["minimum"], bins["maximum"]), (1, 128))
            self.assertIn("tip_profile", schema["properties"])
            _, low, high, invalid = serve(journal, dict(detail["example"], bins=1, tip_profile=True),
                                          dict(detail["example"], bins=128), dict(detail["example"], bins=129))
            self.assertEqual(len(high["across"]), 128)
            self.assertEqual(low["across"][0]["range"], [0, 1])
            self.assertTrue(low["tip_recession_um"]["flat"])
            self.assertFalse(invalid["ok"])
            self.assertEqual(json.loads(cli("capabilities", journal, "--brush", "flat").stdout),
                             {key: value for key, value in brush.items() if key != "ok"})

    def test_rejected_selector_returns_a_field_and_runnable_recovery(self):
        with TemporaryDirectory() as folder:
            journal = Path(folder) / "painting.sqlite"
            serve(journal)
            cases = [
                (dict(op="capabilities", tool="missing"), "unknown wet tool", "unknown_tool", "tool"),
                (dict(op="capabilities", brush="missing"), "unknown brush", "unknown_brush", "brush"),
                (dict(op="inventory", tool="missing"), "unknown wet tool", "unknown_tool", "tool"),
                (dict(op="capabilities", operation="missing"), "choose a painting operation", "unknown_operation", "operation"),
                (dict(op="capabilities", toool="flat"), "unknown capabilities fields: toool", "unknown_field", "toool"),
            ]
            _, *errors = serve(journal, *(request for request, *_ in cases))
            for (_, wording, reason, field), error in zip(cases, errors, strict=True):
                self.assertFalse(error["ok"])
                self.assertIn(wording, error["error"])
                self.assertEqual((error["reason"], error["field"]), (reason, field))
            _, *recoveries = serve(journal, *(error["recover"] for error in errors))
            self.assertTrue(all(recovery["ok"] for recovery in recoveries))
            rejected = cli("capabilities", journal, "--brush", "missing", check=False)
            self.assertEqual(rejected.returncode, 1)
            self.assertIn("unknown brush", rejected.stderr)

    def test_direct_guards_and_session_fields_recover_at_the_same_head(self):
        with TemporaryDirectory() as folder:
            journal = Path(folder) / "painting.sqlite"
            wait = dict(op="wait", id="dry", seconds=0)
            _, accepted = serve(journal, wait)
            cases = [
                (dict(op="wait", seconds=0), "missing_field", "id"),
                (dict(wait, id=""), "invalid_value", "id"),
                (dict(wait, seconds=1), "id_conflict", "id"),
                (dict(wait, id="second", if_revision=0), "stale_revision", "if_revision"),
                (dict(wait, id="second", if_revision_id="0" * 64), "stale_revision", "if_revision_id"),
                (dict(wait, id="second", if_revision=-1), "invalid_value", "if_revision"),
                (dict(wait, id="second", preview=[0, 0, 0, 2]), "invalid_value", "preview"),
                (dict(wait, id="second", view_divisor=0), "invalid_value", "view_divisor"),
                (dict(op="wait", id="second"), "missing_field", "seconds"),
                (dict(op="wait", id="second", seconds=-1), "invalid_value", "seconds"),
                (dict(op="context", action_revision=200), "invalid_value", "action_revision"),
                (dict(op="inventory", brush="flat", bins=129), "invalid_value", "bins"),
                (dict(op="inventory", tip_profile="yes"), "invalid_value", "tip_profile"),
                (dict(op="quit", close=True), "unknown_field", "close"),
            ]
            _, *errors, head = serve(journal, *(q for q, _, _ in cases), {"op": "context"})
            self.assertEqual(head["revision_id"], accepted["revision_id"])
            _, *recovered = serve(journal, *(e["recover"] for e in errors))
            for (request, reason, field), error, next_reply in zip(cases, errors, recovered, strict=True):
                with self.subTest(request=request):
                    self.assertFalse(error["ok"])
                    self.assertEqual((error["reason"], error.get("field")), (reason, field))
                    self.assertTrue(next_reply["ok"], next_reply)
                    if reason == "stale_revision":
                        self.assertEqual(next_reply["revision_id"], head["revision_id"])

    def test_unknown_fields_keep_their_spelling_in_direct_and_nested_requests(self):
        with TemporaryDirectory() as folder:
            journal = Path(folder) / "painting.sqlite"
            stroke = dict(op="stroke", points=[[0, 4, 4, .5, 90]])
            path = dict(polyline=[[4, 4], [9, 4]], pressure=.5, duration_ms=30)
            invalid_path = dict(op="stroke", path={**path, "pressure, unused": 1})
            cases = [
                ({"op": "wipe", "id": "wipe", "fraction": .5, "fraction, unused": .2}, "fraction, unused"),
                ({"op": "observe", "crop, unused": 1, "crop": [0, 0, 4, 4]}, "crop, unused"),
                (dict(invalid_path, id="stroke"), "path.pressure, unused"),
                (dict(op="orient", stroke=invalid_path, rotation_fraction=.5), "stroke.path.pressure, unused"),
                (dict(op="observe", light={"ambient, unused": .5}), "light.ambient, unused"),
                (dict(op="preview-stroke", variants=[{"label": "lift", "label, unused": 1, "actions": [stroke]}]),
                 "variants[0].label, unused"),
                (dict(op="preview-stroke", actions=[{"op": "wipe", "fraction, unused": .2}, stroke]),
                 "actions[0].fraction, unused"),
            ]
            _, *errors, head = serve(journal, *(req for req, _ in cases), dict(op="context"))
            self.assertEqual(head["revision"], 0)
            _, *recovered = serve(journal, *(error["recover"] for error in errors))
            for (_, field), error, card in zip(cases, errors, recovered, strict=True):
                with self.subTest(field=field):
                    self.assertFalse(error["ok"])
                    self.assertEqual((error["reason"], error["field"]), ("unknown_field", field))
                    self.assertTrue(card["ok"], card)

    def test_session_cards_lead_from_discovery_through_one_wait_to_checkpoint_and_close(self):
        with TemporaryDirectory() as folder:
            journal = Path(folder) / "painting.sqlite"
            study = Path(folder) / "study.json"
            study.write_text(json.dumps(dict(format="bristle-paint/2", canvas=dict(width=32, height=16))))
            ready, = serve(journal, options=("--study", study))
            _, root = serve(journal, ready["discover"])
            names = ("capabilities", "context", "wait", "checkpoint", "quit")
            _, *cards = serve(journal, *(root["directory"][name]["lookup"] for name in names))
            caps, context, wait, checkpoint, quit_session = cards
            for name, card in zip(names, cards, strict=True):
                self.assertEqual(card["input_schema"]["properties"]["op"]["const"], name)
                self.assertTrue(card["effects"])
                self.assertTrue(card["result_fields"])
            self.assertEqual(caps["input_schema"]["properties"].keys(), {"op", "operation", "tool", "brush", "configuration", "field"})
            self.assertEqual(context["input_schema"]["properties"].keys(), {"op", "action_revision"})
            schema = wait["input_schema"]
            self.assertEqual(set(schema["required"]), {"op", "id", "seconds"})
            self.assertEqual(schema["properties"].keys(), {"op", "id", "if_revision", "if_revision_id", "seconds", "preview", "view_divisor"})
            self.assertEqual((schema["properties"]["seconds"]["minimum"], schema["properties"]["seconds"]["maximum"]), (0, 86400))
            for card in (checkpoint, quit_session):
                self.assertEqual(card["input_schema"]["properties"].keys(), {"op"})
            delay = dict(wait["example"], seconds=0, if_revision=0, if_revision_id=ready["revision_id"])
            _, index, applied, retried, head, saved, closed = serve(journal, caps["example"], delay, delay,
                dict(context["example"], action_revision=1), checkpoint["example"], quit_session["example"],
                dict(op="wait", id="too-late", seconds=1), options=("--checkpoint-mib", "4"))
            self.assertEqual(index["directory"], root["directory"])
            self.assertEqual(applied["revision"], 1)
            self.assertTrue(retried["repeated"])
            self.assertEqual(head["selected_action"]["action"], {"op": "wait", "seconds": 0})
            self.assertEqual(saved["revision_id"], head["revision_id"])
            self.assertEqual(Path(saved["checkpoint"]).stat().st_size, saved["bytes"])
            self.assertEqual(closed, {"ok": True, "closed": True})

    def test_archived_metadata_matches_offline_without_replay_or_new_artifacts(self):
        with TemporaryDirectory() as folder:
            journal = Path(folder) / "archived.sqlite"
            saved = gzip.decompress((ROOT / "tests/fixtures/pre-sponge-blade-profiles.sqlite.gz").read_bytes())
            journal.write_bytes(saved)
            neighbor = Path(folder) / "neighbor.txt"
            neighbor.write_bytes(b"another painter's notes")
            checks = [({}, []), ({"tool": "blade"}, ["--tool", "blade"]),
                      ({"operation": "inventory", "brush": "flat"}, ["--operation", "inventory", "--brush", "flat"])]
            lines = "".join(json.dumps(dict(op="capabilities", **selectors)) + "\n" for selectors, _ in checks)
            session = cli("serve", journal, "--context", "--progress", commands=lines)
            ready, root, blade, brush = map(json.loads, session.stdout.splitlines())
            self.assertGreater(ready["revision"], 0)
            self.assertEqual(root["saved_journal"]["engine"], "e9a6e830bfeb968b991b04809c7631c6c1e77ff7fd029abce8ee8b327b88ef2d")
            self.assertEqual(ready["history_engine"], root["saved_journal"]["engine"])
            self.assertEqual(blade["settings"]["profile"], "compliant_edge")
            self.assertNotIn("Replaying saved painting", session.stderr)
            for (_, args), live in zip(checks, (root, blade, brush), strict=True):
                self.assertTrue(live.pop("ok"))
                self.assertEqual(live, json.loads(cli("capabilities", journal, *args).stdout))
            self.assertCountEqual(Path(folder).iterdir(), [journal, neighbor])
            self.assertEqual(journal.read_bytes(), saved)
            self.assertEqual(neighbor.read_bytes(), b"another painter's notes")
