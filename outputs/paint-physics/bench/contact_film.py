"""Relate a timed firm-tip view to wet film sampled at the same canvas sites."""

from collections import Counter

from contact_trials import real, rectangle


def freeze(raw, contact, crop, pitch_mm, stroke_end_ms):
    if not contact or not contact.get("include_firm_centers"):
        raise ValueError("contact_film needs a contact trace with include_firm_centers")
    required = {"detection_um", "body_um", "release_window_s", "sites"}
    if not isinstance(raw, dict) or set(raw) - {"height_uncertainty_um"} != required:
        raise ValueError("contact_film needs detection_um, body_um, release_window_s and sites")
    detection = real(raw["detection_um"], "detection_um")
    body = real(raw["body_um"], "body_um")
    if not 0 < detection < body:
        raise ValueError("contact_film needs positive detection below the body threshold")
    uncertainty = {}
    if "height_uncertainty_um" in raw:
        bound = real(raw["height_uncertainty_um"], "height_uncertainty_um")
        if bound < 0:
            raise ValueError("contact_film height uncertainty must be nonnegative")
        uncertainty["height_uncertainty_um"] = bound
    window = raw["release_window_s"]
    if not isinstance(window, list) or len(window) != 2:
        raise ValueError("give two times for the contact_film release window")
    start, end = [real(t, "release_window_s") for t in window]
    if not 0 <= start <= end:
        raise ValueError("contact_film needs an ordered post-release acquisition window")
    x, y, w, h = crop
    left, top, right, bottom = [v * pitch_mm for v in (x, y, x + w, y + h)]
    samples = raw["sites"]
    if not isinstance(samples, list) or not samples:
        raise ValueError("give the sites to compare in contact_film")
    ids, sites = set(), []
    for sample in samples:
        if not isinstance(sample, dict) or set(sample) != {"id", "stroke_ms", "bounds_mm"}:
            raise ValueError("a contact_film site needs id, stroke_ms and bounds_mm")
        name, time = sample["id"], real(sample["stroke_ms"], "stroke_ms")
        if not isinstance(name, str) or not name.strip() or name in ids:
            raise ValueError("give each contact_film site a distinct ID")
        x0, y0, x1, y1 = rectangle(sample["bounds_mm"], "contact_film site")
        if not (left - 1e-8 <= x0 < x1 <= right + 1e-8 and top - 1e-8 <= y0 < y1 <= bottom + 1e-8):
            raise ValueError("each contact_film site must have positive area within the frozen coupon")
        if not 0 <= time <= stroke_end_ms:
            raise ValueError("contact_film site time must be within the stroke")
        sites.append(dict(id=name, stroke_ms=time, bounds_mm=[x0, y0, x1, y1]))
        ids.add(name)
    return dict(detection_um=detection, body_um=body, release_window_s=[start, end], sites=sites,
                contact_tolerance_ms=contact["maximum_offset_ms"], **uncertainty)


def film_band(height, detection, body):
    if height < detection:
        return "below_detection"
    if height < body:
        return "thin_film"
    return "body"


def film_interval(low, high, limits):
    first, last = film_band(low, *limits), film_band(high, *limits)
    return first if first == last else "crosses_band"


def score(settings, contact, profiles):
    start, end = settings["release_window_s"]
    limits = settings["detection_um"], settings["body_um"]
    frames = contact["frames"] if contact is not None else []
    uncertainty = settings.get("height_uncertainty_um")
    results = []
    for site in settings["sites"]:
        x0, y0, x1, y1 = site["bounds_mm"]
        views = [
            (abs(frame["stroke_ms"] - site["stroke_ms"]), frame, probe)
            for frame in frames for probe in frame.get("firm_tip_probes", [])
            if probe["bounds_mm"] == site["bounds_mm"]
            and abs(frame["stroke_ms"] - site["stroke_ms"]) <= settings["contact_tolerance_ms"]
        ]
        reading = None
        if views:
            if len({frame["stroke_ms"] for _, frame, _ in views}) != len(views):
                raise ValueError("give at most one contact probe for each joined site in a frame")
            _, frame, probe = min(views, key=lambda view: view[0])
            reading = dict(observed_occupied=probe["observed_occupied"], observed_stroke_ms=frame["stroke_ms"],
                           native_occupied=probe.get("native_occupied"), native_stroke_ms=frame.get("native_ms"))
        observed, native, bounded = Counter(), Counter(), Counter()
        excluded = 0
        for origin, pitch, samples in profiles:
            for sample in samples:
                x = origin[0] + sample["x_mm"] + .5 * pitch[0]
                y = origin[1] + (sample["row"] + .5) * pitch[1]
                if not (x0 <= x < x1 and y0 <= y < y1):
                    continue
                if "start_s" not in sample or not start <= sample["start_s"] <= sample["end_s"] <= end:
                    excluded += 1
                    continue
                height = real(sample["measured_um"], "observed film height")
                observed[film_band(height, *limits)] += 1
                if uncertainty is not None:
                    bounded[film_interval(height - uncertainty, height + uncertainty, limits)] += 1
                if "model_low_um" not in sample:
                    native["unscored"] += 1
                    continue
                native[film_interval(sample["model_low_um"], sample["model_high_um"], limits)] += 1
        result = dict(**site, contact=reading, observed_film=dict(observed),
                      native_film=dict(native), samples_outside_acquisition_window=excluded)
        if uncertainty is not None:
            result.update(height_uncertainty_um=uncertainty, observed_film_with_uncertainty=dict(bounded))
        results.append(result)
    return results
