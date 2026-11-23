"""Compare co-registered wet thickness and diffuse backing visibility."""

import math
from statistics import mean, stdev

import numpy as np

from contact_trials import real
from crossing_relief import cell_edges, rectangle, shared_band


BACKINGS = ("dark", "light")
WINDOWS = tuple(f"{arm}_{read}_window_s" for arm in BACKINGS for read in ("height", "optics"))


def settings(spec):
    keys = {"crop_xywh_mm", "dark_reflectance", "light_reflectance", "maximum_offset_s",
            "thickness_tolerance_um", "detection_threshold_um", "minimum_bare_difference"}
    if not isinstance(spec, dict) or spec.keys() != keys:
        raise ValueError("backing needs crop, neutral reflectances, time and thickness tolerances, detection threshold and minimum bare contrast")
    crop = rectangle(spec["crop_xywh_mm"], "backing crop")
    result = {key: real(value, key) for key, value in spec.items() if key != "crop_xywh_mm"}
    if not 0 <= result["dark_reflectance"] < result["light_reflectance"] <= 1:
        raise ValueError("choose distinct dark and light neutral backing reflectances")
    if min(result[key] for key in ("maximum_offset_s", "thickness_tolerance_um", "detection_threshold_um")) < 0:
        raise ValueError("use nonnegative timing and thickness tolerances")
    if not 0 < result["minimum_bare_difference"] < 1:
        raise ValueError("choose a positive minimum bare luminance difference below one")
    return dict(crop_xywh_mm=crop, **result)


def freeze(study, brush, revision, revision_id, crop, spec, elapsed, pitch, depth, path):
    # Supplying a light makes the existing paired replay use the diffuse
    # albedo in both views. The light is ignored when rendering albedo.
    from backings import luminance, observe

    diffuse = dict(azimuth_deg=0., elevation_deg=90., ambient=1.)
    view = dict(study, canvas=dict(study["canvas"], light=diffuse))
    pair = observe(view, revision, crop, spec["dark_reflectance"], spec["light_reflectance"])
    shape = (crop[3], crop[2])
    amount = np.asarray(brush.surface("amount", crop))
    np.testing.assert_array_equal(pair["amount"], amount)
    np.testing.assert_array_equal(pair["donor"], brush.surface("tracer", crop))
    dark, light = (pair["arms"][arm] for arm in BACKINGS)

    def difference(name):
        return (np.asarray(luminance(light[name])) - np.asarray(luminance(dark[name]))).reshape(shape)

    np.savez_compressed(path, thickness_um=(amount.astype(float)*depth).reshape(shape),
                        bare_difference=difference("bare"), coated_difference=difference("coated"))
    return dict(**spec, time_origin="end_of_stroke", model_elapsed_s=elapsed, revision=revision,
                revision_id=revision_id, pitch_xy_mm=[pitch, pitch], member=path.name,
                material_sha256=pair["state"],
                rendered_srgb_codes=[pair["arms"][arm]["code"] for arm in BACKINGS])


def scalar(record, name):
    value = np.asarray(record[name])
    if value.shape != () or value.dtype.kind not in "iuf":
        raise ValueError(f"expected a numeric scalar for {name}")
    return real(value.item(), name)


def vector(record, name, nonnegative=False):
    value = np.asarray(record[name])
    if value.shape != (2,) or value.dtype.kind not in "iuf" or not np.isfinite(value).all():
        raise ValueError(f"expected two finite numbers for {name}")
    if nonnegative and (value < 0).any():
        raise ValueError(f"expected nonnegative values for {name}")
    return value.astype(float)


def error_stats(observed, predicted, weights):
    area = float(weights.sum())
    if area == 0:
        return dict(area_mm2=0., mean_observed=None, mean_predicted=None, bias=None, rmse=None)
    error = predicted - observed
    return dict(area_mm2=area, mean_observed=float(np.average(observed, weights=weights)),
                mean_predicted=float(np.average(predicted, weights=weights)),
                bias=float(np.average(error, weights=weights)),
                rmse=math.sqrt(float(np.average(error**2, weights=weights))))


