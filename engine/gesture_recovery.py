"""Attribute a rejected gesture to the field the painter can correct."""
from gesture_discovery import EDIT_READINGS, points_schema
from journal_discovery import lookup
from pose_clock import MAX_POSES


class GestureValueError(ValueError):
    """A validator has the index of a rejected path coordinate or pressure knot."""
    def __init__(self, message, field):
        super().__init__(message)
        self.field = field


def pose_field(points, canvas, brayer_error):
    if not isinstance(points, list) or not (2 if brayer_error else 1) <= len(points) <= MAX_POSES:
        return "points"
    components = points_schema(canvas)["items"]["prefixItems"]
    previous = -1
    for i, pose in enumerate(points):
        path = f"points[{i}]"
        if not isinstance(pose, list) or len(pose) not in (5, 6):
            return path
        for j, (value, spec) in enumerate(zip(pose, components)):
            if type(value) not in (int, float) or not spec["minimum"] <= value <= spec["maximum"]:
                return f"{path}[{j}]"
        if (i == 0 and pose[0] != 0) or pose[0] <= previous:
            return f"{path}[0]"
        previous = pose[0]
        if brayer_error:
            if pose[4] != 90:
                return f"{path}[4]"
            if len(pose) == 6 and pose[5] != 0:
                return f"{path}[5]"
            if pose[2] % 1:
                return f"{path}[2]"
    if brayer_error:
        for i, (start, end) in enumerate(zip(points, points[1:]), 1):
            if max(start[3], end[3]) > 0 and start[2] != end[2]:
                return f"points[{i}][2]"
            if min(start[3], end[3]) > 0 and start[1] == end[1]:
                return f"points[{i}][1]"
    return "points"


def path_field(path, error):
    if not isinstance(path, dict):
        return "path"
    if error.startswith("unknown stroke path fields: "):
        return "path." + error.partition(" fields: ")[2].split(", ", 1)[0]
    if error.startswith(("a stroke path needs one cubic", "give the stroke either")):
        return "path"
    if error.startswith(("pressure knot", "give 2 to 8192 pressure knots", "path pressure")):
        return "path.pressure"
    if error.startswith(("duration", "consecutive pose times")):
        return "path.duration_ms"
    if error.startswith(("ferrule offset", "ferrule_offset_deg", "select either a fixed angle")):
        return "path.ferrule_offset_deg"
    if error.startswith("ferrule angle"):
        return "path.ferrule_deg"
    if error.startswith("lean"):
        return "path.lean"
    if error.startswith("brayer poses require"):
        if "ferrule_deg" in path and path["ferrule_deg"] != 90:
            return "path.ferrule_deg"
        if path.get("lean", 0) != 0:
            return "path.lean"
    return "path.cubic" if "cubic" in path else "path.polyline"


EDIT_ERROR_FIELDS = {
    "lift distance": "widths", "turn distance": "widths", "pressure at start": "from_pressure",
    "rotation fraction": "rotation_fraction", "finish turn": "degrees", "release duration in ms": "last_ms",
    "release exponent": "exponent", "fraction of the release": "hold_fraction", "leave part": "hold_fraction",
    "speed must": "speed", "start_ms must": "start_ms", "end_ms must": "end_ms", "peak pressure": "peak",
    "by_widths": "by_widths", "offset in brush widths": "by_widths", "moved ": "by_widths", "pose clock": "hz",
}


