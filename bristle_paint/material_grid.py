"""Change material sampling while preserving the physical canvas and timed poses."""
from copy import deepcopy

from .engine import STROKE_FIELDS, config_of, fields, glaze_path, number
from .pose_clock import read_path


def regrid(document, pixels_per_unit):
    config = config_of(document)
    old = config["canvas"].get("pixels_per_unit", 1)
    new = number(pixels_per_unit, "material pixels per unit", 1, 8, True)
    result = deepcopy(document)
    if old == new:
        return result
    canvas = result["canvas"]

    def cells(value):
        size, remainder = divmod(number(value, "grid coordinate", 0, 4096, True) * new, old)
        if remainder:
            raise ValueError("the physical canvas must contain whole cells at the requested material pitch")
        return size

    for key in ("width", "height"):
        canvas[key] = cells(canvas[key])
    canvas["pixels_per_unit"] = new
    if "brushes" in result:
        result["brushes"] = {name: width * new / old for name, width in result["brushes"].items()}
    for tool in result.get("tools", {}).values():
        for key in ("width", "depth"):
            tool[key] *= new / old
    config_of(result)
    actions = result.get("actions", [])
    if not isinstance(actions, list):
        raise ValueError("study actions must be an array")
    for index, action in enumerate(actions):
        if not isinstance(action, dict):
            raise ValueError("expected a stroke action object")
        if action.get("op") == "stroke":
            fields(action, STROKE_FIELDS, "stroke")
            read_path(action["points"], config["canvas"])
            points = [
                [pose[0], pose[1] * new / old, pose[2] * new / old, *pose[3:]]
                for pose in action["points"]
            ]
            read_path(points, canvas)
            # In-memory studies can reuse the same stroke for overpainting.
            # Replace each entry so a shared gesture is never scaled twice.
            actions[index] = dict(action, points=points)
        elif action.get("op") == "glaze":
            if "points" in action:
                glaze_path(action["points"], action.get("width"), config["canvas"])
                xy = [[x * new / old, y * new / old] for x, y in action["points"]]
                width = action["width"] * new / old
                glaze_path(xy, width, canvas)
                actions[index] = dict(action, width=width, points=xy)
            elif action.get("region") is not None:
                actions[index] = dict(action, region=[cells(v) for v in action["region"]])
    return result
