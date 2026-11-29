"""Point a rejected study to a field description after the engine has rejected it."""
import json
import math
import re

from configuration_help import ConfigurationError, configuration_request, path_value
from engine import KNIFE_PROFILES
from journal_discovery import error_reply
from setup_recovery import rejected_field
from study_help import study_schema


def action_rejection(action, index, error, config):
    path = f"actions.{index}"
    alternatives = study_schema()["properties"]["actions"]["items"]["oneOf"]
    if not isinstance(action, dict):
        return ConfigurationError(str(error), path, configuration_request("study", "actions"))
    op = action.get("op")
    for spec in alternatives:
        if op == spec["properties"]["op"]["const"]:
            detail = f"actions.{op}"
            found = rejected_field(spec, action, path, detail)
            actual, route = found or (path, detail)
            guidance = error_reply(action, error, config)
            if "field" in guidance:
                # The live validator numbers tuple components with brackets. The study directory uses dots.
                field = guidance["field"]
                if guidance["reason"] != "unknown_field":
                    field = re.sub(r"\[(\d+)\]", r".\1", field)
                native_path = f"{path}.{field}"
                if actual != native_path and not actual.startswith(native_path + "."):
                    actual = native_path
                    known = field.split(".", 1)[0] in spec["properties"] and guidance["reason"] != "unknown_field"
                    route = f"{detail}.{field}" if known else detail
            next_op = guidance["recover"].get("operation", op)
            message = str(error)
            if next_op != op:
                route = f"actions.{next_op}"
                if "tool" in action:
                    message += f'. Keep "tool": {json.dumps(action["tool"])} on the {next_op} example.'
            return ConfigurationError(message, actual, configuration_request("study", route))
    return ConfigurationError(str(error), path + ".op", configuration_request("study", "actions"))


def study_rejection(document, error):
    schema = study_schema()
    if "actions" in document and not isinstance(document["actions"], list):
        return ConfigurationError(str(error), "actions", configuration_request("study", "actions"))
    # The import loop locates rejected action bodies; a configuration rejection only needs setup fields.
    structural = rejected_field(schema, {key: value for key, value in document.items() if key != "actions"})
    if structural:
        actual, detail = structural
    else:
        actual, detail = related_study_field(document, str(error))
    return ConfigurationError(str(error), actual or "study", configuration_request("study", detail or None))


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
    for path in ("brush_profiles", "retained_bend_mm", "tip_recession_um", "charge_calibration.capacity_mm3",
                 "brush_feed.by_brush", "wet_rework.squeeze_depth.by_brush"):
        settings = document
        for part in path.split("."):
            settings = path_value(settings, part)
        if isinstance(settings, dict):
            for name in settings:
                if name not in brushes:
                    return f"{path}.{name}", path

    # Native errors include names for local rules and prose for relations across sections.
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
        "capacity_mm3 must name": "charge_calibration.capacity_mm3",
        "the slope scale": "leveling.depth_to_length",
        "graph curvature needs": "leveling.depth_to_length",
        "depth_to_length is used": "leveling.depth_to_length",
        "receding_contact requires": "wet_exchange",
        "supply at least one named brush feed": "brush_feed.by_brush",
    }
    for prefix, path in aliases.items():
        if message.startswith(prefix):
            return path, path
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
