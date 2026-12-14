"""Describe charge actions from the saved setup without opening a simulator."""
from __future__ import annotations

from itertools import combinations
import re
from typing import Any

from .configuration_help import quantity
from .journal_discovery import (BRUSH_MARKS, HEAD_FIELDS, MARKS, brush_family, default_brush, edit_fields, implement_operations,
                               lookup, name_field, request_schema, required_selector, unknown_field)
from .oil_mixture import TUBES


PROFILE_MARKS = {
    "firm-sparse-v1": "Firm sparse bristles leave stronger grouped tracks.",
    "compliant-dense-v1": "Compliant dense bristles spread wider at moderate pressure with lower ridges.",
    "card": "The card edge leaves a fuller band over set relief.",
    "compliant_edge": "The compliant edge lays a thinner film over set relief.",
}
BLEND_MARK = "Blend contact moves workable paint during brush travel."
BLEND_CHARGE = "This stroke uses paint on the canvas. The brush keeps its retained charge during the stroke."
TINT_MARK = "A falling-pressure contact can tint the brush's retained charge with workable color."
TINT_CHARGE = "Tint requires a retained charge. The brush samples color without picking up canvas paint or its tracer."
CHARGE = {
    "brush": "Load targets a ferrule range. Bristles retain paint in the tip, belly, outer coat and pockets. "
            "A stroke releases paint and can pick up wet color. Wipe discards a fraction from the selected bristles.",
    "knife": "The blade holds one mixture. A stroke deposits that paint or scrapes up wet paint from the canvas. "
             "Wipe discards a fraction of the retained mixture.",
    "pad": "The pad acquires a charge from workable paint on the canvas. "
           "Wipe discards a fraction of paint already held by the pad.",
    "sponge": "The sponge holds paint from a load or wet canvas contact. "
              "Its pores transfer the retained mixture. Wipe discards a fraction of the mixture.",
    "brayer": "Load fills sectors across the full axle width. Bins around the cylinder retain their own mixtures "
              "and release paint as they roll through contact. Wipe discards a fraction from every bin and preserves the phase.",
}


def fresh_implement_families() -> dict:
    routes = {}
    for family, purpose in MARKS.items():
        if family == "flat":
            field = "brushes"
        elif family in BRUSH_MARKS:
            field = "brush_heads"
        else:
            field = f"tools.{family}"
        routes[family] = dict(purpose=purpose, lookup=lookup(configuration="setup", field=field))
    return routes


def implement_summary(config: dict, selector: dict) -> dict:
    if "tool" in selector:
        spec = config["tools"][selector["tool"]]
        family = spec["kind"]
        profile = spec.get("profile")
        result = dict(family=family, width_px=spec["width"])
        if family == "knife":
            result["profile"] = profile
    else:
        name = selector["brush"]
        family = brush_family(config, name)
        profile = config.get("brush_profiles", {}).get(name)
        result = dict(family=family, width_px=config["brushes"][name], profile=profile,
                      is_default_brush=name == default_brush(config))
        if family != "flat":
            result["head"] = config["brush_heads"][name]
        if name in config.get("brush_blend", {}):
            result["blend"] = config["brush_blend"][name]
        if name in config.get("brush_tint", {}):
            result["tint"] = config["brush_tint"][name]
    purpose = BLEND_MARK if "blend" in result else MARKS[family]
    if "blend" not in result and profile in PROFILE_MARKS:
        purpose += " " + PROFILE_MARKS[profile]
    if "tint" in result:
        purpose += " " + TINT_MARK
    return dict(result, purpose=purpose)


def implements(config: dict) -> dict:
    entries = {}
    for key, group in (("brush", config["brushes"]), ("tool", config.get("tools", {}))):
        for name in group:
            selector = {key: name}
            entries[name] = dict(implement_summary(config, selector), lookup=lookup(**selector))
    return entries


def implement_card(config: dict, selector: dict, brush_edits: dict) -> dict:
    summary = implement_summary(config, selector)
    family = summary["family"]
    settings = (config["tools"][selector["tool"]] if "tool" in selector
                else dict(width=summary["width_px"], profile=summary["profile"]))
    if "head" in summary:
        settings["head"] = summary["head"]
    if "blend" in summary:
        settings["blend"] = summary["blend"]
    charge = BLEND_CHARGE if "blend" in summary else CHARGE["brush" if "brush" in selector else family]
    if "tint" in summary:
        settings["tint"] = summary["tint"]
        charge = TINT_CHARGE
    return dict(**selector, **summary, settings=settings, charge=charge,
                operations={op: lookup(operation=op, **selector) for op in implement_operations(family, brush_edits)})


