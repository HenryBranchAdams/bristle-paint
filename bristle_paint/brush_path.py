"""Turn an artist-drawn centerline and pressure profile into native brush poses."""

from bisect import bisect_right
from collections.abc import Sequence
from math import atan2, degrees, hypot, isfinite, remainder, sqrt, ulp

MAX_PATH_POSES = 8192
Profile = tuple[Sequence[float], Sequence[float]]


def cubic_centerline(controls, *, tolerance_px=0.3):
    """Sample a cubic curve from two ends and two artist-drawn tangent controls."""
    controls = tuple((x, y) for x, y in controls)
    if len(controls) != 4 or not all(isfinite(x) and isfinite(y) for x, y in controls):
        raise ValueError("a cubic centerline needs four finite (x, y) positions")
    if not isfinite(tolerance_px) or tolerance_px <= 0:
        raise ValueError("tolerance_px must be finite and positive")

    vertices = [controls[0]]

    def split(a, b, c, d, depth):
        if max(_chord_distance(b, a, d), _chord_distance(c, a, d)) <= tolerance_px:
            if d != vertices[-1]:
                vertices.append(d)
            return
        if depth >= 13:
            raise ValueError("curve needs finer sampling than the native pose limit")
        ab, bc, cd = _midpoint(a, b), _midpoint(b, c), _midpoint(c, d)
        abc, bcd = _midpoint(ab, bc), _midpoint(bc, cd)
        middle = _midpoint(abc, bcd)
        split(a, ab, abc, middle, depth + 1)
        split(middle, bcd, cd, d, depth + 1)

    split(*controls, 0)
    if not 2 <= len(vertices) <= MAX_PATH_POSES:
        raise ValueError("curve must yield between two and 8192 positions")
    return vertices


def smooth_centerline(waypoints):
    """Sample a centripetal Catmull–Rom spline through the painted gesture's waypoints."""
    points = [tuple(point) for point in waypoints]
    intervals = [sqrt(hypot(b[0] - a[0], b[1] - a[1])) for a, b in zip(points, points[1:])]
    if any(not step for step in intervals):
        raise ValueError("consecutive smooth waypoints must differ")

    secants = [tuple((end - start) / step for start, end in zip(a, b))
               for a, b, step in zip(points, points[1:], intervals)]
    tangents = [secants[0]]
    for left, right, before, after in zip(secants, secants[1:], intervals, intervals[1:]):
        weight = before / (before + after)
        tangents.append(tuple(a + (b - a) * weight for a, b in zip(left, right)))
    tangents.append(secants[-1])

    vertices = [points[0]]
    for a, d, start, end, step in zip(points, points[1:], tangents, tangents[1:], intervals):
        # Convert the endpoint derivatives to the two Bézier handles for this span.
        b = tuple(x + v * step / 3 for x, v in zip(a, start))
        c = tuple(x - v * step / 3 for x, v in zip(d, end))
        vertices.extend(cubic_centerline((a, b, c, d))[1:])
        if len(vertices) > MAX_PATH_POSES:
            raise ValueError("smooth curve needs more than 8192 sampled positions")
    return vertices


def _midpoint(a, b):
    return (a[0] / 2 + b[0] / 2, a[1] / 2 + b[1] / 2)


def _chord_distance(point, start, end):
    dx, dy = end[0] - start[0], end[1] - start[1]
    length = hypot(dx, dy)
    if not length:
        return hypot(point[0] - start[0], point[1] - start[1])
    u = ((point[0] - start[0]) * (dx / length) + (point[1] - start[1]) * (dy / length)) / length
    u = min(1., max(0., u))
    return hypot(point[0] - start[0] - u * dx, point[1] - start[1] - u * dy)


def _profile(value, name: str, low: float, high: float) -> Profile:
    if isinstance(value, (int, float)):
        if not low <= value <= high:
            raise ValueError(f"{name} must be between {low} and {high}")
        return (0, 1), (value, value)
    knots = list(value)
    if (len(knots) < 2 or knots[0][0] != 0 or knots[-1][0] != 1
            or any(not low <= v <= high for _, v in knots)
            or any(not a < b for (a, _), (b, _) in zip(knots, knots[1:]))):
        raise ValueError(f"{name} knots must progress from fraction 0 to 1 with values in [{low}, {high}]")
    stations, values = zip(*knots)
    return stations, values


def _value(profile: Profile, fraction: float, *, angle: bool = False) -> float:
    stations, values = profile
    i, q = _segment(stations, fraction)
    if q == 1:
        return values[i + 1]
    change = values[i + 1] - values[i]
    return values[i] + (remainder(change, 360) if angle else change) * q


def _breaks(profile: Profile):
    """Only changes of slope should subdivide an intentional turn."""
    positions, values = profile
    for i in range(1, len(positions) - 1):
        q = (positions[i] - positions[i - 1]) / (positions[i + 1] - positions[i - 1])
        estimate = values[i - 1] + (values[i + 1] - values[i - 1]) * q
        if estimate != values[i]:
            yield positions[i]


def _extra_turns(bearing: Profile, turn: Profile, samples: list[float]):
    # A bend and a twist can add to more than half a turn. Keep the
    # native shortest arc from sending the brush the other way.
    for a, b in zip(samples, samples[1:]):
        rotation = sum(remainder(_value(p, b, angle=True) - _value(p, a, angle=True), 360)
                       for p in (bearing, turn))
        if abs(rotation) >= 180:
            yield a + (b - a) / 3
            yield b - (b - a) / 3


