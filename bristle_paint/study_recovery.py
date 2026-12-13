"""Point a rejected study to a field description after the engine has rejected it."""
import json
import math
import re

from .configuration_help import ConfigurationError, configuration_request, path_value
from .engine import KNIFE_PROFILES, OIL_RELIEF_LIGHT_LIMITS
from .journal_discovery import error_reply
from .setup_recovery import brush_blend_rate_field, rejected_field
from .study_help import study_description, study_schema


def imported_action_field(action, spec, path, detail, guidance):
    field = guidance.get("field")
    if field is None:
        return rejected_field(spec, action, path, detail) or (path, detail)
    if guidance["reason"] == "unknown_field":
        return f"{path}.{field}", detail
    # Only validator-generated indices use brackets. Literal keys above keep their spelling.
    field = re.sub(r"\[(\d+)\]", r".\1", field)
    actual = f"{path}.{field}"
    root = field.split(".", 1)[0]
    properties = spec["properties"]
    if root not in properties:
        return actual, detail
    if guidance["reason"] in ("invalid_value", "invalid_brayer_motion") and root in action:
        # Refine a rejected value inside its own submitted field (e.g. a ferrule range endpoint).
        nested = rejected_field(properties[root], action[root], f"{path}.{root}", f"{detail}.{root}")
        if nested and (nested[0] == actual or nested[0].startswith(actual + ".")):
            return nested
    return actual, f"{detail}.{field}"


def action_rejection(action, index, error, config):
    path = f"actions.{index}"
    alternatives = study_schema()["properties"]["actions"]["items"]["oneOf"]
    if not isinstance(action, dict):
        return ConfigurationError(str(error), path, configuration_request("study", "actions"))
    op = action.get("op")
    for spec in alternatives:
        if op == spec["properties"]["op"]["const"]:
            detail = f"actions.{op}"
            guidance = error_reply(action, error, config)
            actual, route = imported_action_field(action, spec, path, detail, guidance)
            next_op = guidance["recover"].get("operation", op)
            message = str(error)
            if next_op != op:
                route = f"actions.{next_op}"
                if "tool" in action:
                    message += f'. Keep "tool": {json.dumps(action["tool"])} on the {next_op} example.'
            elif guidance["reason"] == "unknown_field" and "tool" in action and guidance.get("field") in spec["properties"]:
                message += f'. Omit {json.dumps(guidance["field"])} when using tool {json.dumps(action["tool"])}.'
            return ConfigurationError(message, actual, configuration_request("study", route))
    return ConfigurationError(str(error), path + ".op", configuration_request("study", "actions"))


def study_rejection(document, error):
    if "actions" in document and not isinstance(document["actions"], list):
        return ConfigurationError(str(error), "actions", configuration_request("study", "actions"))
    message = str(error)
    # The import loop locates rejected action bodies; a configuration rejection only needs setup fields.
    setup = {key: value for key, value in document.items() if key != "actions"}
    actual, detail = (native_study_constraint(setup, message) or rejected_field(study_schema(), setup)
                      or related_study_field(setup, message))
    return ConfigurationError(message, actual or "study", configuration_request("study", detail or None))


def related_study_field(document, message):
    canvas = document["canvas"]
    ground = canvas.get("ground_map", {})
    scale = canvas.get("pixels_per_unit", 1)
    brushes = document.get("brushes", {"flat": 48 * scale})
    tools = document.get("tools", {})
    for name, width in brushes.items():
        if not .5 * scale <= width <= 256 * scale:
            return f"brushes.{name}", "brushes.<name>"
    for name, spec in tools.items():
        family = spec["kind"]
        if name in brushes:
            return f"tools.{name}", "tools"
        if family == "brayer" and (not ground or "leveling" in document):
            return f"tools.{name}", "tools.brayer"
        if family != "brayer":
            for key in ("width", "depth"):
                if not scale <= spec[key] <= 256 * scale:
                    return f"tools.{name}.{key}", f"tools.{family}.{key}"
        if family == "knife":
            for key in ("profile_version", "profile_flex_um"):
                if key in spec and "profile" not in spec:
                    return f"tools.{name}.{key}", f"tools.knife.{key}"
            if "profile_flex_um" in spec and spec["profile_flex_um"] != KNIFE_PROFILES[spec["profile"]][1]:
                return f"tools.{name}.profile_flex_um", "tools.knife.profile_flex_um"

    if "charge_calibration" in document:
        calibration = document["charge_calibration"]
        for key in ("mm_per_unit", "paint_unit_um"):
            if key not in ground and key not in calibration:
                return f"charge_calibration.{key}", f"charge_calibration.{key}"
            if key in ground and key in calibration and not math.isclose(ground[key], calibration[key], rel_tol=1e-9):
                return f"charge_calibration.{key}", f"charge_calibration.{key}"
    feed = document.get("brush_feed", {})
    if "by_brush" in feed:
        for key in feed:
            if key != "by_brush":
                return f"brush_feed.{key}", "brush_feed"
    key = message.split(" ", 1)[0].strip("'")
    top = study_schema()["properties"]
    if key in top:
        return key, key
    if key.startswith("ground_map."):
        key = "canvas." + key
    if "." in key and key.split(".", 1)[0] in top:
        return key, key
    for group in ("wet_rework", "leveling", "canvas", "brush_feed"):
        if key in top[group]["properties"]:
            return f"{group}.{key}", f"{group}.{key}"
    return "", ""


