"""Choose a saved implement and use its charge controls through the painting interface."""
import json
from importlib.util import find_spec
from pathlib import Path
import shlex
import subprocess
from tempfile import TemporaryDirectory
from typing import Any
import unittest

from test_painter_setup import exchange
from test_relief_replay import cli, follow_hint


EDIT_ENVELOPE = {"id", "if_revision", "if_revision_id", "preview", "view_divisor"}

KIT: dict[str, Any] = dict(canvas=dict(width=48, height=24), brushes={"pin": 8, "broad": 18},
           brush_profiles={"pin": "firm-sparse-v1", "broad": "compliant-dense-v1"},
           tools={"scraper": dict(kind="knife", width=12, depth=6, capacity=12, profile="card"),
                  "flex": dict(kind="knife", width=9, depth=5, capacity=8, profile="compliant_edge"),
                  "rag": dict(kind="pad", width=14, depth=5, capacity=16),
                  "daub": dict(kind="sponge", width=7, depth=5, capacity=8, pattern_seed=33),
                  "press": dict(kind="brayer", width=5, capacity=12,
                                rolling=dict(version=1, radius_px=4, sectors=8, compliance_um=50)),
                  "wheel": dict(kind="brayer", width=4, capacity=8,
                                rolling=dict(version=1, radius_px=2, sectors=2, compliance_um=20))})


