"""Inspect paint by following the requests advertised by a live journal."""
import json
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
        study = dict(format="bristle-paint/2", canvas=canvas, brushes={"wash": 8})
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
        palette = dict(film["examples"][0], coefficient_unit="per micrometre")
        base = palette["paints"][palette["native_pair"][1]]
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
