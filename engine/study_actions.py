"""Bare actions accepted when importing a study, before a live session exists."""
from itertools import combinations

from configuration_help import object_schema, quantity
from study_materials import choice, pair


def pose_schema(*, first=False):
    time = quantity("Elapsed time from the start of this stroke; pose times increase strictly.",
                    "milliseconds", 0, 3600000)
    if first:
        time["const"] = 0
    return dict(
        type="array", minItems=5, maxItems=6, items=False,
        description="One timed pose [ms, x, y, pressure, ferrule angle, optional lean]. "
                    "Angles rotate from positive x toward positive y. A brayer uses a 90° axle, integer y and zero lean.",
        prefixItems=[
            time,
            quantity("Canvas x, increasing right; upper bound is canvas.width + 4096.",
                     "native pixels", -4096, 8192),
            quantity("Canvas y, increasing down; upper bound is canvas.height + 4096.",
                     "native pixels", -4096, 8192),
            quantity("Contact pressure. Zero lifts the implement.", "fraction", 0, 1),
            quantity("Ferrule or tool angle in the canvas plane.", "degrees", -36000, 36000),
            quantity("Signed lean across the ferrule. Positive favors its higher-index edge.",
                     "fraction", -1, 1, default=0)],
        examples=[[0 if first else 160, 16, 12, .65, 90]])


def action_schema(op):
    descriptions = {
        "load": "Supply paint to a brush, knife, sponge or brayer. A wiping pad acquires paint from the canvas.",
        "wipe": "Discard a fraction of the retained paint on the selected implement.",
        "stroke": "Move the implement through timed poses. A brayer needs at least two poses. "
                  "It rolls along x at constant integer y in contact, axle at 90°, zero lean, "
                  "and cannot dwell under positive pressure. Two air poses allow repositioning.",
        "wait": "Advance the simulated drying and leveling clock.",
    }
    props = {"op": dict(type="string", const=op, description=descriptions[op])}
    required = ["op"]
    constraints: list[dict] = []
    extras: dict = {}
    example = {"op": op}
    if op == "wait":
        props["seconds"] = quantity("Elapsed simulation time. Waiting may dry or level the paint.",
                                    "seconds", 0, 86400)
        required.append("seconds")
        example["seconds"] = .5
    else:
        name = dict(type="string", minLength=1, maxLength=64, pattern="^[A-Za-z0-9_-]+$")
        props["brush"] = dict(name, description="A brush name in this study. Omit both selectors for flat if "
                                               "present, otherwise the first brush name in sorted order.")
        props["tool"] = dict(name, description="A wet tool name in this study. Supply this selector to use a "
                                              "knife, sponge, pad or brayer.")
        constraints.append({"not": {"required": ["brush", "tool"]}})
    if op in ("load", "wipe"):
        props["range"] = pair("Part of the brush ferrule to treat. Give two strictly increasing fractions from "
                              "edge 0 to edge 1. Omit for the full width. Brush only.",
                              quantity("Start edge, inclusive.", "fraction of ferrule width", 0, 1, exclusiveMaximum=1),
                              quantity("End edge.", "fraction of ferrule width", 0, 1, exclusiveMinimum=0), default=[0, 1])
        props["feather"] = quantity("Soften the ferrule-range edges. Brush only.", "fraction of ferrule width",
                                    0, .5, default=0)
    if op == "load":
        rgb = dict(type="string", minLength=7, maxLength=7, pattern="^#[a-fA-F0-9]{6}$", examples=["#a45438"])
        props.update(
            color=dict(rgb, description="RGB color of the fresh load."),
            donor_color=dict(rgb, description="Color of the tagged fraction. Requires tracer. Omit for the same "
                                              "color as the base. Brush only."),
            amount=quantity("Fresh dose relative to capacity, per selected bin on a brayer. Choose at most "
                            "one of amount, volume_mm3 and mass_mg.", "fraction of capacity", 0, 1, default=1),
            volume_mm3=quantity("Absolute volume for a brush. Requires charge_calibration or canvas.ground_map; "
                                "the selected hairs must have enough capacity at native dosing precision. "
                                "Omit for a relative load.", "mm³", 0, 1e15),
            mass_mg=quantity("Absolute wet mass for a brush. Requires charge_calibration; the selected hairs "
                             "must have enough capacity at native dosing precision. Omit for a relative load.",
                             "mg", 0, 1e15),
            mode=choice("Replace clears the selected charge; topup mixes into the remaining room.",
                        ("replace", "topup"), default="replace"),
            tracer=quantity("Fraction of the fresh volume tracked as donor paint.", "volume fraction", 0, 1, default=0),
            tip_fraction=quantity("Offer this fraction of internal paint to the tips. Omit for the native "
                                  "per-hair allocation constrained by remaining capacity. Brush only.",
                                  "fraction of fresh internal paint", 0, 1),
            coat_fraction=quantity("Offer this fraction of fresh paint to the exterior coat first. Brush only.",
                                   "fraction of fresh paint", 0, 1, default=0),
            sectors=pair("Brayer only. Charge a span of angular sectors with first < end. Omit for the entire "
                         "cylinder. Both indices depend on the configured rolling.sectors.",
                         quantity("First sector, from 0 to count minus one.", "sector index", 0, 255, integer=True),
                         quantity("Exclusive end, up to the saved sector count.", "sector index", 1, 256, integer=True),
                         examples=[[0, 2]]))
        required.append("color")
        extras["dependentRequired"] = {"donor_color": ["tracer"], "sectors": ["tool"]}
        constraints.extend({"not": {"required": list(pairing)}} for pairing in
                           combinations(("amount", "volume_mm3", "mass_mg"), 2))
        example.update(color="#a45438")
    if op == "wipe":
        props["fraction"] = quantity("Fraction of each selected store to discard.", "fraction", 0, 1, default=1)
        example["fraction"] = .5
    if op == "stroke":
        props["points"] = dict(type="array", minItems=1, maxItems=8192, prefixItems=[pose_schema(first=True)],
                               items=pose_schema(), description="One to 8192 timed poses; the first starts at zero. "
                               "Brayer contact additionally requires the rolling geometry described on the stroke.",
                               examples=[[[0, 8, 12, .5, 90], [160, 32, 12, .65, 90]]])
        props["pressure_displacement"] = dict(type="boolean", default=True,
                                              description="Apply the configured squeeze-depth model on this brush "
                                                          "stroke. False suppresses pressure displacement. Brush only.")
        required.append("points")
        example["points"] = props["points"]["examples"][0]

    brush_only = [key for key in ("range", "feather", "tip_fraction", "coat_fraction", "donor_color", "mass_mg",
                                  "volume_mm3", "pressure_displacement") if key in props]
    if brush_only:
        constraints.append({"if": {"required": ["tool"]},
                            "then": {"not": {"anyOf": [{"required": [key]} for key in brush_only]}}})
    if constraints:
        extras["allOf"] = constraints
    return object_schema(descriptions[op], props, required, examples=[example], **extras)


def actions_schema():
    items = {"oneOf": [action_schema(op) for op in ("load", "wipe", "stroke", "wait")],
             "x-discriminator": "op"}
    return dict(type="array", items=items, default=[], description=
                "Bare actions executed in order on import. Each becomes one revision. Use timed points for a stroke. "
                "Request IDs, revision guards, path expansion and image controls belong to the live journal.")
