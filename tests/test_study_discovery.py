"""Author a portable study from public discovery and inspect its saved setup."""
import gzip
import json
import shlex
import subprocess
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
import unittest

from bristle_paint import BRUSH_HEADS
from fixtures.oil import studio_study
from test_painter_setup import exchange
from test_relief_replay import ROOT, cli, follow_hint
from test_setup_discovery import offline


class StudyDiscovery(unittest.TestCase):
    def mapped_study(self, brush):
        with TemporaryDirectory() as folder:
            journal = Path(folder) / "mapped.sqlite"
            exported = Path(folder) / "mapped.json"
            kit = {"canvas": {"width": 24, "height": 12}, "brushes": {brush: 8}}
            exchange(journal, options=("--setup", json.dumps(kit)))
            cli("export", journal, exported)
            return json.loads(exported.read_text())

    def assert_import_correction(self, document, field, expected_card):
        with TemporaryDirectory() as folder:
            journal = Path(folder) / "painting.sqlite"
            source = Path(folder) / "study.json"
            source.write_text(json.dumps(document))
            rejected = cli("serve", journal, "--context", "--study", source, check=False)
            self.assertEqual(rejected.returncode, 1, rejected.stderr)
            self.assertIn(f"(field {field})", rejected.stderr)
            self.assertFalse(journal.exists())
            correction = subprocess.run(shlex.split(rejected.stderr.splitlines()[-1]), text=True, capture_output=True)
            self.assertEqual(correction.returncode, 0, correction.stderr)
            card = json.loads(correction.stdout)
            self.assertEqual((card["configuration"], card["field"]), ("study", expected_card))
            return rejected.stderr, card

    def test_invalid_pressure_in_a_later_imported_pose_points_to_its_tuple_component(self):
        action = dict(op="stroke", points=[[0, 5, 5, .8, 90], [20, 8, 6, 2, 90]])
        study = dict(format="bristle-paint/2", canvas={"width": 24, "height": 12}, actions=[action])
        self.assert_import_correction(study, "actions.0.points.1.3", "actions.stroke.points.<item>.3")

    def test_imported_ferrule_range_identifies_the_rejected_endpoint(self):
        study = dict(format="bristle-paint/2", canvas={"width": 24, "height": 12})
        cases = [(dict(op="wipe", range=[-.25, .75]), 0),
                 (dict(op="load", color="#336699", range=[.5, 1.2]), 1)]
        for action, endpoint in cases:
            with self.subTest(action=action):
                self.assert_import_correction(dict(study, actions=[action]), f"actions.0.range.{endpoint}",
                                              f"actions.{action['op']}.range.{endpoint}")

    def test_an_unknown_imported_key_keeps_its_literal_spelling(self):
        for key in ("range[0]", "bad[0]", "fraction, unused"):
            with self.subTest(key=key):
                study = dict(format="bristle-paint/2", canvas={"width": 24, "height": 12},
                             actions=[{"op": "wipe", key: .2, "fraction": .5}])
                self.assert_import_correction(study, f"actions.0.{key}", "actions.wipe")

    def test_follow_the_study_stroke_correction_with_the_original_pad(self):
        study = dict(format="bristle-paint/2", canvas={"width": 24, "height": 12},
                     tools={"linen": {"kind": "pad", "width": 4, "depth": 3, "capacity": 8}})
        invalid = dict(study, actions=[dict(op="load", color="#ad6343", tool="linen")])
        message, card = self.assert_import_correction(invalid, "actions.0.tool", "actions.stroke")
        self.assertIn('"tool": "linen"', message)
        stroke = dict(card["example"], tool="linen")
        with TemporaryDirectory() as folder:
            source = Path(folder) / "corrected.json"
            source.write_text(json.dumps(dict(study, actions=[stroke])))
            _, head = exchange(Path(folder) / "corrected.sqlite", dict(op="context", action_revision=1),
                               options=("--study", source))
            self.assertEqual((head["revision"], head["selected_action"]["action"]), (1, stroke))

    def test_imported_charge_rejections_name_the_input_and_offer_a_supported_operation(self):
        study = dict(format="bristle-paint/2", canvas={"width": 24, "height": 12}, brushes={"reed": 8},
                     tools={"cloth": {"kind": "pad", "width": 4, "depth": 3, "capacity": 8}})
        load = dict(op="load", color="#ad6343")
        cases = [(dict(load, donor_color="#3187aa"), "tracer", "actions.load.tracer"),
                 (dict(load, tool="cloth"), "tool", "actions.stroke"),
                 (dict(load, tool="clot"), "tool", "actions.load.tool"),
                 (dict(load, brush="reedd"), "brush", "actions.load.brush"),
                 (dict(load, brush="reedd", range=[-.25, .75]), "brush", "actions.load.brush"),
                 ({**load, "brush": "typo", "brush.note": "unused"}, "brush", "actions.load.brush"),
                 (dict(op="wipe", tool="cloth", range=[-.25, .75]), "range", "actions.wipe"),
                 (dict(load, amount=.5, volume_mm3=1), "volume_mm3", "actions.load.volume_mm3")]
        for action, field, card in cases:
            with self.subTest(action=action):
                message, _ = self.assert_import_correction(dict(study, actions=[action]), f"actions.0.{field}", card)
                if action["op"] == "wipe":
                    self.assertIn('Omit "range" when using tool "cloth"', message)

    def test_unconfigured_brush_in_material_settings_links_to_the_named_map(self):
        study = self.mapped_study("reed")
        cases = [
            (dict(brush_profiles={"reedd": "firm-sparse-v1"}), "brush_profiles"),
            (dict(brush_heads={"reedd": "round-v1"}), "brush_heads"),
            (dict(brush_blend={"reedd": dict(version=1, span=1, length=.7, travel_gain=.7,
                                             falloff=2, leading_bias=.2)}), "brush_blend"),
            (dict(retained_bend_mm={"reedd": .1}), "retained_bend_mm"),
            (dict(tip_recession_um={"reedd": [[0, 0], [1, 20]]}), "tip_recession_um"),
            (dict(charge_calibration={"base_density_mg_per_mm3": 1.2, "capacity_mm3": {"reedd": 1}}),
             "charge_calibration.capacity_mm3"),
            (dict(brush_feed={"by_brush": {"reedd": {"wet_length_widths": 1, "recharge_seconds": .4}}}),
             "brush_feed.by_brush"),
            (dict(wet_rework={"full_contact_depth": .7, "squeeze_depth": {"by_brush": {"reedd": .5}}}),
             "wet_rework.squeeze_depth.by_brush"),
        ]
        for fields, path in cases:
            with self.subTest(field=path):
                self.assert_import_correction(dict(study, **fields), path + ".reedd", path)

    def test_study_guidance_follows_the_native_rejection_when_other_settings_are_invalid(self):
        light = dict(azimuth_deg=30, elevation_deg=45, ambient=.3)
        canvas = dict(width=20, height=14, light=light)
        for bad_profile in ("firm-sparse-v1", 12):
            with self.subTest(profile=bad_profile):
                document = dict(format="bristle-paint/2", canvas=canvas, brush_profiles={"reedd": bad_profile})
                error, _ = self.assert_import_correction(document, "canvas.light", "canvas.light")
                self.assertIn("surface lighting needs a ground_map", error)
        study = self.mapped_study("flat")
        document = dict(study, tip_recession_um={"flat": [[0, 0], [0, 20]]},
                        charge_calibration={"base_density_mg_per_mm3": 1.2, "capacity_mm3": {"typo": 1}})
        error, _ = self.assert_import_correction(document, "tip_recession_um", "tip_recession_um")
        self.assertIn("tip profile positions must increase strictly", error)

    def test_oil_relief_study_light_requires_the_model_and_both_controls(self):
        document = self.mapped_study("flat")
        legacy = dict(azimuth_deg=218, elevation_deg=32, ambient=.55)
        model = dict(legacy, model="oil-relief-v1")
        cases = [(dict(legacy, slope_gain=2), "slope_gain"),
                 (dict(model, wet_depth_um=12), "slope_gain"),
                 (dict(model, slope_gain=2), "wet_depth_um"),
                 (dict(model, slope_gain=2, wet_depth_um=12, model="unknown"), "model")]
        for light, key in cases:
            with self.subTest(light=light):
                rejected = dict(document, canvas=dict(document["canvas"], light=light))
                path = f"canvas.light.{key}"
                self.assert_import_correction(rejected, path, path)

        light = dict(model, slope_gain=2, wet_depth_um=12)
        complete = dict(document, canvas=dict(document["canvas"], light=light))
        with TemporaryDirectory() as folder:
            journal, source, exported = (Path(folder) / name for name in ("view.sqlite", "study.json", "export.json"))
            source.write_text(json.dumps(complete))
            lookup = dict(op="capabilities", configuration="study", field="canvas.light")
            _, card = exchange(journal, lookup, options=("--study", source))
            self.assertEqual(card["saved_journal"]["value"], light)
            cli("export", journal, exported)
            self.assertEqual(json.loads(exported.read_bytes())["canvas"]["light"], light)

    def test_compound_squeeze_depth_rejection_locates_its_missing_map_or_unknown_sibling(self):
        base = dict(format="bristle-paint/2", canvas={"width": 20, "height": 14})
        owner = "wet_rework.squeeze_depth"
        cases = [({"by_brush": {"flat": 1}, "unused": 2}, owner + ".unused", owner),
                 ({}, owner + ".by_brush", owner + ".by_brush"),
                 ({"by_brush": {}}, owner + ".by_brush", owner + ".by_brush")]
        for depth, actual, help_field in cases:
            with self.subTest(depth=depth):
                study = dict(base, wet_rework={"full_contact_depth": .5, "squeeze_depth": depth})
                message, _ = self.assert_import_correction(study, actual, help_field)
                self.assertIn("squeeze_depth.by_brush must name configured brushes", message)

    def test_rejected_sample_spacing_identifies_a_bad_axis_or_the_physical_area_mismatch(self):
        study = self.mapped_study("flat")
        ground = study["canvas"]["ground_map"]
        pitch = ground["pitch_mm"]
        pair = "canvas.ground_map.pitch_mm"
        cases = [([0, pitch[1]], pair + ".0", "ground_map sample pitch"),
                 ([pitch[0], 0], pair + ".1", "ground_map sample pitch"),
                 ([2 * pitch[0], 0], pair, "same physical area")]
        with TemporaryDirectory() as folder:
            journal = Path(folder) / "reference.sqlite"
            source = Path(folder) / "valid.json"
            source.write_text(json.dumps(study))
            exchange(journal, options=("--study", source))
            for values, field, wording in cases:
                with self.subTest(pitch=values):
                    invalid = dict(study, canvas=dict(study["canvas"], ground_map=dict(ground, pitch_mm=values)))
                    message, card = self.assert_import_correction(invalid, field, field)
                    self.assertIn(wording, message)
                    _, live = exchange(journal, dict(op="capabilities", configuration="study", field=field))
                    self.assertTrue(live["ok"], live)
                    self.assertEqual(live["input_schema"], card["input_schema"])

    def test_author_sets_drying_time_in_the_study_reached_from_a_blank_kit(self):
        fresh = json.loads(cli("capabilities").stdout)["fresh_study"]
        kit = offline(fresh["studio_setup"]["describe"])
        study = offline(kit["full_study"])
        drying = offline(study["fields"]["open_seconds"])
        self.assertEqual(drying["input_schema"]["default"], 12)
        self.assertEqual(drying["input_schema"]["x-unit"], "seconds")
        document = dict(study["example"], open_seconds=9)
        with TemporaryDirectory() as temp:
            source = Path(temp) / "study.json"
            journal = Path(temp) / "painting.sqlite"
            source.write_text(json.dumps(document))
            ready, card = exchange(journal, study["fields"]["open_seconds"], options=("--study", source))
            self.assertTrue(card.pop("ok"), card)
            self.assertEqual(ready["settings"]["open_seconds"], 9)
            self.assertEqual(card["saved_journal"]["engine"], ready["history_engine"])
            self.assertEqual(card["saved_journal"]["value"], 9)
            self.assertEqual(card, offline(study["fields"]["open_seconds"], journal))
            self.assertIsNone(drying["saved_journal"])

    def test_public_study_inputs_and_their_material_controls_are_browsable(self):
        # Independently transcribed from the public study inputs (baseline 20fd797).
        inventory = {
            "": "format canvas seed open_seconds brushes brush_profiles brush_heads brush_blend brush_tint tools actions leveling footprint "
                "charge_calibration wet_exchange brush_feed wet_rework tip_recession_um retained_bend_mm "
                "optical_depth_scale coat_extinction oil_film_response pose_sampling wet_tip_shape bundle_contact palette",
            "canvas": "width height paper support pixels_per_unit ground_map light",
            "canvas.ground_map": "sample_id width height pitch_mm mm_per_unit datum_um full_indent_um paint_unit_um "
                                 "height_um_f32le contact_sampling tuft_surface tip_transfer surface_response",
            "canvas.ground_map.pitch_mm": "0 1",
            "canvas.light": "azimuth_deg elevation_deg ambient model slope_gain wet_depth_um ground_gain cast_shadow",
            "canvas.light.cast_shadow": "azimuth_deg azimuth_halfwidth_deg elevation_low_deg elevation_high_deg direct_fraction bias_um",
            "charge_calibration": "mm_per_unit paint_unit_um base_density_mg_per_mm3 donor_density_mg_per_mm3 capacity_mm3",
            "charge_calibration.capacity_mm3": "<name>",
            "brush_feed": "wet_length_widths recharge_seconds tip_affinity light_contact by_brush",
            "brush_feed.by_brush": "<name>",
            "brush_feed.by_brush.<name>": "wet_length_widths recharge_seconds tip_affinity light_contact",
            "wet_rework": "full_contact_depth squeeze_depth squeeze_routing swept_pressure_um swept_pressure_scope "
                          "min_conducting_film_um pressure_solver pressure_relief pickup_layers drying_clock "
                          "contact_boundary buried_optics peak_slump_um",
            "wet_rework.squeeze_depth": "by_brush",
            "wet_rework.squeeze_depth.by_brush": "<name>",
            "leveling": "capillary_rate yield_threshold curvature depth_to_length step_control timestep_fraction",
            "bundle_contact": "drive rest_seconds",
            "retained_bend_mm": "<name>",
            "tip_recession_um": "<name>",
            "tip_recession_um.<name>": "<item>",
            "tip_recession_um.<name>.<item>": "0 1",
            "brushes": "<name>", "brush_profiles": "<name>", "brush_heads": "<name>", "tools": "knife pad sponge brayer",
            "brush_blend": "<name>", "brush_tint": "<name>",
            "brush_blend.<name>": "version span length travel_gain falloff leading_bias transfer_rate",
            "tools.knife": "kind width depth capacity profile profile_version profile_flex_um",
            "tools.pad": "kind width depth capacity pickup_allocation",
            "tools.sponge": "kind width depth capacity pattern_seed",
            "tools.brayer": "kind width capacity rolling",
            "tools.brayer.rolling": "version radius_px sectors compliance_um",
        }
        root = offline({"configuration": "study"})
        paths = dict.fromkeys(path for parent, children in inventory.items() for path in
                              ([parent] + [f"{parent}.{name}" if parent else name for name in children.split()]))
        requests = [{"op": "capabilities", "configuration": "study", **({"field": path} if path else {})}
                    for path in paths]
        with TemporaryDirectory() as temp:
            journal = Path(temp) / "mapped.sqlite"
            _, *replies = exchange(journal, *requests, options=("--setup", '{"canvas":{"width":8,"height":8}}'))
        cards = dict(zip(paths, replies, strict=True))
        for path, card in cards.items():
            with self.subTest(path=path):
                self.assertTrue(card["ok"], card)
                self.assertTrue(card["input_schema"]["description"])
                if path:
                    self.assertTrue(card["omission"])
                if path in inventory:
                    fields = {f"{path}.{name}" if path else name for name in inventory[path].split()}
                    self.assertEqual(set(card["fields"]), fields)
        self.assertEqual(set(root["input_schema"]["required"]), {"format", "canvas"})
        ground = cards["canvas.ground_map.height_um_f32le"]
        self.assertEqual(ground["input_schema"]["contentEncoding"], "base64")
        self.assertIn("float32", ground["input_schema"]["description"])
        self.assertIn("export", ground["read_saved_command"])
        self.assertFalse(ground["saved_journal"].get("value"))
        self.assertNotIn("height_um_f32le", root["example"]["canvas"].get("ground_map", {}))
        self.assertEqual(cards["canvas.paper"]["input_schema"]["default"], "#f5efe2")
        self.assertEqual(cards["canvas.pixels_per_unit"]["input_schema"]["default"], 1)
        self.assertEqual(cards["footprint"]["input_schema"]["default"], "center")

        limits = [
            ("integer", 0, 2**32 - 1, "seed tools.sponge.pattern_seed"),
            ("integer", 1, 4096, "canvas.width canvas.height"),
            ("integer", 1, 8, "canvas.pixels_per_unit"),
            ("integer", 1, 8192, "canvas.ground_map.width canvas.ground_map.height"),
            ("number", .05, 86400, "open_seconds"),
            ("number", 1e-6, 1e6, "optical_depth_scale canvas.ground_map.mm_per_unit charge_calibration.mm_per_unit "
                                  "bundle_contact.rest_seconds"),
            ("number", 1e-9, 1e6, "canvas.ground_map.pitch_mm.0 canvas.ground_map.pitch_mm.1"),
            ("number", -1e7, 1e7, "canvas.ground_map.datum_um tip_recession_um.<name>.<item>.1"),
            ("number", .001, 1e7, "canvas.ground_map.full_indent_um canvas.ground_map.paint_unit_um "
                                  "charge_calibration.paint_unit_um"),
            ("number", -360, 360, "canvas.light.azimuth_deg"),
            ("number", 0, 90, "canvas.light.elevation_deg"),
            ("number", 0, 1, "canvas.light.ambient tip_recession_um.<name>.<item>.0"),
            ("number", 0, 32, "canvas.light.slope_gain"),
            ("number", .01, 1000, "canvas.light.wet_depth_um"),
            ("number", 0, 1e4, "retained_bend_mm.<name>"),
            ("number", 1e-6, 1e4, "charge_calibration.base_density_mg_per_mm3 charge_calibration.donor_density_mg_per_mm3"),
            ("number", 1e-12, 1e12, "charge_calibration.capacity_mm3.<name>"),
            ("number", 1e-9, 1e9, "brush_feed.wet_length_widths brush_feed.recharge_seconds brush_feed.tip_affinity "
                                  "brush_feed.by_brush.<name>.wet_length_widths brush_feed.by_brush.<name>.recharge_seconds "
                                  "brush_feed.by_brush.<name>.tip_affinity"),
            ("number", 1e-8, 1e6, "wet_rework.full_contact_depth"),
            ("number", 0, 1e6, "wet_rework.squeeze_depth wet_rework.squeeze_depth.by_brush.<name> wet_rework.min_conducting_film_um"),
            ("number", .1, 1e6, "wet_rework.swept_pressure_um"),
            ("number", 1e-12, 100, "leveling.capillary_rate"),
            ("number", 0, 1e12, "leveling.yield_threshold"),
            ("number", 1e-12, 1e10, "leveling.depth_to_length"),
            ("number", 1e-6, 1, "leveling.timestep_fraction"),
            ("number", .25, 2048, "brushes.<name>"),
            ("number", .15, 4, "brush_blend.<name>.span brush_blend.<name>.length"),
            ("number", .001, 16, "brush_blend.<name>.travel_gain"),
            ("number", .10, 8, "brush_blend.<name>.falloff"),
            ("number", -1, 1, "brush_blend.<name>.leading_bias"),
            ("number", 1, 2048, "tools.knife.width tools.knife.depth tools.pad.width tools.pad.depth tools.sponge.width tools.sponge.depth"),
            ("number", 1e-6, 1e6, "tools.knife.capacity tools.pad.capacity tools.sponge.capacity tools.brayer.capacity"),
            ("integer", 1, 160, "tools.brayer.width"),
            ("number", 1, 128, "tools.brayer.rolling.radius_px"),
            ("integer", 2, 256, "tools.brayer.rolling.sectors"),
            ("number", 1, 1000, "tools.brayer.rolling.compliance_um"),
        ]
        for kind, low, high, names in limits:
            for path in names.split():
                with self.subTest(path=path):
                    schema = cards[path]["input_schema"]
                    numeric = next(item for item in schema.get("oneOf", [schema]) if item.get("type") == kind)
                    self.assertEqual((numeric["minimum"], numeric["maximum"]), (low, high))
                    self.assertFalse({"exclusiveMinimum", "exclusiveMaximum"} & numeric.keys())
        choices = {
            "format": "bristle-paint/1 bristle-paint/2", "canvas.support": "paper primed_canvas",
            "footprint": "center cell_integral swept_cell_integral",
            "wet_exchange": "film_split coated_contact integrated_coated_contact receding_contact shared_receding_contact sliding_film",
            "oil_film_response": "layered-coverage-v1", "coat_extinction": "uniform-rgb-v1 finite-oil-v1",
            "pose_sampling": "contact_clock", "wet_tip_shape": "exterior_fraction",
            "canvas.ground_map.contact_sampling": "cell source_tip source_area",
            "canvas.ground_map.tuft_surface": "bare firm_at_touchdown",
            "canvas.ground_map.tip_transfer": "local_relief scumble_relief fill_relief",
            "canvas.ground_map.surface_response": "local_relief",
            "canvas.light.model": "oil-relief-v1 oil-relief-v2 oil-relief-v3",
            "brush_heads.<name>": " ".join(BRUSH_HEADS),
            "brush_tint.<name>": "pressure-release-v1",
            "brush_profiles.<name>": "firm-sparse-v1 compliant-dense-v1", "tools.knife.profile": "card compliant_edge",
            "tools.pad.pickup_allocation": "proportional", "brush_feed.light_contact": "local",
            "brush_feed.by_brush.<name>.light_contact": "local", "bundle_contact.drive": "previous_contact",
            "wet_rework.squeeze_routing": "pressure gap sliding-gap layered-slide layered-flow",
            "wet_rework.swept_pressure_scope": "thin_film", "wet_rework.pressure_solver": "fast turbo",
            "wet_rework.pressure_relief": "set_underpaint", "wet_rework.pickup_layers": "workable surface",
            "wet_rework.drying_clock": "deposition oil", "wet_rework.contact_boundary": "lift_off",
            "wet_rework.buried_optics": "ordered", "leveling.curvature": "small_slope graph",
            "leveling.step_control": "global_peak face_mobility",
        }
        for path, alternatives in choices.items():
            with self.subTest(path=path):
                schema = cards[path]["input_schema"]
                self.assertCountEqual(schema.get("enum", [schema.get("const")]), alternatives.split())

    def test_swept_pressure_uses_the_chosen_grid_and_rejections_point_to_a_detail(self):
        lookup = {"op": "capabilities", "configuration": "study", "field": "wet_rework.swept_pressure_um"}
        step = offline(lookup)
        self.assertIn("cell_pitch_um / 64", step["input_schema"]["description"])
        rework = offline(dict(lookup, field="wet_rework"))["example"]
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            original = folder / "cotton.sqlite"
            exchange(original, options=("--setup", '{"canvas":{"width":24,"height":12}}'))
            source = folder / "study.json"
            cli("export", original, source)
            mapped = json.loads(source.read_text())
            # Make a 200 µm cell with a 3.125 µm minimum numeric pressure step.
            mapped["canvas"].pop("light")  # Exercise the standalone pressure example on its own clock.
            mapped["canvas"]["pixels_per_unit"] = 1
            ground = mapped["canvas"]["ground_map"]
            ground["pitch_mm"] = [ground["mm_per_unit"]] * 2
            mapped["wet_rework"] = dict(rework, swept_pressure_um=3.125)
            source.write_text(json.dumps(mapped))
            journal = folder / "advanced.sqlite"
            ready, saved = exchange(journal, lookup, options=("--study", source))
            self.assertEqual(ready["settings"]["wet_rework"]["swept_pressure_um"], 3.125)
            self.assertEqual(saved["saved_journal"]["value"], 3.125)
            self.assertEqual(saved["saved_journal"]["cell_pitch_um"], 200)
            self.assertEqual(saved["saved_journal"]["minimum_step_um"], 3.125)
            for value in (dict(rework, swept_pressure_um=3.12), dict(full_contact_depth=1, swept_pressure_um=4),
                          dict(full_contact_depth=1, swept_pressure_scope="thin_film")):
                with self.subTest(value=value):
                    target = folder / "invalid.sqlite"
                    source.write_text(json.dumps(dict(mapped, wet_rework=value)))
                    rejected = cli("serve", target, "--study", source, check=False)
                    self.assertEqual(rejected.returncode, 1)
                    field = "wet_rework." + ("swept_pressure_scope" if "swept_pressure_scope" in value
                                             else "swept_pressure_um")
                    self.assertIn(field, rejected.stderr)
                    self.assertEqual(json.loads(follow_hint(rejected.stderr.splitlines()[-1]))["field"], field)
                    self.assertFalse(target.exists())

    def test_fresh_options_and_fixed_values_on_mapped_unscaled_calibrated_and_archived_journals(self):
        control = {"configuration": "study", "field": "charge_calibration.mm_per_unit"}
        fresh = offline(control)
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            for label in ("mapped", "unscaled", "calibrated", "archived"):
                with self.subTest(label=label):
                    journal = folder / f"{label}.sqlite"
                    if label == "archived":
                        fixture = ROOT / "tests/fixtures/pre-sponge-blade-profiles.sqlite.gz"
                        journal.write_bytes(gzip.decompress(fixture.read_bytes()))
                    elif label == "mapped":
                        exchange(journal, options=("--setup", '{"canvas":{"width":8,"height":8}}'))
                    else:
                        study: dict[str, object] = dict(format="bristle-paint/2", canvas={"width": 10, "height": 10})
                        if label == "calibrated":
                            study["charge_calibration"] = dict(mm_per_unit=.04, paint_unit_um=20,
                                                               base_density_mg_per_mm3=1.2)
                        source = folder / f"{label}.json"
                        source.write_text(json.dumps(study))
                        exchange(journal, options=("--study", source))
                    before = journal.read_bytes()
                    neighbors = set(folder.iterdir())
                    ready, one = exchange(journal, dict(control, op="capabilities"), options=("--checkpoint-mib", "0"))
                    self.assertTrue(one.pop("ok"), one)
                    self.assertEqual(one, offline(control, journal))
                    self.assertEqual(one["input_schema"], fresh["input_schema"])
                    self.assertEqual(one["saved_journal"]["engine"], ready["history_engine"])
                    if label == "calibrated":
                        self.assertEqual(one["saved_journal"]["value"], .04)
                        self.assertNotIn("ground_map", ready["canvas"])
                    if label == "unscaled":
                        self.assertFalse(one["saved_journal"]["stored"])
                    self.assertEqual(journal.read_bytes(), before)
                    self.assertEqual(set(folder.iterdir()), neighbors)

    def test_initial_actions_can_be_imported_from_their_cards_and_reject_journal_only_inputs(self):
        lookup = {"op": "capabilities", "configuration": "study", "field": "actions"}
        actions = offline(lookup)
        fields = {
            "load": "op brush tool color donor_color medium amount mass_mg volume_mm3 range mode feather tracer "
                    "tip_fraction coat_fraction sectors",
            "wipe": "op brush tool fraction range feather",
            "stroke": "op brush tool points pressure_displacement",
            "wait": "op seconds set_glaze",
            "glaze": "op thickness_um color opacity region points width",
        }
        self.assertEqual(set(actions["fields"]), {f"actions.{name}" for name in fields})
        with TemporaryDirectory() as temp:
            source, journal = Path(temp) / "painting.json", Path(temp) / "actions.sqlite"
            cards = {}
            for op, inputs in fields.items():
                card = offline(actions["fields"][f"actions.{op}"])
                self.assertEqual(set(card["input_schema"]["properties"]), set(inputs.split()))
                cards[op] = card
            document = offline({"configuration": "study"})["example"]
            document["actions"] = [cards[op]["example"] for op in ("load", "stroke", "wipe", "wait", "glaze")]
            source.write_text(json.dumps(document))
            ready, *saved = exchange(journal, *({"op": "context", "action_revision": i} for i in range(1, 6)),
                                     options=("--study", source))
            self.assertEqual(ready["revision"], 5)
            activity = offline(lookup, journal)
            self.assertNotIn("stored", activity["saved_journal"])
            self.assertIn("action_revision", activity["saved_actions"])
            self.assertEqual([entry["selected_action"]["action"] for entry in saved], document["actions"])
            for bad in ({"op": "stroke", "path": {"polyline": [[0, 0], [5, 6]]}},
                        {"op": "wait", "seconds": 1, "id": "live"}):
                with self.subTest(action=bad):
                    source.write_text(json.dumps(dict(document, actions=[cards["load"]["example"], bad])))
                    target = Path(temp) / "bad.sqlite"
                    rejected = cli("serve", target, "--study", source, check=False)
                    only = "path" if "path" in bad else "id"
                    self.assertIn(f"(field actions.1.{only})", rejected.stderr)
                    command = shlex.split(rejected.stderr.splitlines()[-1])
                    self.assertEqual(json.loads(cli(*command[2:]).stdout)["field"], f"actions.{bad['op']}")
                    self.assertFalse(target.exists())

    def test_focus_on_an_authors_own_brush_tool_and_indexed_sample(self):
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            journal = folder / "mapped.sqlite"
            kit = dict(canvas={"width": 24, "height": 12}, brushes={"reed": 15},
                       tools={"lift": {"kind": "pad", "width": 12, "depth": 6, "capacity": 10}})
            exchange(journal, options=("--setup", json.dumps(kit)))
            source = folder / "source.json"
            cli("export", journal, source)
            doc = json.loads(source.read_text())
            doc["brush_feed"] = {"by_brush": {"reed": {"recharge_seconds": .52, "wet_length_widths": 2}}}
            doc["tip_recession_um"] = {"reed": [[0, 0], [1, 63]]}
            source.write_text(json.dumps(doc))
            paths = {"brushes.reed": 15, "tools.lift.depth": 6, "brush_feed.by_brush.reed.recharge_seconds": .52,
                     "tip_recession_um.reed.1.1": 63}
            target = folder / "study.sqlite"
            requests = [{"op": "capabilities", "configuration": "study", "field": path} for path in paths]
            ready, *cards = exchange(target, *requests, options=("--study", source))
            for request, card in zip(requests, cards, strict=True):
                self.assertTrue(card.pop("ok"), card)
                self.assertEqual(card, offline(request, target))
                self.assertEqual(card["saved_journal"]["engine"], ready["history_engine"])
                self.assertEqual(card["saved_journal"]["value"], paths[card["field"]])
            self.assertEqual(offline(dict(requests[2]))["input_schema"], cards[2]["input_schema"])
            bad = cli("capabilities", target, "--configuration", "study", "--field", "tools.lift.nope", check=False)
            self.assertEqual(bad.returncode, 1)
            recovered = json.loads(follow_hint(bad.stderr.splitlines()[-1]))
            self.assertEqual(recovered["input_schema"]["properties"]["kind"]["const"], "pad")

    def test_saved_study_field_correction_keeps_the_journal(self):
        with TemporaryDirectory() as temp:
            journal = Path(temp) / "--my panel.sqlite"
            exchange(journal, options=("--setup", '{"canvas":{"width":27,"height":14}}'))
            bad = cli("capabilities", "--configuration", "study", "--field", "canvas.width.extra",
                      "--", journal.name, cwd=journal.parent, check=False)
            self.assertEqual(bad.returncode, 1, bad.stderr)
            correction = shlex.split(bad.stderr.splitlines()[-1])
            followed = subprocess.run(correction, cwd=journal.parent, text=True, capture_output=True)
            self.assertEqual(followed.returncode, 0, followed.stderr)
            card = json.loads(followed.stdout)
            self.assertEqual((card["field"], card["saved_journal"]["value"]), ("canvas.width", 27))

            request = dict(op="capabilities", configuration="study", field="canvas.width.extra")
            session = cli("serve", "--context", "--", journal.name, cwd=journal.parent, commands=json.dumps(request) + "\n")
            _, error = map(json.loads, session.stdout.splitlines())
            self.assertFalse(error["ok"])
            message, command = error["error"].split("\n", 1)
            self.assertIn("Unknown study field 'canvas.width.extra'", message)
            _, live = exchange(journal, error["recover"])
            self.assertTrue(live.pop("ok"))
            self.assertEqual(live, card)
            from_message = subprocess.run(shlex.split(command), cwd=journal.parent, text=True, capture_output=True)
            self.assertEqual(from_message.returncode, 0, from_message.stderr)
            self.assertEqual(json.loads(from_message.stdout), card)

    @unittest.skipUnless(find_spec("jsonschema"), "requires the evaluation environment's jsonschema")
    def test_study_import_and_live_schema_agree_on_ferrule_ranges_and_later_pose_times(self):
        from jsonschema import Draft202012Validator

        study = dict(format="bristle-paint/2", canvas={"width": 24, "height": 12})
        study_validator = Draft202012Validator(offline({"configuration": "study"})["input_schema"])
        first = [0, 8, 8, .5, 90]
        cases = [(dict(op="load", range=[.5, .5], color="#ab4211"), False),
                 (dict(op="wipe", range=[.5, .5]), False),
                 (dict(op="stroke", points=[first, [0, 10, 8, .5, 90]]), False),
                 (dict(op="load", range=[0, 1], color="#ab4211"), True),
                 (dict(op="wipe", range=[0, 1]), True),
                 (dict(op="stroke", points=[first, [.01, 10, 8, .5, 90]]), True)]
        with TemporaryDirectory() as folder:
            source = Path(folder) / "study.json"
            live = Path(folder) / "live.sqlite"
            source.write_text(json.dumps(study))
            exchange(live, options=("--study", source))
            for i, (action, accepted) in enumerate(cases):
                with self.subTest(action=action):
                    document = dict(study, actions=[action])
                    source.write_text(json.dumps(document))
                    imported = cli("serve", Path(folder) / f"import-{i}.sqlite", "--context", "--study", source, check=False)
                    self.assertEqual(imported.returncode, 0 if accepted else 1, imported.stderr)
                    request = dict(action, id=f"direct-{i}", preview=False)
                    _, card, reply = exchange(live, dict(op="capabilities", operation=action["op"]), request)
                    self.assertEqual(reply["ok"], accepted, reply)
                    self.assertEqual(Draft202012Validator(card["input_schema"]).is_valid(request), accepted)
                    self.assertEqual(study_validator.is_valid(document), accepted)

    @unittest.skipUnless(find_spec("jsonschema"), "requires the evaluation environment's jsonschema")
    def test_study_schema_checks_material_prerequisites_and_bare_action_bodies(self):
        from jsonschema import Draft202012Validator

        card = offline({"configuration": "study"})
        schema = card["input_schema"]
        Draft202012Validator.check_schema(schema)
        validator = Draft202012Validator(schema)
        mapped = studio_study()
        flat: dict[str, Any] = {"format": "bristle-paint/2", "canvas": {"width": 10, "height": 10}}
        calibrated = dict(flat, charge_calibration={"base_density_mg_per_mm3": 1, "mm_per_unit": 1, "paint_unit_um": 40})
        for doc in (card["example"], mapped, flat, dict(flat, format="bristle-paint/1"), calibrated,
                    dict(flat, brush_heads={}), dict(flat, brush_heads={"flat": "round-v1"}),
                    dict(calibrated, leveling={"curvature": "graph", "capillary_rate": 1, "yield_threshold": 0}),
                    dict(flat, canvas=dict(flat["canvas"], pixels_per_unit=8), brushes={"wide": 2048}),
                    dict(calibrated, actions=[{"op": "load", "color": "#887766", "mass_mg": .001}])):
            validator.validate(doc)
        invalid = [
            dict(flat, canvas=dict(flat["canvas"], origin=[0, 0])),
            dict(flat, canvas=dict(flat["canvas"], light=dict(azimuth_deg=0, elevation_deg=0, ambient=1))),
            dict(flat, format="bristle-paint/1", tools={}),
            dict(flat, format="bristle-paint/1", brush_heads={}),
            dict(flat, brush_heads={"flat": "square"}),
            dict(flat, brush_heads={"unknown": "round-v1"}),
            dict(flat, charge_calibration={"base_density_mg_per_mm3": 1}),
            dict(flat, canvas=dict(flat["canvas"], pixels_per_unit=8), brushes={"short": 1.99}),
            dict(flat, wet_exchange="shared_receding_contact"),
            dict(flat, wet_rework={"full_contact_depth": 1, "swept_pressure_scope": "thin_film"}),
            dict(mapped, wet_rework={"full_contact_depth": 1, "squeeze_depth": 1, "squeeze_routing": "gap", "pressure_solver": "fast"}),
            dict(mapped, leveling={"capillary_rate": 1, "yield_threshold": 0}, wet_rework={"full_contact_depth": 1, "buried_optics": "ordered"}),
            dict(mapped, tip_recession_um={"flat": [[.2, 0], [1, 1]]}),
            dict(flat, brush_feed={"by_brush": {"flat": {"wet_length_widths": 1, "recharge_seconds": 1}}, "tip_affinity": 2}),
            dict(flat, leveling={"curvature": "graph", "capillary_rate": 1, "yield_threshold": 0}),
            dict(flat, actions=[{"op": "stroke", "path": {"polyline": [[0, 0], [1, 1]]}}]),
            dict(flat, actions=[{"op": "wait", "seconds": 1, "id": "journal"}]),
            dict(flat, actions=[{"op": "stroke", "points": [[1, 0, 0, 0, 0]]}]),
            dict(flat, actions=[{"op": "load", "color": "#887766", "brush": "unknown"}]),
            dict(flat, actions=[{"op": "wipe", "tool": "missing"}]),
            dict(flat, actions=[{"op": "load", "color": "#887766", "mass_mg": 1}]),
            dict(flat, actions=[{"op": "load", "color": "#887766", "donor_color": "#123456"}]),
            dict(calibrated, actions=[{"op": "load", "color": "#887766", "amount": 0, "mass_mg": 0}]),
        ]
        for i, doc in enumerate(invalid):
            with self.subTest(case=i):
                self.assertFalse(validator.is_valid(doc))

    def test_a_tool_named_after_another_family_keeps_both_fresh_and_saved_lookups(self):
        with TemporaryDirectory() as temp:
            journal = Path(temp) / "families.sqlite"
            kit = {"canvas": {"width": 8, "height": 8},
                   "tools": {"pad": {"kind": "knife", "width": 4, "depth": 4, "capacity": 1, "profile": "card"}}}
            _, directory = exchange(journal, {"op": "capabilities", "configuration": "study", "field": "tools"},
                                    options=("--setup", json.dumps(kit)))
            saved_tool = offline(directory["saved_journal"]["fields"]["pad"], journal)
            pad_family = offline(directory["fields"]["tools.pad"], journal)
            self.assertEqual(saved_tool["input_schema"]["properties"]["kind"]["const"], "knife")
            self.assertEqual(saved_tool["saved_journal"]["value"]["profile"], "card")
            self.assertEqual(pad_family["input_schema"]["properties"]["kind"]["const"], "pad")

    @unittest.skipUnless(find_spec("jsonschema"), "requires the evaluation environment's jsonschema")
    def test_catalog_and_configuration_directories_accept_the_advertised_study_selectors(self):
        from jsonschema import Draft202012Validator

        session = json.loads(cli("capabilities", "--operation", "capabilities").stdout)
        lookup = json.loads(cli("capabilities").stdout)["fresh_study"]["describe"]
        study = offline(lookup)
        schema = Draft202012Validator(session["input_schema"])
        schema.validate(lookup)
        schema.validate(study["fields"]["brush_feed"])
        schema.validate(dict(lookup, field="wet_rework.swept_pressure_um"))
        self.assertFalse(schema.is_valid(dict(lookup, operation="stroke")))