def brush_doses(config: dict) -> list[str]:
    forms = ["amount"]
    if "ground_map" in config["canvas"] or "charge_calibration" in config:
        forms.append("volume_mm3")
    if "charge_calibration" in config:
        forms.append("mass_mg")
    return forms


def ferrule_range():
    unit = "fraction of ferrule width"
    return dict(type="array", minItems=2, maxItems=2, uniqueItems=True, items=False, default=[0, 1],
                description="Region across the ferrule, from edge 0 to edge 1. The start must be below the end. "
                            "Positive stroke lean bears toward edge 1. Omit for the full width.",
                prefixItems=[quantity("Start across the ferrule.", unit, 0, 1, exclusiveMaximum=1),
                             quantity("End across the ferrule.", unit, 0, 1, exclusiveMinimum=0)])


def example_color(config: dict):
    return {"yellow": 3, "blue": 1} if "palette" in config else "#ad6343"


def paint_schema(tubes: bool, description: str = "Fresh paint.") -> dict:
    if not tubes:
        return dict(type="string", minLength=7, maxLength=7, pattern="^#[a-fA-F0-9]{6}$",
                    description=description + " Use #rrggbb.")
    return {
        "type": "object",
        "properties": {key: dict(type="number", minimum=0, description=f"Parts of {key} by weight.") for key in TUBES},
        "additionalProperties": False,
        "not": {"additionalProperties": {"const": 0}},
        "description": description + " Use parts by weight. At least one weight must be positive.",
    }


def medium_schema() -> dict:
    return quantity("Clear share of the fresh load by volume on an oil-clock panel. "
                    "0 gives undiluted paint, 1 gives clear medium.", "volume fraction", 0, 1, default=0)


def brush_fields(operation: str, config: dict) -> dict:
    props = dict(
        range=ferrule_range(),
        feather=quantity("Soften the coverage boundary at each interior end of the ferrule range. "
                         "Zero gives a hard edge.", "fraction of ferrule width", 0, .5, default=0))
    if operation == "wipe":
        return props
    props.update(
        donor_color=paint_schema("palette" in config, "Paint tagged by tracer. Omit to use color for both components. "
                                                     "An explicit donor color needs an explicit tracer fraction."),
        tip_fraction=quantity("Requested share of fresh internal paint to place in the tips. The belly takes the rest, "
                              "subject to each store's remaining room. Omit for the native model's per-hair allocation.",
                              "fraction of fresh internal volume", 0, 1),
        coat_fraction=quantity("Offer this share of fresh paint to the outer coat before distributing the remainder "
                               "between tip and belly. The outer coat has finite capacity.", "fraction of offered volume",
                               0, 1, default=0))
    doses = brush_doses(config)
    if "volume_mm3" in doses:
        props["volume_mm3"] = quantity("Fresh paint volume to add. Requires physical length and paint depth. "
                                       "Use in place of amount or mass_mg.", "mm³", 0, 1e15)
    if "mass_mg" in doses:
        props["mass_mg"] = quantity("Fresh wet mass to add. The saved densities and tracer volume fraction determine "
                                    "the corresponding volume. Use in place of amount or volume_mm3.", "mg", 0, 1e15)
    return props


def sector_span(count: int) -> dict:
    return dict(type="array", minItems=2, maxItems=2, uniqueItems=True, items=False, default=[0, count],
                description="Angular sectors across the cylinder's full axle width. Write the indices as JSON integers. "
                            "The first index must be below the end. Omit for the whole cylinder.",
                prefixItems=[quantity("First sector to charge, inclusive.", "sector index", 0, count - 1, integer=True),
                             quantity("End of the span, exclusive.", "sector index", 1, count, integer=True)])