def capture_fields(capture, valid_key, names):
    shape = None
    fields = {}
    for arm in BACKINGS:
        mask = capture[f"{arm}_{valid_key}"]
        if mask.ndim != 2 or not mask.size or mask.dtype != np.bool_ or (shape is not None and mask.shape != shape):
            raise ValueError(f"both backings need {valid_key} masks on the same nonempty registered raster")
        shape = mask.shape
        planes = {"valid": mask}
        for name in names:
            field = capture[f"{arm}_{name}"]
            if field.shape != shape or field.dtype.kind not in "iuf" or not np.isfinite(field[mask]).all():
                raise ValueError(f"{arm} {name} needs finite readings at the valid registered sites")
            if name != "thickness_um" and np.any((field[mask] < 0) | (field[mask] > 1)):
                raise ValueError("diffuse luminance must be linear and between zero and one")
            planes[name] = np.where(mask, field, np.nan)
        fields[arm] = planes
    return shape, fields


def area_projection(bounds, source, detector):
    mod, obs, overlap = shared_band(bounds, cell_edges(*source), cell_edges(*detector))

    def integrate(field):
        out = np.zeros(detector[2])
        np.add.at(out, obs, field[mod] * overlap)
        return out

    return integrate


def project(frozen, bounds, model_pitch, origin, pitch, shape):
    """Integrate the native material and linear reflectance onto detector cells."""
    model_z = frozen["thickness_um"]
    integrate = area_projection(bounds, (bounds[:2], model_pitch, model_z.shape), (origin, pitch, shape))
    area = integrate(np.ones(model_z.shape))

    def average(native):
        return integrate(native) / area

    bare = average(frozen["bare_difference"])
    visibility = np.full(shape, np.nan)
    np.divide(average(frozen["coated_difference"]), bare, where=bare > 0, out=visibility)
    return area, average(model_z), average(model_z == 0), visibility


def match_grid(bounds, origin, pitch, shape, name):
    if (pitch <= 0).any() or not np.allclose([*origin, *([shape[1], shape[0]]*pitch)], bounds, atol=1e-9, rtol=0.):
        raise ValueError(f"register the measured {name} planes to the frozen physical crop")


def complete_area(covered, total):
    return (total > 0) & np.isclose(covered, total, rtol=1e-8, atol=0.)


def project_height_scans(frozen, spec, grids, fields, area):
    """Score each scan on its own grid, then integrate valid heights onto the color detector."""
    bounds = spec["crop_xywh_mm"]
    height_grid, optical_grid = grids
    shape = height_grid[2]
    model = frozen["thickness_um"]
    native_to_scan = area_projection(bounds, (bounds[:2], spec["pitch_xy_mm"], model.shape), height_grid)
    model_area = native_to_scan(np.ones(model.shape))
    model_height = native_to_scan(model) / model_area
    onto_color = area_projection(bounds, height_grid, optical_grid)
    detected = {}
    optical_heights = []
    scores = {}
    condition = []
    cutoff, tolerance = spec["detection_threshold_um"], spec["thickness_tolerance_um"]
    for arm in BACKINGS:
        valid, measured = (fields[arm][k] for k in ("valid", "thickness_um"))
        height = np.full_like(area, np.nan)
        covered = onto_color(valid)
        np.divide(onto_color(np.where(valid, measured, 0.)), covered,
                  where=complete_area(covered, area), out=height)
        optical_heights.append(height)
        weights = model_area[valid]
        scores[f"{arm}_thickness_um"] = error_stats(measured[valid], model_height[valid], weights)
        below = valid & (measured <= cutoff)
        detected[arm] = onto_color(below)
        condition.append(valid & (np.abs(measured - model_height) <= tolerance))
    dark, light = (fields[arm] for arm in BACKINGS)
    both = dark["valid"] & light["valid"]
    observed_profile = both & (np.abs(dark["thickness_um"] - light["thickness_um"]) <= tolerance)
    return optical_heights, scores, detected, {
        "observed": complete_area(onto_color(observed_profile), area),
        "model": complete_area(onto_color(observed_profile & condition[0] & condition[1]), area),
    }


