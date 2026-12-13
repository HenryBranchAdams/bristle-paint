"""Reconcile published help with painting requests observed independently on 20fd797.

The fixture records accepted and rejected requests in journal order. A runtime_rule
marks a relationship JSON Schema cannot determine from that input alone. Every
such request still goes through the public engine. No engine modules are imported.
"""
import ast
from collections.abc import Callable, Generator, Iterator
from contextlib import contextmanager
from copy import deepcopy
import gzip
from importlib.util import find_spec
import json
import math
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
from typing import Any
import unittest

from test_charge_discovery import KIT
from test_relief_replay import ROOT, cli
from test_setup_discovery import offline


Json = dict[str, Any]
WITNESSES: Json = json.loads((Path(__file__).parent / "fixtures/discovery-inputs.json").read_text())

# Open and closed endpoints of the scalar controls in the baseline request validators.
OPERATION_LIMITS = (
    (0, 1, "[]", "load.amount load.tracer load.tip_fraction load.coat_fraction wipe.fraction "
                 "backings.dark backings.light orient.rotation_fraction set-pressure.peak"),
    (0, .5, "[]", "load.feather wipe.feather"),
    (0, 1e15, "[]", "load.volume_mm3 load.mass_mg"),
    (0, 86400, "[]", "wait.seconds"),
    (0, 2**53 - 1, "[]", "load.if_revision wipe.if_revision stroke.if_revision wait.if_revision preview-stroke.if_revision"),
    (1, 4096, "[]", "load.view_divisor wipe.view_divisor stroke.view_divisor wait.view_divisor observe.view_divisor"),
    (1, 128, "[]", "inventory.bins"),
    (.1, 3600000, "[]", "trace.sample_ms"),
    (1e-8, 1e6, "[]", "taper.widths turn-lift.widths"),
    (1e-8, 1, "[]", "taper.from_pressure"),
    (-180, 180, "[]", "turn-lift.degrees"),
    (0, 3600000, "(]", "shape-lift.last_ms retime.end_ms"),
    (0, 3600000, "[)", "retime.start_ms"),
    (0, 1e6, "(]", "shape-lift.exponent"),
    (0, 1, "[)", "shape-lift.hold_fraction"),
    (0, sys.float_info.max, "(]", "shape-lift.speed retime.speed"),
    (1, 1000, "[]", "resample.hz"),
)


@contextmanager
def painting(journal: Path, *options: str | Path,
             diagnostics: list[str] | None = None) -> Generator[tuple[Json, Callable[[Json], Json]], None, None]:
    """Keep the public JSON-lines session open for returned tokens, heads and relative capture paths."""
    command = [sys.executable, str(ROOT / "paint.py"), "serve", str(journal), "--context", *map(str, options)]
    with subprocess.Popen(command, cwd=journal.parent, text=True, stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE) as process:
        stdin, stdout, stderr = process.stdin, process.stdout, process.stderr
        assert stdin and stdout and stderr

        def receive() -> Json:
            line = stdout.readline()
            if not line:
                raise AssertionError(f"Painting ended before its reply: {stderr.read()}")
            reply: Json = json.loads(line)
            return reply

        def send(request: Json) -> Json:
            stdin.write(json.dumps(request) + "\n")
            stdin.flush()
            return receive()

        try:
            yield receive(), send
        finally:
            stdin.close()
            if process.wait(timeout=15):
                raise AssertionError(stderr.read())
            if diagnostics is not None:
                diagnostics.append(stderr.read())


def settings(folder: Path, name: str, document: Json) -> tuple[str, Path]:
    source = folder / f"{name}.json"
    source.write_text(json.dumps(document))
    return ("--setup" if name == "kit" else "--study", source)


def expand(value: Any, state: Json) -> Any:
    if isinstance(value, list):
        return [expand(item, state) for item in value]
    if isinstance(value, dict):
        if "$part" in value:
            return WITNESSES["request_parts"][value["$part"]]
        if "$valid_token" in value:
            return state["token"]
        if "$head_digest" in value:
            return state["head"]
        return {key: expand(item, state) for key, item in value.items()}
    return value


