"""Compare signed wet relief ahead of and beside a moving brush."""
import numpy as np

from contact_trials import real


MEMBER = "crossing-relief.npz"
BANDS = ("front", "left", "right")


def rectangle(values, name):
    if not isinstance(values, list) or len(values) != 4:
        raise ValueError(f"give [x, y, width, height] in mm for {name}")
    x, y, w, h = [real(v, name) for v in values]
    if w <= 0 or h <= 0:
        raise ValueError(f"{name} needs positive dimensions")
    return x, y, w, h


def settings(spec, duration_ms):
    if not isinstance(spec, dict) or set(spec) != {"crop_xywh_mm", "bands_xywh_mm", "stroke_ms", "maximum_offset_ms"}:
        raise ValueError("crossing relief needs a crop, three bands, a stroke time and a timing tolerance")
    x, y, w, h = rectangle(spec["crop_xywh_mm"], "relief crop")
    bands = spec["bands_xywh_mm"]
    if not isinstance(bands, dict) or set(bands) != set(BANDS):
        raise ValueError("register the front, left and right relief bands")
    for name in BANDS:
        bx, by, bw, bh = rectangle(bands[name], name)
        if bx < x or by < y or bx+bw > x+w+1e-9 or by+bh > y+h+1e-9:
            raise ValueError("relief bands must lie inside the frozen crop")
    t = real(spec["stroke_ms"], "stroke_ms")
    tolerance = real(spec["maximum_offset_ms"], "maximum_offset_ms")
    if not .1 <= t < duration_ms or tolerance < 0:
        raise ValueError("sample relief during the crossing with a nonnegative timing tolerance")
    return dict(spec)


def freeze(brush, action, crop, pitch, paint_unit_um, spec, path):
    from engine import TRANSFER_FLOATS, TRANSFER_INTS, TRANSFER_KINDS

    x, y, w, h = crop
    duration = action["points"][-1][0]
    target = spec["stroke_ms"]
    dtype = np.dtype([(name, "=f8") for name in TRANSFER_FLOATS] +
                     [(name, "=i4") for name in TRANSFER_INTS])
    pickup = TRANSFER_KINDS.index("pickup")
    exchange = np.zeros((2, h*w))
    sampled_ms = None
    change = None

    def material():
        return np.stack([brush.surface(name, crop) for name in ("amount", "tracer")]).astype(float).reshape(2, h, w)

    before = material()

    def observe(ms):
        nonlocal sampled_ms, change
        if sampled_ms is None and ms >= target:
            sampled_ms = ms
            change = (material() - before) * paint_unit_um

    def collect(block):
        events = np.frombuffer(block, dtype)
        # Before the observer fires the buffer can include the pose it will
        # sample. Later buffers may contain transfers beyond that pose.
        if sampled_ms is not None:
            events = events[events["ms"] <= sampled_ms]
        cells = (events["y"]-y)*w + events["x"]-x
        sign = np.where(events["kind"] == pickup, -1, 1)
        depth = brush.pixels_per_unit**2 * paint_unit_um
        for row, field in zip(exchange, ("volume", "donor")):
            np.add.at(row, cells, events[field] * sign * depth)

    brush.apply(action, observer=observe, interval_ms=target, transfer_sink=collect, transfer_crop=crop)
    if sampled_ms is None or sampled_ms >= duration:
        raise ValueError("no native pose sampled before the end of the crossing")
    np.savez_compressed(path, height_change_um=change, brush_exchange_um=exchange.reshape(2, h, w))
    return dict(**spec, model_stroke_ms=sampled_ms, origin_xy_mm=[x*pitch, y*pitch], pitch_xy_mm=[pitch, pitch],
                residual_basis="pressure_and_rest" if "leveling" in brush.config else "pressure")


def cell_edges(origin, pitch, shape):
    return [start + step*np.arange(n+1) for start, step, n in zip(origin, pitch, shape[::-1])]


def shared_axis(start, width, first, second):
    low = max(start, first[0], second[0])
    high = min(start+width, first[-1], second[-1])
    if high <= low:
        return np.empty(0, int), np.empty(0, int), np.empty(0)
    edges = np.union1d(first[(first > low) & (first < high)], second[(second > low) & (second < high)])
    edges = np.r_[low, edges, high]
    left = edges[:-1]
    return np.searchsorted(first, left, side="right")-1, np.searchsorted(second, left, side="right")-1, np.diff(edges)


