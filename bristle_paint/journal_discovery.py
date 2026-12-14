"""Metadata for navigating a journal without opening the paint simulator."""
from pathlib import Path
import shlex
import sys

EDIT_OPS = ("load", "stroke", "wipe", "wait", "glaze")

# Name, intended use, and conditions a painter should check before executing it.
OPERATIONS = {
    "capabilities": ("Find tools, operations and their request fields.", ""),
    "context": ("Read the verified head, saved setup and recent actions.", ""),
    "load": ("Charge a brush, knife, sponge or brayer with paint.", "Choose an implement that accepts a load."),
    "stroke": ("Lay, move, lift or print paint along a gesture.", "Use a fresh edit ID."),
    "wipe": ("Discard paint held on an implement.", "Use a fresh edit ID."),
    "wait": ("Advance the drying clock and record the elapsed time.", "Use a fresh edit ID."),
    "glaze": ("Tint the finish over the paint without moving it.", "Use a fresh edit ID."),
    "preview-stroke": ("Try a gesture or compare alternatives on the current paint.", "End each trial with one stroke."),
    "keep-preview": ("Commit the actions in a chosen trial.", "Use the keep request returned for that trial."),
    "inventory": ("Read retained paint on an implement.", ""),
    "observe": ("View the painting or a crop and optionally summarize its paint.", ""),
    "set-appearance": ("Set the current live browser view's lighting and material appearance.",
                       "Start the session with serve --live-assets."),
    "weigh": ("Measure wet paint mass on the canvas and implements.", "Requires saved charge_calibration."),
    "measure": ("Export native material fields at the current revision.", ""),
    "trace": ("Export bristle positions and material transfers for a saved stroke.", "Select a saved brush stroke."),
    "carry": ("Follow paint from a canvas region or brush store across later actions.", "Choose a source revision."),
    "backings": ("Compare the same paint on dark and light neutral backings.", ""),
    "capture-relief": ("Export the current color and physical relief.",
                       "Use a mapped ground, at least 2 × 2 native pixels and a new output directory."),
    "orient": ("Adjust the amount of ferrule rotation.", "Provide a proposed brush stroke."),
    "turn-lift": ("Turn the brush as it lifts off the canvas.", "Provide a brush stroke with travel in its final contact run."),
    "taper": ("Ease pressure into the end of a brush mark.", "Provide a brush stroke with travel in its final contact run."),
    "shape-lift": ("Reshape the pressure and speed of a release.", "Provide a brush stroke ending in a pressure release."),
    "retime": ("Change speed over a timed interval.", "Provide a proposed brush stroke and an interval within it."),
    "set-pressure": ("Scale a brush gesture to a target peak pressure.", "Provide a proposed brush stroke."),
    "move-stroke": ("Translate a proposed gesture in brush widths.", "Provide a proposed brush stroke."),
    "resample": ("Put a proposed gesture on a common clock.", "Provide a proposed stroke."),
    "checkpoint": ("Save a local restart file at the current revision.",
                   "Record at least one action and allow a nonzero checkpoint disk budget."),
    "quit": ("Close this live session and acknowledge shutdown.", ""),
}


def lookup(**selectors):
    return dict(op="capabilities", **selectors)


def command_prefix() -> tuple[str, ...]:
    """Help should work in the directory where the painter requested it."""
    entry = Path(__file__).resolve().parents[1] / "paint.py"
    if sys.argv and Path(sys.argv[0]).name == "bristle-paint":
        return (sys.argv[0],)
    if sys.argv and Path(sys.argv[0]).name == "paint.py" and Path(sys.argv[0]).resolve() == entry:
        if sys.argv[0] == "paint.py":
            return ("python3", "paint.py")
        return (sys.executable, str(entry))
    return (sys.executable, "-m", "bristle_paint")


PROGRAM = command_prefix()
CLI = shlex.join(PROGRAM)