def timed_path(centerline, *, duration_ms, pressure, ferrule_deg=None, ferrule_offset_deg=0, lean=0,
               timing=None, _legacy_following=False):
    """Return [ms, x, y, pressure, angle, lean] for one moving brush gesture.

    Supply distinct consecutive (x, y) points in material pixels. Pressure,
    lean and following offset can each be a constant or (fraction of
    travel, value) pairs from 0 to 1 in order. Angles take the short turn.
    The brush passes through every supplied vertex. It moves at constant
    speed unless timing maps travel fractions to elapsed fractions.
    By default the broad face follows the path. A signed
    ferrule_offset_deg rotates that following face toward a narrower
    contact. Heading comes from the centreline, independently of pressure
    sampling. A numeric ferrule_deg holds an absolute orientation instead.
    Use explicit native poses for a dwell or a timed turn
    at a sharp reversal.
    """
    points = [(x, y) for x, y in centerline]
    if not 0 < duration_ms <= 3_600_000:
        raise ValueError("duration_ms must be positive and at most one hour")
    tilt = _profile(lean, "lean", -1, 1)
    turn = _profile(ferrule_offset_deg, "ferrule_offset_deg", -180, 180)
    force = _profile(pressure, "pressure", 0, 1)
    if ferrule_deg is not None and not -36_000 <= ferrule_deg <= 36_000:
        raise ValueError("ferrule_deg is outside the native angle range")
    if ferrule_deg is not None and ferrule_offset_deg:
        raise ValueError("select either a fixed angle or a following offset")
    if len(points) < 2 or not all(isfinite(x) and isfinite(y) for x, y in points):
        raise ValueError("centerline needs two or more finite positions")
    travel, elapsed = (), ()
    if timing is not None:
        if (len(timing) < 2 or tuple(timing[0]) != (0, 0) or tuple(timing[-1]) != (1, 1)
                or any(not (a < b and t < u) for (a, t), (b, u) in zip(timing, timing[1:]))):
            raise ValueError("timing knots must increase in travel and elapsed fractions from [0, 0] to [1, 1]")
        travel, elapsed = zip(*timing)

    distances = [0.0]
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        distance = distances[-1] + hypot(x1 - x0, y1 - y0)
        if not distances[-1] < distance < float("inf"):
            raise ValueError("consecutive positions must have positive, finite travel")
        distances.append(distance)
    length = distances[-1]
    stations = [distance / length for distance in distances]
    rotating = not isinstance(ferrule_offset_deg, (int, float))
    if rotating:
        controls = sorted(set(turn[0]).union(_breaks(force), _breaks(tilt), _breaks((travel, elapsed))))
    else:
        # Scalar turns keep every author knot, as in existing journal receipts.
        controls = sorted(set(force[0]).union(travel, tilt[0]))

    def clock_time(fraction):
        elapsed_fraction = fraction if timing is None else _value((travel, elapsed), fraction)
        return duration_ms * elapsed_fraction

    # Summing segment lengths can move a vertex's travel fraction by a few
    # floating-point steps per segment while mapping to the same time as a knot.
    # Use the knot's station for that vertex and preserve distinct author knots.
    roundoff_steps = max(2, len(stations))
    for i in range(1, len(stations) - 1):
        fraction = stations[i]
        at = bisect_right(controls, fraction)
        if controls[at - 1] == fraction:
            continue
        for knot in controls[at - 1:at + 1]:
            if (abs(knot - fraction) <= roundoff_steps * ulp(fraction)
                    and stations[i - 1] < knot < stations[i + 1]
                    and clock_time(knot) == clock_time(fraction)):
                stations[i] = knot
                break
    samples = sorted(set(stations).union(controls))
    bearing = stations, _headings(points, 0 if rotating else ferrule_offset_deg)
    if rotating:
        samples = sorted([*samples, *_extra_turns(bearing, turn, samples)])
    if len(samples) > MAX_PATH_POSES:
        raise ValueError("path and control knots exceed the native pose limit")

    xy = [_interpolate(stations, points, fraction) for fraction in samples]
    # Only retries of old requests can refer to the earlier heading rule.
    if _legacy_following and not rotating:
        bearing = samples, _headings(xy, ferrule_offset_deg)
    poses = []
    for fraction, (x, y) in zip(samples, xy):
        angle = ferrule_deg
        if angle is None:
            angle = _value(bearing, fraction, angle=True)
            if rotating:
                angle += _value(turn, fraction, angle=True)
        contact = lean if isinstance(lean, (int, float)) else _value(tilt, fraction)
        time = clock_time(fraction)
        if poses and time <= poses[-1][0]:
            raise ValueError("consecutive pose times coincide at this duration")
        poses.append([time, x, y, _value(force, fraction), angle, contact])
    return poses


def _headings(points, offset):
    angles = []
    for i, (x, y) in enumerate(points):
        # At a reversal use the exit when the directions on either side cancel.
        left = points[max(0, i - 1)]
        right = points[min(len(points) - 1, i + 1)]
        dx, dy = right[0] - left[0], right[1] - left[1]
        if dx == dy == 0:
            dx, dy = right[0] - x, right[1] - y
        angles.append(degrees(atan2(dy, dx)) + 90 + offset)
    return angles


def _segment(stations, fraction):
    i = min(bisect_right(stations, fraction) - 1, len(stations) - 2)
    return i, (fraction - stations[i]) / (stations[i + 1] - stations[i])


def _interpolate(stations, values, fraction):
    i, q = _segment(stations, fraction)
    if q == 1:
        return values[i + 1]
    return tuple(a + (b - a) * q for a, b in zip(values[i], values[i + 1]))
