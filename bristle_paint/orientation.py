"""Edit in-plane ferrule rotation on an existing timed gesture."""
import math

from .engine import BRUSH_STROKE_FIELDS, fields, number
from .pose_clock import MAX_POSES, interpolate, last_contact_distances, read_path


def orient_stroke(stroke, config, fraction):
    """Retain a fraction of each commanded in-plane turn about the initial orientation."""
    if not isinstance(stroke,dict) or stroke.get("op")!="stroke":
        raise ValueError("provide a stroke to orient")
    fields(stroke,BRUSH_STROKE_FIELDS,"stroke")
    brushes = config["brushes"]
    name = stroke.get("brush","flat" if "flat" in brushes else next(iter(brushes)))
    if not isinstance(name,str) or name not in brushes:
        raise ValueError("unknown brush")
    fraction = number(fraction,"rotation fraction",0,1)
    original = stroke.get("points")
    _,path,_ = read_path(original,config["canvas"])
    initial = path[0][4]
    points = [list(row) for row in original]
    if fraction != 1:
        for point,pose in zip(points,path):
            angle = initial+fraction*(pose[4]-initial)
            point[4] = angle if abs(angle)<=36000 else math.remainder(angle,360)
    return dict(stroke,points=points),dict(brush=name,rotation_fraction=fraction,
        original_net_degrees=path[-1][4]-initial,revised_net_degrees=fraction*(path[-1][4]-initial))


def turn_lift_stroke(stroke, config, widths, degrees):
    """Add a signed in-plane turn over the closing travel of the last contact."""
    if not isinstance(stroke, dict) or stroke.get("op") != "stroke":
        raise ValueError("provide a stroke to turn")
    fields(stroke, BRUSH_STROKE_FIELDS, "stroke")
    brushes = config["brushes"]
    name = stroke.get("brush", "flat" if "flat" in brushes else next(iter(brushes)))
    if not isinstance(name, str) or name not in brushes:
        raise ValueError("unknown brush")
    widths = number(widths, "turn distance in brush widths", 1e-8, 1e6)
    degrees = number(degrees, "finish turn in degrees", -180, 180)
    original = stroke.get("points")
    _, path, extended = read_path(original, config["canvas"])
    start, stop, remaining = last_contact_distances(path)
    span = min(brushes[name] * widths, remaining[start])
    receipt = dict(brush=name, degrees=degrees, actual_widths=span/brushes[name],
                   lift_off_ms=path[stop][0])
    if degrees == 0:
        return dict(stroke, points=[list(row) for row in original]), receipt

    knots = [(path[0], 0.)]
    for i in range(1, len(path)):
        if start < i <= stop and remaining[i] < span < remaining[i-1]:
            a, b = path[i-1:i+1]
            fraction = (remaining[i-1]-span)/(remaining[i-1]-remaining[i])
            ms = a[0] + fraction*(b[0]-a[0])
            if a[0] < ms < b[0]:
                knots.append((interpolate(a, b, ms), 0.))
        offset = 0.
        if i > stop:
            offset = degrees
        elif i > start:
            offset = degrees*max(0., 1.-remaining[i]/span)
        knots.append((path[i], offset))

    points = []
    previous = None
    originals = {row[0]: row for row in original}
    for pose, offset in knots:
        if offset == 0 and pose[0] in originals:
            points.append(list(originals[pose[0]]))
            previous = pose
            continue
        current = (*pose[:4], pose[4]+offset, pose[5])
        # The native stroke takes the shortest turn. Split a half turn so that
        # wrapping either endpoint cannot reverse a requested rotation.
        if previous is None:
            previous = current
        pieces = max(1, math.ceil(abs(current[4]-previous[4])/179.))
        for k in range(1, pieces+1):
            row = list(current if k == pieces else interpolate(
                previous, current, previous[0]+(current[0]-previous[0])*k/pieces))
            row[4] = math.remainder(row[4], 360.)
            points.append(row if extended else row[:5])
        previous = current
    if len(points) > MAX_POSES:
        raise ValueError("the turned path exceeds the stroke pose limit")
    return dict(stroke, points=points), receipt