def document_for(case: Json) -> Json:
    document: Json = deepcopy(WITNESSES["settings"][case["base"]])
    for path in [*case["patch"], *case.get("remove", [])]:
        parent = document
        *ancestors, key = path.split(".")
        for node in ancestors:
            parent = parent[node]
        if path in case["patch"]:
            parent[key] = expand(case["patch"][path], {})
        else:
            del parent[key]
    return document


def renamed_study() -> Json:
    study: Json = deepcopy(WITNESSES["settings"]["mapped_tools"])
    study["brushes"] = {"reed": 4}
    study["brush_profiles"] = {"reed": "firm-sparse-v1"}
    names = {"k": "edge", "p": "linen", "r": "press", "s": "foam"}
    study["tools"] = {names[k]: v for k, v in study["tools"].items()}
    study["charge_calibration"] = {"base_density_mg_per_mm3": 1}
    return study


def browse(catalog: Json, send: Callable[[Json], Json]) -> Iterator[tuple[Json, Json]]:
    for entry in catalog["directory"].values():
        request = entry["lookup"]
        yield request, send(request)
    for entry in catalog["implements"].values():
        request = entry["lookup"]
        implement = send(request)
        yield request, implement
        for request in implement["operations"].values():
            yield request, send(request)


def examples(card: Json) -> Iterator[Json]:
    """Executable examples on the card and its named tools. Parameter schemas describe individual values."""
    for key, value in card.items():
        if key == "example" or key.endswith("_example"):
            yield value
        elif key not in ("input_schema", "result_fields") and isinstance(value, dict):
            yield from examples(value)


def files(folder: Path) -> dict[Path, bytes | None]:
    return {path.relative_to(folder): path.read_bytes() if path.is_file() else None
            for path in folder.rglob("*")}


