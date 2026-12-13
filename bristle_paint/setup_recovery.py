"""Locate rejected --setup values using the same field descriptions the painter can read."""
import re

from .configuration_help import ConfigurationError, configuration_request, setup_schema
from .engine import KNIFE_PROFILES
from .studio_setup import MAX_PANEL_CELLS


def appended(path, key):
    return f"{path}.{key}" if path else str(key)


def value_fits(schema, value):
    kind = schema.get("type")
    if kind == "object":
        return (isinstance(value, dict) and schema.get("minProperties", 0) <= len(value)
                <= schema.get("maxProperties", len(value)))
    if kind == "array":
        return isinstance(value, list) and schema.get("minItems", 0) <= len(value) <= schema.get("maxItems", len(value))
    if kind == "string":
        if (not isinstance(value, str) or not schema.get("minLength", 0) <= len(value)
                <= schema.get("maxLength", len(value))):
            return False
        if "pattern" in schema and not re.search(schema["pattern"], value):
            return False
    if kind == "boolean" and type(value) is not bool:
        return False
    if kind in ("integer", "number"):
        if type(value) not in ((int,) if kind == "integer" else (int, float)):
            return False
        if not schema.get("minimum", value) <= value <= schema.get("maximum", value):
            return False
        if "exclusiveMinimum" in schema and value <= schema["exclusiveMinimum"]:
            return False
        if "exclusiveMaximum" in schema and value >= schema["exclusiveMaximum"]:
            return False
    return value == schema.get("const", value) and ("enum" not in schema or value in schema["enum"])


def rejected_field(schema, value, path="", help_path=""):
    """Locate a field after native validation failed. This never decides whether to accept a kit."""
    if not value_fits(schema, value):
        return path, help_path
    if "oneOf" in schema and "properties" not in schema:
        matches = [alt for alt in schema["oneOf"] if value_fits(alt, value)]
        if len(matches) == 1:
            return rejected_field(matches[0], value, path, help_path)
        if not matches:
            return path, help_path
    if "properties" in schema:
        props = schema["properties"]
        for key in value:
            if key not in props:
                return appended(path, key), help_path
        for key in schema.get("required", ()):
            if key not in value:
                return appended(path, key), appended(help_path, key)
        for key, child in value.items():
            found = rejected_field(props[key], child, appended(path, key), appended(help_path, key))
            if found:
                return found
    elif "propertyNames" in schema:
        name_rules = schema["propertyNames"]
        child_schema = schema["additionalProperties"]
        for key, child in value.items():
            actual = appended(path, key)
            if (not name_rules["minLength"] <= len(key) <= name_rules["maxLength"]
                    or re.search(name_rules["not"]["pattern"], key)):
                return actual, help_path
            if "oneOf" in child_schema:
                families = {s["properties"]["kind"]["const"]: s for s in child_schema["oneOf"]}
                if not isinstance(child, dict):
                    return actual, help_path
                kind = child.get("kind")
                if not isinstance(kind, str) or kind not in families:
                    return appended(actual, "kind"), help_path
                found = rejected_field(families[kind], child, actual, appended(help_path, kind))
            else:
                found = rejected_field(child_schema, child, actual, appended(help_path, "<name>"))
            if found:
                return found
    elif schema.get("type") == "array":
        prefix = schema.get("prefixItems", [])
        for index, child in enumerate(value):
            child_schema, key = (prefix[index], index) if index < len(prefix) else (schema.get("items"), "<item>")
            if isinstance(child_schema, dict):
                found = rejected_field(child_schema, child, appended(path, index), appended(help_path, key))
                if found:
                    return found
    return None


def related_field(setup, starter):
    """Find constraints linking multiple well-formed settings."""
    panel = setup.get("canvas", {})
    defaults = starter["canvas"]
    if panel.get("width", defaults["width"]) * panel.get("height", defaults["height"]) > MAX_PANEL_CELLS:
        return "canvas", "canvas"
    brushes = setup.get("brushes", starter["brushes"])
    for field in ("brush_profiles", "brush_heads", "brush_blend", "brush_tint"):
        for name in setup.get(field, {}):
            if name not in brushes:
                return f"{field}.{name}", field
    for name in setup.get("brush_tint", {}):
        if name in setup.get("brush_blend", {}):
            return f"brush_tint.{name}", "brush_tint.<name>"
    for name, tool in setup.get("tools", {}).items():
        if name in brushes:
            return f"tools.{name}", "tools"
        if tool["kind"] == "brayer" and "leveling" in starter:
            return f"tools.{name}", "tools.brayer"
        if tool["kind"] == "knife":
            for key in ("profile_version", "profile_flex_um"):
                if key in tool and "profile" not in tool:
                    return f"tools.{name}.{key}", f"tools.knife.{key}"
            if "profile_flex_um" in tool and tool["profile_flex_um"] != KNIFE_PROFILES[tool["profile"]][1]:
                return f"tools.{name}.profile_flex_um", "tools.knife.profile_flex_um"
    return None


def brush_blend_rate_field(message):
    field = message.partition(" ")[0]
    if re.fullmatch(r"brush_blend\.[A-Za-z0-9_-]{1,64}\.transfer_rate", field):
        return field, "brush_blend.<name>.transfer_rate"
    return None


def setup_rejection(setup, starter, error):
    found = (brush_blend_rate_field(str(error)) or rejected_field(setup_schema(starter), setup)
             or related_field(setup, starter))
    if found is None:
        return None
    path, help_path = found
    if path == "open_seconds":
        message = f"{error}. Change open_seconds in the full --study document."
        return ConfigurationError(message, path, configuration_request("study", path))
    return ConfigurationError(str(error), path or "setup", configuration_request("setup", help_path or None))