def roller_fields(tools: dict, scoped: bool, conditions: list) -> dict:
    by_count: dict[int, list[str]] = {}
    for name, spec in tools.items():
        if spec["kind"] == "brayer":
            by_count.setdefault(spec["rolling"]["sectors"], []).append(name)
    if not by_count:
        return {}
    span = sector_span(max(by_count))
    if not scoped:
        rollers = [name for names in by_count.values() for name in names]
        conditions.append({"if": {"required": ["sectors"]},
                           "then": {"required": ["tool"], "properties": {"tool": {"enum": rollers}}}})
    if len(by_count) > 1:
        del span["default"]
        for count, names in by_count.items():
            bounds = {"prefixItems": [{"maximum": count - 1}, {"maximum": count}], "default": [0, count]}
            conditions.append({"if": {"required": ["tool"], "properties": {"tool": {"enum": names}}},
                               "then": {"properties": {"sectors": bounds}}})
    return {"sectors": span}


def charge_schema(operation: str, config: dict, selector: dict | None = None, *, direct: bool = False) -> dict:
    """A bare load/wipe for nested actions, or a direct edit with its journal envelope."""
    selector = selector or {}
    props: dict[str, Any] = {}
    required: list[str] = []
    constraints: dict[str, Any] = {}
    conditions: list[dict] = []
    if operation == "load":
        required.append("color")
        if config.get("wet_rework", {}).get("drying_clock") == "oil":
            props["medium"] = medium_schema()
        props.update(
            color=paint_schema("palette" in config),
            amount=quantity("Fresh paint as a fraction of capacity, per selected bin on a roller. "
                            "A topup stops at the remaining room.", "fraction of capacity", 0, 1, default=1),
            tracer=quantity("Donor proportion by volume in the new paint. Inventory reports the retained tagged paint.",
                            "volume fraction", 0, 1, default=0),
            mode=dict(type="string", enum=["replace", "topup"], default="replace",
                      description="Replace discards the selected charge before adding paint. Topup mixes with retained paint."))
    else:
        props["fraction"] = quantity("Share of the selected retained paint to discard. Zero keeps it and one removes it.",
                                     "fraction of retained volume", 0, 1, default=1)
    if "tool" not in selector:
        brushes = config["brushes"]
        default = default_brush(config)
        description = f"Name of a saved brush. Omit both selectors to use {default!r}."
        if "brush" in selector:
            props["brush"] = dict(const=selector["brush"], description=description)
        else:
            props["brush"] = dict(name_field(brushes, description), default=default)
        brush_only = brush_fields(operation, config)
        props.update(brush_only)
        if operation == "load":
            constraints["dependentRequired"] = {"donor_color": ["tracer"]}
            conditions.extend({"not": {"required": list(pair)}} for pair in combinations(brush_doses(config), 2))
    if "brush" not in selector:
        tools = config.get("tools", {})
        if "tool" in selector:
            name = selector["tool"]
            tools = {name: tools[name]}
            props["tool"] = dict(const=name, description="Select this saved wet tool.")
            if operation == "load" and tools[name]["kind"] == "pad":
                constraints["not"] = {}
                constraints["description"] = "A wiping pad acquires its charge from wet paint on the canvas during a stroke."
        else:
            tools = {name: spec for name, spec in tools.items() if operation != "load" or spec["kind"] != "pad"}
            if tools:
                props["tool"] = name_field(tools, "Select a named wet tool. Omit brush when using a tool.")
                conditions.append({"if": {"required": ["tool"]},
                                   "then": {"properties": dict.fromkeys(["brush", *brush_only], False)}})
        if operation == "load":
            props.update(roller_fields(tools, bool(selector), conditions))
    required.extend(required_selector(config, selector))
    if conditions:
        constraints["allOf"] = conditions
    if direct:
        props.update(edit_fields(config["canvas"], preview_default=False))
        required.append("id")
    return request_schema(operation, props, required, **constraints)