def compare(spec, frozen, capture, expected):
    for key, wanted in dict(**expected, time_origin=spec["time_origin"]).items():
        item = np.asarray(capture[key])
        if item.ndim or item.dtype.kind != "U" or item.item() != wanted:
            raise ValueError(f"observed backing {key} disagrees with the frozen specimen")
    field_ids = []
    for arm in BACKINGS:
        item = np.asarray(capture[f"{arm}_field_id"])
        if item.ndim or item.dtype.kind != "U" or not item.item().strip():
            raise ValueError("identify the physical ground field for each backing")
        field_ids.append(item.item())
        name = f"{arm}_reflectance"
        if not math.isclose(scalar(capture, name), spec[name], abs_tol=1e-8, rel_tol=0.):
            raise ValueError("use the frozen nominal backing reflectances")
    if len(set(field_ids)) != 2:
        raise ValueError("identify two distinct measured backing fields")

    bounds = spec["crop_xywh_mm"]
    basis = np.asarray(capture["sampling"])
    if basis.ndim or basis.dtype.kind != "U" or basis.item() != "cell_area_mean":
        raise ValueError("use registered cell-area means for height and linear luminance")
    origin = vector(capture, "origin_xy_mm")
    pitch = vector(capture, "pitch_xy_mm")
    height_keys = {"height_origin_xy_mm", "height_pitch_xy_mm", "dark_height_valid", "light_height_valid"}
    distinct = height_keys.intersection(capture)
    if distinct and distinct != height_keys:
        raise ValueError("supply the height scan origin, pitch and both valid masks together")
    names = ("bare_y", "coated_y") if distinct else ("thickness_um", "bare_y", "coated_y")
    shape, fields = capture_fields(capture, "valid", names)
    match_grid(bounds, origin, pitch, shape, "backing")
    if distinct:
        height_origin = vector(capture, "height_origin_xy_mm")
        height_pitch = vector(capture, "height_pitch_xy_mm")
        height_shape, heights = capture_fields(capture, "height_valid", ("thickness_um",))
        match_grid(bounds, height_origin, height_pitch, height_shape, "height")
    at = spec["model_elapsed_s"]
    windows = {key: vector(capture, key, nonnegative=True) for key in WINDOWS}
    if any(start > end for start, end in windows.values()):
        raise ValueError("give ordered acquisition windows since stroke release")
    maximum_offset = max(float(np.max(np.abs(window-at))) for window in windows.values())
    result = dict(crop_xywh_mm=bounds, model_elapsed_s=at, observation_pitch_xy_mm=pitch.tolist(),
                  capture_windows_s={key: t.tolist() for key, t in windows.items()},
                  maximum_used_offset_s=maximum_offset,
                  time_paired=maximum_offset <= spec["maximum_offset_s"],
                  dark_field_id=field_ids[0], light_field_id=field_ids[1],
                  thickness_tolerance_um=spec["thickness_tolerance_um"],
                  detection_threshold_um=spec["detection_threshold_um"],
                  minimum_bare_difference=spec["minimum_bare_difference"],
                  maximum_offset_s=spec["maximum_offset_s"],
                  dark_reflectance=spec["dark_reflectance"], light_reflectance=spec["light_reflectance"])
    if distinct:
        result["height_scan_pitch_xy_mm"] = height_pitch.tolist()
    if not result["time_paired"]:
        return result

    area, height, native_gap, visibility = project(frozen, bounds, spec["pitch_xy_mm"], origin, pitch, shape)
    dark, light = (fields[arm] for arm in BACKINGS)
    valid = dark["valid"] & light["valid"]
    if distinct:
        projected, height_scores, below_area, profiles = project_height_scans(
            frozen, spec, ((height_origin, height_pitch, height_shape), (origin, pitch, shape)), heights, area)
        lab_dark, lab_light = projected
        valid &= np.isfinite(lab_dark) & np.isfinite(lab_light)
    else:
        lab_dark, lab_light = dark["thickness_um"], light["thickness_um"]
    tolerance = spec["thickness_tolerance_um"]
    measured_matched = valid & (np.abs(lab_light-lab_dark) <= tolerance)
    observed_thickness = .5*(lab_dark+lab_light)
    bare = light["bare_y"] - dark["bare_y"]
    optical = measured_matched & (bare >= spec["minimum_bare_difference"]) & np.isfinite(visibility)
    remaining = np.full_like(bare, np.nan)
    remaining[optical] = (light["coated_y"][optical] - dark["coated_y"][optical])/bare[optical]
    same_thickness = (optical & (np.abs(height-lab_dark) <= tolerance) &
                      (np.abs(height-lab_light) <= tolerance))
    cutoff = spec["detection_threshold_um"]
    observed_below_detection = (lab_dark <= cutoff) & (lab_light <= cutoff)

    def measure(mask, observed, predicted):
        return error_stats(observed[mask], predicted[mask], area[mask])

    def fraction(region, condition):
        return float(area[region & condition].sum()/area[region].sum()) if region.any() else None

    if not distinct:
        height_scores = {f"{arm}_thickness_um": measure(fields[arm]["valid"], fields[arm]["thickness_um"], height)
                         for arm in BACKINGS}
    result.update(crop_area_mm2=float(area.sum()), both_fields_valid_mm2=float(area[valid].sum()),
                  observed_thickness_matched_mm2=float(area[measured_matched].sum()),
                  **height_scores,
                  model_exact_gap_fraction=float(np.average(native_gap[measured_matched], weights=area[measured_matched]))
                      if measured_matched.any() else None,
                  model_below_detection_fraction=fraction(measured_matched, height <= cutoff),
                  observed_below_detection_fraction=fraction(measured_matched, observed_below_detection),
                  observed_disagree_on_detection_fraction=fraction(
                      measured_matched, (lab_dark <= cutoff) != (lab_light <= cutoff)),
                  thickness_um=measure(measured_matched, observed_thickness, height),
                  backing_visibility=measure(optical, remaining, visibility),
                  backing_visibility_at_matched_model_thickness=measure(same_thickness, remaining, visibility))
    if distinct:
        result["height_profile_mismatch_mm2"] = float(area[measured_matched & ~profiles["observed"]].sum())
        result["backing_visibility_at_matched_observed_height_profile"] = measure(
            optical & profiles["observed"], remaining, visibility)
        result["backing_visibility_at_matched_model_height_profile"] = measure(
            same_thickness & profiles["model"], remaining, visibility)
        result["some_height_below_detection_despite_detected_average"] = {
            arm: fraction(measured_matched, (scanned > cutoff) & (below_area[arm] > 1e-8*area))
            for arm, scanned in zip(BACKINGS, (lab_dark, lab_light), strict=True)
        }
        result["some_height_above_detection_despite_low_average"] = {
            arm: fraction(measured_matched, (scanned <= cutoff) & (below_area[arm] < (1.-1e-8)*area))
            for arm, scanned in zip(BACKINGS, (lab_dark, lab_light), strict=True)
        }
        matched_area = area[measured_matched].sum()
        result["height_scan_below_detection_fraction"] = {
            arm: float(below_area[arm][measured_matched].sum() / matched_area) if matched_area else None
            for arm in BACKINGS
        }
    return result