def lookup_command(request, journal=None):
    command = [*PROGRAM, "capabilities"]
    if journal is not None:
        path = str(journal)
        command.append("./" + path if path.startswith("-") else path)
    for key, value in request.items():
        if key != "op":
            option = f"--{key}"
            if value.startswith("-"):
                command.append(f"{option}={value}")
            else:
                command.extend((option, value))
    return shlex.join(command)


class DiscoveryError(ValueError):
    def __init__(self, message, reason, field, recover=None, **details):
        super().__init__(message)
        self.reason = reason
        self.field = field
        self.recover = lookup() if recover is None else recover
        self.details = details

    def cli_message(self, journal):
        return f"{self} ({self.reason}, field {self.field})\n{lookup_command(self.recover, journal)}"


class StaleHead(ValueError):
    def __init__(self, message: str, field: str):
        super().__init__(message)
        self.field = field


def unknown_field(message, value, parent=""):
    """Match the validator's comma-separated list against complete keys in the submitted object."""
    names = str(message).partition(" fields: ")[2]
    if isinstance(value, dict):
        matches = (key for key in value if names == key or names.startswith(key + ", "))
        key = max(matches, key=len, default=None)
        if key is not None:
            return f"{parent}.{key}" if parent else key
    return parent or None


def session_rejection(request, exc):
    """Identify session controls rejected before, or outside, the painting action."""
    op, error = request["op"], str(exc)
    field = None
    if op in EDIT_OPS:
        if isinstance(exc, StaleHead):
            return dict(reason="stale_revision", field=exc.field, recover={"op": "context"})
        if error == "request id already used for a different action":
            return dict(reason="id_conflict", field="id")
        if error == "give each edit a request id":
            field = "id"
        elif error.startswith("crop ") and op == "glaze" and "region" in request and not isinstance(request.get("preview"), list):
            field = "region"
        elif error.startswith(("edit preview ", "crop ")):
            field = "preview"
        elif error.startswith("view divisor must "):
            field = "view_divisor"
        elif error.startswith("if_revision must "):
            field = "if_revision"
        elif op == "wait" and (error.startswith("seconds must ") or isinstance(exc, KeyError) and exc.args == ("seconds",)):
            field = "seconds"
        elif op == "wait" and error.startswith("set_glaze "):
            field = "set_glaze"
    elif op == "inventory":
        if error == "choose either a brush or a tool":
            return dict(reason="conflicting_selectors", field="tool")
        if error == "bins and tip profiles require a brush":
            field = "bins" if request.get("bins") is not None else "tip_profile"
            return dict(reason="unsupported_implement", field=field)
        if error.startswith("inventory bins must "):
            field = "bins"
        elif error.startswith(("tip_profile must ", "a tip profile requires ")):
            field = "tip_profile"
    elif op == "context" and (error.startswith("action revision must ") or error == "this journal has no saved actions"):
        return dict(reason="invalid_value", field="action_revision", recover={"op": "context"})
    elif op == "preview-stroke" and error.startswith("if_revision must "):
        field = "if_revision"
    elif op == "quit":
        for key in request:
            if key != "op":
                return dict(reason="unknown_field", field=key)
    if field is not None:
        return dict(reason="invalid_value" if field in request else "missing_field", field=field)
    return {}


def error_reply(request, exc, config):
    """Preserve the validator's error text and point to an executable next request."""
    error = str(exc)
    op = request.get("op") if isinstance(request, dict) else None
    known = isinstance(op, str) and op in OPERATIONS
    result = dict(ok=False, error=error, reason="invalid_request", recover=lookup(operation=op) if known else lookup())
    if isinstance(exc, DiscoveryError):
        result.update(reason=exc.reason, field=exc.field, recover=exc.recover, **exc.details)
    elif error == "unknown brush":
        result.update(reason="unknown_brush", field="brush", recover=lookup())
    elif error == "unknown wet tool":
        result.update(reason="unknown_tool", field="tool", recover=lookup())
    elif error.startswith(f"unknown {op} fields: ") and isinstance(request, dict):
        result.update(reason="unknown_field", field=unknown_field(error, request))
    elif isinstance(request, dict) and not known:
        result.update(reason="unknown_operation", field="op")
    if op in ("load", "wipe"):
        from .charge_discovery import charge_rejection
        result.update(charge_rejection(request, exc, config))
    elif op in ("observe", "measure", "weigh", "trace", "carry", "backings", "capture-relief", "preview-stroke"):
        from .passage_recovery import reading_rejection
        result.update(reading_rejection(request, exc, config))
    elif known:
        from .gesture_recovery import gesture_rejection
        result.update(gesture_rejection(request, exc, config))
    if known:
        result.update(session_rejection(request, exc))
    if result.get("field") is None:
        result.pop("field", None)
    return result