def charge_detail(operation: str, config: dict, selector: dict) -> dict:
    detail: dict[str, Any] = dict(input_schema=charge_schema(operation, config, selector, direct=True),
                  prerequisites=["Use a fresh ID for a new edit."],
                  effects="Records one action. Resend the same action and ID to retrieve its saved revision. "
                          "A requested preview image is written after commit.",
                  result_fields=dict(HEAD_FIELDS, repeated="True for an already saved action with the same ID.",
                                     brushes="Retained charge and fill for each saved brush.",
                                     supplied="Cumulative fresh paint added, in native volume units.",
                                     wiped="Cumulative paint discarded by wipes and replacement, in native volume units.",
                                     image="Local PNG path when requested.", preview_error="Image failed after the edit was saved."),
                  read_charge=dict(op="inventory", **selector))
    if config.get("tools"):
        detail["result_fields"]["tools"] = "Retained paint, tagged volume and capacity by wet tool."
    if "tool" in selector:
        name = selector["tool"]
        spec = config["tools"][name]
        if operation == "wipe":
            detail["controls"] = CHARGE[spec["kind"]]
        elif spec["kind"] == "brayer":
            count = spec["rolling"]["sectors"]
            detail["sector_example"] = dict(op="load", tool=name, id=f"{name}-sector-load-1", color=example_color(config),
                                            amount=.75, tracer=.25, sectors=[count - 1, count])
    elif operation == "load":
        dose_forms: dict[str, object] = dict(available=brush_doses(config),
            rule="For a brush, choose at most one dose. Omitting all doses uses amount 1. A volume needs length and paint depth "
                 "from a ground map or charge calibration. A mass also needs calibrated wet densities. An absolute dose "
                 "must fit the selected bristles' available capacity at native dosing precision. A rejected absolute dose "
                 "reports the available quantity for that range, mode and distribution.")
        if "charge_calibration" in config:
            dose_forms["read_capacity"] = {"op": "weigh"}
            dose_forms["capacity_reading"] = "brushes.<name>.internal_capacity_mm3 is the full internal capacity."
        detail["dose_forms"] = dose_forms
        name = selector.get("brush", default_brush(config))
        detail["edge_example"] = dict(op="load", **selector, id=f"{name}-edge-load-1", color=example_color(config),
                                      amount=.65, range=[.6, 1], feather=.03)
    return detail


def charge_failure(request: dict, exc: Exception) -> tuple[str, str] | None:
    """Attribute a native charge rejection to its public field, after the actual handler has rejected it."""
    error = str(exc)
    if error == "a wiping pad acquires its load from the canvas":
        return "unsupported_implement", "tool"
    if error == "supply a single dose using amount, volume_mm3 or mass_mg":
        doses = [key for key in ("amount", "volume_mm3", "mass_mg") if key in request]
        return "conflicting_doses", doses[1]
    if error.startswith(("mass_mg needs ", "volume_mm3 needs ")):
        return "unavailable_dose", error.split()[0]
    if error.startswith("cannot add ") and "available capacity and dosing precision" in error:
        return "dose_capacity", "mass_mg" if "mass_mg" in request else "volume_mm3"
    if error == "a two-color load needs tracer, the donor volume fraction":
        return "missing_field", "tracer"
    if isinstance(exc, KeyError) and exc.args == ("color",):
        return "missing_field", "color"
    if error.startswith(("unknown load fields: ", "unknown wipe fields: ", "unknown tool load fields: ",
                         "unknown tool cleaning fields: ")):
        field = unknown_field(error, request)
        return ("unknown_field", field) if field is not None else None
    if error == "color must be #rrggbb":
        base_color = request.get("color")
        return "invalid_value", ("donor_color" if isinstance(base_color, str) and
                                 re.fullmatch("#[0-9a-fA-F]{6}", base_color) else "color")
    labels = {"color needs ": "color", "donor_color needs ": "donor_color",
              "load mode ": "mode", "range ": "range", "provide an increasing range": "range",
              "sectors ": "sectors", "first sector ": "sectors[0]", "sector end ": "sectors[1]",
              "fresh paint mass ": "mass_mg", "fresh paint volume ": "volume_mm3"}
    for prefix, field in labels.items():
        if error.startswith(prefix):
            return "invalid_value", field
    field = error.partition(" must be between ")[0]
    if field in ("amount", "medium", "fraction", "tracer", "feather", "tip_fraction", "coat_fraction"):
        return "invalid_value", field
    return None


def charge_rejection(request: dict, exc: Exception, config: dict) -> dict:
    failure = charge_failure(request, exc)
    if failure is None:
        return {}
    operation = request["op"]
    if "tool" in request:
        name = request["tool"]
        selector = dict(tool=name)
        if operation == "load" and config["tools"][name]["kind"] == "pad":
            operation = "stroke"
    else:
        selector = dict(brush=request.get("brush", default_brush(config)))
    reason, field = failure
    return dict(reason=reason, field=field, recover=lookup(operation=operation, **selector))
