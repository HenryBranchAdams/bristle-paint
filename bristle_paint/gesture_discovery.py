"""Describe a journal's stroke geometry without simulating the stroke."""
import sys

from .journal_discovery import HEAD_FIELDS, default_brush, edit_fields, lookup, name_field, request_schema, required_selector
from .pose_clock import MAX_POSES


def number_field(description, minimum, maximum, **annotations):
    return dict(type="number", minimum=minimum, maximum=maximum, description=description, **annotations)


def tuple_schema(components, description, *, required=None):
    count = len(components)
    return dict(type="array", prefixItems=components, items=False,
                minItems=count if required is None else required, maxItems=count, description=description)


def position_from_start(first):
    """The first pose time or path fraction is zero, and later ones must be positive."""
    return {"const": 0} if first else {"exclusiveMinimum": 0}


def starts_at_zero():
    # Intersect with the tuple schema that "items" applies to every row.
    return {"prefixItems": [{"prefixItems": [position_from_start(first=True)]}],
            "items": {"prefixItems": [position_from_start(first=False)]}}


BRAYER_MOTION = ("Use a 90 degree axle, zero lean and an integer native y pixel at every pose. While either "
                 "endpoint has pressure, keep y fixed. While both have pressure, x must change. Roll either "
                 "direction. Move between rows only across two airborne (zero-pressure) poses.")
BRAYER_ANGLE = dict(const=90, description="Brayer axle angle in degrees.")
BRAYER_LEAN = dict(const=0, default=0, description="Keep the axle level.")
BRAYER_Y = dict(type="integer", description="Integer native pixel row of the axle, increasing downward.")

TOOL_LEAN = {
    "knife": "Signed blade lean. Use near zero for the broad face and higher absolute lean for an edge scrape.",
    "pad": "Signed pad lean. Lean narrows and offsets the contact toward one edge.",
    "sponge": "Signed lean. Turn the sponge with its angle to rotate the pore pattern.",
}


def canvas_axes(canvas, family):
    x = number_field("Horizontal position in native canvas pixels, increasing to the right.", -4096, canvas["width"] + 4096)
    y = number_field("Vertical position in native canvas pixels, increasing downward.", -4096, canvas["height"] + 4096)
    if family == "brayer":
        y.update(BRAYER_Y)
    return [x, y]


def points_schema(canvas: dict, family: str = "flat") -> dict:
    pose = tuple_schema([
        number_field("Milliseconds since the start of this stroke.", 0, 3_600_000),
        *canvas_axes(canvas, family),
        number_field("Contact pressure. Zero lifts the implement and one commands full pressure.", 0, 1),
        number_field("In-plane ferrule or tool angle in degrees. Zero spans left to right. Positive angles turn "
                     "clockwise on the canvas. Successive angles interpolate through the shortest turn.", -36_000, 36_000),
        number_field(TOOL_LEAN.get(family, "Signed lean. Zero is level. On a brush, positive lean bears toward ferrule range 1."),
                     -1, 1, default=0),
    ], "[time, x, y, pressure, angle, optional lean]", required=5)
    motion = "Use timed poses for a dwell, a turn in place or variable speed."
    if family == "brayer":
        pose["prefixItems"][4:6] = [BRAYER_ANGLE, BRAYER_LEAN]
        motion = BRAYER_MOTION
    return dict(type="array", items=pose, minItems=2 if family == "brayer" else 1, maxItems=MAX_POSES,
                allOf=[starts_at_zero()], description=f"Start at 0 ms and increase time strictly for each subsequent pose. {motion}")