def rejected_study_value(document, path):
    """Refine an error only inside the value identified by the native validator."""
    value = document
    for part in path.split("."):
        value = path_value(value, part)
    schema = study_description(None, None, path)["input_schema"]
    return rejected_field(schema, value, path, path) or (path, path)


def native_study_constraint(document, message):
    """Identify the relationship the validator rejected before considering any other malformed input."""
    rate = brush_blend_rate_field(message)
    if rate is not None:
        return rate
    key = message.partition(" ")[0]
    if key == "palette":
        return key, key
    if key.startswith("cast_shadow."):
        return f"canvas.light.{key}", f"canvas.light.{key}"
    if message.startswith("unknown cast_shadow fields: "):
        return rejected_study_value(document, "canvas.light.cast_shadow")
    if key in ("model", "cast_shadow", "ground_gain", *OIL_RELIEF_LIGHT_LIMITS) and isinstance(path_value(document.get("canvas"), "light"), dict):
        path = f"canvas.light.{key}"
        return path, path
    if key.startswith("brush_blend.") or message.startswith("unknown brush_blend."):
        return rejected_study_value(document, "brush_blend")
    if key.startswith("brush_tint."):
        return key, "brush_tint.<name>"
    brush_maps = {
        "brush_profiles must name configured brushes": "brush_profiles",
        "brush_heads must name configured brushes": "brush_heads",
        "brush_blend must name configured brushes": "brush_blend",
        "brush_tint must name configured brushes": "brush_tint",
        "retained_bend_mm requires a mapped ground and named brushes": "retained_bend_mm",
        "tip_recession_um requires a mapped ground and named brushes": "tip_recession_um",
        "capacity_mm3 must name configured brushes": "charge_calibration.capacity_mm3",
        "unknown brush_feed.by_brush fields: ": "brush_feed.by_brush",
        "squeeze_depth.by_brush must name configured brushes": "wet_rework.squeeze_depth.by_brush",
    }
    for prefix, path in brush_maps.items():
        if message.startswith(prefix):
            names = path.split(".")
            parent = document
            for part in names[:-1]:
                parent = path_value(parent, part)
            key = names[-1]
            if key == "by_brush" and isinstance(parent, dict) and parent.keys() != {key}:
                return rejected_study_value(document, ".".join(names[:-1]))
            settings = path_value(parent, key)
            brushes = document.get("brushes", {"flat": None})
            if isinstance(settings, dict) and isinstance(brushes, dict):
                for name in settings:
                    if name not in brushes:
                        return f"{path}.{name}", path
            return path, path
    aliases = {
        "swept pressure step": "wet_rework.swept_pressure_um",
        "gap routing needs": "wet_rework.squeeze_routing",
        "the ground scan and canvas": "canvas.ground_map.pitch_mm",
        "ground_map sample pitch": "canvas.ground_map.pitch_mm",
        "ground_map exceeds": "canvas.ground_map",
        "ground_map must contain one little-endian": "canvas.ground_map.height_um_f32le",
        "ground_map requires finite": "canvas.ground_map.height_um_f32le",
        "invalid encoded ground": "canvas.ground_map.height_um_f32le",
        "surface lighting needs": "canvas.light",
        "canvas exceeds": "canvas",
        "tip profile positions": "tip_recession_um",
        "the declared brush capacity": "charge_calibration.capacity_mm3",
        "the slope scale": "leveling.depth_to_length",
        "graph curvature needs": "leveling.depth_to_length",
        "depth_to_length is used": "leveling.depth_to_length",
        "receding_contact requires": "wet_exchange",
        "supply at least one named brush feed": "brush_feed.by_brush",
    }
    for prefix, path in aliases.items():
        if message.startswith(prefix):
            if " must be between " in message or message.endswith(" must be an integer"):
                return rejected_study_value(document, path)
            return path, path
    return None
