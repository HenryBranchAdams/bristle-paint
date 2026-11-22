"""Exercise the joined trial with known offsets, independent masks and actual native replays."""
import copy
import io
import json
from pathlib import Path
import sys
import tempfile
import zipfile

import numpy as np

import capture_pair
import trial_prediction as pred
import trial_score
from score_profile import store

OUT = Path(__file__).resolve().parents[1]/"evidence/flat-brush-trials/manufactured"
sys.path.insert(1,str(pred.AGENT.parent.parent/"flat-oil-ground/bench"))
import coupons


def write(path,data):
    path.write_text(json.dumps(data,indent=2,allow_nan=False)+"\n")


def studies(folder):
    y,x=np.indices((75,75))
    height=12*np.cos(2*np.pi*x/11)*np.sin(2*np.pi*y/13)
    material=dict(brush_id="synthetic-flat",paint_lot="numerical-paint-1",support_id="analytic-ground",
                  formulation="manufactured-density-control",donor_paint_lot="numerical-blue-1",donor_formulation="manufactured-donor")
    coupons.SETTINGS=dict(capillary_rate=.003,yield_threshold=.025,curvature="graph",step_control="face_mobility")
    def make(i,z,acts,n=75):
        doc=coupons.document(z,"analytic-scan-"+i,1,acts,width=n)
        doc["footprint"]="cell_integral"
        doc["canvas"]["ground_map"]["contact_sampling"]="source_area"
        write(folder/(i+".json"),doc)
        return doc
    cal=make("development",height,[coupons.load(.31,0),coupons.pull(pressure=.32)])
    make("straight",height,[coupons.load(.22,0),coupons.pull(pressure=.21)])
    make("crossing",coupons.atlas(height,3),[coupons.load(.8),coupons.stroke([[0,35,11,.64,90],[530,35,64,.64,90]]),
        dict(op="wipe",brush="flat"),coupons.load(.16,0,"#a02d26"),coupons.pull(6,67,pressure=.36),
        coupons.pull(84,137,pressure=.36),coupons.pull(159,212,pressure=.36),dict(op="wait",seconds=.5)],225)
    with pred.Engine(cal) as brush:
        for a in cal["actions"]:
            brush.apply(a)
        imposed_mg=np.asarray(brush.surface("amount"),float).sum()*.2**2*.040*1.25
    def ref(i):
        return dict(sample_id="synthetic-"+i,ground_scan_id="analytic-scan-"+i,study=i+".json")
    landings=[dict(stage=name,sample_id="synthetic-"+name,release_revision=rev,coupon_xywh_mm=[15*i,0,15,15])
              for i,(name,rev) in enumerate((("first",6),("second",7)),1)]
    landings[0]["read_revision"]=8
    design=dict(format="flat-brush-trial/1",brush="flat",material=material,density_mg_per_mm3=1.25,donor_density_mg_per_mm3=1.48,
        calibration=dict(**ref("development"),release_revision=2,mass_before_mg=100.,mass_after_mg=100.+imposed_mg,depth_bounds_um=[10,85]),
        straight=dict(**ref("straight"),release_revision=2,times_since_release_s=[0,.25,1,2],
                      width=dict(start_xy_mm=[1.6,7.5],end_xy_mm=[13.6,7.5],width_mm=8.,bins=6,threshold_um=1.,
                                 search_from_fraction=.50,depletion_gap_fraction=.8)),
        crossing=dict(**ref("crossing"),crossing_revision=5,landings=landings))
    design["straight"]["require_profile_registration"] = True
    write(folder/"design.json",design)
    return design


