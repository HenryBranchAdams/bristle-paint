"""Check continuous weighed pulls, timed contacts and repeat scoring on manufactured coupons."""
from copy import deepcopy
import io
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import numpy as np

import capture_pair
import trial_prediction as pred
import trial_score
from trial_checks import coupons, expect_failure, studies, write


def weighed(study):
    study["pose_sampling"]="contact_clock"
    study["canvas"]["ground_map"].update(tuft_surface="firm_at_touchdown",tip_transfer="local_relief",
                                         surface_response="local_relief")
    study["wet_rework"]=dict(full_contact_depth=.75,pickup_layers="workable",squeeze_depth=.25,
                             squeeze_routing="pressure",pressure_solver="fast")
    for action in study["actions"]:
        if action["op"]=="load":
            action["mass_mg"]=5.*action.pop("amount")
    return study


def pack_smooth(folder, study, ground, scan):
    source=folder/"unpacked.json"
    heights=folder/"smooth.npy"
    output=folder/"control.json"
    write(source,study)
    np.save(heights,ground)
    packer=pred.OUTPUTS/"flat-oil-ground/bench/pack_ground.py"
    subprocess.run([sys.executable,str(packer),str(source),str(heights),str(output),
                    "--current","--sample-id",scan,"--pitch-mm",".2",".2","--mm-per-unit",".2",
                    "--datum-um","0","--full-indent-um","500","--paint-unit-um","40"],check=True)
    expected=study["canvas"]["ground_map"]
    actual=json.loads(output.read_bytes())["canvas"]["ground_map"]
    assert actual["height_um_f32le"]!=expected["height_um_f32le"]
    assert all(actual[k]==expected[k] for k in ("contact_sampling","tuft_surface","tip_transfer","surface_response"))
    heights.unlink()


def fixture(folder):
    design=studies(folder)
    material=design["material"]
    design["engine_release"]=pred.ACTIVE_RELEASE
    design["crossing"]["record_inventory"] = True
    design["reservoir_calibration"]=dict(sample_id="capacity-weighing",brush_id=material["brush_id"],
                                        paint_lot=material["paint_lot"],tare_mg=100.,charged_mg=105.)
    design["calibration"].update(fixed_depth_um=40.,depth_reference_id="independent-depth-reference")
    del design["calibration"]["depth_bounds_um"]
    for name in ("development","straight","crossing"):
        path=folder/f"{name}.json"
        write(path,weighed(json.loads(path.read_bytes())))

    series=[]
    row_shape=(75,225)
    y,x=np.indices(row_shape)
    rough=8*np.sin(y/4)*np.cos(x/3)
    smooth=np.zeros(row_shape)
    for name,support,ground in (("first","prepared",rough),("repeat","prepared",rough[::-1]),("control","smooth",smooth)):
        scan=f"registered-ground-{name}"
        actions=[coupons.load(.42,0),coupons.pull(y=37.5,pressure=.58),dict(op="wait",seconds=.23),
                 coupons.pull(84,141,pressure=.58),coupons.pull(159,216,pressure=.58)]
        study=coupons.document(rough if name=="control" else ground,scan,1,actions,width=row_shape[1])
        study["footprint"]="cell_integral"
        study["canvas"]["ground_map"]["contact_sampling"]="source_area"
        study=weighed(study)
        if name=="control":
            pack_smooth(folder,study,ground,scan)
        else:
            write(folder/f"{name}.json",study)
        pulls=[]
        for i,rev in enumerate((2,4,5)):
            left=i*15
            pulls.append(dict(sample_id=f"{name}-mark-{i+1}",release_revision=rev,
                              coupon_xywh_mm=[left,0,15,15],width=design["straight"]["width"],
                              times_since_release_s=[0.] if i<2 else [0.,.11,.33]))
        if name == "repeat":
            pulls[1]["width"] = dict(pulls[1]["width"], start_xy_mm=[1.6,6.5], end_xy_mm=[13.6,6.5])
        pulls[0]["contact_trace"] = dict(sample_ms=8., maximum_offset_ms=2.)
        if name == "first":
            pulls[0]["contact_trace"]["include_firm_centers"] = True
        series.append(dict(sample_id=f"run-{name}",support_id=support,condition_id="one-full-charge",
                           study=f"{name}.json",ground_scan_id=scan,pulls=pulls))
    design["successive_pulls"]=series
    write(folder/"design.json",design)
    return design