def shared_band(band, native_edges, measured_edges):
    x, y, w, h = band
    model_x, scan_x, dx = shared_axis(x, w, native_edges[0], measured_edges[0])
    model_y, scan_y, dy = shared_axis(y, h, native_edges[1], measured_edges[1])
    return np.ix_(model_y, model_x), np.ix_(scan_y, scan_x), dy[:, None]*dx


def compare(spec, frozen, capture, observation_path):
    change, donor_change = frozen["height_change_um"]
    exchange, donor_exchange = frozen["brush_exchange_um"]
    residual = change-exchange
    donor_residual = donor_change-donor_exchange
    model_edges = cell_edges(spec["origin_xy_mm"], spec["pitch_xy_mm"], change.shape)
    result = dict(model_stroke_ms=spec["model_stroke_ms"], residual_basis=spec["residual_basis"], bands={})
    measured_edges = None
    support_motion = None
    if capture:
        times = capture["capture_ms"]
        if not isinstance(times, list) or len(times) != 2:
            raise ValueError("report the relief acquisition start and end in stroke milliseconds")
        lo, hi = [real(v, "capture_ms") for v in times]
        if not 0 <= lo <= hi:
            raise ValueError("relief acquisition times must be ordered and nonnegative")
        offset = max(abs(v-spec["model_stroke_ms"]) for v in (lo, hi))
        result.update(capture_ms=times, maximum_used_offset_ms=offset, paired=offset <= spec["maximum_offset_ms"])
        with np.load(observation_path(capture["file"]), allow_pickle=False) as scan:
            observed, valid = scan["height_change_um"], scan["valid"]
            origin, pitch = scan["origin_xy_mm"], scan["pitch_xy_mm"]
            if ("support_motion_um" in scan) != ("support_valid" in scan):
                raise ValueError("provide support_motion_um and support_valid together")
            if "support_motion_um" in scan:
                support_motion, support_valid = scan["support_motion_um"], scan["support_valid"]
        if (observed.ndim != 2 or not observed.size or observed.dtype.kind not in "fiu" or
                valid.shape != observed.shape or valid.dtype != bool or
                not np.isfinite(observed[valid]).all()):
            raise ValueError("the registered scan needs signed heights and a matching valid mask")
        if origin.shape != (2,) or pitch.shape != (2,) or not np.isfinite([origin, pitch]).all() or np.any(pitch <= 0):
            raise ValueError("register the crossing scan's origin and positive pitches in mm")
        if support_motion is not None:
            if (support_motion.shape != observed.shape or support_motion.dtype.kind not in "fiu" or
                    support_valid.shape != observed.shape or support_valid.dtype != bool or
                    not np.isfinite(support_motion[support_valid]).all()):
                raise ValueError("the registered support motion needs signed heights and a matching valid mask")
            valid = valid & support_valid
        if result["paired"]:
            measured_edges = cell_edges(origin, pitch, observed.shape)

    for name in BANDS:
        band = spec["bands_xywh_mm"][name]
        native, _, area = shared_band(band, model_edges, model_edges)
        volume = area / 1000
        prediction = dict(total_mm3=float(np.sum(change[native]*volume)),
                          brush_exchange_mm3=float(np.sum(exchange[native]*volume)),
                          displacement_mm3=float(np.sum(residual[native]*volume)),
                          tagged_displacement_mm3=float(np.sum(donor_residual[native]*volume)))
        region = dict(area_mm2=float(area.sum()), predicted=prediction, compared=None)
        if measured_edges is not None:
            native, scan, area = shared_band(band, model_edges, measured_edges)
            mask = valid[scan]
            if mask.any():
                volumes = area[mask] / 1000
                surface = float(np.sum(observed[scan][mask]*volumes))
                predicted = float(np.sum(change[native][mask]*volumes))
                compared = dict(area_mm2=float(area[mask].sum()), measured_mm3=surface, predicted_mm3=predicted)
                if support_motion is not None:
                    motion = float(np.sum(support_motion[scan][mask]*volumes))
                    compared.update(raw_surface_mm3=surface, support_motion_mm3=motion, measured_mm3=surface-motion)
                compared["residual_mm3"] = predicted-compared["measured_mm3"]
                region["compared"] = compared
        result["bands"][name] = region
    return result
