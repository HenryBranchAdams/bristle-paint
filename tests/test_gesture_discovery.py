"""Shape and revise a mark through the live journal and its offline capability cards."""
from importlib.util import find_spec
import json
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import unittest

from test_operation_directory import serve
from test_relief_replay import cli


ROLLER = dict(kind="brayer", width=5, capacity=30,
              rolling=dict(version=1, radius_px=3, sectors=8, compliance_um=100))


class GestureDiscovery(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.journal = Path(folder.name) / "painting.sqlite"

    def start(self, width=73, height=41, **kit):
        setup = self.journal.with_suffix(".json")
        kit.setdefault("brushes", {"sable": 8})
        setup.write_text(json.dumps(dict(canvas=dict(width=width, height=height), **kit)))
        ready, = serve(self.journal, options=("--setup", setup))
        return ready

    def card(self, operation, **selector):
        request = dict(op="capabilities", operation=operation, **selector)
        _, live = serve(self.journal, request)
        self.assertTrue(live.pop("ok"), live)
        args = [value for key, value in request.items() if key != "op" for value in ("--" + key, value)]
        self.assertEqual(json.loads(cli("capabilities", self.journal, *args).stdout), live)
        return live

    @unittest.skipUnless(find_spec("jsonschema"), "requires the evaluation environment's jsonschema")
    def test_an_omitted_selector_uses_the_saved_default_brush(self):
        from jsonschema import Draft202012Validator

        self.start(brushes={"sash": 8, "trim": 5})
        operations = ("load", "wipe", "stroke", "inventory", "preview-stroke", "move-stroke")
        schemas = {}
        for scope in ({}, {"brush": "sash"}, {"brush": "trim"}):
            _, *cards = serve(self.journal, *(dict(op="capabilities", operation=op, **scope) for op in operations))
            schemas[scope.get("brush")] = [Draft202012Validator(card["input_schema"]) for card in cards]
        for name in (None, "sash", "trim", "missing"):
            selector = {} if name is None else {"brush": name}
            load = dict(op="load", color="#a45d35", **selector)
            wipe = dict(op="wipe", **selector)
            stroke = dict(op="stroke", points=[[0, 12, 12, .5, 90]], **selector)
            edits = [dict(body, id=f"{name}-{body['op']}", preview=False) for body in (load, wipe, stroke)]
            requests = [*edits, dict(op="inventory", **selector), dict(op="preview-stroke", actions=[load, wipe, stroke]),
                        dict(op="move-stroke", stroke=stroke, by_widths=[0, 0])]
            _, *replies = serve(self.journal, *requests)
            for i, (request, reply) in enumerate(zip(requests, replies, strict=True)):
                with self.subTest(name=name, op=request["op"]):
                    self.assertEqual(reply["ok"], name != "missing", reply)
                    if reply["ok"] and request["op"] == "inventory":
                        self.assertEqual(reply["brush"], name or "sash")
                    for scope, validators in schemas.items():
                        matches = name != "missing" and (scope is None or scope == (name or "sash"))
                        self.assertEqual(validators[i].is_valid(request), matches, scope)

    @unittest.skipUnless(find_spec("jsonschema"), "requires the evaluation environment's jsonschema")
    def test_brush_stroke_contract_matches_timed_poses_and_spatial_paths(self):
        from jsonschema import Draft202012Validator

        self.start()
        card = self.card("stroke", brush="sable")
        schema = card["input_schema"]
        self.assertEqual(schema["properties"].keys(), {
            "op", "brush", "pressure_displacement", "points", "path",
            "id", "if_revision", "if_revision_id", "preview", "view_divisor",
        })
        Draft202012Validator.check_schema(schema)
        validator = Draft202012Validator(schema)
        path = dict(polyline=[[1, 5], [18, 4]], pressure=.8, duration_ms=25)
        fields = schema["properties"]["path"]["properties"]
        self.assertEqual(fields.keys(), {
            "smooth", "polyline", "cubic", "duration_ms", "timing", "pressure", "lean", "ferrule_deg", "ferrule_offset_deg",
        })
        smooth = card["path_example"]["path"]
        self.assertGreater(len(smooth["smooth"]), 2)
        self.assertGreater(len(smooth["timing"]), 2)
        good = [
            card["example"], card["path_example"],
            dict(points=[[0, -4096, 4137, 0, -36000, -1]]),
            dict(points=[[0, 10, 20, 0, 36000], [15, 10, 20, 1, 90, 1]], pressure_displacement=False),
            dict(path=path), dict(path=dict(path, pressure=[[0, 1], [1, 0]], ferrule_deg=35, ferrule_offset_deg=0)),
            dict(path=dict(path, lean=[[0, -1], [1, 1]], ferrule_offset_deg=[[0, 170], [.5, -170], [1, 30]])),
        ]
        bad = [
            dict(points=[]), dict(points=[[0, 0, 0, 1]]), dict(points=[[0, 0, 4138, 0, 90]]),
            dict(points=[[0, 0, 0, 0, 90, -1.1]]), dict(points=[[1, 5, 3, 1, 90]]),
            dict(points=[[0, 5, 3, 1, 90], [0, 6, 4, .5, 90]]),
            dict(points=[[0, 5, 3, 1, 90]], path=path), {},
            dict(path=dict(path, pressure=[[0, 1], [1, 1.01]])),
            dict(path=dict(path, lean=[[0, -1], [.5, 0]])),
            dict(path=dict(path, ferrule_offset_deg=[[0, 1], [1, 190]])),
            dict(path=dict(path, ferrule_deg=90, ferrule_offset_deg=[[0, 0], [1, 30]])),
            dict(path=dict(path, polyline=[[2, -4097], [18, 4]])),
            dict(path=dict(cubic=[[0, 0], [2, 0], [3, 0], [1, 4138]], duration_ms=1, pressure=0)),
            dict(path=dict(path, duration_ms=0)), dict(path=dict(path, ferrule_deg=0, ferrule_offset_deg=1)),
            dict(path=dict(path, cubic=[[0, 0], [1, 1], [2, 2], [3, 3]])), dict(path=dict(path, tension=.5)),
            dict(path=dict(smooth, polyline=path["polyline"])), dict(path=dict(smooth, smooth=[[0, 0]])),
            dict(path=dict(smooth, timing=[[0, .1], [1, 1]])), dict(path=dict(smooth, timing=[[0, 0], [1, .8]])),
        ]
        for cases, accepted in ((good, True), (bad, False)):
            requests = [dict(case, op="stroke", brush="sable", id=f"mark-{accepted}-{i}", preview=False)
                        for i, case in enumerate(cases)]
            _, *replies = serve(self.journal, *requests)
            for request, reply in zip(requests, replies, strict=True):
                with self.subTest(request=request):
                    self.assertEqual(validator.is_valid(request), accepted)
                    self.assertEqual(reply["ok"], accepted, reply)

    @unittest.skipUnless(find_spec("jsonschema"), "requires the evaluation environment's jsonschema")
    def test_roll_and_wet_tool_examples_fit_a_one_pixel_panel(self):
        from jsonschema import Draft202012Validator

        tools: dict[str, dict] = {name: dict(kind=kind, width=8, depth=5, capacity=30)
                 for name, kind in (("card", "knife"), ("cloth", "pad"), ("stamp", "sponge"))}
        tools["pin"] = ROLLER
        self.start(width=1, height=1, tools=tools)
        generic = Draft202012Validator(self.card("stroke")["input_schema"])
        for name in tools:
            card = self.card("stroke", tool=name)
            schema = card["input_schema"]
            self.assertFalse({"brush", "pressure_displacement"} & schema["properties"].keys())
            validator = Draft202012Validator(schema)
            for form in ("example", "path_example"):
                action = card[form]
                self.assertEqual(action["tool"], name)
                for contract in (generic, validator):
                    contract.validate(action)
                    self.assertFalse(contract.is_valid(dict(action, pressure_displacement=False)))
                _, receipt = serve(self.journal, dict(action, id=f"{name}-{form}"))
                self.assertTrue(receipt["ok"], receipt)
        roll = self.card("stroke", tool="pin")
        scoped = Draft202012Validator(roll["input_schema"])
        motions = [
            ([[0, .1, 0, 1, 90]], False),  # too few poses
            ([[0, .1, 0, 1, 90], [3, .7, .5, 1, 90]], False),
            ([[0, .1, 0, 1, 90], [3, .7, 0, 1, -90]], False),
            ([[0, .1, 0, 1, 90], [3, .7, 0, 1, 90, .2]], False),
            ([[0, .7, 0, 1, 90], [3, .1, 0, 0, 90], [4, .2, 1, 0, 90]], True),
        ]
        for i, (points, valid) in enumerate(motions):
            action = dict(op="stroke", tool="pin", id=f"roll-{i}", points=points)
            for contract in (generic, scoped):
                self.assertEqual(contract.is_valid(action), valid)
            _, result = serve(self.journal, action)
            self.assertEqual(result["ok"], valid, result)
        for i, (waypoints, valid) in enumerate((([[.1, 0], [.4, 0], [.7, 0]], True),
                                                 ([[.1, 0], [.4, .1], [.7, 0]], False))):
            action = dict(op="stroke", tool="pin", id=f"smooth-roll-{i}",
                          path=dict(smooth=waypoints, duration_ms=300, pressure=.6, ferrule_deg=90))
            for contract in (generic, scoped):
                self.assertEqual(contract.is_valid(action), valid)
            _, result = serve(self.journal, action)
            self.assertEqual(result["ok"], valid, result)

    def test_guarded_stroke_receipt_survives_failed_image_and_retry(self):
        ready = self.start()
        card = self.card("stroke")
        self.assertTrue({"revision", "revision_id", "repeated", "image", "preview_error", "last_stroke"}
                        <= card["result_fields"].keys())
        self.assertTrue(card["input_schema"]["properties"]["preview"]["default"])
        request = dict(card["example"], if_revision=0, if_revision_id=ready["revision_id"],
                       preview=[3, 4, 8, 6], view_divisor=2)
        # Model a real filesystem failure after the action has been saved.
        image_folder = self.journal.with_name(self.journal.name + ".images")
        image_folder.write_text("directory unavailable")
        _, saved = serve(self.journal, request)
        self.assertTrue(saved["ok"], saved)
        self.assertEqual((saved["revision"], saved["repeated"]), (1, False))
        self.assertTrue(saved["preview_error"])
        self.assertNotIn("image", saved)
        image_folder.rename(image_folder.with_suffix(".aside"))
        _, retry, reused, head = serve(self.journal, request, dict(request, points=[[0, 5, 6, .1, 0]]),
                                       dict(op="context", action_revision=1))
        self.assertTrue(retry["ok"], retry)
        self.assertTrue(retry["repeated"])
        self.assertEqual(saved["revision_id"], retry["revision_id"])
        self.assertEqual(retry["revision_id"], head["revision_id"])
        self.assertEqual(head["revision"], 1)
        image = Path(retry["image"]).read_bytes()
        self.assertEqual(struct.unpack(">II", image[16:24]), (4, 3))
        self.assertFalse(reused["ok"])

    def test_stroke_edit_ids_and_head_guards_belong_to_direct_edits(self):
        self.start()
        stroke = dict(op="stroke", brush="sable", points=[[0, 4, 5, .5, 90]])
        edit = dict(stroke, id="mark", preview=False)
        orient = dict(op="orient", stroke=stroke, rotation_fraction=.5)
        cases = [
            (stroke, "missing_field", "id"),
            (dict(edit, id=""), "invalid_value", "id"),
            (dict(edit, points=[[0, 2, 5, .5, 90]]), "id_conflict", "id"),
            (dict(edit, id="second", if_revision=0), "stale_revision", "if_revision"),
            (dict(edit, id="second", if_revision_id="0" * 64), "stale_revision", "if_revision_id"),
            (dict(orient, id="editor"), "unknown_field", "id"),
            (dict(orient, stroke=dict(stroke, if_revision=0)), "unknown_field", "stroke.if_revision"),
        ]
        _, saved, *errors = serve(self.journal, edit, *(request for request, _, _ in cases))
        _, *corrections = serve(self.journal, *(error["recover"] for error in errors))
        for (request, reason, field), error, corrected in zip(cases, errors, corrections, strict=True):
            with self.subTest(request=request):
                self.assertFalse(error["ok"])
                self.assertEqual((error["reason"], error["field"]), (reason, field))
                self.assertTrue(corrected["ok"], corrected)
                if reason == "stale_revision":
                    self.assertEqual(corrected["revision_id"], saved["revision_id"])
                else:
                    self.assertEqual(corrected["operation"], request["op"])

    def test_editors_calculate_strokes_at_the_same_head_then_paint_the_results(self):
        self.start(tools={"pin": ROLLER})
        _, loaded = serve(self.journal, dict(op="load", id="charge", brush="sable", color="#b34e17"))
        controls = {
            "taper": (["widths"], ["from_pressure"]), "orient": (["rotation_fraction"], []),
            "turn-lift": (["widths", "degrees"], []), "shape-lift": (["last_ms"], ["exponent", "hold_fraction", "speed"]),
            "retime": (["start_ms", "end_ms", "speed"], []), "move-stroke": (["by_widths"], []),
            "set-pressure": (["peak"], []), "resample": ([], ["hz"]),
        }
        cards = [self.card(name, brush="sable") for name in controls]
        cards.append(self.card("resample", tool="pin"))
        for card in cards:
            name = card["operation"]
            expected, optional = controls[name]
            schema = card["input_schema"]
            self.assertEqual(set(schema["required"]), {"op", "stroke", *expected})
            self.assertEqual(schema["properties"].keys(), {"op", "stroke", *expected, *optional})
            embedded = schema["properties"]["stroke"]["properties"]
            self.assertFalse({"id", "if_revision", "if_revision_id", "preview", "view_divisor"} & embedded.keys())
            self.assertTrue({"points", "path"} <= embedded.keys())
            self.assertTrue(card["effects"])
            self.assertIn("stroke", card["result_fields"])
        read = dict(op="inventory", brush="sable")
        _, before, *replies, after = serve(self.journal, read, *(card["example"] for card in cards), read)
        self.assertEqual(after, before)
        self.assertEqual(after["revision_id"], loaded["revision_id"])
        self.assertTrue(all(reply["ok"] for reply in replies), replies)
        self.assertEqual(replies[-1]["stroke"]["tool"], "pin")
        _, *painted, head = serve(self.journal, *(dict(reply["stroke"], id=f"edited-{i}", preview=False)
                                                  for i, reply in enumerate(replies)), dict(op="context"))
        self.assertTrue(all(reply["ok"] for reply in painted), painted)
        self.assertGreater(painted[0]["last_stroke"]["deposited"], 0)
        self.assertEqual(head["revision"], len(cards) + 1)

    @unittest.skipUnless(find_spec("jsonschema"), "requires the evaluation environment's jsonschema")
    def test_editor_boundaries_and_deferred_paint_validation(self):
        from jsonschema import Draft202012Validator

        self.start(brushes={"flat": 32, "sable": 8}, tools={"pin": ROLLER})
        edits = [
            ("taper", {"widths": 1e-8, "from_pressure": 1}, {"widths": 0}),
            ("orient", {"rotation_fraction": 0}, {"rotation_fraction": -.01}),
            ("turn-lift", {"widths": 1, "degrees": -180}, {"degrees": 181}),
            ("shape-lift", {"last_ms": 75}, {"hold_fraction": 1}),
            ("retime", {"start_ms": 0, "end_ms": 280, "speed": 1}, {"speed": 0}),
            ("move-stroke", {"by_widths": [.1, -.2]}, {"by_widths": [260, 0]}),
            ("set-pressure", {"peak": 0}, {"peak": 1.01}),
            ("resample", {"hz": 1.5}, {"hz": 0}),
        ]
        for name, good, bad in edits:
            card = self.card(name)
            validator = Draft202012Validator(card["input_schema"])
            valid, invalid = (dict(card["example"], **change) for change in (good, bad))
            with self.subTest(name=name):
                validator.validate(valid)
                self.assertFalse(validator.is_valid(invalid))
                _, accepted, rejected = serve(self.journal, valid, invalid)
                self.assertTrue(accepted["ok"], accepted)
                self.assertFalse(rejected["ok"], rejected)

        airborne = dict(op="stroke", points=[[0, 2, 1, 0, 40]])
        for name, change in (("turn-lift", {}), ("set-pressure", {"peak": .5}),
                             ("shape-lift", {}), ("retime", {"start_ms": 0, "end_ms": 1})):
            card = self.card(name)
            request = dict(card["example"], stroke=airborne, **change)
            self.assertFalse(Draft202012Validator(card["input_schema"]).is_valid(request), name)
            _, rejected = serve(self.journal, request)
            self.assertFalse(rejected["ok"], rejected)

        # Check the calculation and the returned action at their respective public boundaries.
        points = [[0, 3, 2, .5, 60]]
        for name, stroke in (("resample", dict(tool="pin", points=points)),
                             ("resample", dict(tool="unknown", points=points)),
                             ("orient", dict(brush="sable", points=points, pressure_displacement="yes"))):
            card = self.card(name)
            calculation = dict(card["example"], stroke=dict(op="stroke", **stroke))
            Draft202012Validator(card["input_schema"]).validate(calculation)
            _, calculated = serve(self.journal, calculation)
            self.assertTrue(calculated["ok"], calculated)
            _, rejected = serve(self.journal, dict(calculated["stroke"], id="deferred", preview=False))
            self.assertFalse(rejected["ok"], rejected)
        _, head = serve(self.journal, dict(op="context"))
        self.assertEqual(head["revision"], 0)

    def test_bad_geometry_points_to_its_field_and_an_executable_lookup(self):
        self.start(tools={"pin": ROLLER})
        load = dict(op="load", tool="pin", color="#812ca4", id="charge")
        read = dict(op="inventory", tool="pin")
        _, _, before = serve(self.journal, load, read)
        line = dict(polyline=[[1, 2], [9, 2]], duration_ms=40, pressure=.5)
        brush = dict(op="stroke", brush="sable", id="invalid")
        roll = dict(op="stroke", tool="pin", id="invalid")
        bad = [
            (dict(brush, path=dict(line, polyline=[[1, 2], [False, 3]])), "path.polyline[1][0]", "brush", "sable"),
            (dict(brush, path=dict(line, density=.4)), "path.density", "brush", "sable"),
            (dict(brush, path=dict(line, lean=[[0, 1], [1, 1.1]])), "path.lean[1][1]", "brush", "sable"),
            (dict(brush, path=dict(line, ferrule_offset_deg=[[0, 60], [.7, 0], [.2, 0], [1, 90]])),
             "path.ferrule_offset_deg", "brush", "sable"),
            (dict(op="orient", rotation_fraction=.5, stroke=dict(op="stroke", brush="sable",
                  path=dict(line, pressure=[[0, .5], [1, 2]]))), "stroke.path.pressure[1][1]", "brush", "sable"),
            (dict(brush, points=[[0, 1, 2, .5, 0], [0, 9, 2, 0, 0]]), "points[1][0]", "brush", "sable"),
            (dict(roll, points=[[0, 1, 2, .5, 90], [20, 9, 2, .5, 91]]), "points[1][4]", "tool", "pin"),
            (dict(roll, points=[[0, 1, 2, .5, 90], [20, 9, 3, .5, 90]]), "points[1][2]", "tool", "pin"),
            (dict(roll, path=dict(line, ferrule_deg=45)), "path.ferrule_deg", "tool", "pin"),
            (dict(op="taper", widths=1, stroke=dict(op="stroke", tool="pin", points=[[0, 1, 2, .5, 90]])),
             "stroke.tool", "tool", "pin"),
        ]
        _, *errors, after = serve(self.journal, *(request for request, *_ in bad), read)
        self.assertEqual(after, before)
        _, *cards = serve(self.journal, *(error["recover"] for error in errors))
        for (_, field, implement, name), error, card in zip(bad, errors, cards, strict=True):
            with self.subTest(field=field):
                self.assertFalse(error["ok"])
                self.assertTrue(error["reason"])
                self.assertTrue(error["error"])
                self.assertEqual(error["field"], field)
                self.assertTrue(card["ok"], card)
                self.assertEqual(card[implement], name)

    def test_move_example_on_a_tiny_study_and_failed_editor_controls(self):
        self.start(width=1, height=1)
        move = self.card("move-stroke", brush="sable")
        _, shifted = serve(self.journal, move["example"])
        self.assertTrue(all(0 <= x < 1 and 0 <= y < 1 for _, x, y, *_ in shifted["stroke"]["points"]))
        stroke = move["example"]["stroke"]
        bad = [(dict(op="shape-lift", stroke=stroke, last_ms=0), "last_ms"),
               (dict(op="shape-lift", stroke=stroke, last_ms=20, exponent=0), "exponent"),
               (dict(op="retime", stroke=stroke, start_ms=10, end_ms=2, speed=1), "end_ms"),
               (dict(op="retime", stroke=stroke, start_ms=0, end_ms=10, speed=0), "speed")]
        _, *errors, head = serve(self.journal, *(request for request, _ in bad), dict(op="context"))
        self.assertEqual([error["field"] for error in errors], [field for _, field in bad])
        self.assertEqual(head["revision"], 0)
