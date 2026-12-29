"""Discover the portable study accepted by serve --study, without constructing an engine."""
from functools import lru_cache

from .configuration_help import (
    MISSING, brush_blend_schema, brush_heads_schema, brush_tint_schema, film_response_schema, configuration_card, configuration_request,
    extinction_schema, inherited_implement_names, named_map, object_schema, palette_schema,
    path_value, quantity, setup_example, tool_schemas,
)
from .engine import BRUSH_PROFILES, DAY, FORMAT, GAP_ROUTING, LEGACY_FORMAT, MIN_BRUSH_WIDTH_UNITS, OIL_CLOCK_LIGHTS, RECEDING_CONTACT
from .journal_discovery import CLI
from .study_actions import actions_schema
from .study_materials import (
    calibration_schema, canvas_schema, choice, feed_schema, leveling_schema, tip_profile_schema, wet_rework_schema,
)

EXPORT_STUDY = f"{CLI} export JOURNAL.sqlite STUDY.json"


def study_implements():
    families = tool_schemas()
    examples = setup_example()
    for spec in examples["tools"].values():
        families[spec["kind"]]["examples"] = [spec]
    return {
        "brushes": named_map("Map 1 to 64 names to nominal ferrule widths. Names are 1 to 64 ASCII letters, "
                            "digits, underscores or dashes. The default brush is the one named 'flat' if present, otherwise "
                            "the lexicographically first name. Omit to create 'flat' at 48 × pixels_per_unit.",
                            quantity("Ferrule width in native pixels, from 0.25 × pixels_per_unit through "
                                     "256 × pixels_per_unit inclusive.", "native pixels",
                                     MIN_BRUSH_WIDTH_UNITS, 256 * 8, examples=[8]),
                            minProperties=1, maxProperties=64),
        "brush_heads": brush_heads_schema(),
        "brush_blend": brush_blend_schema(),
        "brush_tint": brush_tint_schema(),
        "brush_profiles": named_map("Assign profiles to configured brushes. Requires bristle-paint/2. "
                                   "Omitted names use the ordinary bristle profile.",
                                   choice("Select bristle compliance, pressure-driven spread and density.", sorted(BRUSH_PROFILES)), default={}),
        "tools": named_map("Choose up to 16 names, distinct from the brushes. Requires bristle-paint/2. "
                           "Browse a kind, then supply a tool name of your choice as the key. "
                           "Brayers require a mapped ground and a study without leveling.",
                           {"oneOf": list(families.values())}, maxProperties=16, default={}),
    }