def path_schema(canvas, family):
    vertex = tuple_schema(canvas_axes(canvas, family), "[x, y] position reached by the gesture.")
    handle = tuple_schema([number_field("Horizontal native pixels, increasing to the right.", -8192, 8192),
                           number_field("Vertical native pixels, increasing downward.", -8192, 8192)], "[x, y] control handle.")

    def profile(name, description, minimum, maximum, **annotations):
        value = number_field(description, minimum, maximum)
        knot = tuple_schema([number_field("Fraction of total travel.", 0, 1), value], f"[fraction of travel, {name}]")
        knots = dict(type="array", minItems=2, maxItems=MAX_POSES, items=knot, allOf=[starts_at_zero()],
                     contains={"prefixItems": [{"const": 1}]}, maxContains=1,
                     description="Start at fraction 0, strictly increase the travel fractions and end at 1.")
        return dict(oneOf=[value, knots], description=description, **annotations)

    timing = tuple_schema([number_field("Fraction of total travel.", 0, 1),
                           number_field("Fraction of total elapsed time.", 0, 1)],
                          "[travel fraction, elapsed fraction]")
    timing_limits = dict(prefixItems=[dict(prefixItems=[{"const": 0}, {"const": 0}])],
                         items=dict(prefixItems=[{"exclusiveMinimum": 0}, {"exclusiveMinimum": 0}]))
    props = dict(
        smooth=dict(type="array", minItems=2, maxItems=MAX_POSES, items=vertex,
                    description="Pass a smooth curve through these waypoints in order. Consecutive positions must differ. "
                                "Choose a polyline for deliberate corners."),
        polyline=dict(type="array", minItems=2, maxItems=MAX_POSES, items=vertex,
                      description="Travel through these vertices in order. Consecutive positions must differ."),
        cubic=tuple_schema([vertex, handle, handle, vertex], "Four cubic Bézier controls ordered from start through "
                           "outgoing and incoming handles to end. Each authored coordinate must also lie in [-8192, 8192]."),
        duration_ms=dict(type="number", exclusiveMinimum=0, maximum=3_600_000,
                         description="Total travel time in milliseconds. Omit timing to move at constant speed."),
        timing=dict(type="array", minItems=2, maxItems=MAX_POSES, items=timing, allOf=[timing_limits],
                    contains=dict(prefixItems=[{"const": 1}, {"const": 1}]), maxContains=1,
                    description="Start at [0, 0] and end at [1, 1] with both fractions strictly increasing. "
                                "Assign more elapsed time to the part of the path you want to take slowly."),
        pressure=profile("pressure", "Pressure from airborne (0) to full (1).", 0, 1),
        ferrule_deg=number_field("Hold this absolute angle in degrees. Omit to turn the broad face with the path.", -36_000, 36_000),
        ferrule_offset_deg=profile("offset", "Degrees added to the path angle. Offsets take the shortest turn. "
                                   "A fixed angle permits only zero offset.", -180, 180, default=0),
        lean=profile("lean", "Signed lean. Omit for level contact.", -1, 1, default=0),
    )
    if family == "brayer":
        props["lean"] = BRAYER_LEAN
        props["ferrule_deg"] = dict(BRAYER_ANGLE, description="Set to 90°. Omit only if the path-following angle "
                                                              "equals exactly 90° at every generated pose.")
    return dict(type="object", properties=props, additionalProperties=False, required=["duration_ms", "pressure"],
                oneOf=[{"required": [shape]} for shape in ("smooth", "polyline", "cubic")],
                **{"if": {"required": ["ferrule_deg"]}, "then": {"properties": {"ferrule_offset_deg": {"const": 0}}}},
                description="A spatial path expands to 2–8192 timed poses with increasing times inside the canvas-relative "
                            "pose limits. Pressure, lean and offset can be constants or linearly interpolated profiles.")