def operation_summary(operation):
    purpose, prerequisite = OPERATIONS[operation]
    return dict(purpose=purpose, prerequisites=[prerequisite] if prerequisite else [])


def directory():
    return {name: dict(**operation_summary(name), lookup=lookup(operation=name)) for name in OPERATIONS}


COMMAND_HELP = {"all": f"{CLI} --help"}
COMMAND_HELP.update({name: f"{CLI} {name} --help" for name in (
    "serve", "regrid", "render", "film", "fork", "revise-stroke", "revise-strokes", "export",
    "texture-replay", "relief-replay",
)})


BRUSH_MARKS = {
    "oil-flat": "Flat tuft with pressure-dependent shoulder contact. Versions 2 and 3 spread during lateral travel. Version 3 seats gradually.",
    "flat": "Flat tuft with a broad face and narrow edge.",
    "round": "Circular tuft that follows the direction of travel.",
    "mop": "A clean mop softens an edge between touching wet colors. Load it to paint with a round tuft.",
    "liner": "Pointed tuft with a small contact area.",
    "filbert": "Oval tuft with a rounded face that follows the stroke.",
    "rake": "Row of bristle tufts that follows the stroke and deposits parallel ridges.",
    "fan": "Spread tuft with a broad face and narrow edgewise contact.",
}
MARKS = {
    **BRUSH_MARKS,
    "knife": "Blade with pressure- and lean-dependent deposition and scraping.",
    "pad": "Contact pad that lifts wet paint from the canvas.",
    "sponge": "Porous contact that absorbs wet paint and releases a retained charge during a dab or drag.",
    "brayer": "Cylinder that rolls and transfers paint held in angular sectors.",
}


def default_brush(config):
    brushes = config["brushes"]
    return "flat" if "flat" in brushes else next(iter(brushes))


def required_selector(config, selector):
    return [] if selector.get("brush") == default_brush(config) else list(selector)


def brush_family(config, name):
    head = config.get("brush_heads", {}).get(name)
    return head.partition("-v")[0] if head else "flat"


def implement_operations(family, brush_edits):
    operations = ["stroke", "preview-stroke", "wipe", "inventory", "resample"]
    if family != "pad":
        operations.insert(0, "load")
    if family in BRUSH_MARKS:
        operations.extend(brush_edits)
        operations.extend(("trace", "carry"))
    return operations


DRAFT = "https://json-schema.org/draft/2020-12/schema"
HEAD_FIELDS = dict(revision="Number of accepted actions at this revision.",
                   revision_id="Digest of the exact journal history through this revision.")


def request_schema(operation, properties=None, required=(), **constraints):
    """Schema of one JSON line at the serve interface."""
    return {"$schema": DRAFT, "type": "object", "properties": {"op": {"const": operation}, **(properties or {})},
            "required": ["op", *required], "additionalProperties": False, **constraints}


def name_field(names, description):
    choices: dict = dict(enum=list(names)) if names else {"not": {}}
    return dict(type="string", description=description, **choices)