def study_conditions():
    """Relationships between distinct sections of the document."""
    def load_colors(kind):
        fields = {key: {"type": kind} for key in ("color", "donor_color")}
        action = {"if": {"properties": {"op": {"const": "load"}}}, "then": {"properties": fields}}
        return {"properties": {"actions": {"items": action}}}

    no_ground = {"properties": {"canvas": {"not": {"required": ["ground_map"]}}}}
    no_brayer = {"properties": {"tools": {"additionalProperties": {
        "not": {"properties": {"kind": {"const": "brayer"}}, "required": ["kind"]}}}}}
    no_buried = {"properties": {"wet_rework": {"not": {"required": ["buried_optics"]}}}}
    rules = [
        {"if": {"properties": {"canvas": {"required": ["light"], "properties": {
            "light": {"required": ["model"], "properties": {"model": {"enum": list(OIL_CLOCK_LIGHTS)}}}}}}},
         "then": {"required": ["wet_rework"], "properties": {"wet_rework": {
             "required": ["drying_clock"], "properties": {"drying_clock": {"const": "oil"}}}}}},
        {"if": {"required": ["wet_rework"], "properties": {"wet_rework": {
            "required": ["drying_clock"], "properties": {"drying_clock": {"const": "oil"}}}}},
         "then": {"properties": {"open_seconds": {"const": DAY}, "canvas": {"required": ["ground_map"]}}},
         "else": {"properties": {"actions": {"items": {"properties": {"seconds": {"maximum": DAY}}}}}}},
        {"if": {"required": ["palette"]}, "then": load_colors("object"), "else": load_colors("string")},
        {"not": {"required": ["palette", "charge_calibration"]}},
        {"if": {"required": ["coat_extinction"], "properties": {"coat_extinction": {"const": "finite-oil-v1"}}},
         "then": {"required": ["palette", "wet_rework"], "not": {"required": ["oil_film_response"]},
                  "properties": {"canvas": {"required": ["ground_map"]}, "wet_rework": {"required": ["buried_optics"]}}}},
        {"if": {"allOf": [no_ground, {"not": {"required": ["charge_calibration"]}}]},
         "then": {"properties": {"wet_rework": {"not": {"required": ["peak_slump_um"]}}}}},
        {"if": {"properties": {"tools": {"maxProperties": 0}}}, "then": {
            "properties": {"actions": {"items": {"not": {"required": ["tool"]}}}}}},
        {"if": {"not": {"required": ["brushes"]}}, "then": {
            "properties": {"actions": {"items": {"properties": {"brush": {"const": "flat"}}}},
                           **inherited_implement_names(("flat",)),
                           "retained_bend_mm": {"propertyNames": {"const": "flat"}},
                           "tip_recession_um": {"propertyNames": {"const": "flat"}},
                           "charge_calibration": {"properties": {"capacity_mm3": {"propertyNames": {"const": "flat"}}}},
                           "brush_feed": {"properties": {"by_brush": {"propertyNames": {"const": "flat"}}}},
                           "wet_rework": {"properties": {"squeeze_depth": {"properties": {
                               "by_brush": {"propertyNames": {"const": "flat"}}}}}}}}},
        {"if": {"properties": {"format": {"const": LEGACY_FORMAT}}}, "then": {
            "not": {"anyOf": [{"required": [k]} for k in ("brush_profiles", "brush_heads", "brush_blend", "brush_tint",
                                                         "tools", "palette", "coat_extinction", "oil_film_response")]},
            "properties": {"wet_rework": {"not": {"anyOf": [{"required": ["drying_clock"]},
                                                            {"required": ["buried_optics"]}]}}}}},
        {"if": no_ground, "then": {
            "not": {"anyOf": [{"required": ["tip_recession_um"]}, {"required": ["retained_bend_mm"]}]},
            "properties": {
                "wet_exchange": {"not": {"enum": list(RECEDING_CONTACT)}},
                "wet_rework": {"properties": {"squeeze_routing": {"not": {"enum": list(GAP_ROUTING)}}},
                               "not": {"anyOf": [{"required": ["min_conducting_film_um"]},
                                                 {"required": ["swept_pressure_um"]}]}},
                "charge_calibration": {"required": ["mm_per_unit", "paint_unit_um"]}}}},
        {"if": {"allOf": [no_ground, {"required": ["oil_film_response"]}]},
         "then": {"required": ["charge_calibration"]}},
        {"if": {"anyOf": [no_ground, {"required": ["leveling"]}]}, "then": no_brayer},
        {"if": {"required": ["leveling"]}, "then": no_buried},
        {"if": {"allOf": [no_ground, {"not": {"required": ["charge_calibration"]}},
                          {"properties": {"leveling": {"properties": {"curvature": {"const": "graph"}},
                                                       "required": ["curvature"]}}}]},
         "then": {"properties": {"leveling": {"required": ["depth_to_length"]}}}},
    ]
    # A study may choose any of the eight grid densities. Focused width cards describe the same formula.
    for scale in range(1, 9):
        grid: dict = {"properties": {"pixels_per_unit": {"const": scale}}}
        if scale != 1:
            grid["required"] = ["pixels_per_unit"]
        dimension = {"minimum": scale, "maximum": 256 * scale}
        rules.append({"if": {"properties": {"canvas": grid}}, "then": {"properties": {
            "brushes": {"additionalProperties": {"minimum": MIN_BRUSH_WIDTH_UNITS * scale,
                                                 "maximum": 256 * scale}},
            "tools": {"additionalProperties": {
                "if": {"properties": {"kind": {"enum": ["knife", "sponge", "pad"]}}},
                "then": {"properties": {"width": dimension, "depth": dimension}}}}}}})
    # Physical dose units are available only when the new document supplies their calibration.
    no_charge = {"not": {"required": ["charge_calibration"]}}
    for condition, key in ((no_charge, "mass_mg"), ({"allOf": [no_ground, no_charge]}, "volume_mm3")):
        rules.append({"if": condition, "then": {"properties": {
            "actions": {"items": {"not": {"required": [key]}}}}}})
    return rules