def first_release_profile(folder, prediction, run, material, *, contact_control=False):
    first=run["pulls"][0]
    with ZipFile(prediction) as archive, np.load(io.BytesIO(archive.read(first["member"])),allow_pickle=False) as history:
        assert history["model_time_s"].tolist()==[0.]
        model=history["paint_height_um"][0].astype(float)
    height,width=model.shape
    references=np.zeros(model.shape,dtype=bool)
    references[[0,-1]]=True
    ground=np.zeros(model.shape)
    actual=np.where(references,0.,model+1.3)
    if contact_control:
        actual[height//2:height//2+2,5:10] = .2
        actual[height//2:height//2+2,10:15] = 1.2
        actual[height//2:height//2+2,15:20] = 6.2
    fiducials=np.array([[0,0],[width-1,0],[0,height-1],[width-1,height-1]],float)
    arrays=dict(ground_um=ground,painted_um=actual,coupon=~references,stationary_reference=references,
                painted_fiducials_xy=fiducials,ground_fiducials_xy=fiducials)
    middle=height//2
    meta=dict(sample_id=first["sample_id"],brush_id=material["brush_id"],paint_lot=material["paint_lot"],
              support_id=run["support_id"],phase="release",elapsed_since_release_s=0.,painted_pitch_xy_mm=[.2,.2],
              time_origin="end_of_stroke",sections=[middle,middle+1],section_times_s={str(middle):0.,str(middle+1):.05})
    if contact_control:
        meta["profile_registration"] = dict(origin_xy_mm=[0.,0.],ground_scan_id=run["ground_scan_id"])
    info,field,valid=capture_pair.measure(arrays,meta)
    path=folder/("joined-contact-release.zip" if contact_control else "first-release.zip")
    capture_pair.write_pair(path,info,field,valid,meta)
    return path.name


def verify_contact_film(folder, design):
    design = deepcopy(design)
    sites = [
        dict(id=name, stroke_ms=29., bounds_mm=[float(i), 7.4, float(i+1), 7.8])
        for i, name in ((1,"clear"), (2,"firm-thin"), (3,"film-without-visible-firm-tip"))
    ]
    sequence = design["successive_pulls"][0]
    pull = sequence["pulls"][0]
    pull["contact_film"] = dict(detection_um=.5,body_um=5.,release_window_s=[0.,.01],
                                height_uncertainty_um=.35,sites=sites)
    design_path, bundle = folder/"contact-film-design.json", folder/"contact-film-frozen.zip"
    write(design_path,design)
    run = pred.prediction(design_path,bundle)["successive_pulls"][0]
    assert run["pulls"][0]["require_profile_registration"]
    assert run["pulls"][0]["contact_film"]["sites"]==sites
    material = design["material"]
    registered = first_release_profile(folder,bundle,run,material,contact_control=True)
    identity = {k:run[k] for k in ("sample_id","support_id","condition_id","ground_scan_id")}
    paths = folder/"site-contact.json", folder/"site-observations.json"
    capture = dict(
        format="bristle-contact-observations/1",time_origin="start_of_stroke",basis="firm_tip_centers",
        **{**identity,"sample_id":pull["sample_id"]},
        **{k:material[k] for k in ("brush_id","paint_lot")},
        frames=[
            dict(stroke_ms=9.,firm_tip_probes=[dict(bounds_mm=sites[0]["bounds_mm"],occupied=True)]),
            dict(stroke_ms=29.,firm_tip_probes=[dict(bounds_mm=site["bounds_mm"],occupied=occupied)
                                             for site,occupied in zip(sites,(False,True,False),strict=True)]),
        ],
    )
    input_pull = dict(sample_id=pull["sample_id"],registered_contact=paths[0].name,registered_profiles=[registered])
    observations=dict(format="flat-brush-observations/1",material=material,
                      successive_pulls=[dict(**identity,pulls=[input_pull])])
    write(paths[0],capture)
    write(paths[1],observations)

    def score():
        result = trial_score.score(bundle,paths[1])
        return result["successive_pulls"]["runs"][0]["pulls"][0]["contact_film"]

    at_sites = score()
    for row, observed, film_band in zip(at_sites,(False,True,False),("below_detection","thin_film","body"),strict=True):
        assert row["contact"]["observed_occupied"] is observed
        assert row["contact"]["observed_stroke_ms"]==29.
        assert row["contact"]["native_stroke_ms"]==28.5
        assert sum(row["native_film"].values()) == 5
        assert row["observed_film"] == {film_band:5}
        assert row["samples_outside_acquisition_window"] == 5
    assert [row["contact"]["native_occupied"] for row in at_sites] == [True,True,False]
    assert [row["observed_film_with_uncertainty"] for row in at_sites] == [
        {"crosses_band": 5}, {"thin_film": 5}, {"body": 5},
    ]
    assert all(row["height_uncertainty_um"] == .35 for row in at_sites)
    capture["frames"][1]["stroke_ms"] += 4.
    write(paths[0],capture)
    untimed = score()
    assert all(row["contact"] is None and row["observed_film"]==reference["observed_film"]
               for row,reference in zip(untimed,at_sites,strict=True))
    input_pull["registered_profiles"] = [first_release_profile(folder,bundle,run,material)]
    write(paths[1],observations)
    expect_failure(score,"profile registration")
    pull["contact_film"]["sites"][0]["bounds_mm"][0] = -1.
    write(design_path,design)
    before = bundle.read_bytes()
    failure = subprocess.run([sys.executable,pred.__file__,str(design_path),str(bundle)],
                             text=True,capture_output=True)
    assert failure.returncode and "within the frozen coupon" in failure.stderr
    assert bundle.read_bytes() == before
    return dict(sites=at_sites, mistimed_contact_left_missing=True, unregistered_profile_rejected=True,
                out_of_coupon_site_rejected=True)


def contact_capture(folder, bundle, run, material, width):
    pull = run["pulls"][0]
    with ZipFile(bundle) as archive, np.load(io.BytesIO(archive.read(pull["member"])), allow_pickle=False) as history:
        contacting = history["firm_contact"]
        indices = np.flatnonzero(contacting[:, 1] > 0)
        first, second, third = contacting[indices[1:4]]
        centers = history["firm_tip_centers_mm"][indices[1]] if "firm_tip_centers_mm" in history else None
    left, top, _, bottom = first[4:]
    measured_left = left + .2
    offset = min(.25, (third[0] - second[0]) * .25)
    capture = dict(format="bristle-contact-observations/1", time_origin="start_of_stroke", basis="firm_tip_centers",
                   sample_id=pull["sample_id"], support_id=run["support_id"], ground_scan_id=run["ground_scan_id"],
                   brush_id=material["brush_id"], paint_lot=material["paint_lot"], frames=[
        dict(stroke_ms=-.3, normal_force_n=-.01),
        dict(stroke_ms=first[0], firm_tip_bounds_mm=[measured_left, top, measured_left + width, bottom],
             normal_force_n=.72, tangential_force_n=.14),
        dict(stroke_ms=second[0] + offset, firm_tip_bounds_mm=None, normal_force_n=.91),
        dict(stroke_ms=third[0], normal_force_n=.84),
    ])
    if centers is not None:
        firm = centers[np.isfinite(centers).all(axis=1)]
        x, y = firm[0]
        touched = dict(bounds_mm=[x-.001, y-.001, x+.001, y+.001], occupied=True)
        heights = np.unique(firm[:, 1])
        gap = np.diff(heights)
        i = int(gap.argmax())
        clear = dict(bounds_mm=[float(firm[:, 0].min())-.001, heights[i]+gap[i]/4,
                               float(firm[:, 0].max())+.001, heights[i+1]-gap[i]/4], occupied=False)
        capture["frames"][0]["firm_tip_probes"] = [touched]
        capture["frames"][1]["firm_tip_probes"] = [touched, clear]
    path = folder / f"{run['sample_id']}-contacts.json"
    write(path, capture)
    return path.name


def coverage_capture(folder, run, pull, material, painted_width, elapsed, cells, *, missing=False):
    pitch = 15. / cells
    edges = np.linspace(0., 15., cells+1)
    center = pull["width"]["start_xy_mm"][1]
    low, high = center-painted_width/2, center+painted_width/2
    covered_y = np.maximum(0., np.minimum(edges[1:], high)-np.maximum(edges[:-1], low))
    coverage = np.broadcast_to(np.clip(covered_y[:,None]/pitch, 0., 1.), (cells, cells))
    valid = np.ones((cells, cells), dtype=bool)
    if missing:
        # Leave some of the first 2 mm interval unobserved.
        valid[:, round(2./pitch)] = False
    path = folder / f'{pull["sample_id"]}-coverage.npz'
    np.savez_compressed(path, sample_id=pull["sample_id"], brush_id=material["brush_id"],
                        paint_lot=material["paint_lot"], support_id=run["support_id"], time_origin="end_of_stroke",
                        basis="wet_height_above_threshold", threshold_um=pull["width"]["threshold_um"],
                        elapsed_s=elapsed, origin_xy_mm=[0.,0.], pitch_xy_mm=[pitch,pitch],
                        covered_fraction=coverage, valid=valid)
    return path.name


def verify(folder):
    design=fixture(folder)
    path=folder/"design.json"
    target=folder/"frozen.zip"
    meta=pred.prediction(path,target)
    assert len(meta["successive_pulls"])==3
    frozen=target.read_bytes()
    assert pred.prediction(path,target)==meta and target.read_bytes()==frozen
    cross = meta["crossing"]
    inventory = cross["inventory"]
    before, release = (inventory[phase] for phase in ("before", "release"))
    assert before["revision"] + 1 == release["revision"] == cross["crossing_revision"]
    assert before["time_s"] < release["time_s"] and release["revision_id"] == cross["revision_id"]
    assert before["brush"]["donor_mg"] == 0 < release["brush"]["donor_mg"]
    transport = inventory["gross_transport_native"]
    assert transport["donor_pickup"] > transport["donor_deposit"] > 0 and transport["pressure_displaced"] > 0
    returned_donor = (transport["donor_pickup"]-transport["donor_deposit"])*meta["scale"]["mm3_per_volume_unit"]*meta["donor_density_mg_per_mm3"]
    np.testing.assert_allclose(release["brush"]["donor_mg"], returned_donor, atol=2e-7, rtol=0)
    measured=[]
    for i,run in enumerate(meta["successive_pulls"]):
        before=[p["predicted_on_brush_before_mg"] for p in run["pulls"]]
        after=[p["predicted_on_brush_after_mg"] for p in run["pulls"]]
        np.testing.assert_allclose(before[1:],after[:-1],atol=1e-6,rtol=0)
        assert all(b>a for b,a in zip(before,after))
        masses=[p["predicted_wet_mass_mg"] for p in run["pulls"]]
        np.testing.assert_allclose(masses,np.array(before)-after,atol=1e-6,rtol=0)
        assert run["pulls"][1]["release_clock_s"]>run["pulls"][0]["release_clock_s"]+.23
        np.testing.assert_allclose([p["since_previous_release_s"] for p in run["pulls"][1:]],
                                   [.23,0.],atol=1e-7,rtol=0)
        # Known synthetic balance readings and a staggered missing value.
        observed=[.18,.12,.07] if i==0 else [.22,.08,.05]
        pulls=[dict(sample_id=p["sample_id"],mass_before_mg=100.,mass_after_mg=100.+mass,
                    paint_on_brush_after_mg=left+.002)
               for p,mass,left in zip(run["pulls"],observed,after)]
        pulls[1]["air_interval_s"] = .235
        if i==1:
            del pulls[2]["paint_on_brush_after_mg"]
        pulls[0]["registered_contact"] = contact_capture(folder, target, run, design["material"], 3. + .4 * i)
        for j, pull in enumerate(pulls):
            if i==2 and j>0:
                continue
            pull["registered_coverage"] = coverage_capture(
                folder, run, run["pulls"][j], design["material"], 4.+i,
                (.11 if i==0 else .33) if j==2 else 0., 150 if i==1 else 75, missing=(i==1 and j==0))
        measured.append({**{k:run[k] for k in ("sample_id","support_id","condition_id","ground_scan_id")},"pulls":pulls})
    obs=dict(format="flat-brush-observations/1",material=design["material"],successive_pulls=measured)
    observations_at_crossing = {phase: {place: dict(inventory[phase][place]) for place in ("brush", "canvas")}
                                for phase in ("before", "release")}
    observations_at_crossing["release"]["brush"]["donor_mg"] += .004
    observations_at_crossing["release"]["canvas"]["donor_mg"] -= .004
    obs["crossing"] = dict(sample_id=cross["sample_id"], inventory=observations_at_crossing)
    measured[0]["pulls"][0]["registered_profiles"]=[first_release_profile(folder,target,meta["successive_pulls"][0],design["material"])]
    observations=folder/"observations.json"
    write(observations,obs)
    score = trial_score.score(target,observations)
    timed = score["successive_pulls"]["runs"][0]["pulls"]
    assert "air_interval" not in timed[0]
    np.testing.assert_allclose(timed[1]["air_interval"]["residual_s"],-.005,atol=1e-7,rtol=0)
    assert timed[2]["air_interval"]["measured_s"] is None
    invalid_interval = deepcopy(obs)
    invalid_interval["successive_pulls"][0]["pulls"][0]["air_interval_s"] = .23
    write(observations,invalid_interval)
    expect_failure(lambda:trial_score.score(target,observations),"after a previous pull")
    invalid_interval["successive_pulls"][0]["pulls"][0].pop("air_interval_s")
    invalid_interval["successive_pulls"][0]["pulls"][1]["air_interval_s"] = -.001
    write(observations,invalid_interval)
    expect_failure(lambda:trial_score.score(target,observations),"nonnegative")
    write(observations,obs)
    crossing_score = score["crossing"]["inventory"]
    changes = crossing_score["net_change"]
    np.testing.assert_allclose([changes["brush"]["donor_mg"]["residual_mg"],
                                changes["canvas"]["donor_mg"]["residual_mg"]], [-.004, .004], atol=1e-12, rtol=0)
    for balance in crossing_score["brush_and_canvas_closure"].values():
        np.testing.assert_allclose([balance["predicted_mg"],balance["measured_mg"]], 0., atol=1e-6, rtol=0)
    partial = deepcopy(obs)
    del partial["crossing"]["inventory"]["release"]["canvas"]["donor_mg"]
    write(observations, partial)
    partial_crossing = trial_score.score(target,observations)["crossing"]["inventory"]
    assert partial_crossing["brush_and_canvas_closure"]["donor_mg"]["measured_mg"] is None
    assert partial_crossing["net_change"]["brush"]["donor_mg"] == changes["brush"]["donor_mg"]
    write(observations, obs)
    without_inventory = deepcopy(design)
    del without_inventory["crossing"]["record_inventory"]
    plain_design, plain_target = folder / "plain.json", folder / "plain.zip"
    write(plain_design, without_inventory)
    plain = pred.prediction(plain_design, plain_target)
    assert plain["member_sha256"] == meta["member_sha256"]
    expect_failure(lambda:trial_score.score(plain_target,observations), "freeze crossing inventory")
    result=score["successive_pulls"]
    profile=result["runs"][0]["pulls"][0]["ridge_profiles"][0]
    np.testing.assert_allclose(profile["point_rmse_um"],1.3,atol=1e-6)
    assert profile["counts"]["outside_model_time"]==profile["counts"]["point"]>0
    prepared, smooth=result["repeat_mass"]
    assert prepared["support_id"]=="prepared" and smooth["support_id"]=="smooth"
    np.testing.assert_allclose(prepared["pulls"][0]["coupon_mass_mg"]["mean_mg"],.2,atol=1e-12)
    np.testing.assert_allclose(prepared["pulls"][0]["coupon_mass_mg"]["repeat_sd_mg"],.04/np.sqrt(2),atol=1e-12)
    np.testing.assert_allclose(prepared["pulls"][0]["returned_brush_mass_mg"]["mean_residual_mg"],-.002,atol=1e-12)
    assert prepared["pulls"][2]["returned_brush_mass_mg"]["n"]==1
    assert prepared["pulls"][2]["returned_brush_mass_mg"]["repeat_sd_mg"] is None
    assert smooth["pulls"][0]["coupon_mass_mg"]["n"]==1

    prepared_coverage, smooth_coverage = result["repeat_coverage"]
    assert prepared_coverage["support_id"] == "prepared" and smooth_coverage["support_id"] == "smooth"
    shared, = prepared_coverage["pulls"][0]
    incomplete, paired, *_ = shared["bins"]
    assert incomplete["sample_ids"] == ["first-mark-1"] and incomplete["n"] == 1
    assert incomplete["repeat_sd_width_mm"] is None and incomplete["repeat_sd_gap_fraction"] is None
    assert paired["n"] == 2 and paired["sample_ids"] == ["first-mark-1", "repeat-mark-1"]
    np.testing.assert_allclose([paired["mean_width_mm"], paired["repeat_sd_width_mm"],
                                paired["mean_gap_fraction"], paired["repeat_sd_gap_fraction"]],
                               [4.5, 1./np.sqrt(2), 1.-4.5/8., 1./(8.*np.sqrt(2))], atol=1e-10, rtol=0.)
    assert [r["start_xy_mm"][1] for r in prepared_coverage["pulls"][1]] == [7.5, 6.5]
    assert [r["elapsed_s"] for r in prepared_coverage["pulls"][2]] == [.11, .33]
    for separate in prepared_coverage["pulls"][1:] + smooth_coverage["pulls"]:
        assert all(all(row["n"] == 1 for row in summary["bins"]) for summary in separate)

    contact = result["runs"][0]["pulls"][0]["contact"]
    assert (contact["matched"], contact["unmatched"], contact["paired_bounds"]) == (3, 1, 1)
    assert contact["firm_contact_state"] == {"agrees": 1, "disagrees": 1}
    assert 0. < contact["maximum_used_offset_ms"] <= .25
    assert contact["frames"][1]["tangential_force_n"] == .14
    assert "native_pressed" not in contact["frames"][0]
    assert contact["firm_tip_probe_state"] == {"agrees": 2, "disagrees": 0, "unmatched": 1}
    assert "native_occupied" not in contact["frames"][0]["firm_tip_probes"][0]
    positive, clear = contact["frames"][1]["firm_tip_probes"]
    assert positive["native_firm_tips"] > 0 and clear["native_firm_tips"] == 0
    assert "firm_tip_probe_state" not in result["runs"][1]["pulls"][0]["contact"]
    np.testing.assert_allclose(contact["bounds_rmse_mm"][:2], [.2, 0.], atol=1e-12)
    repeated = result["repeat_contact"][0]["pulls"][0]["width_x_mm"]
    assert repeated["n"] == 2
    np.testing.assert_allclose([repeated["mean_mm"], repeated["repeat_sd_mm"]], [3.2, .4 / np.sqrt(2)], atol=1e-12)

    registered = folder / measured[0]["pulls"][0]["registered_contact"]
    capture = json.loads(registered.read_bytes())
    write(registered, dict(capture, ground_scan_id="wrong-coupon"))
    expect_failure(lambda:trial_score.score(target,observations), "ground_scan_id")
    changed_probe = deepcopy(capture)
    changed_probe["frames"][1]["firm_tip_probes"][1]["occupied"] = True
    write(registered, changed_probe)
    changed = trial_score.score(target,observations)["successive_pulls"]["runs"][0]["pulls"][0]["contact"]
    assert changed["bounds_rmse_mm"] == contact["bounds_rmse_mm"]
    assert changed["firm_tip_probe_state"] == {"agrees": 1, "disagrees": 1, "unmatched": 1}
    write(registered, capture)
    no_centers = folder / measured[1]["pulls"][0]["registered_contact"]
    prior = json.loads(no_centers.read_bytes())
    no_centers_capture = deepcopy(prior)
    no_centers_capture["frames"][1]["firm_tip_probes"] = capture["frames"][1]["firm_tip_probes"]
    write(no_centers, no_centers_capture)
    expect_failure(lambda:trial_score.score(target,observations), "freeze contact with include_firm_centers")
    write(no_centers, prior)

    invalid=deepcopy(obs)
    invalid["successive_pulls"][0]["pulls"][1]["sample_id"]=measured[1]["pulls"][1]["sample_id"]
    write(observations,invalid)
    expect_failure(lambda:trial_score.score(target,observations),"specimen identities")
    invalid=deepcopy(design)
    invalid["successive_pulls"][1]["sample_id"]=design["calibration"]["sample_id"]
    write(path,invalid)
    command=[sys.executable,pred.__file__,str(path),str(target)]
    failure=subprocess.run(command,text=True,capture_output=True)
    assert failure.returncode and "distinct physical identities" in failure.stderr
    assert target.read_bytes()==frozen

    write(path,design)
    study_path=folder/design["successive_pulls"][0]["study"]
    original=study_path.read_bytes()
    changed=json.loads(original)
    changed["actions"][2]=dict(op="wipe",brush="flat",fraction=.1)
    write(study_path,changed)
    failure=subprocess.run(command,text=True,capture_output=True)
    assert failure.returncode and "without reloading or wiping" in failure.stderr
    assert target.read_bytes()==frozen
    study_path.write_bytes(original)
    relief = verify_crossing_relief(folder, design, meta)
    joined_film = verify_contact_film(folder, design)
    return dict(repeat_mass=result["repeat_mass"], repeat_contact=result["repeat_contact"],
                repeat_coverage=result["repeat_coverage"],
                air_interval_control=dict(scored=timed[1]["air_interval"], missing=timed[2]["air_interval"],
                                          first_pull_and_negative_intervals_rejected=True),
                contact_film_control=joined_film,
                contact_control={k:v for k,v in contact.items() if k != "frames"},
                crossing_control=crossing_score, relief_control=relief)


def verify_crossing_relief(folder, design, baseline):
    design = deepcopy(design)
    design.pop("successive_pulls")
    crossing = design["crossing"]
    crossing["relief"] = dict(crop_xywh_mm=[0, 0, 15, 15], stroke_ms=305., maximum_offset_ms=6.,
                              bands_xywh_mm={"front":[7.8, 6.5, 1.25, 2.],
                                             "left":[5.6, 5.05, 2.2, 1.25], "right":[5.6, 8.75, 2.2, 1.25]})
    design_path, output = folder/"relief-design.json", folder/"relief-frozen.zip"
    write(design_path, design)
    meta = pred.prediction(design_path, output)
    relief = meta["crossing"]["relief"]
    assert relief["residual_basis"] == "pressure_and_rest"
    assert 305. <= relief["model_stroke_ms"] < 311.
    assert meta["crossing"]["inventory"] == baseline["crossing"]["inventory"]
    for member in ("straight.npz", "first.zip", "second.zip"):
        assert meta["member_sha256"][member] == baseline["member_sha256"][member]
    with ZipFile(output) as pack, np.load(io.BytesIO(pack.read(relief["member"]))) as fields:
        difference = fields["height_change_um"] - fields["brush_exchange_um"]
        assert np.abs(difference).max() > .1
        np.testing.assert_allclose(difference.sum(axis=(1,2)) * .2**2 / 1000, 0, atol=2e-7)

    # Offset scanner cells cut both model cells and the frozen band edges.
    # The invalid part of the front and the short right scan stay unmeasured.
    mask = np.broadcast_to(np.arange(25)<20, (24,25))
    scan = folder/"relief-scan.npz"
    np.savez_compressed(scan, height_change_um=np.where(mask, -40., np.nan), valid=mask,
                        pitch_xy_mm=[.16, .19], origin_xy_mm=[5.43, 4.83])
    when = relief["model_stroke_ms"]
    capture = dict(file=scan.name, ground_scan_id=relief["ground_scan_id"], capture_ms=[when-2, when+3])
    observed = dict(format="flat-brush-observations/1", material=design["material"],
                    crossing=dict(sample_id=crossing["sample_id"], registered_relief=capture))
    path = folder/"relief-observations.json"
    write(path, observed)
    result = trial_score.score(output, path)["crossing"]["relief"]
    assert result["paired"] and result["maximum_used_offset_ms"] == 3.
    for name, area in (("front", .83*2), ("left", 2.2*1.25), ("right", 2.2*.64)):
        band = result["bands"][name]
        np.testing.assert_allclose([band["compared"]["area_mm2"], band["compared"]["measured_mm3"]],
                                   [area, -.040*area], atol=1.e-12, rtol=0)
        model = band["predicted"]
        np.testing.assert_allclose(model["total_mm3"], model["brush_exchange_mm3"]+model["displacement_mm3"], atol=1e-12)

    # The cloth moves by different amounts across the scan. Its motion is
    # missing in the last visible column, which must leave the common area.
    columns = np.arange(25)[None, :]
    support_valid = np.broadcast_to(columns < 19, mask.shape)
    motion = np.broadcast_to(np.where(columns < 15, -75., -175.), mask.shape)
    fields = dict(height_change_um=np.where(mask, -40.+motion, np.nan), valid=mask,
                  pitch_xy_mm=[.16, .19], origin_xy_mm=[5.43, 4.83],
                  support_motion_um=np.where(support_valid, motion, np.nan))
    np.savez_compressed(scan, **fields)
    expect_failure(lambda:trial_score.score(output,path), "provide support_motion_um and support_valid together")
    np.savez_compressed(scan, **fields, support_valid=support_valid)
    corrected = trial_score.score(output, path)["crossing"]["relief"]
    for name, area in (("front", .67*2), ("left", 2.2*1.25), ("right", 2.2*.64)):
        band = corrected["bands"][name]["compared"]
        shift = (-75.*.03-175.*.64)*2/1000 if name=="front" else -.075*area
        np.testing.assert_allclose([band["area_mm2"], band["measured_mm3"], band["support_motion_mm3"],
                                    band["raw_surface_mm3"], band["residual_mm3"]],
                                   [area, -.040*area, shift, -.040*area+shift, band["predicted_mm3"]+.040*area],
                                   atol=1.e-12, rtol=0)
    capture["capture_ms"][1] += 4
    write(path, observed)
    late = trial_score.score(output, path)["crossing"]["relief"]
    assert not late["paired"] and all(row["compared"] is None for row in late["bands"].values())
    capture["ground_scan_id"] = "misregistered-scan"
    write(path, observed)
    expect_failure(lambda:trial_score.score(output,path), "ground_scan_id")
    expect_failure(lambda:trial_score.score(folder/"frozen.zip",path), "freeze crossing relief")
    return dict(result, support_motion_control=corrected)


if __name__=="__main__":
    with TemporaryDirectory() as scratch:
        print(json.dumps(verify(Path(scratch)),indent=2,allow_nan=False))