def observations(folder,meta):
    straight=meta["straight"]
    cross=meta["crossing"]
    identity={k:meta["material"][k] for k in ("brush_id","paint_lot","support_id")}
    identity["sample_id"]=straight["sample_id"]
    with zipfile.ZipFile(folder/"prediction.zip") as frozen:
        with np.load(io.BytesIO(frozen.read("straight.npz"))) as src:
            fields=src["paint_height_um"].astype(float)
            times=src["model_time_s"]
        ny,nx=fields.shape[1:]
        y,x=np.indices((ny,nx))
        ref=(y<5)|(y>=ny-5)
        coupon=~ref
        painted=fields[1].copy()
        rows=[30,35,40]
        for col in range(nx):
            painted[30,col]=np.interp(2*col/(nx-1),times,fields[:,30,col])
        painted[coupon]+=2.5
        painted[ref]=0
        ground=17+.1*y
        points=np.array([[0,0],[nx-1,0],[0,ny-1],[nx-1,ny-1]],float)
        arrays=dict(ground_um=ground,painted_um=painted+ground+.01*x-.03*y,coupon=coupon,stationary_reference=ref,
                    painted_fiducials_xy=points,ground_fiducials_xy=points)
        registration = dict(origin_xy_mm=[0., 0.], ground_scan_id=meta["ground_scans"]["straight"])
        cap=dict(**identity,profile_registration=registration,phase="post-release",elapsed_since_release_s=.25,painted_pitch_xy_mm=[.2,.2],
                 time_origin="end_of_stroke",sections=rows,section_times_s={"35":.25},
                 section_windows_s={"30":dict(start=0,end=2,sweep="uniform_x_increasing")})
        info,h,valid=capture_pair.measure(arrays,cap)
        capture_pair.write_pair(folder/"ridge.zip",info,h,valid,cap)
        coverage=(fields[1]>1.).astype(float)
        coverage[:,x[0]>=55]=0
        np.savez_compressed(folder/"width.npz",**identity,basis="wet_height_above_threshold",time_origin="end_of_stroke",elapsed_s=.25,
                            threshold_um=1.,pitch_xy_mm=[.2,.2],origin_xy_mm=[0.,0.],covered_fraction=coverage,valid=np.ones_like(x,dtype=bool))
        landings=[]
        for idx,landing in enumerate(cross["landings"]):
            key=landing["stage"]
            with zipfile.ZipFile(io.BytesIO(frozen.read(key+".zip"))) as z:
                amount=np.load(io.BytesIO(z.read("amount.npy"))).astype(float)
                tracer=np.load(io.BytesIO(z.read("tracer.npy"))).astype(float)
            depth=meta["scale"]["paint_unit_um"]/1000
            areal=tracer*depth*meta["donor_density_mg_per_mm3"]
            total=(areal+(amount-tracer)*depth*meta["scale"]["density_mg_per_mm3"]).sum()*.2**2
            donor=areal.sum()*.2**2
            assert total>donor>0
            map_name=key+"-donor.npz"
            np.savez_compressed(folder/map_name,donor_mg_per_mm2=np.roll(areal,3*idx,axis=0),
                   valid=np.ones_like(areal,dtype=bool),pitch_xy_mm=[.2,.2],origin_xy_mm=landing["coupon_xywh_mm"][:2])
            delay=landing["model_read_time_s"]-landing["model_release_time_s"]
            landings.append(dict(stage=key,sample_id=landing["sample_id"],mass_before_mg=100.,
                                 mass_after_mg=100.+total+[.02,-.015][idx],donor_mass_mg=donor,
                                 donor_basis="independent_assay",assay_id="manufactured-shift",registered_donor_map=map_name,
                                 map_window_since_release_s=[delay,delay]))
    result=dict(format="flat-brush-observations/1",material=meta["material"],straight=dict(sample_id=straight["sample_id"],
         mass_before_mg=100.,mass_after_mg=100.+straight["predicted_wet_mass_mg"]+.012,
         paint_on_brush_before_mg=straight["predicted_on_brush_before_mg"]+.020,
         registered_coverage="width.npz",registered_profiles=["ridge.zip"],profile_sampling="cell_area_mean"),
         crossing=dict(sample_id=cross["sample_id"],landings=landings))
    write(folder/"observations.json",result)
    return result


def expect_failure(fn,phrase):
    try:
        fn()
    except ValueError as exc:
        if phrase not in str(exc):
            raise
    else:
        raise AssertionError(f"expected rejection mentioning {phrase}")