def gesture_rejection(request, exc, config):
    """Called only after the ordinary handler failed. Preserve its wording and acceptance rules."""
    op, error = request["op"], str(exc)
    if op != "stroke" and op not in EDIT_READINGS:
        return {}
    editing = op != "stroke"
    stroke = request.get("stroke") if editing else request
    prefix = "stroke." if editing else ""
    selector = {}
    if isinstance(stroke, dict):
        for key, names in (("tool", config.get("tools", {})), ("brush", config["brushes"])):
            name = stroke.get(key)
            if isinstance(name, str) and name in names:
                selector = {key: name}
                break
    recovery = lookup(operation=op, **selector)
    if editing and op != "resample" and "tool" in selector:
        recovery = lookup(**selector)
    result = dict(recover=recovery)
    if error.startswith(f"unknown {op} fields: "):
        return dict(result, reason="unknown_field", field=error.partition(" fields: ")[2].split(", ", 1)[0])
    if not isinstance(stroke, dict) or stroke.get("op") != "stroke":
        return dict(result, reason="invalid_value" if "stroke" in request else "missing_field", field="stroke")
    if error in ("unknown brush", "unknown wet tool"):
        key = "brush" if error == "unknown brush" else "tool"
        return dict(reason=f"unknown_{key}", field=prefix + key, recover=lookup())
    if error.startswith(("unknown stroke fields: ", "unknown tool stroke fields: ")):
        field = error.partition(" fields: ")[2].split(", ", 1)[0]
        reason = "unsupported_implement" if field in ("tool", "pressure_displacement") else "unknown_field"
        return dict(result, reason=reason, field=prefix + field)
    # These controls belong to the outer editor or direct-edit envelope.
    for label, field in EDIT_ERROR_FIELDS.items():
        if editing and error.startswith(label):
            return dict(result, reason="invalid_value" if field in request else "missing_field", field=field)
    if error == "release duration and exponent must be positive":
        return dict(result, reason="invalid_value", field="last_ms" if request.get("last_ms") == 0 else "exponent")
    if error == "retime needs a positive speed and a nonempty interval":
        return dict(result, reason="invalid_value", field="speed" if request.get("speed") == 0 else "end_ms")
    if not editing:
        if error.startswith(("expected revision ", "parent revision id differs")):
            field = "if_revision" if error.startswith("expected revision ") else "if_revision_id"
            return dict(reason="stale_revision", field=field, recover=dict(op="context"))
        for label, field in (("give each edit a request id", "id"), ("request id already used", "id"),
                             ("if_revision must", "if_revision"), ("view divisor", "view_divisor"),
                             ("edit preview", "preview"), ("crop ", "preview")):
            if error.startswith(label):
                return dict(result, reason="invalid_value" if field in request else "missing_field", field=field)
    if isinstance(exc, GestureValueError):
        return dict(result, reason="invalid_value", field=prefix + exc.field)
    if error.startswith("pressure_displacement must"):
        return dict(result, reason="invalid_value", field=prefix + "pressure_displacement")
    # An unrelated I/O or journal error carries the operation lookup without blaming its geometry.
    geometry_errors = ("a stroke", "a brayer", "a cubic", "brayer ", "sideways brayer ", "a distance-based",
                       "a pressure knot", "pose ", "time in ms ", "x must", "y must", "angle must",
                       "pressure ", "lean ", "stroke path", "unknown stroke path", "give the stroke",
                       "each path", "curve ", "path ", "give 2 to", "duration", "ferrule", "select either",
                       "centerline ", "consecutive ", "expected a five-", "the stroke needs", "shape-lift needs",
                       "an airborne path", "the tapered path", "the turned path", "the shaped lift", "retimed ")
    if not isinstance(exc, KeyError) and not error.startswith(geometry_errors):
        return result
    if "path" in stroke:
        field = path_field(stroke["path"], error)
        path = stroke["path"]
        reason = "unknown_field" if error.startswith("unknown stroke path fields: ") else "invalid_value"
        if isinstance(path, dict) and field in ("path.duration_ms", "path.pressure") and field[5:] not in path:
            reason = "missing_field"
    elif "points" not in stroke:
        reason, field = "missing_field", "points"
    else:
        brayer_error = "brayer" in error
        field = pose_field(stroke["points"], config["canvas"], brayer_error)
        reason = "invalid_brayer_motion" if brayer_error else "invalid_value"
    return dict(result, reason=reason, field=prefix + field)