def stroke_schema(config: dict, selector: dict | None = None, *, direct: bool = False, editor: str | None = None) -> dict:
    """Contract for a proposed stroke, or a committed edit with its request envelope."""
    selector = selector or {}
    canvas, brushes = config["canvas"], config["brushes"]
    default = default_brush(config)
    tools = config.get("tools", {})
    family = tools[selector["tool"]]["kind"] if "tool" in selector else "flat"
    # Resampling interpolates poses before the paint handler checks wet-tool motion.
    geometry = "flat" if editor == "resample" else family
    props = dict(points=points_schema(canvas, geometry), path=path_schema(canvas, geometry))
    if "tool" not in selector:
        props["brush"] = name_field(brushes, f"Brush name. Omitting both selectors uses {default!r}.")
        props["pressure_displacement"] = dict(type="boolean", default=True,
            description="Use this brush's configured pressure-driven redistribution of wet paint. False skips "
                        "redistribution for this stroke while preserving contact, pickup and deposition.")
        if editor is not None:
            props["pressure_displacement"] = dict(examples=[True, False], description="Passed through by the calculation. "
                "When painting, only a brush accepts this control and its value must be boolean.")
    if "brush" not in selector and editor in (None, "resample"):
        props["tool"] = name_field(tools, "Choose a saved wet tool in place of a brush.")
        if editor == "resample":
            props["tool"] = dict(examples=list(tools), description="Tool selector passed through by resampling. "
                "Painting requires a saved tool name and permits only one implement selector.")
    required = required_selector(config, selector)
    for key, name in selector.items():
        description = props[key]["description"] if key == "brush" else "Select this saved tool."
        props[key] = dict(const=name, description=description)
    if direct:
        required.append("id")
        props.update(edit_fields(canvas, preview_default=True))
    constraints: dict = {"oneOf": [{"required": ["points"]}, {"required": ["path"]}]}
    if not selector and editor is None:
        constraints.update({"if": {"required": ["tool"]},
                            "then": {"properties": {"brush": False, "pressure_displacement": False}}})
        rollers = [name for name, spec in tools.items() if spec["kind"] == "brayer"]
        if rollers:
            row = dict(prefixItems=[True, BRAYER_Y])
            limits = dict(points=dict(minItems=2, items=dict(prefixItems=[True, True, BRAYER_Y, True,
                                                                         BRAYER_ANGLE, BRAYER_LEAN])),
                          path=dict(properties=dict(ferrule_deg=BRAYER_ANGLE, lean=BRAYER_LEAN,
                                                    smooth=dict(items=row), polyline=dict(items=row),
                                                    cubic=dict(prefixItems=[row, True, True, row]))))
            constraints["allOf"] = [{"if": {"required": ["tool"], "properties": {"tool": {"enum": rollers}}},
                                      "then": {"properties": limits, "description": BRAYER_MOTION}}]
    return request_schema("stroke", props, required, **constraints)


def stroke_detail(config, selector):
    result = dict(HEAD_FIELDS, repeated="True if this ID already saved the same action. The receipt names its original revision.",
                  image="Local PNG of the committed revision, when requested and produced.",
                  preview_error="Image generation failed after commit. The successful receipt and its revision still stand. "
                                "Retry the same ID and stroke after fixing the image destination.",
                  last_stroke="Transfer readings for this mark, including deposited and picked_up in native volume units.",
                  brushes="Retained charge on the brushes after this action.",
                  on_paper="Total paint on the canvas in native volume units.",
                  time_seconds="Elapsed painting time in seconds.",
                  publication_error="Optional failure publishing the saved action to a live viewer.")
    if config.get("tools"):
        result["tools"] = "Retained paint and capacity on each saved wet tool."
    return dict(input_schema=stroke_schema(config, selector, direct=True),
                effects="Commits one stroke, storing its timed poses. Supply a fresh ID for each new action. A repeated ID "
                        "with the same action returns its saved receipt even when the original revision guards are stale. "
                        "Reusing an ID with a changed action fails. Preview crops are checked before commit. The image "
                        "is written afterward. Send preview-stroke for a trial before deciding to keep the mark.",
                result_fields=result, try_first=lookup(operation="preview-stroke", **selector),
                next=dict(op="inventory", **selector))