@lru_cache(maxsize=1)
def study_schema():
    return object_schema(
        "A portable painting with a fixed starting setup and an ordered list of actions. Use JSON integers for "
        "whole-number fields. A full study supplies its own canvas and has its own defaults.",
        {"format": choice("Use bristle-paint/2 for the current material and tool choices. Version 1 preserves "
                          "legacy aging. Named profiles, Brush Blend, brush tint, wet tools, uniform coat extinction, "
                          "deposition drying and ordered buried optics require version 2.", (FORMAT, LEGACY_FORMAT)),
         "canvas": canvas_schema(),
         "palette": palette_schema(),
         "seed": quantity("Seed for reproducible support and paint simulation.", "seed", 0, 0xffffffff,
                          integer=True, default=1),
         "open_seconds": quantity("Time scale for paint to lose mobility as the drying clock advances.",
                                  "seconds", .05, 86400, default=12, **{"x-omission":
                                  "Oil drying uses 86400 seconds per day. Other studies default to 12 seconds."}),
         **study_implements(),
         "actions": actions_schema(),
         "leveling": leveling_schema(),
         "footprint": choice("Sample tip contact at the cell center, integrate over each touched cell, or "
                             "integrate contact over the swept cells along the stroke.",
                             ("center", "cell_integral", "swept_cell_integral"), default="center"),
         "charge_calibration": calibration_schema(), "brush_feed": feed_schema(),
         "wet_exchange": choice("Sliding film carries picked-up oil along each hair's path. It and the "
                                "receding modes release paint at lift and require canvas.ground_map. "
                                "Sliding film and shared receding contact share the wet patch among lifting tips.",
                                ("film_split", "coated_contact", "integrated_coated_contact", *RECEDING_CONTACT)),
         "wet_rework": wet_rework_schema(),
         "tip_recession_um": tip_profile_schema(),
         "retained_bend_mm": named_map("Limit retained bristle bend for named brushes on a mapped ground. "
                                      "Omitted brushes use the ordinary bend model.",
                                      quantity("Maximum retained bend of this brush.", "millimetres", 0, 1e4),
                                      minProperties=1),
         "optical_depth_scale": quantity("Multiplier for the optical thickness of paint. Higher values hide "
                                         "more backing at the same deposited thickness.", "ratio", 1e-6, 1e6,
                                         default=1),
         "oil_film_response": film_response_schema(),
         "coat_extinction": extinction_schema(),
         "pose_sampling": choice("Drive pose sampling from the contact clock. Omit for the ordinary stroke "
                                 "sampling schedule.", ("contact_clock",)),
         "wet_tip_shape": choice("Set wet tip footprint from the fraction of paint held outside the hairs. "
                                 "Omit for ordinary wet-tip geometry.", ("exterior_fraction",)),
         "bundle_contact": object_schema(
             "Retain contact between neighboring hairs as the tuft lifts. Omit for the ordinary bundle model.",
             {"drive": choice("Drive the bundle from previous contact.", ("previous_contact",)),
              "rest_seconds": quantity("Time for exterior paint and sheltered pockets to approach equilibrium "
                                       "while suspended. Omit to preserve their passive allocation.", "seconds",
                                       1e-6, 1e6)}, ("drive",), examples=[{"drive": "previous_contact"}])},
        ("format", "canvas"), allOf=study_conditions())


def study_description(config, history_engine, field):
    example = dict(format=FORMAT, canvas={"width": 48, "height": 32}, brushes={"flat": 8}, open_seconds=9, actions=[])
    card = configuration_card("study", study_schema(), example, field,
                              lifecycle="The setup is fixed at journal creation. Each imported action becomes "
                                        "a revision. Use observe or inventory to measure paint at a revision.",
                              command=f"{CLI} serve work/painting.sqlite --study STUDY.json", document=config)
    card["saved_journal"] = None if config is None else dict(engine=history_engine, format=config["format"])
    if field == "actions" or (field and field.startswith("actions.")):
        card["lifecycle"] = "Supplied per imported action. Each accepted action advances the journal one revision."
        card["saved_actions"] = "Use context for the head, then context with action_revision to read an exact body."
        card["read_saved_command"] = EXPORT_STUDY
        return card
    if field and (field.startswith("canvas.ground_map") or field.startswith("tip_recession_um")):
        card["read_saved_command"] = EXPORT_STUDY
    if config is not None and field:
        value = config
        for part in field.split("."):
            value = path_value(value, part)
        saved = card["saved_journal"]
        saved["stored"] = value is not MISSING
        if field == "wet_rework.swept_pressure_um" and "ground_map" in config["canvas"]:
            canvas = config["canvas"]
            pitch = 1000 * canvas["ground_map"]["mm_per_unit"] / canvas.get("pixels_per_unit", 1)
            saved.update(cell_pitch_um=pitch, minimum_step_um=max(.1, pitch / 64))
        if "propertyNames" in card["input_schema"] and isinstance(value, dict):
            saved["fields"] = {name: configuration_request("study", f"{field}.{name}") for name in value}
        samples = field.startswith("tip_recession_um") and isinstance(value, (dict, list))
        if value is not MISSING and field != "canvas.ground_map.height_um_f32le" and not samples:
            if field == "canvas.ground_map":
                value = {key: v for key, v in value.items() if key != "height_um_f32le"}
            if field == "canvas" and "ground_map" in value:
                ground = {key: v for key, v in value["ground_map"].items() if key != "height_um_f32le"}
                value = dict(value, ground_map=ground)
            saved["value"] = value
    return card
