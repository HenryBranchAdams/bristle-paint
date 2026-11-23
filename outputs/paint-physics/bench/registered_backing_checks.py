"""Exercise frozen backing predictions and the masking and timing checks."""

from copy import deepcopy
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import numpy as np

import registered_backing as backing
from score_profile import store
from successive_pull_checks import fixture
from trial_checks import expect_failure, write
import trial_prediction as pred
import trial_score


def setting(x=0.):
    return dict(crop_xywh_mm=[x+4., 5., 4., 3.], dark_reflectance=.053, light_reflectance=.75,
                maximum_offset_s=.01, thickness_tolerance_um=.5, detection_threshold_um=1.,
                minimum_bare_difference=.05)


def make_capture(model, spec, identity, offset=0., masked=False):
    z = model["thickness_um"]
    response = model["coated_difference"].astype(float) / model["bare_difference"]
    # Independent height and luminance readouts with known differences.
    dark_z, light_z = z.copy(), z.copy()
    valid = np.ones(z.shape, bool)
    dark_y = np.full(z.shape, .053)
    bare_light = np.full(z.shape, .75)
    target = response + offset
    if masked:
        light_z[0, :] += 1.5  # The two measured coatings differ.
        dark_z[1, :] += 2.
        light_z[1, :] += 2.   # Equal to each other, thicker than the prediction.
        target[1, :] += .06
        valid[2, :] = False
        bare_light[3, :] = .055  # Too little contrast to measure.
    windows = {key: [spec["model_elapsed_s"]]*2 for key in backing.WINDOWS}
    sample = identity["sample_id"]
    return dict(**identity, **windows, time_origin="end_of_stroke", sampling="cell_area_mean",
                dark_field_id=sample+"-dark", light_field_id=sample+"-light",
                origin_xy_mm=spec["crop_xywh_mm"][:2], pitch_xy_mm=spec["pitch_xy_mm"],
                dark_reflectance=spec["dark_reflectance"],light_reflectance=spec["light_reflectance"],
                dark_valid=valid, light_valid=np.ones(z.shape, bool),
                dark_bare_y=dark_y, light_bare_y=bare_light, dark_coated_y=dark_y,
                light_coated_y=dark_y + target*(bare_light-dark_y),
                dark_thickness_um=dark_z, light_thickness_um=light_z)


def different_pitch():
    spec = backing.settings(dict(setting(), crop_xywh_mm=[0,0,2,1]))
    spec.update(pitch_xy_mm=[1.,1.], time_origin="end_of_stroke", model_elapsed_s=0.)
    model = dict(thickness_um=np.array([[1.,3.]]), bare_difference=np.array([[.4,.8]]),
                 coated_difference=np.array([[.4,.32]]))
    measured = dict(thickness_um=np.array([[1.,2.,3.]]), bare_difference=np.ones((1,3)),
                    coated_difference=np.array([[1.,.6,.4]]))
    expect = dict(sample_id="noninteger-pitch")
    capture = make_capture(measured, spec, expect)
    capture["pitch_xy_mm"] = [2./3, 1.]
    result = backing.compare(spec, model, capture, expect)
    np.testing.assert_allclose(result["both_fields_valid_mm2"],2.)
    np.testing.assert_allclose(result["dark_thickness_um"]["rmse"],0.,atol=1e-12)
    np.testing.assert_allclose(result["backing_visibility_at_matched_model_thickness"]["area_mm2"],2.)
    np.testing.assert_allclose(result["backing_visibility_at_matched_model_thickness"]["rmse"],0.,atol=1e-12)
    capture.update(height_origin_xy_mm=[0.,0.], height_pitch_xy_mm=[1.,1.],
                   dark_height_valid=np.ones((1,2),bool),light_height_valid=np.ones((1,2),bool),
                   dark_thickness_um=model["thickness_um"],light_thickness_um=model["thickness_um"])
    separate = backing.compare(spec,model,capture,expect)
    np.testing.assert_allclose(separate["backing_visibility_at_matched_model_height_profile"]["area_mm2"],2.)
    np.testing.assert_allclose(separate["backing_visibility_at_matched_model_height_profile"]["rmse"],0.,atol=1e-12)
    assert separate["dark_thickness_um"]["rmse"] == 0.
    return result


