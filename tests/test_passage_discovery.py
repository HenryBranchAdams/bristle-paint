"""Inspect paint by following the requests advertised by a live journal."""
import json
from importlib.util import find_spec
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

from test_operation_directory import serve
from test_relief_replay import cli


class PassageDiscovery(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.journal = self.folder / "passage.sqlite"

    def open_study(self, *, mapped=False, calibrated=False):
        canvas = {"width": 48, "height": 32}
        if mapped:
            canvas["ground_map"] = dict(sample_id="level", width=1, height=1, pitch_mm=[48, 32],
                                        mm_per_unit=1, datum_um=0, full_indent_um=10,
                                        paint_unit_um=40, height_um_f32le="AAAAAA==")
        study: dict[str, object] = dict(format="bristle-paint/2", canvas=canvas, brushes={"wash": 8})
        if calibrated:
            study["charge_calibration"] = dict(mm_per_unit=1, paint_unit_um=40, base_density_mg_per_mm3=1.2)
        path = self.folder / "study.json"
        path.write_text(json.dumps(study))
        ready, = serve(self.journal, options=("--study", path))
        _, directory = serve(self.journal, ready["discover"])
        return directory

    def card(self, directory, name):
        _, card = serve(self.journal, directory["directory"][name]["lookup"])
        self.assertTrue(card.pop("ok"), card)
        self.assertEqual(card, json.loads(cli("capabilities", self.journal, "--operation", name).stdout))
        return card

    def paint_passage(self, color="#963822"):
        _, loaded, stroke = serve(self.journal, dict(op="load", id="charge", brush="wash", color=color),
                                  dict(op="stroke", id="passage", brush="wash", preview=False,
                                       points=[[0, 5, 16, .8, 90], [160, 42, 16, .8, 90]]))
        self.assertTrue(loaded["ok"], loaded)
        self.assertGreater(stroke["last_stroke"]["deposited"], 0)
        return stroke

    def test_observe_a_painted_crop_under_the_discovered_light(self):
        directory = self.open_study(mapped=True)
        stroke = self.paint_passage()
        observe = self.card(directory, "observe")
        schema = observe["input_schema"]
        self.assertEqual(schema["required"], ["op"])
        props = schema["properties"]
        self.assertEqual(props.keys(), {"op", "crop", "view_divisor", "light", "paint_summary"})
        lamp = props["light"]
        self.assertEqual(set(lamp["required"]), {"azimuth_deg", "elevation_deg", "ambient"})
        self.assertEqual(lamp["properties"]["elevation_deg"]["maximum"], 90)
        self.assertEqual([item["maximum"] for item in props["crop"]["prefixItems"]], [47, 31, 48, 32])
        self.assertEqual(props["view_divisor"]["maximum"], 4096)
        self.assertIn("image", observe["result_fields"])
        self.assertIn("paint_summary", observe["result_fields"])
        request = dict(observe["example"], view_divisor=2, light=lamp["examples"][0])
        _, reading, head = serve(self.journal, request, dict(op="context"))
        self.assertEqual(reading["revision_id"], head["revision_id"])
        self.assertEqual(head["revision_id"], stroke["revision_id"])
        summary = reading["paint_summary"]
        self.assertEqual(summary["crop"], request["crop"])
        self.assertGreater(summary["native_volume"], 0)
        self.assertGreater(summary["peak_thickness_um"], 0)
        width, height = summary["crop"][2:]
        png = Path(reading["image"]).read_bytes()
        self.assertEqual(struct.unpack(">II", png[16:24]), ((width + 1) // 2, (height + 1) // 2))

    def test_compare_color_and_surface_lighting_at_the_same_revision(self):
        for mapped in (False, True):
            with self.subTest(mapped=mapped):
                self.journal = self.folder / f"color-{mapped}.sqlite"
                directory = self.open_study(mapped=mapped)
                stroke = self.paint_passage()
                card = self.card(directory, "observe")
                settled = card["example"]
                color = card["color_example"]
                self.assertEqual({key: value for key, value in color.items() if key != "light"}, settled)
                self.assertEqual(color["light"]["ambient"], 1)
                self.assertNotIn("cast_shadow", color["light"])
                _, lit_view, color_view, later_view, head = serve(
                    self.journal, settled, color, settled, dict(op="context"))
                self.assertTrue(all(reply["ok"] for reply in (lit_view, color_view, later_view, head)))
                for reply in (lit_view, color_view, later_view, head):
                    self.assertEqual(reply["revision_id"], stroke["revision_id"])
                self.assertEqual(lit_view["paint_summary"], color_view["paint_summary"])
                self.assertEqual(lit_view, later_view)
                self.assertNotEqual(Path(lit_view["image"]).read_bytes(), Path(color_view["image"]).read_bytes())

    @unittest.skipUnless(find_spec("jsonschema"), "requires the evaluation environment's jsonschema")
    def test_oil_relief_observe_schema_agrees_with_light_validation(self):
        from jsonschema import Draft202012Validator

        directory = self.open_study(mapped=True)
        stroke = self.paint_passage()
        card = self.card(directory, "observe")
        schema = card["input_schema"]
        Draft202012Validator.check_schema(schema)
        validator = Draft202012Validator(schema)
        legacy, relief = schema["properties"]["light"]["examples"]
        bare_model = dict(legacy, model="oil-relief-v1")
        shadow = schema["properties"]["light"]["properties"]["cast_shadow"]["examples"][0]
        samples = [(None, None), (legacy, None), (relief, None),
                   (dict(relief, ground_gain=.04), None),
                   (dict(relief, ground_gain=1.1), "ground_gain"),
                   (dict(legacy, ground_gain=0), "ground_gain"),
                   (dict(relief, slope_gain=0, wet_depth_um=.01), None),
                   (dict(relief, slope_gain=32, wet_depth_um=1000), None),
                   (dict(legacy, wet_depth_um=12), "wet_depth_um"),
                   (dict(bare_model, wet_depth_um=12), "slope_gain"),
                   (dict(bare_model, slope_gain=2), "wet_depth_um"),
                   (dict(relief, slope_gain=32.01), "slope_gain"),
                   (dict(relief, wet_depth_um=.009), "wet_depth_um"),
                   (dict(relief, model="unknown"), "model"),
                   (dict(relief, cast_shadow=shadow), None),
                   (dict(legacy, cast_shadow=shadow), "cast_shadow"),
                   (dict(relief, cast_shadow=dict(shadow, direct_fraction=1.2)), "cast_shadow.direct_fraction")]
        requests = [dict(op="observe", light=light) for light, _ in samples]
        _, *replies = serve(self.journal, *requests)
        for request, reply, (_, key) in zip(requests, replies, samples, strict=True):
            with self.subTest(light=request["light"]):
                self.assertEqual(validator.is_valid(request), key is None)
                self.assertEqual(reply["ok"], key is None, reply)
                if key is None:
                    self.assertEqual(reply["revision_id"], stroke["revision_id"])
                else:
                    self.assertEqual(reply["field"], f"light.{key}")

    def test_trace_finds_the_brush_stroke_and_returns_its_revision(self):
        directory = self.open_study()
        stroke = self.paint_passage()
        trace = self.card(directory, "trace")
        props = trace["input_schema"]["properties"]
        self.assertEqual(props.keys(), {"op", "at", "crop", "sample_ms"})
        interval = props["sample_ms"]
        self.assertEqual((interval["minimum"], interval["maximum"], interval["default"]), (.1, 3600000, 20))
        self.assertEqual(props["at"]["minimum"], 1)
        _, brush = serve(self.journal, directory["implements"]["wash"]["lookup"])
        _, named = serve(self.journal, brush["operations"]["trace"])
        _, head, context, report = serve(self.journal, dict(op="wait", id="wait", seconds=0),
                                         named["prerequisite_request"], named["example"])
        self.assertEqual(context["recent_actions"][-2]["brush"], "wash")
        self.assertGreater(head["revision"], report["revision"])
        self.assertEqual(report["revision_id"], stroke["revision_id"])
        self.assertGreater(report["events"], 0)
        self.assertGreater(report["samples"], 1)
        with ZipFile(report["trace"]) as archive:
            meta = json.loads(archive.read("metadata.json"))
            self.assertEqual((meta["brush"], meta["revision_id"]), ("wash", stroke["revision_id"]))
            self.assertEqual(meta["crop_xywh"], named["example"]["crop"])
            self.assertTrue({"hairs.npy", "times.npy", "transfers.bin"}.issubset(archive.namelist()))

    def test_follow_a_loaded_brush_store_into_a_receiver(self):
        directory = self.open_study(mapped=True, calibrated=True)
        stroke = self.paint_passage()
        carry = self.card(directory, "carry")
        schema = carry["input_schema"]
        self.assertEqual(set(schema["required"]), {"op", "after"})
        props = schema["properties"]
        self.assertEqual(props.keys(), {"op", "after", "at", "source", "receiver", "routes", "brush_store"})
        name, store = props["brush_store"]["prefixItems"]
        self.assertEqual(name["enum"], ["wash"])
        self.assertEqual(set(store["enum"]), {"tip", "belly", "skin", "pocket"})
        _, brush = serve(self.journal, directory["implements"]["wash"]["lookup"])
        _, named = serve(self.journal, brush["operations"]["carry"])
        request = dict(named["example"], routes=True)
        _, report, head = serve(self.journal, request, dict(op="context"))
        self.assertEqual((report["revision_id"], head["revision_id"]), (stroke["revision_id"], stroke["revision_id"]))
        self.assertEqual(report["brush_store"], ["wash", "tip"])
        self.assertEqual(report["receiver_xywh"], request["receiver"])
        marked, deposited = report["stages"]
        self.assertEqual(marked["revision"], 1)
        self.assertGreater(marked["marked"]["volume_mm3"], 0)
        self.assertGreater(deposited["in_receiver"]["mass_mg"], 0)
        self.assertTrue(deposited["routes"])
        _, by_region = serve(self.journal, dict(op="carry", after=2, source=request["receiver"]))
        self.assertIsNone(by_region["receiver_xywh"])
        self.assertGreater(by_region["stages"][0]["on_canvas"]["native_volume"], 0)

    def test_measure_the_layer_stack_and_an_opaque_pair(self):
        directory = self.open_study(mapped=True)
        stroke = self.paint_passage()
        card = self.card(directory, "measure")
        props = card["input_schema"]["properties"]
        self.assertEqual(props.keys(), {"op", "crop", "layers", "opaque_pair"})
        tagged, untagged = props["opaque_pair"]["prefixItems"]
        self.assertEqual({code.upper() for code in tagged["enum"]}, {"BU", "CR", "CY", "CB", "TW"})
        self.assertEqual(tagged["enum"], untagged["enum"])
        self.assertFalse(props["layers"]["default"])
        _, reading, head = serve(self.journal, dict(card["example"], layers=True, opaque_pair=["tW", "TW"]),
                                 dict(op="context"))
        self.assertEqual((reading["revision_id"], head["revision_id"]), (stroke["revision_id"], stroke["revision_id"]))
        with ZipFile(reading["measurement"]) as archive:
            meta = json.loads(archive.read("metadata.json"))
            self.assertEqual(meta["opaque_pair"]["codes"], ["TW", "TW"])
            self.assertEqual(meta["crop_xywh"], card["example"]["crop"])
            self.assertEqual(meta["layers"]["order"], "ground to air")
            self.assertTrue({"layer_offsets.npy", "amount.npy", "ground_um.npy", "opaque_mixture.png"}
                            .issubset(archive.namelist()))

    def test_weigh_a_calibrated_passage_without_a_mapped_ground(self):
        directory = self.open_study(calibrated=True)
        stroke = self.paint_passage()
        weigh = self.card(directory, "weigh")
        relief = self.card(directory, "capture-relief")
        self.assertTrue(weigh["available"])
        self.assertFalse(relief["available"])
        self.assertNotIn("example", relief)
        self.assertEqual(weigh["input_schema"]["properties"].keys(), {"op", "crop"})
        self.assertEqual(relief["input_schema"]["properties"].keys(), {"op", "crop", "output"})
        self.assertEqual(set(relief["input_schema"]["required"]), {"op", "output"})
        self.assertIn("region", weigh["result_fields"])
        _, reading, setup = serve(self.journal, weigh["example"], relief["prerequisite_request"])
        self.assertEqual(reading["revision_id"], stroke["revision_id"])
        self.assertEqual(reading["region"]["crop"], weigh["example"]["crop"])
        self.assertGreater(reading["region"]["total_mg"], 0)
        self.assertAlmostEqual(reading["region"]["total_mg"], reading["region"]["volume_mm3"] * 1.2)
        self.assertLessEqual(reading["region"]["total_mg"], reading["on_canvas"]["total_mg"])
        self.assertTrue(setup["ok"], setup)

    def test_compare_paint_on_neutral_backings_with_the_discovered_palette(self):
        directory = self.open_study(calibrated=True)
        card = self.card(directory, "backings")
        props = card["input_schema"]["properties"]
        self.assertEqual(props.keys(), {"op", "at", "crop", "dark", "light", "film_palette"})
        self.assertEqual((props["dark"]["default"], props["light"]["default"]), (.053, .75))
        film = props["film_palette"]
        self.assertEqual(set(film["required"]), {"basis", "format", "native_pair", "coefficient_unit",
                                                 "paints", "backings", "spectrum_to_linear_srgb"})
        parts = film["properties"]
        self.assertEqual(set(parts["paints"]["additionalProperties"]["required"]), {"load_color", "absorption", "scattering"})
        self.assertEqual(parts["backings"]["required"], ["white"])
        self.assertEqual(parts["backings"]["properties"]["white"]["minItems"], 3)
        self.assertTrue(parts["native_pair"]["uniqueItems"])
        example = film["examples"][0]
        palette = dict(example, coefficient_unit="per micrometre")
        base = example["paints"][example["native_pair"][1]]
        stroke = self.paint_passage(base["load_color"])
        _, native, reading, head = serve(self.journal, card["example"], dict(card["example"], film_palette=palette),
                                         dict(op="context"))
        self.assertTrue(native["ok"], native)
        self.assertEqual((reading["revision_id"], head["revision_id"]), (stroke["revision_id"], stroke["revision_id"]))
        self.assertLess(reading["window"]["bare_fraction"], 1)
        self.assertGreater(reading["window"]["mean_thickness_um"], 0)
        with ZipFile(reading["measurement"]) as archive:
            meta = json.loads(archive.read("metadata.json"))
            self.assertEqual(meta["requested_neutral_reflectances"], [.053, .75])
            self.assertEqual(meta["original_revision_id"], stroke["revision_id"])
            self.assertTrue({"contrast_ratio.npy", "backing_difference.npy", "dark-coated.png",
                             "light-bare.png", "film-palette.json"}.issubset(archive.namelist()))

    def test_recover_from_observation_typos_and_missing_paint_or_calibration(self):
        self.open_study(mapped=True)
        _, typo, bad_lamp, no_stroke, no_mass, head = serve(self.journal,
            dict(op="observe", paint_sumary=True), dict(op="observe", light={"azimuth_degg": 32}),
            dict(op="trace"), dict(op="weigh"), dict(op="context"))
        cases = [(typo, "unknown_field", "paint_sumary"), (bad_lamp, "unknown_field", "light.azimuth_degg"),
                 (no_stroke, "missing_prerequisite", "at"), (no_mass, "missing_prerequisite", "charge_calibration")]
        for error, reason, field in cases:
            self.assertFalse(error["ok"])
            self.assertTrue(error["error"])
            self.assertEqual((error["reason"], error.get("field")), (reason, field))
        _, see, lamp, stroke, charge = serve(self.journal, *(error["recover"] for error, _, _ in cases))
        self.assertEqual((see["operation"], lamp["operation"], stroke["operation"]), ("observe", "observe", "stroke"))
        self.assertEqual((charge["configuration"], charge["field"]), ("study", "charge_calibration"))
        _, view, before, saved, traced = serve(self.journal, dict(see["example"], light=lamp["light"]),
                                               dict(op="context"), stroke["example"], dict(op="trace"))
        self.assertEqual(view["revision_id"], head["revision_id"])
        self.assertEqual(before["revision"], 0)
        self.assertEqual((saved["revision"], traced["revision"]), (1, 1))

    def test_capture_one_revision_in_a_fresh_directory(self):
        directory = self.open_study(mapped=True)
        card = self.card(directory, "capture-relief")
        self.assertTrue(card["available"])
        self.assertIn("fresh", " ".join(card["prerequisites"]))
        self.assertEqual([item["minimum"] for item in card["input_schema"]["properties"]["crop"]["prefixItems"]],
                         [0, 0, 2, 2])
        self.assertFalse(self.card(directory, "weigh")["available"])
        stem = self.folder / "surface"
        request = dict(card["example"], crop=[7, 12, 5, 4], output=str(stem))
        stroke = self.paint_passage()
        _, captured, duplicate, narrow, head = serve(self.journal, request, request,
            dict(request, crop=[7, 12, 1, 4], output=str(self.folder / "narrow")), dict(op="context"))
        self.assertEqual(Path(captured["capture"]), stem.resolve())
        self.assertEqual((captured["samples"], captured["pitch_um"]), (1, 1000))
        self.assertEqual(captured["end_revision_id"], stroke["revision_id"])
        self.assertEqual(captured["end_revision_id"], head["revision_id"])
        self.assertEqual(captured["view_xywh"][2:], [5, 4])
        self.assertTrue((stem / "fields.bin").stat().st_size)
        manifest = json.loads((stem / "manifest.json").read_bytes())
        self.assertEqual(manifest["revision"], 2)
        self.assertEqual((duplicate["reason"], duplicate.get("field")), ("destination_exists", "output"))
        self.assertEqual((narrow["reason"], narrow.get("field")), ("invalid_value", "crop"))
        _, guide = serve(self.journal, duplicate["recover"])
        self.assertEqual(guide["operation"], "capture-relief")

    def test_rejected_reading_points_to_the_input_or_saved_setting(self):
        directory = self.open_study()
        stroke = self.paint_passage()
        _, held = serve(self.journal, dict(op="inventory", brush="wash"))
        palette = self.card(directory, "backings")["input_schema"]["properties"]["film_palette"]["examples"][0]
        base = palette["native_pair"][1]
        incomplete = dict(palette["paints"])
        incomplete[base] = {key: value for key, value in incomplete[base].items() if key != "absorption"}
        cases = [
            (dict(op="observe", light={}), "missing_prerequisite", "light"),
            (dict(op="observe", view_divisor=0), "invalid_value", "view_divisor"),
            (dict(op="measure", opaque_pair=["TW", "missing"]), "invalid_value", "opaque_pair"),
            (dict(op="measure", layers=1), "invalid_value", "layers"),
            (dict(op="trace", at=1), "missing_prerequisite", "at"),
            (dict(op="trace", sample_ms=0), "invalid_value", "sample_ms"),
            (dict(op="carry"), "missing_field", "after"),
            (dict(op="carry", after=2, at=1), "invalid_revision", "at"),
            (dict(op="carry", after=1, source=[0, 0, 1, 1], brush_store=["wash", "tip"]),
             "conflicting_fields", "brush_store"),
            (dict(op="carry", after=1, brush_store=["typo", "tip"]), "unknown_brush", "brush_store[0]"),
            (dict(op="carry", after=2, source=[0, 0, 1, 1], receiver=[47, 31, 4, 4]),
             "invalid_value", "receiver"),
            (dict(op="backings", dark=.5001, light=.5002), "invalid_value", "light"),
            (dict(op="backings", film_palette=dict(palette, basis="sRGB")), "invalid_value", "film_palette.basis"),
            (dict(op="backings", film_palette=dict(palette, paints=incomplete)),
             "missing_field", f"film_palette.paints.{base}.absorption"),
            (dict(op="backings", film_palette=dict(palette, backings={})), "missing_field", "film_palette.backings.white"),
            (dict(op="backings", film_palette=dict(palette, coefficient_unit="per micrometre")),
             "missing_prerequisite", "film_palette.coefficient_unit"),
            (dict(op="capture-relief", output=str(self.folder / "capture")), "missing_prerequisite", "canvas.ground_map"),
        ]
        _, *errors = serve(self.journal, *(request for request, _, _ in cases))
        for (request, reason, field), error in zip(cases, errors, strict=True):
            with self.subTest(request=request["op"], field=field):
                self.assertFalse(error["ok"])
                self.assertEqual((error["reason"], error.get("field")), (reason, field))
        _, *fixed, head, after = serve(self.journal, *(error["recover"] for error in errors),
                                       dict(op="context"), dict(op="inventory", brush="wash"))
        self.assertTrue(all(reply["ok"] for reply in fixed))
        self.assertEqual(head["revision_id"], stroke["revision_id"])
        self.assertEqual(held["stores"], after["stores"])

    def test_describing_passage_readings_leaves_the_painted_journal_and_neighbors_intact(self):
        directory = self.open_study(mapped=True, calibrated=True)
        stroke = self.paint_passage()
        neighbor = self.folder / "color-note.txt"
        neighbor.write_text("Retain the warm edge.")

        def files():
            return {p.relative_to(self.folder): p.read_bytes() if p.is_file() else None
                    for p in self.folder.rglob("*")}

        before = files()
        names = ("observe", "measure", "weigh", "trace", "carry", "backings", "capture-relief")
        lines = "".join(json.dumps(directory["directory"][name]["lookup"]) + "\n" for name in names)
        output = cli("serve", self.journal, "--context", "--progress", commands=lines)
        ready, *descriptions = map(json.loads, output.stdout.splitlines())
        self.assertEqual(ready["revision_id"], stroke["revision_id"])
        self.assertNotIn("Replaying saved painting", output.stderr)
        for name, card in zip(names, descriptions, strict=True):
            self.assertTrue(card.pop("ok"), card)
            self.assertTrue(card["effects"])
            self.assertTrue(card["result_fields"])
            self.assertEqual(card, json.loads(cli("capabilities", self.journal, "--operation", name).stdout))
        self.assertEqual(files(), before)