def analytic_width():
    model=np.zeros((2,8,12))
    model[:,:,2:8]=2.
    hist=dict(model_time_s=np.array([0.,1.]),paint_height_um=model,pitch_xy_mm=np.array([1.,1.]))
    spec=dict(start_xy_mm=[0.,4.],end_xy_mm=[12.,4.],width_mm=4.,bins=6,threshold_um=1.,
              search_from_fraction=.5,depletion_gap_fraction=.5)
    cap=dict(basis="wet_height_above_threshold",time_origin="end_of_stroke",elapsed_s=.5,threshold_um=1.,
             pitch_xy_mm=[.5,.5],origin_xy_mm=[0.,0.],covered_fraction=np.repeat(np.repeat((model[0]>1).astype(float),2,axis=0),2,axis=1),
             valid=np.ones((16,24),bool))
    def run():
        f=io.BytesIO()
        np.savez(f,**cap)
        f.seek(0)
        return trial_score.width_score(hist,spec,f,{})
    exact=run()
    np.testing.assert_allclose([b["measured_effective_width_mm"] for b in exact["bins"]],[0,4,4,4,0,0],atol=1e-12)
    assert exact["first_measured_depletion_bin_mm"]==[8,10] and exact["width_mae_mm"]==0
    cap["valid"][:,15]=False
    partial=run()
    assert partial["fully_scored_bins"]==5 and partial["first_measured_depletion_bin_mm"] is None
    cap["valid"][:]=True
    cap["covered_fraction"][:]=1
    model[:]=2
    spec.update(start_xy_mm=[2.1,2.],end_xy_mm=[9.85,5.9],width_mm=2.6,bins=5)
    oblique=run()
    np.testing.assert_allclose([b["measured_effective_width_mm"] for b in oblique["bins"]],2.6,atol=1e-12)
    assert oblique["width_mae_mm"]==0
    return dict(analytic_widths_mm=[0,4,4,4,0,0],onset_bin_mm=[8,10],subpixel_oblique_width_mm=2.6,
                finer_mask_and_missing_cells_checked=True)