def height_profile():
    spec = backing.settings(dict(setting(),crop_xywh_mm=[0,0,4,1]))
    spec.update(pitch_xy_mm=[.5,1.],time_origin="end_of_stroke",model_elapsed_s=0.)
    model = dict(thickness_um=np.array([[0.,4.,4.,0.,2.,2.,3.,3.]]),
                 bare_difference=np.ones((1,8)),
                 coated_difference=np.array([[1.,.4,.4,1.,.65,.65,.5,.5]]))
    means = dict(thickness_um=np.array([[2.,2.,2.,3.]]),
                 bare_difference=np.ones((1,4)),coated_difference=np.array([[.7,.85,.65,.5]]))
    expect = dict(sample_id="resolved-height-profile")
    capture = make_capture(means,spec,expect)
    capture.update(pitch_xy_mm=[1.,1.],height_origin_xy_mm=[0.,0.],height_pitch_xy_mm=[.5,1.],
                   dark_thickness_um=model["thickness_um"],
                   light_thickness_um=np.array([[0.,4.,0.,4.,2.,2.,3.,np.nan]]),
                   dark_height_valid=np.ones((1,8),bool),
                   light_height_valid=np.array([[True]*7+[False]]))
    score = backing.compare(spec,model,capture,expect)
    np.testing.assert_allclose(score["both_fields_valid_mm2"],3.)
    np.testing.assert_allclose(score["observed_thickness_matched_mm2"],3.)
    np.testing.assert_allclose(score["height_profile_mismatch_mm2"],1.)
    assert score["observed_below_detection_fraction"]==0.
    assert score["height_scan_below_detection_fraction"]=={"dark":1/3,"light":1/3}
    assert score["some_height_below_detection_despite_detected_average"]=={"dark":2/3,"light":2/3}
    below_mean = backing.compare(dict(spec,detection_threshold_um=2.1),model,capture,expect)
    assert below_mean["observed_below_detection_fraction"] == 1.
    assert below_mean["some_height_above_detection_despite_low_average"]=={"dark":2/3,"light":2/3}
    assert score["dark_thickness_um"]["rmse"]==0.
    assert score["light_thickness_um"]["area_mm2"]==3.5
    for kind in ("observed","model"):
        matched = score[f"backing_visibility_at_matched_{kind}_height_profile"]
        np.testing.assert_allclose([matched["area_mm2"],matched["rmse"]],[2.,0.],rtol=0,atol=1e-12)
    np.testing.assert_allclose(score["backing_visibility_at_matched_model_thickness"]["rmse"],.15/np.sqrt(3))
    expect_failure(lambda:backing.compare(spec,model,dict(capture,height_origin_xy_mm=[.01,0]),expect),
                   "height planes")
    del capture["light_height_valid"]
    expect_failure(lambda:backing.compare(spec,model,capture,expect),"both valid masks together")
    return score