EDIT_CONTROLS = dict(
    widths=number_field("Distance before the end of the final contact run, in selected brush widths.", 1e-8, 1e6),
    from_pressure=number_field("Pressure ceiling one requested span before lift-off. The ceiling falls linearly to zero.",
                               1e-8, 1, default=1),
    rotation_fraction=number_field("Fraction of the original ferrule rotation to retain. Zero holds the initial angle.", 0, 1),
    degrees=number_field("Signed in-plane turn to add over the closing travel of the brush, in degrees.", -180, 180),
    last_ms=dict(type="number", exclusiveMinimum=0, maximum=3_600_000,
                 description="Milliseconds of the final declining pressure interval to reshape, ending at lift-off."),
    exponent=dict(type="number", exclusiveMinimum=0, maximum=1e6, default=1,
                  description="Pressure curve exponent. Above one drops pressure earlier. One keeps the pressure curve."),
    hold_fraction=dict(type="number", minimum=0, exclusiveMaximum=1, default=0,
                       description="Fraction of the release interval to hold its starting pressure before it falls."),
    speed=dict(type="number", exclusiveMinimum=0, maximum=sys.float_info.max,
               description="Speed multiplier within the selected interval. Values above one shorten its elapsed time."),
    start_ms=dict(type="number", minimum=0, exclusiveMaximum=3_600_000,
                  description="Original clock time where the speed change starts, in milliseconds."),
    end_ms=dict(type="number", exclusiveMinimum=0, maximum=3_600_000,
                description="Original clock time where the speed change ends, in milliseconds. Must exceed start_ms "
                            "and lie within the stroke duration."),
    peak=number_field("Target peak pressure. All contact pressures scale in proportion, with zero producing an airborne stroke.", 0, 1),
    hz=number_field("Pose clock frequency in hertz. Fractional rates are supported.", 1, 1000, default=120),
)

EDIT_READINGS = {
    "taper": dict(brush="Selected brush.", requested_widths="Requested taper distance in brush widths.",
                  available_widths="Available travel in the final contact run, in brush widths.",
                  from_pressure="Pressure ceiling at the start of the requested span.", lift_off_ms="Time at the end of contact in ms.",
                  input_poses="Original pose count.", output_poses="Edited pose count."),
    "orient": dict(brush="Selected brush.", rotation_fraction="Retained fraction of the original rotation.",
                   original_net_degrees="Original signed net rotation in degrees.", revised_net_degrees="Edited signed net rotation in degrees."),
    "turn-lift": dict(brush="Selected brush.", degrees="Added turn in degrees.",
                      actual_widths="Turning span clipped to available contact travel, in brush widths.", lift_off_ms="Time at end of contact in ms."),
    "shape-lift": dict(start_ms="Start of the selected release interval in ms.", lift_off_ms="Edited lift-off time in ms.",
                       start_pressure="Original pressure at the start of this interval.", exponent="Exponent applied to the release.",
                       hold_fraction="Held fraction, when a hold was added.", release_start_ms="Time the held pressure begins to fall, in ms.",
                       original_lift_off_ms="Original lift-off time in ms when speed changed.", speed="Applied speed multiplier when changed.",
                       duration_ms="Edited duration in ms when speed changed."),
    "retime": dict(start_ms="Start time on the original and edited clocks, in ms.", end_ms="Original end of interval in ms.",
                   new_end_ms="Edited end of interval in ms.", speed="Applied speed multiplier.", duration_ms="Edited stroke duration in ms."),
    "move-stroke": dict(brush="Selected brush.", by_widths="Signed translation in brush widths.", offset_px="Applied [x, y] shift in native pixels."),
    "set-pressure": dict(previous_peak="Original highest pressure.", peak="Edited highest pressure."),
    "resample": dict(hz="Pose clock frequency used.", geometry="Input and output pose counts, whether the original was kept at "
                     "the pose limit, and maximum errors in material position units, pressure, angle degrees and lean."),
}

