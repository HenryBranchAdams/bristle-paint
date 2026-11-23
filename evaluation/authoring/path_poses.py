"""Turn an artist-drawn centerline and pressure profile into native brush poses."""

from bisect import bisect_right
from math import atan2, degrees, hypot, isfinite


def timed_path(centerline, *, duration_ms, pressure, ferrule_deg=None, ferrule_offset_deg=0, lean=0):
    """Return [ms, x, y, pressure, angle, lean] for one moving brush gesture.

    Supply distinct consecutive (x, y) points in material pixels. Pressure
    knots are (fraction of travel, pressure) pairs from 0 to 1 in order.
    The brush moves at constant speed and passes through every supplied
    vertex. By default the broad face follows the path. A signed
    ferrule_offset_deg rotates that following face toward a narrower
    contact. A numeric ferrule_deg holds an absolute orientation instead.
    Use explicit native poses for a dwell, variable speed, or a timed turn
    at a sharp reversal.
    """
    points = [(x, y) for x, y in centerline]
    knots = [(fraction, value) for fraction, value in pressure]
    if not 0 < duration_ms <= 3_600_000:
        raise ValueError("duration_ms must be positive and at most one hour")
    if not -1 <= lean <= 1:
        raise ValueError("lean must be between -1 and 1")
    if ferrule_deg is not None and not -36_000 <= ferrule_deg <= 36_000:
        raise ValueError("ferrule_deg is outside the native angle range")
    if not -180 <= ferrule_offset_deg <= 180:
        raise ValueError("ferrule_offset_deg must be between -180 and 180")
    if ferrule_deg is not None and ferrule_offset_deg:
        raise ValueError("select either a fixed angle or a following offset")
    if len(points) < 2 or not all(isfinite(x) and isfinite(y) for x, y in points):
        raise ValueError("centerline needs two or more finite positions")
    if (len(knots) < 2 or knots[0][0] != 0 or knots[-1][0] != 1
            or any(not 0 <= value <= 1 for _, value in knots)
            or any(not a < b for (a, _), (b, _) in zip(knots, knots[1:]))):
        raise ValueError("pressure knots must progress from fraction 0 to 1 with values in [0, 1]")

    distances = [0.0]
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        distance = distances[-1] + hypot(x1 - x0, y1 - y0)
        if not distances[-1] < distance < float("inf"):
            raise ValueError("consecutive positions must have positive, finite travel")
        distances.append(distance)
    length = distances[-1]
    stations = [distance / length for distance in distances]
    fields = [fraction for fraction, _ in knots]
    samples = sorted(set(stations + fields))
    if len(samples) > 8192:
        raise ValueError("path and pressure knots exceed the native pose limit")

    xy = [_interpolate(stations, points, fraction) for fraction in samples]
    values = [(value,) for _, value in knots]
    poses = []
    for i, (fraction, (x, y)) in enumerate(zip(samples, xy)):
        angle = ferrule_deg
        if angle is None:
            # Estimate a heading across the vertex. At a reversal use the exit
            # direction when the directions on either side cancel.
            left = xy[max(0, i - 1)]
            right = xy[min(len(xy) - 1, i + 1)]
            dx, dy = right[0] - left[0], right[1] - left[1]
            if dx == dy == 0:
                dx, dy = right[0] - x, right[1] - y
            angle = degrees(atan2(dy, dx)) + 90 + ferrule_offset_deg
        (force,) = _interpolate(fields, values, fraction)
        time = duration_ms * fraction
        if poses and time <= poses[-1][0]:
            raise ValueError("consecutive pose times coincide at this duration")
        poses.append([time, x, y, force, angle, lean])
    return poses


def _interpolate(stations, values, fraction):
    i = min(bisect_right(stations, fraction) - 1, len(stations) - 2)
    q = (fraction - stations[i]) / (stations[i + 1] - stations[i])
    if q == 1:
        return values[i + 1]
    return tuple(a + (b - a) * q for a, b in zip(values[i], values[i + 1]))