class ChargeDiscovery(unittest.TestCase):
    def test_load_one_roller_sector_then_wipe_and_retry_the_original_edit(self):
        kit = dict(canvas=dict(width=48, height=24), brushes={"detail": 12},
                   tools={"press": dict(kind="brayer", width=7, capacity=40,
                                        rolling=dict(version=1, radius_px=4, sectors=5, compliance_um=80))})
        with TemporaryDirectory() as folder:
            journal = Path(folder) / "rolled.sqlite"
            ready, = exchange(journal, options=("--setup", json.dumps(kit)))
            _, directory = exchange(journal, ready["discover"])
            press = next(entry for entry in directory["implements"].values() if "roll" in entry["purpose"].lower())
            _, implement = exchange(journal, press["lookup"])
            _, load, wipe, inventory = exchange(journal, *(implement["operations"][op] for op in ("load", "wipe", "inventory")))
            for card in (load, wipe):
                offline = cli("capabilities", journal, "--operation", card["operation"], "--tool", "press")
                self.assertEqual({k: v for k, v in card.items() if k != "ok"}, json.loads(offline.stdout))
            span = load["input_schema"]["properties"]["sectors"]
            self.assertEqual(span["default"], [0, 5])
            self.assertEqual([(pos["minimum"], pos["maximum"]) for pos in span["prefixItems"]], [(0, 4), (1, 5)])
            edit = dict(load["sector_example"], if_revision=0, if_revision_id=ready["revision_id"])
            _, loaded, charged, cleaned, retry, remaining = exchange(
                journal, edit, inventory["example"], dict(wipe["example"], fraction=.5), edit, inventory["example"])
            self.assertEqual((loaded["revision"], cleaned["revision"]), (1, 2))
            self.assertAlmostEqual(charged["load"], 6)
            self.assertAlmostEqual(charged["donor"], 1.5)
            self.assertAlmostEqual(remaining["load"], 3)
            self.assertAlmostEqual(remaining["donor"], .75)
            self.assertEqual((retry["repeated"], retry["revision_id"]), (True, loaded["revision_id"]))
            self.assertEqual(remaining["revision_id"], cleaned["revision_id"])

    def test_a_brush_explains_its_legal_doses_and_places_paint_on_one_edge(self):
        plain = dict(format="bristle-paint/2", canvas=dict(width=64, height=48), brushes={"lining": 20})
        calibrated = dict(plain, charge_calibration=dict(mm_per_unit=1, paint_unit_um=100,
                                                          base_density_mg_per_mm3=1, donor_density_mg_per_mm3=2,
                                                          capacity_mm3={"lining": 10}))
        with TemporaryDirectory() as folder:
            root = Path(folder)
            cases = [("unscaled", plain, {"amount"}), ("oil", None, {"amount", "volume_mm3"}),
                     ("calibrated", calibrated, {"amount", "volume_mm3", "mass_mg"})]
            for name, study, doses in cases:
                with self.subTest(name=name):
                    journal = root / (name + ".sqlite")
                    study_path = root / (name + ".json")
                    if study is not None:
                        study_path.write_text(json.dumps(study))
                    options = ("--study", study_path) if study is not None else ()
                    ready, = exchange(journal, options=options)
                    _, directory = exchange(journal, ready["discover"])
                    brush = directory["saved_journal"]["default_brush"]
                    _, implement = exchange(journal, directory["implements"][brush]["lookup"])
                    _, load, wipe = exchange(journal, *(implement["operations"][op] for op in ("load", "wipe")))
                    props = load["input_schema"]["properties"]
                    oil_fields = {"medium"} if name == "oil" else set()
                    self.assertEqual(set(props), EDIT_ENVELOPE | doses | oil_fields | {
                        "op", "brush", "color", "range", "feather", "mode", "donor_color", "tracer",
                        "tip_fraction", "coat_fraction"})
                    self.assertEqual(set(wipe["input_schema"]["properties"]), EDIT_ENVELOPE | {
                        "op", "brush", "range", "feather", "fraction"})
                    self.assertEqual({field: props[field]["default"] for field in (
                        "range", "feather", "amount", "tracer", "coat_fraction", "mode")},
                        dict(range=[0, 1], feather=0, amount=1, tracer=0, coat_fraction=0, mode="replace"))
                    self.assertNotIn("default", props["tip_fraction"])
                    self.assertIn("native", props["tip_fraction"]["description"].lower())
                    self.assertEqual(props["feather"]["maximum"], .5)
                    self.assertEqual(wipe["input_schema"]["properties"]["fraction"]["default"], 1)
                    self.assertEqual(set(load["dose_forms"]["available"]), doses)
                    self.assertEqual(json.loads(cli("capabilities", journal, "--operation", "load", "--brush", brush).stdout),
                                     {k: v for k, v in load.items() if k != "ok"})
                    edge = dict(load["edge_example"], amount=.4, donor_color="#2233aa", tracer=.25,
                                tip_fraction=.75, coat_fraction=.1, range=[.6, 1], feather=.03)
                    read = dict(load["read_charge"], bins=4)
                    _, loaded, charged, cleaned, after = exchange(journal, edge, read, dict(wipe["example"], fraction=1), read)
                    self.assertTrue(loaded["ok"], loaded)
                    self.assertGreater(charged["stores"]["skin"]["native_volume"], 0)
                    self.assertGreater(charged["across"][3]["total"]["native_donor_volume"], 0)
                    self.assertEqual(charged["across"][0]["total"]["native_volume"], 0)
                    self.assertTrue(cleaned["ok"], cleaned)
                    self.assertEqual(after["total"]["native_volume"], 0)
                    if study is calibrated:
                        base = dict(op="load", color="#112233", donor_color="#445566", tracer=.5)
                        _, by_mass, mass, by_volume, volume, weighed, full = exchange(journal,
                            dict(base, id="weighed", mass_mg=1.5), read, dict(base, id="measured", volume_mm3=2), read,
                            load["dose_forms"]["read_capacity"], dict(base, id="full"))
                        self.assertTrue(by_mass["ok"] and by_volume["ok"])
                        self.assertAlmostEqual(mass["total"]["volume_mm3"], 1, places=5)
                        self.assertAlmostEqual(volume["total"]["total_mg"], 3, places=5)
                        self.assertAlmostEqual(weighed["brushes"][brush]["internal_capacity_mm3"], 10, places=5)
                        self.assertAlmostEqual(full["brushes"][brush]["fill"], 1, places=5)

    @unittest.skipUnless(find_spec("jsonschema"), "requires the evaluation environment's jsonschema")
    def test_general_and_scoped_schemas_accept_the_same_charge_requests_as_the_handlers(self):
        from jsonschema import Draft202012Validator

        with TemporaryDirectory() as folder:
            journal = Path(folder) / "kit.sqlite"
            ready, = exchange(journal, options=("--setup", json.dumps(KIT)))
            _, directory = exchange(journal, ready["discover"])
            _, load, wipe = exchange(journal, *(directory["directory"][op]["lookup"] for op in ("load", "wipe")))
            general = {}
            for card in (load, wipe):
                schema = card["input_schema"]
                Draft202012Validator.check_schema(schema)
                general[card["operation"]] = Draft202012Validator(schema)
            load_common = {"color", "amount", "medium", "tracer", "mode"}
            brush_only = {"range", "feather", "tip_fraction", "coat_fraction", "volume_mm3", "donor_color"}
            for name, entry in directory["implements"].items():
                selector = "brush" if name in KIT["brushes"] else "tool"
                _, implement = exchange(journal, entry["lookup"])
                operations = ["wipe"] if name == "rag" else ["load", "wipe"]
                _, *cards = exchange(journal, *(implement["operations"][op] for op in operations))
                for card in cards:
                    op = card["operation"]
                    with self.subTest(name=name, op=op):
                        expected = {"op", selector} | EDIT_ENVELOPE
                        if op == "load":
                            expected |= load_common
                            if selector == "brush":
                                expected |= brush_only
                            if name in ("wheel", "press"):
                                expected.add("sectors")
                        else:
                            expected.add("fraction")
                            if selector == "brush":
                                expected |= {"range", "feather"}
                        schema = card["input_schema"]
                        self.assertEqual(set(schema["properties"]), expected)
                        self.assertFalse(schema["additionalProperties"])
                        self.assertEqual(schema["properties"][selector]["const"], name)
                        Draft202012Validator.check_schema(schema)
                        edit = dict(card["example"], id=f"test-{op}-{name}")
                        Draft202012Validator(schema).validate(edit)
                        general[op].validate(edit)
                        _, result = exchange(journal, edit)
                        self.assertTrue(result["ok"], result)
            cases: list[tuple[str, dict, bool]] = [
                ("load", {"medium": .45}, True), ("load", {"medium": 1.01}, False),
                ("load", {"tool": "scraper", "medium": .7}, True),
                ("load", {}, True), ("load", {"brush": "pin", "range": [0, .5], "feather": .5}, True),
                ("load", {"donor_color": "#cabCab", "tracer": 1}, True),
                ("load", {"amount": 1, "volume_mm3": 0}, False), ("load", {"donor_color": "#AABBcc"}, False),
                ("load", {"tool": "press", "sectors": [7, 8]}, True), ("load", {"tool": "wheel", "sectors": [1, 3]}, False),
                ("load", {"tool": "press", "sectors": [2, 2]}, False), ("wipe", {"range": [.5, .5]}, False),
                ("load", {"tool": "scraper", "mode": "topup", "amount": 1, "tracer": .2}, True),
                ("load", {"tool": "rag"}, False), ("load", {"sectors": [0, 1]}, False),
                ("load", {"tool": "daub", "range": [0, 1]}, False), ("load", {"tool": "scraper", "brush": "pin"}, False),
                ("load", {"tool": "missing"}, False), ("load", {"field": 4}, False),
                ("wipe", {"tool": "rag", "fraction": 0}, True), ("wipe", {"tool": "press", "sectors": [0, 1]}, False),
                ("wipe", {"tool": "scraper", "range": [0, 1]}, False), ("wipe", {"brush": "pin", "feather": .51}, False),
            ]
            edits = []
            for i, (op, fields, valid) in enumerate(cases):
                edit = dict(op=op, id=f"boundary-{i}", **fields)
                if op == "load":
                    edit["color"] = "#12AbEF"
                with self.subTest(edit=edit):
                    self.assertEqual(general[op].is_valid(edit), valid)
                edits.append(edit)
            _, *results = exchange(journal, *edits)
            for (_, _, valid), edit, result in zip(cases, edits, results, strict=True):
                with self.subTest(edit=edit):
                    self.assertEqual(result["ok"], valid, result)

    def test_rejected_loads_preserve_picked_up_paint_and_return_scoped_help(self):
        with TemporaryDirectory() as folder:
            journal = Path(folder) / "wet.sqlite"
            _, _, _, lift, pad_before, brush_before = exchange(journal,
                dict(op="load", id="charge", color="#93482a"),
                dict(op="stroke", id="passage", preview=False, points=[[0, 4, 12, .8, 90], [150, 43, 12, .8, 90]]),
                dict(op="stroke", id="lift", tool="rag", preview=False, points=[[0, 24, 12, .8, 90]]),
                dict(op="inventory", tool="rag"), dict(op="inventory", brush="broad"), options=("--setup", json.dumps(KIT)))
            self.assertGreater(pad_before["load"], 0)
            self.assertGreater(brush_before["total"]["native_volume"], 0)
            palette = dict(op="load", color="#112233", id="rejected", if_revision=3)
            cases = [
                (dict(palette, tool="rag"), "unsupported_implement", "tool", {"operation": "stroke", "tool": "rag"}),
                (dict(palette, amount=0, volume_mm3=0), "conflicting_doses", "volume_mm3", {"operation": "load", "brush": "broad"}),
                (dict(palette, brush="pin", mass_mg=0), "unavailable_dose", "mass_mg", {"operation": "load", "brush": "pin"}),
                (dict(palette, donor_color="#445566"), "missing_field", "tracer", {"operation": "load", "brush": "broad"}),
                (dict(palette, volume_mm3=1e15), "dose_capacity", "volume_mm3", {"operation": "load", "brush": "broad"}),
                (dict(palette, tool="daub", range=[.5, 1]), "unknown_field", "range", {"operation": "load", "tool": "daub"}),
                (dict(palette, tool="wheel", sectors=[0, 3]), "invalid_value", "sectors[1]", {"operation": "load", "tool": "wheel"}),
                (dict(op="wipe", id="rejected", tool="scraper", feather=.1), "unknown_field", "feather",
                 {"operation": "wipe", "tool": "scraper"}),
            ]
            _, *errors = exchange(journal, *(edit for edit, *_ in cases))
            for (_, reason, field, scope), error in zip(cases, errors, strict=True):
                with self.subTest(error=error):
                    self.assertFalse(error["ok"])
                    self.assertTrue(error["error"])
                    self.assertEqual((error["reason"], error["field"]), (reason, field))
                    self.assertEqual(error["recover"], dict(op="capabilities", **scope))
            _, *recovery = exchange(journal, *(error["recover"] for error in errors))
            self.assertTrue(all(card["ok"] for card in recovery))
            self.assertEqual(recovery[0]["example"]["tool"], "rag")
            self.assertEqual(recovery[1]["input_schema"]["properties"]["brush"]["const"], "broad")
            _, pad_after, brush_after = exchange(journal, dict(op="inventory", tool="rag"), dict(op="inventory", brush="broad"))
            self.assertEqual((pad_after, brush_after), (pad_before, brush_before))
            self.assertEqual(lift["revision_id"], pad_after["revision_id"])

    def test_choose_by_mark_width_and_profile_or_follow_the_family_to_a_fresh_kit(self):
        fresh = json.loads(cli("capabilities").stdout)
        families = fresh["fresh_study"]["implement_families"]
        self.assertEqual(set(families), {"flat", "round", "mop", "filbert", "rake", "fan", "liner", "oil-flat", "knife", "pad", "sponge", "brayer"})
        self.assertIn("softens", families["mop"]["purpose"])
        self.assertIn("lift", families["pad"]["purpose"].lower())
        self.assertEqual(fresh["implements"]["flat"]["profile"], None)
        with TemporaryDirectory() as folder:
            journal = Path(folder) / "named.sqlite"
            ready, = exchange(journal, options=("--setup", json.dumps(KIT)))
            _, directory = exchange(journal, ready["discover"])
            entries = directory["implements"]
            self.assertEqual({name for name, item in entries.items() if item.get("is_default_brush")}, {"broad"})
            # Purpose searches for distinct marks should lead back to the painter's names.
            for name, mark in (("pin", "grouped tracks"), ("broad", "lower ridges"),
                               ("scraper", "fuller band"), ("flex", "thinner film"),
                               ("rag", "lift"), ("daub", "dab"), ("press", "roll")):
                with self.subTest(name=name):
                    self.assertIn(mark, entries[name]["purpose"].lower())
            _, *cards = exchange(journal, *(entry["lookup"] for entry in entries.values()))
            for (name, entry), card in zip(entries.items(), cards, strict=True):
                with self.subTest(name=name):
                    settings = card["settings"]
                    source = KIT["tools"].get(name, {})
                    self.assertEqual(entry["width_px"], source.get("width", KIT["brushes"].get(name)))
                    self.assertEqual(entry["width_px"], settings["width"])
                    if name in KIT["brushes"] or card["family"] == "knife":
                        self.assertEqual(entry["profile"], settings["profile"])
                    self.assertIn("wipe", card["charge"].lower())
                    self.assertEqual(card["operations"]["inventory"]["operation"], "inventory")
                    if name == "rag":
                        self.assertIn("canvas", card["charge"].lower())
                        self.assertIn("discard", card["charge"].lower())
            _, *setup = exchange(journal, *(family["lookup"] for family in families.values()))
            for name, guide in zip(families, setup, strict=True):
                field = {"flat": "brushes", "round": "brush_heads", "filbert": "brush_heads",
                         "rake": "brush_heads", "fan": "brush_heads", "mop": "brush_heads",
                         "liner": "brush_heads", "oil-flat": "brush_heads"}.get(name, "tools." + name)
                self.assertEqual((guide["configuration"], guide["field"]), ("setup", field))
                self.assertEqual(guide["input_schema"]["type"], "object")

    def test_an_unavailable_pad_load_has_the_same_runnable_correction_online_and_offline(self):
        with TemporaryDirectory() as folder:
            journal = Path(folder) / "painter's wet panel.sqlite"
            _, rejected = exchange(journal, dict(op="capabilities", operation="load", tool="rag"),
                                   options=("--setup", json.dumps(KIT)))
            self.assertFalse(rejected["ok"])
            self.assertEqual((rejected["reason"], rejected["field"]), ("unsupported_implement", "tool"))
            _, stroke = exchange(journal, rejected["recover"])
            bad = cli("capabilities", journal, "--operation", "load", "--tool", "rag", check=False)
            self.assertEqual(bad.returncode, 1)
            self.assertIn(rejected["error"], bad.stderr)
            hint = bad.stderr.splitlines()[-1]
            self.assertEqual(shlex.split(hint)[2:4], ["capabilities", str(journal)])
            self.assertEqual(json.loads(follow_hint(hint)), {k: v for k, v in stroke.items() if k != "ok"})
            self.assertEqual(stroke["example"]["tool"], "rag")

    def test_cli_correction_can_select_a_pad_and_journal_named_like_options(self):
        with TemporaryDirectory() as folder:
            journal = Path(folder) / "--painter's wet panel.sqlite"
            setup = dict(canvas=KIT["canvas"], tools={"--lift": KIT["tools"]["rag"]})
            exchange(journal, options=("--setup", json.dumps(setup)))
            error = cli("capabilities", "--tool=--lift", "--operation", "load", "--", journal.name,
                        cwd=journal.parent, check=False)
            self.assertEqual(error.returncode, 1, error.stderr)
            correction = shlex.split(error.stderr.splitlines()[-1])
            stroke = subprocess.run(correction, cwd=journal.parent, text=True, capture_output=True)
            self.assertEqual(stroke.returncode, 0, stroke.stderr)
            self.assertEqual(json.loads(stroke.stdout)["example"]["tool"], "--lift")