def crop_schema(canvas):
    w, h = canvas["width"], canvas["height"]
    dimensions = [("Left x from the canvas origin", 0, w - 1), ("Top y from the canvas origin", 0, h - 1),
                  ("Width", 1, w), ("Height", 1, h)]
    return dict(type="array", minItems=4, maxItems=4, items=False,
                prefixItems=[dict(type="integer", minimum=low, maximum=high, description=f"{label} in native pixels.")
                             for label, low, high in dimensions],
                description="[left, top, width, height] in native pixels, x right and y down. The crop must fit inside the canvas.")


def edit_fields(canvas, *, preview_default):
    return dict(
        id=dict(type="string", minLength=1, maxLength=256,
                description="Unique ID for this edit. Resend the same ID and action to retrieve its original receipt."),
        if_revision=dict(type=["integer", "null"], minimum=0, maximum=2**53-1,
                         description="Require this head action count before a new edit. Omit for no count guard."),
        if_revision_id=dict(type=["string", "null"], pattern="^[0-9a-f]{64}$",
                            description="Require the exact current head digest from context. Omit for no digest guard."),
        preview=dict(anyOf=[dict(type="boolean"), crop_schema(canvas)], default=preview_default,
                     description="Save an image of the committed result. True shows the canvas and a rectangle selects a crop."),
        view_divisor=dict(type="integer", minimum=1, maximum=4096, default=1,
                          description="Reduce preview dimensions by this factor. One outputs native pixels."),
    )


def wait_fields(config=None):
    from .engine import wait_limit

    return dict(
        seconds={"type": "number", "minimum": 0, "maximum": wait_limit(config), "x-unit": "seconds",
                 "description": "Elapsed time for drying and leveling. Up to 31 days with the oil clock, one day otherwise."},
        set_glaze=dict(type="boolean", default=False,
                       description="Fix the glaze color under later paint and remove its gloss. "
                                   "Requires at least 13 times open_seconds and no oil_film_response."))


def glaze_schema(canvas=None):
    """The live journal and an imported study use the same coating."""
    bounds = canvas or {"width": 4096, "height": 4096}
    xy = dict(type="array", minItems=2, maxItems=2, items=False,
              prefixItems=[dict(type="number", minimum=-4096, maximum=bounds[k]+4096,
                                description=axis+" in native pixels.") for axis, k in (("x", "width"), ("y", "height"))])
    fields = dict(
        thickness_um=dict(type="number", minimum=0, maximum=1000,
                          description="Film thickness in micrometers. Zero has no effect."),
        color=dict(type="string", pattern="^#[0-9a-fA-F]{6}$", default="#ffffff", description="Filter color in sRGB."),
        opacity=dict(type="number", minimum=0, maximum=.9999, default=0,
                     description="Fraction filtered in one passage through the film. Zero is clear."),
        region=dict(crop_schema(bounds), type=["array", "null"]),
        points=dict(type="array", minItems=2, maxItems=8192, items=xy,
                    description="A path of [x, y] points with at least two distinct positions."),
        width=dict(type="number", minimum=1, maximum=4096, description="Full width of the soft strip in pixels."))
    required = ["thickness_um"]
    example = dict(op="glaze", points=[[2, 4], [18, 10]], width=8, thickness_um=14, color="#84341a", opacity=.12)
    if canvas:
        fields.update(edit_fields(canvas, preview_default=False))
        required.append("id")
        example["id"] = "glaze-1"
    return request_schema("glaze", fields, required, examples=[example],
                          description="Glaze the whole panel, one region or a soft path. The finish sets with set_glaze "
                                      "or when both wash and paint beneath dry on the oil clock.",
                          dependentRequired={"points": ["width"], "width": ["points"]},
                          **{"not": {"required": ["region", "points"]}})


