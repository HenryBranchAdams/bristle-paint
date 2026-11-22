"""Align measured firm-tip spans and force readings to recorded native stroke times."""
from statistics import mean, stdev

import numpy as np


def real(value, name):
    if type(value) not in (int, float) or not np.isfinite(value):
        raise ValueError(f"{name} must be a finite number")
    return float(value)


def clock(spec):
    if "contact_trace" not in spec:
        return None
    settings = spec["contact_trace"]
    if not isinstance(settings, dict) or set(settings) != {"sample_ms", "maximum_offset_ms"}:
        raise ValueError("contact_trace requires sample_ms and maximum_offset_ms")
    sample = real(settings["sample_ms"], "sample_ms")
    offset = real(settings["maximum_offset_ms"], "maximum_offset_ms")
    if not .1 <= sample <= 3600000 or not 0 <= offset <= 3600000:
        raise ValueError("use a supported contact interval and nonnegative timing tolerance in milliseconds")
    return dict(sample_ms=sample, maximum_offset_ms=offset)


def apply(brush, action, tool, pitch_mm, settings):
    rows = []

    def observe(ms):
        pressed, bridge, _, _, left, top, right, bottom, *other = brush.contact(tool)
        immersed = other[0] if other else 0
        bounds = [v * pitch_mm for v in (left, top, right, bottom)] if pressed else [np.nan] * 4
        rows.append((ms, pressed, bridge, immersed, *bounds))

    brush.apply(action, observer=observe, interval_ms=settings["sample_ms"])
    return np.asarray(rows, dtype="<f8").reshape(-1, 8)


def physical_bounds(row):
    value = row["firm_tip_bounds_mm"]
    if value is None:
        return None
    if not isinstance(value, list) or len(value) != 4:
        raise ValueError("give the four firm tip bounds in canvas millimetres or null for clear contact")
    left, top, right, bottom = [real(v, "firm_tip_bounds_mm") for v in value]
    if left > right or top > bottom:
        raise ValueError("contact bounds must be ordered left, top, right, bottom")
    return [left, top, right, bottom]


def score(history, spec, capture):
    settings = spec.get("contact_trace")
    if settings is None or "firm_contact" not in history:
        raise ValueError("freeze a contact trace before scoring measured contact")
    if (capture.get("format") != "bristle-contact-observations/1" or
        capture.get("time_origin") != "start_of_stroke" or
        capture.get("basis") != "firm_tip_centers"):
        raise ValueError("observe firm tip centers against the start-of-stroke clock")
    observed = capture["frames"]
    if not isinstance(observed, list) or not observed:
        raise ValueError("supply the timed contact frames")
    clock_ms = [real(row["stroke_ms"], "stroke_ms") for row in observed]
    if clock_ms != sorted(set(clock_ms)):
        raise ValueError("contact observations must have strictly increasing times")
    native = history["firm_contact"]
    if native.ndim != 2 or native.shape[1] != 8 or np.any(np.diff(native[:, 0]) <= 0):
        raise ValueError("invalid frozen native contact trace")
    times = native[:, 0]
    records, residuals, displacements = [], [], []
    state_counts = dict(agrees=0, disagrees=0)
    for time, row in zip(clock_ms, observed):
        measured = physical_bounds(row) if "firm_tip_bounds_mm" in row else None
        reading = dict(stroke_ms=time)
        if "firm_tip_bounds_mm" in row:
            reading["observed_bounds_mm"] = measured
        for name in ("normal_force_n", "tangential_force_n"):
            if row.get(name) is not None:
                reading[name] = real(row[name], name)
        before = int(np.searchsorted(times, time))
        candidates = (i for i in (before - 1, before) if 0 <= i < len(times))
        closest = min(candidates, key=lambda i: abs(times[i] - time), default=None)
        if (closest is not None and 0 <= time <= settings["stroke_end_ms"] and
            abs(times[closest] - time) <= settings["maximum_offset_ms"]):
            ms, pressed, bridge, immersed, *bounds = native[closest].tolist()
            offset = ms - time
            displacements.append(abs(offset))
            reading.update(native_ms=ms, time_offset_ms=offset, native_pressed=int(pressed),
                           native_bridge_only=int(bridge), native_immersed_only=int(immersed),
                           native_bounds_mm=bounds if pressed else None)
            if "firm_tip_bounds_mm" in row:
                key = "agrees" if bool(pressed) == (measured is not None) else "disagrees"
                state_counts[key] += 1
            if pressed and measured is not None:
                residual = np.asarray(bounds) - measured
                residuals.append(residual)
                reading["bounds_residual_mm"] = residual.tolist()
        records.append(reading)
    forces = [r["normal_force_n"] for r in records if "normal_force_n" in r]
    return dict(matched=len(displacements), unmatched=len(records) - len(displacements),
                maximum_used_offset_ms=max(displacements, default=None), firm_contact_state=state_counts,
                paired_bounds=len(residuals),
                bounds_rmse_mm=np.sqrt(np.mean(np.square(residuals), axis=0)).tolist() if residuals else None,
                normal_force_n=dict(n=len(forces), minimum=min(forces, default=None), maximum=max(forces, default=None)),
                frames=records)


def repeats(pulls):
    summaries = {}
    for bounds, index in (("width_x_mm", 2), ("width_y_mm", 3)):
        run_means = []
        for pull in pulls:
            rows = pull.get("contact", {}).get("frames", [])
            widths = [row["observed_bounds_mm"][index] - row["observed_bounds_mm"][index - 2]
                      for row in rows if "native_ms" in row and row.get("observed_bounds_mm") is not None]
            if widths:
                run_means.append(mean(widths))
        summaries[bounds] = dict(n=len(run_means), mean_mm=mean(run_means) if run_means else None,
                                repeat_sd_mm=stdev(run_means) if len(run_means) > 1 else None)
    return summaries