def repeats(pulls):
    groups = {}
    for pull in pulls:
        row = pull.get("registered_backing", {})
        stats = row.get("backing_visibility", {})
        if not stats.get("area_mm2") or not math.isclose(stats["area_mm2"], row["crop_area_mm2"], abs_tol=1e-9):
            continue
        key = (tuple(row["crop_xywh_mm"]), tuple(row["observation_pitch_xy_mm"]), *(row[name] for name in (
            "model_elapsed_s", "maximum_offset_s", "thickness_tolerance_um", "detection_threshold_um",
            "minimum_bare_difference", "dark_reflectance", "light_reflectance")),
               tuple(row.get("height_scan_pitch_xy_mm", ())))
        groups.setdefault(key, []).append((pull["sample_id"], row))
    results = []
    for key, samples in groups.items():
        field_ids = [row[name] for _, row in samples for name in ("dark_field_id", "light_field_id")]
        if len(set(field_ids)) != len(field_ids):
            raise ValueError("use independent physical backing fields across repeats")
        values = [row["backing_visibility"]["mean_observed"] for _, row in samples]
        thickness = [row["thickness_um"]["mean_observed"] for _, row in samples]
        summary = dict(crop_xywh_mm=key[0], observation_pitch_xy_mm=key[1], elapsed_s=key[2],
                            sample_ids=[sample for sample, _ in samples],
                            n=len(values), mean_backing_visibility=mean(values),
                            repeat_sd_backing_visibility=stdev(values) if len(values) > 1 else None,
                            mean_thickness_um=mean(thickness),
                            repeat_sd_thickness_um=stdev(thickness) if len(thickness) > 1 else None)
        if key[-1]:
            summary["height_scan_pitch_xy_mm"] = key[-1]
        results.append(summary)
    return results