class DiscoveryContract(unittest.TestCase):
    def assert_readings(self, reply: Json, expected: Json, folder: Path) -> None:
        missing = object()
        for selector, wanted in expected.items():
            path, _, operation = selector.partition(":")
            value: Any = reply
            for key in path.split("."):
                value = value.get(key, missing) if isinstance(value, dict) else missing
            if operation == "exists":
                self.assertEqual(value is not missing, wanted, selector)
                if wanted and path in {"image", "measurement", "capture"}:
                    assert isinstance(value, str), selector
                    self.assertTrue((folder / value).exists(), value)
            elif operation == "count":
                assert isinstance(value, (str, list, dict)), selector
                self.assertEqual(len(value), wanted, selector)
            else:
                self.assertEqual(value, wanted, selector)

    def test_handler_inputs_absent_from_discovery_are_rejected(self) -> None:
        # Only use source literals as candidate spellings. Membership comes from the public serve
        # and configuration validators, independent of where or how the engine dispatches a request.
        spellings = {node.value for path in (ROOT / "bristle_paint").rglob("*.py")
                     for node in ast.walk(ast.parse(path.read_text()))
                     if isinstance(node, ast.Constant) and isinstance(node.value, str)
                     and re.fullmatch(r"[a-z][a-z0-9_-]{0,63}", node.value)}
        spellings.add("unknown_discovery_test_input")
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            journal = folder / "painting.sqlite"
            with painting(journal, *settings(folder, "renamed", renamed_study())) as (ready, send):
                catalog = send(ready["discover"])
                # Derive the unknown-verb diagnostic independently of the published directory.
                sentinel = "unknown_discovery_test_operation"
                unknown = send({"op": sentinel})["error"]
                for name in sorted(spellings - catalog["directory"].keys()):
                    reply = send({"op": name, "unknown_discovery_test_input": True})
                    self.assertEqual(reply.get("error"), unknown.replace(repr(sentinel), repr(name)), name)
                for lookup, card in browse(catalog, send):
                    if "operation" not in lookup:
                        continue
                    op = lookup["operation"]
                    published = WITNESSES["operations"][op]
                    extras = spellings - set(published["required"] + published["optional"])
                    if op == "quit":
                        # Only an exact quit closes the server. A reply on the next line proves it stayed open.
                        self.assertFalse(send({"op": op, **dict.fromkeys(extras)})["ok"])
                        continue
                    if op == "wait":
                        # A tool selector routes the request to that implement before its fields are checked.
                        extras.remove("tool")
                        self.assertFalse(send(dict(card["example"], tool="linen"))["ok"])
                    sample = card.get("example", {"op": "keep-preview", "token": "a" * 64})
                    reply = send({**sample, **dict.fromkeys(extras)})
                    with self.subTest(lookup=lookup):
                        self.assert_reported_fields(reply["error"], extras)
                self.assertEqual(send({"op": "context"})["revision"], 0)
            study = renamed_study()
            study["canvas"]["light"] = WITNESSES["request_parts"]["lamp"]
            study.update(brush_feed={"by_brush": {"reed": {"wet_length_widths": 1, "recharge_seconds": 1}}},
                         bundle_contact={"drive": "previous_contact"},
                         wet_rework={"full_contact_depth": .8, "squeeze_depth": {"by_brush": {"reed": .5}}})
            # Each closed object has its own owner. Supply actual names for named implements and brushes.
            for mode, base in (("setup", KIT), ("study", study)):
                paths = {"": "", "canvas": "canvas"}
                for name, tool in base["tools"].items():
                    paths[f"tools.{name}"] = f"tools.{tool['kind']}"
                    if "rolling" in tool:
                        paths[f"tools.{name}.rolling"] = "tools.brayer.rolling"
                if mode == "study":
                    for path in ("canvas.ground_map", "canvas.light", "charge_calibration", "brush_feed",
                                 "bundle_contact", "wet_rework", "leveling"):
                        paths[path] = path
                    paths["brush_feed.by_brush.reed"] = "brush_feed.by_brush.<name>"
                faces = {"tools.knife", "tools.pad", "tools.sponge"}
                face_fields = {key.rsplit(".", 1)[-1] for family in faces
                               for key in offline({"configuration": mode, "field": family})["fields"]}
                for path, field in paths.items():
                    with self.subTest(configuration=mode, field=field):
                        request = {"configuration": mode, **({"field": field} if field else {})}
                        children = offline(request)["fields"]
                        extras = spellings - {key.rsplit(".", 1)[-1] for key in children}
                        if field in faces:
                            # These families share a field parser; the type-specific cases exercise the next check.
                            extras -= face_fields
                        document = deepcopy(base)
                        if path == "leveling":
                            del document["tools"]["press"]
                            document["leveling"] = {"capillary_rate": .01, "yield_threshold": 0}
                        parent = document
                        for key in path.split(".") if path else ():
                            parent = parent[key]
                        parent.update(dict.fromkeys(extras))
                        source = folder / f"invalid-{mode}.json"
                        source.write_text(json.dumps(document))
                        result = cli("serve", folder / "invalid.sqlite", f"--{mode}", source, commands="", check=False)
                        self.assertNotEqual(result.returncode, 0)
                        self.assert_reported_fields(result.stderr, extras)

    def assert_reported_fields(self, error: str, expected: set[str]) -> None:
        # The public validators report the rejected keys together. A newly accepted, unpublished
        # spelling drops out of this list even if a later value check would reject its null value.
        first_line = error.splitlines()[0].partition(" (field ")[0]
        _, separator, names = first_line.partition(" fields: ")
        self.assertTrue(separator, first_line)
        self.assertEqual(set(names.split(", ")), expected)

    @unittest.skipUnless(find_spec("jsonschema"), "requires the evaluation environment's jsonschema")
    def test_saved_requests_and_receipts_agree_with_the_published_schemas(self) -> None:
        from jsonschema import Draft202012Validator

        for name, cases in WITNESSES["live"].items():
            with self.subTest(study=name), TemporaryDirectory() as temp:
                folder = Path(temp)
                journal = folder / "painting.sqlite"
                options = settings(folder, name, WITNESSES["settings"][name])
                with painting(journal, *options, "--checkpoint-mib", "4") as (ready, send):
                    state = {"head": ready["revision_id"]}
                    validators = {}
                    for case in cases:
                        with self.subTest(request=case["id"]):
                            request = expand(case["request"], state)
                            op = request["op"]
                            if op not in validators:
                                card = send(dict(ready["discover"], operation=op))
                                self.assertTrue(card["ok"], card)
                                validators[op] = Draft202012Validator(card["input_schema"])
                            if "runtime_rule" not in case:
                                self.assertEqual(validators[op].is_valid(request), case["ok"], request)
                            reply = send(request)
                            self.assertEqual(reply["ok"], case["ok"], reply)
                            self.assert_readings(reply, case.get("reply_is", {}), folder)
                            if reply["ok"] and op == "context":
                                state["head"] = reply["revision_id"]
                            if reply["ok"] and op == "preview-stroke":
                                state["token"] = reply.get("variants", [reply])[0]["keep"]["token"]

    @unittest.skipUnless(find_spec("jsonschema"), "requires the evaluation environment's jsonschema")
    def test_study_and_kit_inputs_agree_with_creation_and_saved_values(self) -> None:
        from jsonschema import Draft202012Validator

        validators = {mode: Draft202012Validator(offline({"configuration": mode})["input_schema"])
                      for mode in ("setup", "study")}
        for case in WITNESSES["configuration"]:
            with self.subTest(setting=case["id"]), TemporaryDirectory() as temp:
                folder = Path(temp)
                document = document_for(case)
                mode, source = settings(folder, case["base"], document)
                if "runtime_rule" not in case:
                    self.assertEqual(validators[mode[2:]].is_valid(document), case["ok"], document)
                journal, exported = folder / "painting.sqlite", folder / "export.json"
                if case["id"] == "canvas sample count exact boundary":
                    # Validate the maximum legal grid without allocating a full-size native painting.
                    cli("regrid", source, exported, "--pixels-per-unit", "1")
                    self.assertEqual(json.loads(exported.read_text()), document)
                    continue
                result = cli("serve", journal, "--context", mode, source, commands="", check=False)
                self.assertEqual(result.returncode == 0, case["ok"], result.stderr)
                self.assertEqual(journal.is_file(), case["ok"])
                if "reply_is" in case:
                    ready = json.loads(result.stdout)
                    cli("export", journal, exported)
                    saved = dict(json.loads(exported.read_text()), revision=ready["revision"])
                    self.assert_readings(saved, case["reply_is"], folder)

    @unittest.skipUnless(find_spec("jsonschema"), "requires the evaluation environment's jsonschema")
    def test_action_bodies_in_direct_edits_trials_variants_and_imports(self) -> None:
        from jsonschema import Draft202012Validator

        document = renamed_study()
        brush = dict(op="load", brush="reed", color="#bea343", donor_color="#123456", mode="topup",
                     tracer=.25, tip_fraction=.5, coat_fraction=.1, range=[.1, .9], feather=.5)
        poses = [[0, 4, 8, .7, 90, 0], [150, 16, 8, .4, 90, 0]]
        stroke = dict(op="stroke", brush="reed", points=poses, pressure_displacement=False)
        path = dict(polyline=[[4, 8], [16, 8]], duration_ms=150, pressure=[[0, .7], [1, .4]],
                    lean=.25, ferrule_deg=90, ferrule_offset_deg=0)
        bodies: list[Json] = [dict(brush, amount=.3), dict(brush, mass_mg=0), dict(brush, volume_mm3=0),
                  dict(op="load", tool="press", color="#ad6343", mode="replace", amount=.6, tracer=.1, sectors=[1, 4]),
                  dict(op="wipe", brush="reed", fraction=.25, range=[0, 1], feather=.1),
                  dict(op="wipe", tool="linen", fraction=.1), stroke, dict(op="stroke", tool="press", points=poses),
                  dict(op="stroke", path=path), dict(op="wait", seconds=0),
                  dict(op="glaze", thickness_um=9, region=[1, 2, 4, 7], color="#2255ae", opacity=.1),
                  dict(op="glaze", thickness_um=14, points=[[3, 6], [21, 9]], width=7),
                  dict(op="wait", seconds=780, set_glaze=True)]
        envelope = {"id", "if_revision", "if_revision_id", "preview", "view_divisor"}
        study = Draft202012Validator(offline({"configuration": "study"})["input_schema"])
        imported = [body for body in bodies if "path" not in body]
        study.validate(dict(document, actions=imported))
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            options = settings(folder, "import", dict(document, actions=imported))
            with painting(folder / "import.sqlite", *options) as (ready, send):
                self.assertEqual(ready["revision"], len(imported))
                for rev, body in enumerate(imported, 1):
                    selected = send(dict(op="context", action_revision=rev))["selected_action"]
                    self.assertEqual(selected["action"], body)
            with painting(folder / "painting.sqlite", *settings(folder, "renamed", document)) as (head, send):
                direct = {}
                for op in ("load", "wipe", "stroke", "wait", "glaze"):
                    fields = WITNESSES["operations"][op]
                    witnessed = {key for body in bodies if body["op"] == op for key in body}
                    self.assertEqual(witnessed, set(fields["required"] + fields["optional"]) - envelope, op)
                    direct[op] = Draft202012Validator(send(dict(op="capabilities", operation=op))["input_schema"])
                preview = Draft202012Validator(send(dict(op="capabilities", operation="preview-stroke"))["input_schema"])
                for index, body in enumerate(bodies, 1):
                    with self.subTest(action=body):
                        headers = dict(id=f"edit-{index}", if_revision=head["revision"], if_revision_id=head["revision_id"],
                                       preview=False, view_divisor=2)
                        edit = dict(body, **headers)
                        direct[body["op"]].validate(edit)
                        head = send(edit)
                        self.assertTrue(head["ok"], head)
                        sequence = [body] if body["op"] == "stroke" else [body, stroke]
                        for form in (dict(actions=sequence), dict(variants=[dict(label="try", actions=sequence)])):
                            trial = dict(op="preview-stroke", **form)
                            expected = body["op"] not in ("wait", "glaze")
                            self.assertEqual(preview.is_valid(trial), expected)
                            self.assertEqual(send(trial)["ok"], expected)
                        for key, value in headers.items():
                            bare = dict(body, **{key: value})
                            self.assertFalse(study.is_valid(dict(document, actions=[bare])), key)
                            bad = [bare, *sequence[1:]]
                            for form in (dict(actions=bad), dict(variants=[dict(label="try", actions=bad)])):
                                self.assertFalse(preview.is_valid(dict(op="preview-stroke", **form)), key)
                        self.assertEqual(send({"op": "context"})["revision_id"], head["revision_id"])

    @unittest.skipUnless(find_spec("jsonschema"), "requires the evaluation environment's jsonschema")
    def test_every_operation_and_implement_offers_executable_examples(self) -> None:
        from jsonschema import Draft202012Validator

        with TemporaryDirectory() as temp:
            folder = Path(temp)
            journal = folder / "painting.sqlite"
            assets = folder / "viewer"
            assets.mkdir()
            (assets / "index.html").touch()
            with painting(journal, *settings(folder, "renamed", renamed_study()), "--live-assets", assets) as (ready, send):
                catalog = send(ready["discover"])
                self.assertEqual(catalog["directory"].keys(), WITNESSES["operations"].keys())
                self.assertEqual(catalog["implements"].keys(), {"reed", "linen", "foam", "edge", "press"})
                # The carry example starts with a load at revision 1. Trace selects the latest brush stroke.
                self.assertTrue(send(dict(op="load", brush="reed", id="donor", color="#ad6343"))["ok"])
                passage = [[0, 5, 8, .75, 90], [180, 19, 8, .75, 90]]
                self.assertTrue(send(dict(op="stroke", brush="reed", id="passage", points=passage, preview=False))["ok"])
                requests = []
                keep_schema = None
                general = {}
                for lookup, card in browse(catalog, send):
                    with self.subTest(lookup=lookup):
                        self.assertTrue(card["ok"], card)
                        if "operation" not in lookup:
                            operations = {"stroke", "wipe", "inventory", "preview-stroke", "resample"}
                            if card["family"] != "pad":
                                operations.add("load")
                            if card["family"] == "flat":
                                operations.update(("carry", "trace", "orient", "move-stroke", "retime", "set-pressure",
                                                   "shape-lift", "taper", "turn-lift"))
                            self.assertEqual(card["operations"].keys(), operations)
                            continue
                        op = lookup["operation"]
                        schema = card["input_schema"]
                        if len(lookup) == 2:
                            fields = WITNESSES["operations"][op]
                            self.assertEqual(schema["properties"].keys(), set(fields["required"] + fields["optional"]))
                            self.assertEqual(set(schema["required"]), set(fields["required"]))
                            general[op] = schema["properties"]
                        Draft202012Validator.check_schema(schema)
                        validator = Draft202012Validator(schema)
                        if op == "keep-preview":
                            keep_schema = validator
                            self.assertNotIn("example", card)
                        else:
                            self.assertIn("example", card)
                        for request in examples(card):
                            self.assertEqual(request["op"], op)
                            validator.validate(request)
                            requests.append((lookup, request))

                for low, high, ends, paths in OPERATION_LIMITS:
                    for path in paths.split():
                        op, field = path.split(".")
                        with self.subTest(field=path):
                            control = general[op][field]
                            validator = Draft202012Validator(control)
                            self.assertEqual(validator.is_valid(low), ends[0] == "[")
                            self.assertEqual(validator.is_valid(high), ends[1] == "]")
                            integer = "integer" in control["type"]
                            below = low - 1 if integer else math.nextafter(low, -math.inf)
                            above = high + 1 if integer else math.nextafter(high, math.inf)
                            self.assertFalse(validator.is_valid(below))
                            self.assertTrue(validator.is_valid(low + 1 if integer else math.nextafter(low, math.inf)))
                            self.assertTrue(validator.is_valid(high - 1 if integer else math.nextafter(high, -math.inf)))
                            if math.isfinite(above):
                                self.assertFalse(validator.is_valid(above))

                self.assertIsNotNone(keep_schema)
                kept = False
                # Read the brush history while it is current, keep the passage wet for lifting, and close last.
                order = {"trace": 0, "carry": 0, "wait": 2, "quit": 3}
                requests.sort(key=lambda pair: order.get(pair[1]["op"], 1))
                for index, (lookup, request) in enumerate(requests):
                    with self.subTest(lookup=lookup, example=index):
                        if "id" in request:
                            request = dict(request, id=f"example-{index}-{request['id']}")
                        reply = send(request)
                        self.assertTrue(reply["ok"], reply)
                        if request["op"] == "preview-stroke" and not kept:
                            choice = reply.get("variants", [reply])[0]["keep"]
                            assert keep_schema is not None
                            keep_schema.validate(choice)
                            receipt = send(choice)
                            self.assertTrue(receipt["ok"], receipt)
                            self.assertEqual(send(choice), dict(receipt, repeated=True))
                            kept = True
                self.assertTrue(kept)

    def test_live_and_offline_discovery_preserve_each_painted_journal_and_its_replay(self) -> None:
        for name, mapped, calibrated in (("oil", True, False), ("renamed", True, True),
                                         ("unmapped", False, False), ("calibrated", False, True),
                                         ("archived", True, False)):
            with self.subTest(study=name), TemporaryDirectory() as temp:
                folder = Path(temp)
                journal = folder / "painting.sqlite"
                options: tuple[str | Path, ...] = ()
                if name == "archived":
                    fixture = ROOT / "tests/fixtures/pre-sponge-blade-profiles.sqlite.gz"
                    journal.write_bytes(gzip.decompress(fixture.read_bytes()))
                elif name != "oil":
                    document = renamed_study() if name == "renamed" else WITNESSES["settings"][name]
                    options = settings(folder, name, document)
                with painting(journal, *options, "--checkpoint-mib", "0") as (start, send):
                    if name != "archived":
                        load = send(dict(op="load", id="ground-color", color="#695139"))
                        stroke = send(dict(op="stroke", id="passage", preview=False,
                                           points=[[0, 4, 7, .7, 90], [120, 18, 7, .7, 90]]))
                        self.assertEqual((load["revision"], stroke["revision"]), (1, 2))
                    head = send({"op": "context"})
                    inventory = send({"op": "inventory"})
                self.assertGreater(head["revision"], 0)
                if name == "archived":
                    self.assertEqual(start["history_engine"],
                                     "e9a6e830bfeb968b991b04809c7631c6c1e77ff7fd029abce8ee8b327b88ef2d")

                # Normal opening publishes an image. Take the filesystem baseline after that documented effect.
                normal = json.loads(cli("serve", journal, "--checkpoint-mib", "0", commands="").stdout)
                self.assertEqual(normal["revision_id"], head["revision_id"])
                rendered = Path(normal["image"]).read_bytes()
                (folder / "neighbor.txt").write_bytes(b"Saved alongside this painting.")
                before = files(folder)
                diagnostics: list[str] = []
                with painting(journal, "--checkpoint-mib", "0", "--progress", diagnostics=diagnostics) as (ready, send):
                    self.assertEqual(ready["history_engine"], start["history_engine"])
                    self.assertEqual(ready["revision_id"], head["revision_id"])
                    catalog = send(normal["discover"])
                    self.assertTrue(catalog["ok"], catalog)
                    self.assertEqual(catalog["saved_journal"]["engine"], start["history_engine"])
                    self.assertEqual({k: v for k, v in catalog.items() if k != "ok"}, offline(normal["discover"], journal))
                    self.assertEqual(catalog["directory"].keys(), WITNESSES["operations"].keys())
                    config_lookups = [catalog["fresh_study"]["describe"], catalog["fresh_study"]["studio_setup"]["describe"]]
                    for request, card in [*browse(catalog, send), *((q, send(q)) for q in config_lookups)]:
                        with self.subTest(lookup=request):
                            self.assertTrue(card.pop("ok"), card)
                            self.assertEqual(card, offline(request, journal))
                            op = card.get("operation")
                            if op in ("weigh", "capture-relief"):
                                available = calibrated if op == "weigh" else mapped
                                self.assertEqual(card["available"], available)
                                self.assertEqual("example" in card, available)
                            if op == "load" and "tool" not in request:
                                doses = {"amount"}
                                if mapped or calibrated:
                                    doses.add("volume_mm3")
                                if calibrated:
                                    doses.add("mass_mg")
                                self.assertEqual(set(card["dose_forms"]["available"]), doses)
                    self.assertEqual(send({"op": "context"}), head)
                self.assertNotIn("Replaying saved painting", "".join(diagnostics))
                self.assertEqual(files(folder), before)

                reopened, charge = map(json.loads, cli("serve", journal, "--checkpoint-mib", "0",
                                                        commands='{"op":"inventory"}\n').stdout.splitlines())
                self.assertEqual(reopened["revision_id"], head["revision_id"])
                self.assertEqual(Path(reopened["image"]).read_bytes(), rendered)
                self.assertEqual(charge, inventory)
