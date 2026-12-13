"""Resolve authored stroke geometry and calculate edits without mutating paint."""

from .brush_path import MAX_PATH_POSES, cubic_centerline, smooth_centerline, timed_path
from .engine import fields, number
from .gesture_recovery import GestureValueError
from .orientation import orient_stroke, turn_lift_stroke
from .pose_clock import move_stroke, prepare_study, retime_stroke, set_pressure, shape_lift, taper_stroke


BRUSH_STROKE_EDITORS = {
    "taper": (taper_stroke, ("widths",), ("from_pressure",)),
    "orient": (orient_stroke, ("rotation_fraction",), ()),
    "turn-lift": (turn_lift_stroke, ("widths", "degrees"), ()),
    "shape-lift": (shape_lift, ("last_ms",), ("exponent", "hold_fraction", "speed")),
    "retime": (retime_stroke, ("start_ms", "end_ms", "speed"), ()),
    "move-stroke": (move_stroke, ("by_widths",), ()),
    "set-pressure": (set_pressure, ("peak",), ()),
}
STROKE_EDITS = (*BRUSH_STROKE_EDITORS, "resample")
# The released stroke editors and their example arguments.
STROKE_EDIT_EXAMPLES = {
    "shape-lift": dict(last_ms=75, exponent=2, speed=1.5),
    "turn-lift": dict(widths=.5, degrees=35),
    "taper": dict(widths=1),
    "set-pressure": dict(peak=.3),
    "retime": dict(start_ms=0, end_ms=200, speed=.75),
    "move-stroke": dict(by_widths=[0, .5]),
    "orient": dict(rotation_fraction=.5),
    "resample": dict(hz=60),
}


def expand_stroke_path(action, *, _legacy_following=False):
    """Resolve a journal author's spatial path to ordinary, replayable timed poses."""
    if action.get("op") != "stroke" or "path" not in action:
        return action
    if "points" in action:
        raise ValueError("give the stroke either a path or timed points")
    path = action["path"]
    shapes = ("polyline", "cubic", "smooth")
    fields(path, (*shapes, "duration_ms", "pressure", "ferrule_deg", "ferrule_offset_deg", "lean", "timing"),
           "stroke path")
    selected = [name for name in shapes if name in path]
    if len(selected) != 1:
        raise GestureValueError("a stroke path needs exactly one of polyline, cubic or smooth", "path")
    (shape,) = selected
    xy = path[shape]
    if not isinstance(xy, list) or not 2 <= len(xy) <= MAX_PATH_POSES:
        raise ValueError("a stroke path needs 2 to 8192 positions")
    for i, point in enumerate(xy):
        if not isinstance(point, list) or len(point) != 2:
            raise GestureValueError("each path position is [x, y]", f"path.{shape}[{i}]")
        for j, coordinate in enumerate(point):
            try:
                number(coordinate, "path coordinate", -8192, 8192)
            except ValueError as exc:
                raise GestureValueError(str(exc), f"path.{shape}[{i}][{j}]") from exc
    if shape == "smooth":
        centerline = smooth_centerline(xy)
    elif shape == "cubic":
        centerline = cubic_centerline(xy)
    else:
        centerline = xy
    pressure = path.get("pressure")
    if not isinstance(pressure, list):
        force = number(pressure, "path pressure", 0, 1)
        pressure = [(0, force), (1, force)]
    else:
        if not 2 <= len(pressure) <= MAX_PATH_POSES:
            raise ValueError("give 2 to 8192 pressure knots from 0 to 1")
        for i, knot in enumerate(pressure):
            if not isinstance(knot, list) or len(knot) != 2:
                raise GestureValueError("a pressure knot is [fraction of travel, pressure]", f"path.pressure[{i}]")
            for j, label in enumerate(("fraction of travel", "pressure")):
                try:
                    number(knot[j], label, 0, 1)
                except ValueError as exc:
                    raise GestureValueError(str(exc), f"path.pressure[{i}][{j}]") from exc
    timing = path.get("timing")
    if "timing" in path:
        if not isinstance(timing, list) or not 2 <= len(timing) <= MAX_PATH_POSES:
            raise GestureValueError("give 2 to 8192 timing knots", "path.timing")
        for i, knot in enumerate(timing):
            if not isinstance(knot, list) or len(knot) != 2:
                raise GestureValueError("a timing knot is [fraction of travel, fraction of elapsed time]", f"path.timing[{i}]")
            for j, label in enumerate(("fraction of travel", "fraction of elapsed time")):
                try:
                    number(knot[j], label, 0, 1)
                except ValueError as exc:
                    raise GestureValueError(str(exc), f"path.timing[{i}][{j}]") from exc
    angle = number(path["ferrule_deg"], "ferrule angle", -36000, 36000) if "ferrule_deg" in path else None
    points = timed_path(centerline, duration_ms=number(path.get("duration_ms"), "duration in ms", 0, 3600000),
                        pressure=pressure, ferrule_deg=angle, lean=number(path.get("lean", 0), "lean", -1, 1),
                        ferrule_offset_deg=number(path.get("ferrule_offset_deg", 0), "ferrule offset", -180, 180),
                        timing=timing, _legacy_following=_legacy_following)
    return {**{key:value for key,value in action.items() if key != "path"}, "points":points}


def calculate_stroke_edit(stroke, config, request):
    """Return the changed stroke and its readings without painting."""
    op = request["op"]
    if op == "resample":
        fields(request, ("op", "stroke", "hz"), op)
        if not isinstance(stroke, dict) or stroke.get("op") != "stroke":
            raise ValueError("provide one proposed stroke to resample")
        prepared, readings = prepare_study(dict(config, actions=[stroke]), request.get("hz", 120))
        geometry = {key: value for key, value in readings["strokes"][0].items() if key != "revision"}
        return prepared["actions"][0], dict(hz=readings["hz"], geometry=geometry)

    transform, required, optional = BRUSH_STROKE_EDITORS[op]
    fields(request, ("op", "stroke", *required, *optional), op)
    # Forward only supplied optional arguments so each transform owns its defaults.
    return transform(stroke, config, *(request.get(name) for name in required),
                     **{name: request[name] for name in optional if name in request})
