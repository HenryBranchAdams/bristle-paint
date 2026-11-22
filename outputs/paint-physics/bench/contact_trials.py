"""Align measured firm-tip spans and force readings to recorded native stroke times."""
from statistics import mean, stdev

import numpy as np


def real(value, name):
    if type(value) not in (int, float) or not np.isfinite(value):
        raise ValueError(f"{name} must be a finite number")
    return float(value)


def clock(spec, stiffness=None):
    if "contact_trace" not in spec:
        return None
    settings = spec["contact_trace"]
    required = {"sample_ms", "maximum_offset_ms"}
    optional = {"include_firm_centers", "include_normal_overlap"}
    if not isinstance(settings, dict) or not required <= settings.keys() <= required | optional:
        raise ValueError("contact_trace needs sample_ms and maximum_offset_ms and accepts firm centers and normal overlap")
    sample = real(settings["sample_ms"], "sample_ms")
    offset = real(settings["maximum_offset_ms"], "maximum_offset_ms")
    if not .1 <= sample <= 3600000 or not 0 <= offset <= 3600000:
        raise ValueError("use a supported contact interval and nonnegative timing tolerance in milliseconds")
    trace = dict(sample_ms=sample, maximum_offset_ms=offset)
    for key in sorted(optional):
        value = settings.get(key, False)
        if type(value) is not bool:
            raise ValueError(f"{key} must be a boolean")
        if value:
            trace[key] = True
    if stiffness is not None:
        trace.update(include_normal_overlap=True, normal_stiffness_n_per_mm=stiffness)
    return trace


def apply(brush, action, tool, pitch_mm, settings):
    rows, centers = [], []
    overlap = []
    include_overlap = settings.get("include_normal_overlap", False)
    if include_overlap and not hasattr(brush, "firm_overlap_mm"):
        raise ValueError("normal overlap requires the current engine")
    include_centers = settings.get("include_firm_centers", False)
    if include_centers:
        from engine import HAIR_FIELDS

        coordinates_at = [HAIR_FIELDS.index(field) for field in ("x_px", "y_px")]
        contact_at = HAIR_FIELDS.index("contact")

    def observe(ms):
        pressed, bridge, _, _, left, top, right, bottom, *other = brush.contact(tool)
        immersed = other[0] if other else 0
        bounds = [v * pitch_mm for v in (left, top, right, bottom)] if pressed else [np.nan] * 4
        rows.append((ms, pressed, bridge, immersed, *bounds))
        if include_overlap:
            overlap.append(brush.firm_overlap_mm(tool))
        if include_centers:
            hairs = np.asarray(brush.hair_states(tool)).reshape(-1, len(HAIR_FIELDS))
            coordinates = hairs[:, coordinates_at].astype("<f8") * pitch_mm
            coordinates[hairs[:, contact_at] != 1] = np.nan
            centers.append(coordinates)

    brush.apply(action, observer=observe, interval_ms=settings["sample_ms"])
    fields = {"firm_contact": np.asarray(rows, dtype="<f8").reshape(-1, 8)}
    if include_centers:
        fields["firm_tip_centers_mm"] = np.stack(centers) if centers else np.empty((0, 0, 2), "<f8")
    if include_overlap:
        fields["firm_overlap_mm"] = np.asarray(overlap, dtype="<f8")
    return fields


def rectangle(value, name):
    if not isinstance(value, list) or len(value) != 4:
        raise ValueError(f"give four bounds in canvas millimetres for {name}")
    left, top, right, bottom = [real(v, name) for v in value]
    if left > right or top > bottom:
        raise ValueError("contact bounds must be ordered left, top, right, bottom")
    return [left, top, right, bottom]