def verify(folder):
    folder.mkdir(parents=True,exist_ok=True)
    design=studies(folder)
    frozen=folder/"prediction.zip"
    meta=pred.prediction(folder/"design.json",frozen)
    assert abs(meta["scale"]["paint_unit_um"]-40)<.00002 and len(meta["fit_trials"])>2
    obs=observations(folder,meta)
    full=trial_score.score(frozen,folder/"observations.json")
    s=full["straight"]
    assert abs(s["mass"]["residual_mg"]+.012)<1e-9
    assert abs(s["paint_on_brush"]["before"]["residual_mg"]+.020)<1e-9 and s["paint_on_brush"]["after"]["measured_mg"] is None
    p=s["ridge_profiles"][0]
    assert abs(p["point_rmse_um"]-2.5)<1e-6 and p["counts"]["untimed"]>0
    width=s["width_and_depletion"]
    assert width["width_mae_mm"]>.05 and width["fully_scored_bins"]==6
    a,b=full["crossing"]["landings"]
    assert abs(a["net_residual_mg"]+.02)<1e-8 and abs(b["net_residual_mg"]-.015)<1e-8
    assert abs(b["donor_residual_mg"])<1e-8 and b["spatial"]["normalized_shape_tv"]>.05
    assert a["spatial"]["normalized_shape_tv"]<1e-12 and a["model_elapsed_since_release_s"]>.5
    assert a["spatial_timing"]==b["spatial_timing"]=="within_acquisition_window"
    store(folder/"scored.json",full)
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        temp=Path(tmp)
        # Paths in design/observations resolve beside their manifests.
        def linked(obj):
            candidate=copy.deepcopy(obj)
            if "calibration" in candidate:
                for k in ("calibration","straight","crossing"):
                    candidate[k]["study"]=str((folder/candidate[k]["study"]).resolve())
            return candidate
        for registration, message in (
            (None, "supply the profile registration"),
            (dict(origin_xy_mm=[.2, 0.], ground_scan_id=meta["ground_scans"]["straight"]), "profile origin"),
            (dict(origin_xy_mm=[0., 0.], ground_scan_id="different-scan"), "ground_scan_id"),
        ):
            with zipfile.ZipFile(folder/"ridge.zip") as source, zipfile.ZipFile(temp/"ridge.zip", "w") as target:
                receipt = json.loads(source.read("relief.json"))
                receipt.pop("profile_registration")
                if registration is not None:
                    receipt["profile_registration"] = registration
                for name in source.namelist():
                    target.writestr(name, json.dumps(receipt) if name == "relief.json" else source.read(name))
            wrong_profile = dict(format=obs["format"], material=obs["material"],
                                 straight=dict(sample_id=s["sample_id"], registered_profiles=["ridge.zip"]))
            write(temp/"profile.json", wrong_profile)
            expect_failure(lambda:trial_score.score(frozen,temp/"profile.json"),message)

        def testdesign(obj,phrase):
            path=temp/"design.json"
            write(path,linked(obj))
            target=temp/"bad.zip"
            target.write_bytes(b"prior prediction")
            expect_failure(lambda:pred.prediction(path,target),phrase)
            assert target.read_bytes()==b"prior prediction"
        same=copy.deepcopy(design)
        same["straight"]["sample_id"]=same["calibration"]["sample_id"]
        testdesign(same,"distinct physical")
        wrong=copy.deepcopy(design)
        wrong["calibration"]["depth_bounds_um"]=[1.,2.]
        testdesign(wrong,"not bracketed")
        bad=copy.deepcopy(design)
        bad["crossing"]["landings"][1]["coupon_xywh_mm"]=bad["crossing"]["landings"][0]["coupon_xywh_mm"]
        testdesign(bad,"disjoint")
        shifted=copy.deepcopy(design)
        shifted["crossing"]["landings"][0]["coupon_xywh_mm"]=[29.,0,.6,.8]
        testdesign(shifted,"misses")
        doc=json.loads((folder/"straight.json").read_text())
        doc["brushes"]["auxiliary"]=10
        doc["actions"][-1].pop("brush")
        assert pred.checkpoint(doc,design["straight"],"release_revision","flat")==2
        doc["brushes"]["flat"]-=1
        different=temp/"different-brush.json"
        write(different,doc)
        changed=copy.deepcopy(design)
        changed["straight"]["study"]=str(different.resolve())
        testdesign(changed,"fixed across specimens")
        partial=dict(format=obs["format"],material=obs["material"],crossing=dict(sample_id=obs["crossing"]["sample_id"],
                 landings=[dict(stage="first",sample_id=a["sample_id"],mass_before_mg=100.,mass_after_mg=99.99)]))
        path=temp/"partial.json"
        write(path,partial)
        missing=trial_score.score(frozen,path)
        assert missing["straight"]["width_and_depletion"] is None and missing["straight"]["mass"]["measured_mg"] is None
        ra,rb=missing["crossing"]["landings"]
        assert ra["observed_net_mg"]<0 and ra["observed_donor_mg"] is None and rb["net_residual_mg"] is None
        partial["crossing"]["landings"][0]["sample_id"]=b["sample_id"]
        write(path,partial)
        expect_failure(lambda:trial_score.score(frozen,path),"sample_id")
        with zipfile.ZipFile(frozen) as src,zipfile.ZipFile(temp/"swapped.zip","w") as badzip:
            for name in src.namelist():
                badzip.writestr(name,src.read("first.zip" if name=="second.zip" else name))
        expect_failure(lambda:trial_score.score(temp/"swapped.zip",folder/"observations.json"),"changed")
    return dict(evidence="Manufactured independent offsets against a real native replay. No physical specimens.",
                imposed_depth_um=40.,fitted_depth_um=meta["scale"]["paint_unit_um"],mass_residual_mg=s["mass"]["residual_mg"],
                timed_profile_rmse_um=p["point_rmse_um"],profile_counts=p["counts"],width_mae_mm=width["width_mae_mm"],
                landing_mass_residuals_mg=[a["net_residual_mg"],b["net_residual_mg"]],
                second_landing_mass_preserving_shift_tv=b["spatial"]["normalized_shape_tv"],
                analytic=analytic_width(),partial_measurements_scored=True,duplicate_specimen_rejected=True,
                first_coupon_read_after_second_landing_s=a["model_elapsed_since_release_s"],
                missing_shifted_and_wrong_ground_profiles_rejected=True,
                swapped_coupon_data_rejected=True,overlapping_coupons_rejected=True,inconsistent_scale_bracket_rejected=True)


if __name__=="__main__":
    store(OUT/"checks.json",verify(OUT))