def session_detail(operation, config):
    if operation == "capabilities":
        properties = dict(operation=dict(enum=[None, *OPERATIONS],
                                         description="Operation to inspect. Omit for the directory or a named implement's operations."),
                          configuration=dict(enum=[None, "setup", "study"], description="Select a fresh blank kit (setup) or full study setting. Omit for painting operations."),
                          field=dict(type=["string", "null"], description="Dotted field path from the selected setup or study directory, such as wet_rework.swept_pressure_um in a study. Omit to browse its top-level settings."))
        for key, names in (("brush", config["brushes"]), ("tool", config.get("tools", {}))):
            properties[key] = dict(enum=[None, *names], description=f"Focus on a {key} by its saved name. Omit for general help.")
        is_string = dict(type="string")
        constraints = [
            {"not": {"required": ["brush", "tool"], "properties": {"brush": is_string, "tool": is_string}}},
            {"if": {"required": ["configuration"], "properties": {"configuration": is_string}},
             "then": {"properties": {key: {"type": "null"} for key in ("operation", "brush", "tool")}}},
            {"if": {"required": ["field"], "properties": {"field": is_string}},
             "then": {"required": ["configuration"], "properties": {"configuration": is_string}}},
        ]
        return dict(example=lookup(), input_schema=request_schema(operation, properties, allOf=constraints),
                    effects="Reads setup metadata. Discovery needs no paint simulation, render or replay.",
                    result_fields=dict(directory="Public live operations with purpose, prerequisites and a lookup.",
                                       implements="Names, mark choices and lookups for this setup.", saved_journal="Fixed setup and saved engine identity, or null offline without a journal.",
                                       fresh_study="Choices for creating a study.", command_help="Help commands for offline work.",
                                       operations="On an implement, its applicable operation lookups.",
                                       input_schema="On a focused operation, the request's JSON Schema.",
                                       example="A situated request where the operation permits one.",
                                       effects="What execution does to the journal or local files.", result_fields="Meaning of the main receipt fields."))
    if operation == "context":
        fields = dict(action_revision=dict(type=["integer", "null"], minimum=1,
                                           description="One-based revision of the complete saved action to include, up to the current head. Omit for recent summaries only."))
        return dict(input_schema=request_schema(operation, fields),
                    effects="Verifies the journal's history and reads its setup. No simulation or image generation is needed.",
                    result_fields=dict(HEAD_FIELDS, context_version="Context receipt version.", history_engine="Original journal engine identity.",
                                       kernel="Native kernel source identity.", canvas="Native pixel dimensions, support and any physical scale.",
                                       brushes_px="Saved brush widths in native pixels.", default_brush="Brush used when a painting request omits both selectors.",
                                       tip_profiles="Brush names with explicit saved tip recession profiles.", settings="Saved study and tool settings.",
                                       recent_actions="Summaries of the last eight accepted actions.",
                                       selected_action="Requested complete action with its revision and parent, or null when omitted."))
    if operation == "set-appearance":
        from .live_appearance import appearance_schema
        return dict(example=dict(op=operation, appearance=dict(preset="custom", name="Raking light", elevation=24)),
                    reset_example=dict(op=operation, appearance=dict(preset="soft-light")),
                    input_schema=request_schema(operation, dict(appearance=appearance_schema()), ("appearance",)),
                    effects="Changes the live browser appearance for this session. The journal and native paint are unchanged. "
                            "Each custom look starts from the Soft Light settings and applies the supplied overrides.",
                    result_fields=dict(appearance="Normalized appearance shown by the browser."))
    if operation in ("wait", "glaze"):
        if operation == "glaze":
            schema = glaze_schema(config["canvas"])
            example = schema["examples"][0]
            effect = "Records one transparent coat without changing pigment, relief or the clock."
        else:
            fields = dict(edit_fields(config["canvas"], preview_default=False), **wait_fields(config))
            schema = request_schema(operation, fields, ("id", "seconds"))
            example = dict(op=operation, id="wait-1", seconds=10)
            effect = "Records one action and advances the drying clock. Zero seconds also records an action."
        return dict(example=example, input_schema=schema,
                    effects=effect + " The same ID and action reuse the saved revision. A requested image is written after commit.",
                    result_fields=dict(HEAD_FIELDS, repeated="True when the ID already saved this action.",
                                       brushes="Retained brush charges.", on_paper="Paint on the canvas in native volume units.",
                                       image="Local PNG path when a preview succeeds.",
                                       preview_error="Image failure after saving the edit. The revision remains committed."))
    if operation == "checkpoint":
        return dict(example=dict(op=operation), input_schema=request_schema(operation),
                    effects="May replay to the current head, then writes or replaces the local JOURNAL.checkpoint file within the disk budget. "
                            "The journal revision stays at the saved head. Set the budget with serve --checkpoint-mib (0 disables it).",
                    result_fields=dict(HEAD_FIELDS, checkpoint="Local restart file path.", bytes="Total checkpoint file size in bytes."))
    if operation == "quit":
        return dict(example=dict(op=operation), input_schema=request_schema(operation),
                    effects="Closes the live session. With default automatic checkpointing, enough uncached painting work can write a local checkpoint before acknowledgement.",
                    result_fields=dict(closed="True when the session has finished.", checkpoint="Automatic save receipt, when a checkpoint was written.",
                                       checkpoint_error="Reason an attempted automatic checkpoint could not be saved."))
    return {}