def firm_tip_probes(row, centers_available):
    probes = row.get("firm_tip_probes", [])
    if not isinstance(probes, list):
        raise ValueError("firm_tip_probes must contain the contact windows for this frame")
    if probes and not centers_available:
        raise ValueError("freeze contact with include_firm_centers before scoring firm tip probes")
    validated = []
    for probe in probes:
        if not isinstance(probe, dict) or set(probe) != {"bounds_mm", "occupied"} or type(probe["occupied"]) is not bool:
            raise ValueError("a firm tip probe needs bounds_mm and boolean occupied")
        bounds = rectangle(probe["bounds_mm"], "firm tip probe")
        if bounds[0] == bounds[2] or bounds[1] == bounds[3]:
            raise ValueError("a firm tip probe must have positive area")
        validated.append(dict(bounds_mm=bounds, observed_occupied=probe["occupied"]))
    return validated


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
    overlap = None
    stiffness = settings.get("normal_stiffness_n_per_mm")
    if stiffness is not None and (real(stiffness, "normal stiffness") <= 0 or not settings.get("include_normal_overlap")):
        raise ValueError("normal force prediction requires positive stiffness and saved firm overlap")
    if settings.get("include_normal_overlap", False):
        if "firm_overlap_mm" not in history:
            raise ValueError("freeze normal overlap before scoring the force trace")
        overlap = history["firm_overlap_mm"]
        if (overlap.shape != (len(native),) or not np.isfinite(overlap).all() or (overlap < 0).any() or
                not np.array_equal(overlap > 0, native[:, 1] > 0)):
            raise ValueError("frozen normal overlap disagrees with firm tip contact")
    centers = None
    if "firm_tip_centers_mm" in history:
        centers = history["firm_tip_centers_mm"]
        if centers.ndim != 3 or centers.shape[0] != len(native) or centers.shape[2] != 2:
            raise ValueError("invalid frozen native firm tip centers")
        firm = np.isfinite(centers).all(axis=2)
        if not np.all(firm | np.isnan(centers).all(axis=2)) or not np.array_equal(firm.sum(axis=1), native[:, 1]):
            raise ValueError("frozen firm tip centers disagree with contact counts")
    times = native[:, 0]
    records, residuals, displacements, force_residuals = [], [], [], []
    state_counts = dict(agrees=0, disagrees=0)
    probe_counts = dict(agrees=0, disagrees=0, unmatched=0)
    for time, row in zip(clock_ms, observed):
        value = row.get("firm_tip_bounds_mm")
        measured = rectangle(value, "firm_tip_bounds_mm") if value is not None else None
        reading = dict(stroke_ms=time)
        if "firm_tip_bounds_mm" in row:
            reading["observed_bounds_mm"] = measured
        probes = firm_tip_probes(row, centers is not None)
        if probes:
            reading["firm_tip_probes"] = probes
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
            if overlap is not None:
                reading["firm_overlap_mm"] = float(overlap[closest])
                if stiffness is not None:
                    prediction = stiffness * reading["firm_overlap_mm"]
                    reading["predicted_normal_force_n"] = prediction
                    if "normal_force_n" in reading:
                        error = prediction - reading["normal_force_n"]
                        reading["normal_force_residual_n"] = error
                        force_residuals.append(error)
            if "firm_tip_bounds_mm" in row:
                key = "agrees" if bool(pressed) == (measured is not None) else "disagrees"
                state_counts[key] += 1
            if pressed and measured is not None:
                residual = np.asarray(bounds) - measured
                residuals.append(residual)
                reading["bounds_residual_mm"] = residual.tolist()
            for probe in probes:
                region = probe["bounds_mm"]
                within = (centers[closest] >= region[:2]) & (centers[closest] < region[2:])
                count = int(np.count_nonzero(within.all(axis=1)))
                probe.update(native_firm_tips=count, native_occupied=bool(count))
                key = "agrees" if bool(count) == probe["observed_occupied"] else "disagrees"
                probe_counts[key] += 1
        else:
            probe_counts["unmatched"] += len(probes)
        records.append(reading)
    forces = [r["normal_force_n"] for r in records if "normal_force_n" in r]
    result = dict(matched=len(displacements), unmatched=len(records) - len(displacements),
                  maximum_used_offset_ms=max(displacements, default=None), firm_contact_state=state_counts,
                  paired_bounds=len(residuals),
                  bounds_rmse_mm=np.sqrt(np.mean(np.square(residuals), axis=0)).tolist() if residuals else None,
                  normal_force_n=dict(n=len(forces), minimum=min(forces, default=None), maximum=max(forces, default=None)),
                  frames=records)
    if any(probe_counts.values()):
        result["firm_tip_probe_state"] = probe_counts
    if stiffness is not None:
        result["normal_force_prediction"] = dict(
            pairs=len(force_residuals), bias_n=mean(force_residuals) if force_residuals else None,
            rmse_n=float(np.sqrt(np.mean(np.square(force_residuals)))) if force_residuals else None)
    return result


def fit_normal_force(aligned):
    """Fit one tared elastic coefficient from an aligned development press."""
    poses = {}
    for row in aligned["frames"]:
        if "firm_overlap_mm" in row and "normal_force_n" in row:
            overlap, readings = poses.setdefault(row["native_ms"], (row["firm_overlap_mm"], []))
            readings.append(row["normal_force_n"])
    samples = [(overlap, mean(values)) for overlap, values in poses.values()]
    norm = sum(overlap**2 for overlap, _ in samples)
    product = sum(overlap * force for overlap, force in samples)
    if not np.isfinite([norm, product]).all() or norm <= 0 or product <= 0:
        raise ValueError("a normal-force calibration needs positive force at a paired firm contact")
    stiffness = product / norm
    residual = [stiffness * overlap - force for overlap, force in samples]
    return dict(normal_stiffness_n_per_mm=stiffness, matched_native_poses=len(samples),
                force_readings=sum(len(values) for _, values in poses.values()),
                development_rmse_n=float(np.sqrt(np.mean(np.square(residual)))))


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
    if any("normal_force_prediction" in pull.get("contact", {}) for pull in pulls):
        readings, biases = [], []
        for pull in pulls:
            frames = pull.get("contact", {}).get("frames", [])
            pairs = [row for row in frames if "normal_force_residual_n" in row]
            if pairs:
                readings.append(mean(row["normal_force_n"] for row in pairs))
                biases.append(mean(row["normal_force_residual_n"] for row in pairs))
        summaries["normal_force_n"] = dict(
            n=len(readings), mean_n=mean(readings) if readings else None,
            repeat_sd_n=stdev(readings) if len(readings) > 1 else None,
            mean_residual_n=mean(biases) if biases else None)
    return summaries