def joined(folder):
    design = fixture(folder)
    unfitted = folder/"plain.zip"
    plain = pred.prediction(folder/"design.json", unfitted)
    design["straight"]["backing"] = setting()
    for seq in design["successive_pulls"][:2]:
        seq["pulls"][0]["backing"] = setting()
    design["crossing"]["landings"][0]["backing"] = setting(15.)
    write(folder/"design.json", design)
    output = folder/"prediction.zip"
    prediction = pred.prediction(folder/"design.json", output)
    assert prediction["engine"] == plain["engine"] and prediction["kernel"] == plain["kernel"]
    assert all(prediction["member_sha256"][name] == sha for name,sha in plain["member_sha256"].items())
    assert len(prediction["member_sha256"]) == len(plain["member_sha256"]) + 4

    straight = prediction["straight"]
    cross = prediction["crossing"]
    scanned = prediction["ground_scans"]
    material = {k:prediction["material"][k] for k in ("brush_id", "paint_lot", "support_id")}
    first = cross["landings"][0]
    assert first["backing"]["revision"] == first["read_revision"] > first["release_revision"]
    assert first["backing"]["model_elapsed_s"] > .5

    def capture(pack, spec, ground, support, **kwargs):
        expected = dict(material, sample_id=spec["sample_id"], ground_scan_id=ground, support_id=support)
        with np.load(io.BytesIO(pack.read(spec["backing"]["member"])), allow_pickle=False) as frozen:
            return make_capture(frozen, spec["backing"], expected, **kwargs)

    def save_capture(row):
        name = row["sample_id"]+".npz"
        np.savez_compressed(folder/name, **row)
        return dict(sample_id=row["sample_id"], registered_backing=name)

    with ZipFile(output) as pack:
        delayed = capture(pack, first, scanned["crossing"], material["support_id"], offset=.025)
        parts = []
        for run, offset in zip(prediction["successive_pulls"][:2], (.02,.06), strict=True):
            chosen = run["pulls"][0]
            case = capture(pack, chosen, run["ground_scan_id"], run["support_id"], offset=offset)
            parts.append({**{k:run[k] for k in ("sample_id","support_id","condition_id","ground_scan_id")},
                          "pulls":[save_capture(case)]})
        altered = capture(pack, straight, scanned["straight"], material["support_id"], offset=.04, masked=True)
    obs = dict(format="flat-brush-observations/1", material=prediction["material"],
               straight=save_capture(altered), successive_pulls=parts,
               crossing=dict(sample_id=cross["sample_id"], landings=[dict(stage="first", **save_capture(delayed))]))
    path = folder/"observations.json"
    write(path, obs)
    result = trial_score.score(output, path)
    principal = result["straight"]["registered_backing"]
    height, width = altered["dark_valid"].shape
    pitch = straight["backing"]["pitch_xy_mm"][0]
    row_area = width*pitch**2
    assert principal["time_paired"]
    np.testing.assert_allclose(principal["both_fields_valid_mm2"], (height-1)*row_area)
    np.testing.assert_allclose(principal["observed_thickness_matched_mm2"], (height-2)*row_area)
    np.testing.assert_allclose(principal["backing_visibility"]["area_mm2"], (height-3)*row_area)
    fit = principal["backing_visibility_at_matched_model_thickness"]
    np.testing.assert_allclose(fit["area_mm2"], (height-4)*row_area)
    np.testing.assert_allclose([fit["bias"],fit["rmse"]],[-.04,.04])
    np.testing.assert_allclose(principal["dark_thickness_um"]["rmse"],2./np.sqrt(height-1))
    np.testing.assert_allclose(principal["backing_visibility"]["rmse"],
                               np.sqrt((.10**2+(height-4)*.04**2)/(height-3)))
    receiver = result["crossing"]["landings"][0]["registered_backing"]
    assert receiver["time_paired"]
    np.testing.assert_allclose(receiver["backing_visibility"]["bias"],-.025)
    repeat, = result["successive_pulls"]["repeat_backing"]
    figures, = repeat["pulls"][0]
    values = [r["pulls"][0]["registered_backing"]["backing_visibility"]["mean_observed"]
              for r in result["successive_pulls"]["runs"][:2]]
    assert figures["n"] == 2 and figures["sample_ids"] == ["first-mark-1", "repeat-mark-1"]
    np.testing.assert_allclose(figures["repeat_sd_backing_visibility"],abs(values[1]-values[0])/np.sqrt(2))
    changed = deepcopy(delayed)
    at = receiver["model_elapsed_s"]
    changed["light_optics_window_s"] = [at,at+.03]
    save_capture(changed)
    timing = trial_score.score(output,path)["crossing"]["landings"][0]["registered_backing"]
    assert not timing["time_paired"] and "backing_visibility" not in timing
    save_capture(delayed)
    expect_failure(lambda:trial_score.score(unfitted,path),"freeze the backing comparison")

    shifted = dict(altered, origin_xy_mm=np.array(altered["origin_xy_mm"])+[.2,0])
    save_capture(shifted)
    expect_failure(lambda:trial_score.score(output,path),"frozen physical crop")
    save_capture(altered)
    tampered = folder/"tampered.zip"
    with ZipFile(output) as original, ZipFile(tampered, "w") as modified:
        for name in original.namelist():
            modified.writestr(name, b"changed" if name==straight["backing"]["member"] else original.read(name))
    expect_failure(lambda:trial_score.score(tampered,path),"changed")
    return dict(kernel=prediction["kernel"], preserved_material_receipts=len(plain["member_sha256"]),
                straight=principal, delayed_first_print=receiver, late_capture=timing, repeat=repeat)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory() as directory:
        result = dict(noninteger_pitch=different_pitch(), separate_height_grid=height_profile(),
                      joined=joined(Path(directory)))
    store(args.output, result)