def inventory_detail(config, selector):
    brushes, tools = config["brushes"], config.get("tools", {})
    default = default_brush(config)
    props = dict(bins={"type": ["integer", "null"], "minimum": 1, "maximum": 128,
                       "description": "Number of equal bands across the ferrule. Omit for whole-brush totals."},
                 tip_profile=dict(type="boolean", default=False,
                                  description="Include free-tip recession in micrometres across a brush on a mapped ground."))
    if "ground_map" not in config["canvas"]:
        props["tip_profile"]["const"] = False
    if "tool" not in selector:
        props["brush"] = name_field(brushes, f"Brush to measure. Omit both selectors to read {default!r}.")
    if "brush" not in selector:
        props["tool"] = name_field(tools, "Wet tool to measure. Give its saved name in place of a brush.")
    for key, name in selector.items():
        description = props[key]["description"] if key == "brush" else "Select this saved tool."
        props[key] = dict(const=name, description=description)
    brush_only = dict(bins=dict(type="null"), tip_profile=dict(const=False))
    conditions = {}
    if "tool" in selector:
        props["bins"] = dict(type="null", description="Omit for a wet tool. Ferrule bands apply to brushes.")
        props["tip_profile"] = dict(const=False, default=False, description="Omit for a wet tool. Tip profiles apply to brushes.")
    elif not selector:
        conditions = {"not": {"required": ["brush", "tool"]}, "if": {"required": ["tool"]},
                      "then": {"properties": brush_only}}
    result = dict(HEAD_FIELDS)
    if "tool" not in selector:
        result.update(brush="Measured brush name.", stores="Paint in tip, belly, skin (outer coat) and pocket stores.",
                      total="Sum over stores in native_volume and native_donor_volume. Physical scale adds volume_mm3. "
                            "Charge calibration also adds total_mg, base_mg and donor_mg.",
                      tip_fraction_of_internal_volume="Tip volume divided by tip plus belly volume, or null when empty.",
                      across="One row per requested bin with range across the ferrule (0–1), hair count, stores and total.")
        if "ground_map" in config["canvas"]:
            result["tip_recession_um"] = "With tip_profile, maps the brush name to [fraction across ferrule, recession in µm] pairs."
    if "brush" not in selector and tools:
        result.update(tool="Measured wet tool name.", kind="Saved tool family.", load="Retained paint in native volume units.",
                      donor="Retained tagged paint in native volume units.", capacity="Full capacity in native volume units.")
        measured = [tools[selector["tool"]]] if "tool" in selector else tools.values()
        if any(spec["kind"] == "brayer" for spec in measured):
            result["phase_px"] = "Brayer rotation as native pixels of distance along the circumference."
    return dict(input_schema=request_schema("inventory", props, required_selector(config, selector), **conditions),
                effects="Reads retained paint at the current revision. A cold session may restore a checkpoint or replay actions.",
                result_fields=result)