EDIT_CONDITIONS = {
    "taper": "Taper needs travel during the final contact run. It caps the original pressure by distance to the end of that run.",
    "orient": "The starting angle stays fixed and each subsequent signed turn scales by the supplied fraction.",
    "turn-lift": "The final contact run must travel. Turning uses the smaller of the requested span and the available travel.",
    "shape-lift": "The last positive pressure must be followed by a zero-pressure pose. The release needs resolvable "
                  "times and pressure, and the edited stroke must fit the pose and duration limits.",
    "retime": "The interval must fit inside the original stroke. Later poses shift by the interval's time change. "
              "The edited clock must still increase strictly and finish within one hour.",
    "move-stroke": "Each translated position must fit the canvas-relative pose limits.",
    "set-pressure": "A positive target requires some positive pressure in the original stroke.",
    "resample": "The pose clock retains important events and may keep the original at the pose limit. The paint or trial "
                "operation checks implement compatibility and brayer contact geometry before applying the returned stroke.",
}


def displacement_schema(canvas, width):
    components = []
    for axis, direction in (("width", "right"), ("height", "down")):
        limit = (canvas[axis] + 8192) / width
        components.append(number_field(f"Signed brush widths, positive {direction}.", -limit, limit))
    return tuple_schema(components, "Canvas [horizontal, vertical] translation in widths of the selected brush.")


def contains_pressure(condition):
    """Check contact in either representation of a proposed stroke."""
    poses = dict(contains=dict(prefixItems=[True, True, True, condition]))
    pressure = {"if": {"type": "array"}, "then": {"contains": {"prefixItems": [True, condition]}}, "else": condition}
    return dict(properties=dict(points=poses, path=dict(properties=dict(pressure=pressure))))


def edit_detail(operation, config, selector, required, optional):
    nested = stroke_schema(config, selector, editor=operation)
    props = dict(stroke=nested)
    for name in (*required, *optional):
        if name != "by_widths":
            props[name] = EDIT_CONTROLS[name]
    constraints: dict = {}
    if operation in ("retime", "taper", "turn-lift", "shape-lift"):
        nested["properties"]["points"]["minItems"] = 2
    positive_contact = contains_pressure({"exclusiveMinimum": 0})
    if operation in ("taper", "turn-lift", "shape-lift"):
        nested["allOf"] = [positive_contact]
        if operation == "shape-lift":
            nested["allOf"].append(contains_pressure({"const": 0}))
    if operation == "set-pressure":
        constraints = {"if": {"properties": {"peak": {"exclusiveMinimum": 0}}},
                       "then": {"properties": {"stroke": positive_contact}}}
    if operation == "move-stroke":
        brushes = config["brushes"]
        canvas = config["canvas"]
        if selector:
            props["by_widths"] = displacement_schema(canvas, brushes[selector["brush"]])
        else:
            # The broad limit allows the smallest brush. Narrow it when another width is selected.
            smallest = min(brushes.values())
            props["by_widths"] = displacement_schema(canvas, smallest)
            default = default_brush(config)
            widths = []
            for width in sorted(set(brushes.values()) - {smallest}):
                names = [name for name in brushes if brushes[name] == width]
                brush = dict(properties={"brush": {"enum": names}}, required=[] if default in names else ["brush"])
                widths.append({"if": {"properties": {"stroke": brush}},
                               "then": {"properties": {"by_widths": displacement_schema(canvas, width)}}})
            if widths:
                constraints["allOf"] = widths
    if operation == "shape-lift":
        props["speed"] = dict(EDIT_CONTROLS["speed"], default=1)
    conditions = EDIT_CONDITIONS[operation]
    if operation == "resample" and "tool" in selector and config["tools"][selector["tool"]]["kind"] == "brayer":
        conditions += " " + BRAYER_MOTION
    return dict(input_schema=request_schema(operation, props, ("stroke", *required), **constraints),
                effects="Calculates a proposed stroke. The journal remains at its current revision with the same paint "
                        "and retained charge. " + conditions,
                implements="Brushes and all four wet-tool families." if operation == "resample" else "Brushes.",
                result_fields=dict(stroke="Edited action with timed poses. Put it last in preview-stroke.actions, "
                                          "or add a fresh id and send it directly to commit it.", **EDIT_READINGS[operation]),
                paint_as=lookup(operation="stroke", **selector), next=lookup(operation="preview-stroke", **selector))
