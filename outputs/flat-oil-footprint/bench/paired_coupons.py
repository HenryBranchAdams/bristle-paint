"""Run actual native coupons against known manufactured scale readings and donor maps."""
import copy
import io
import json
import sys
import zipfile

import numpy as np
from interchange import ROOT, GROUND, coupons, engine, prepare, save, settings
sys.path.insert(0,str(ROOT/"agent"))
import paint
sys.path.insert(1,str(ROOT.parent/"paint-physics/bench"))
import score_landings
import volume_scale


def verify():
    folder=ROOT/"evidence/paired-coupon-control"
    folder.mkdir(parents=True,exist_ok=True)
    coupons.SETTINGS=settings("graph","faces")
    with np.load(GROUND/"evidence/cotton-grounds.npz") as f:
        tile=f["plain_relief_um"]
    doc=coupons.document(tile,"synthetic scale specimen",2,[coupons.load(.31),coupons.pull(pressure=.32)])
    doc["footprint"]="cell_integral"
    fit_path=folder/"scale-pull.zip"
    paint.measure(doc,fit_path)
    _,_,volume=volume_scale.read_amount(fit_path)
    density=1.25
    # The imposed physical scale is manufactured: 40 µm per depth, .2 mm per material unit.
    calibration=volume_scale.fit(fit_path,volume*.040*.2**2*density,density,.2,"synthetic-blue")
    save(folder/"frozen-scale.json",calibration)
    wet=prepare(2,coupons.atlas(tile,3),"cell_integral")
    paths=[]
    manifest=dict(brush_id="synthetic-flat",paint_lot="manufactured",support_id="digitized-cotton",
        formulation="synthetic-blue",crossing_id="test-crossing",calibration_sample_ids=["test-development-pull"],
        donor_density_mg_per_mm3=density,landings=[])
    for i,kind in enumerate(("first","second"),1):
        path=folder/(kind+".zip")
        paint.measure(wet,path,through=4+i,crop=[150*i,0,150,150])
        paths.append(path)
        with zipfile.ZipFile(path) as z:
            units=np.load(io.BytesIO(z.read("tracer.npy")),allow_pickle=False).astype(float)
            release=json.loads(z.read("metadata.json"))["time_seconds"]
        areal=units*.040*density
        mass=float(areal.sum()*.1**2)
        coarse=areal.reshape(75,2,75,2).mean((1,3))
        valid=np.ones(coarse.shape,dtype=bool)
        if i==2:
            # Deliberately move paint sideways without changing its total. No model fitting.
            coarse=np.roll(coarse,2,axis=0)
        np.savez_compressed(folder/(kind+".npz"),donor_mg_per_mm2=coarse,valid=valid,
                            origin_xy_mm=[15.*i,0],pitch_xy_mm=[.2,.2])
        manifest["landings"].append(dict(stage=kind,sample_id="test-"+kind,coupon_xywh_mm=[15.*i,0,15,15],
            mass_before_mg=100.,mass_after_mg=100.+mass,net_mass_standard_uncertainty_mg=.001,
            model_release_time_s=release,map_window_since_release_s=[0,0],
            donor_basis="single_source",assay_id="manufactured-field",registered_donor_map=kind+".npz"))
    manifest_path=folder/"synthetic-observations.json"
    save(manifest_path,manifest)
    def score(m):
        return score_landings.score(m,calibration,*paths,folder)
    import subprocess
    full_path=folder/"scored.json"
    subprocess.run([sys.executable,score_landings.__file__,str(manifest_path),str(folder/"frozen-scale.json"),
                    *map(str,paths),str(full_path)],check=True)
    full=json.loads(full_path.read_text())
    a,b=full["landings"]
    assert max(abs(i["net_residual_mg"]) for i in (a,b))<1e-7
    assert a["spatial_timing"]==b["spatial_timing"]=="within_acquisition_window"
    assert a["spatial"]["normalized_shape_tv"]<1e-12
    assert b["spatial"]["normalized_shape_tv"]>.03
    extra=copy.deepcopy(manifest)
    extra["landings"][0].update(donor_basis="total_only",mass_after_mg=99.999)
    extra["landings"][1].update(donor_basis="independent_assay",donor_mass_mg=b["predicted_donor_mg"]+.001)
    mixed=score(extra)
    assert mixed["landings"][0]["donor_residual_mg"] is None
    assert mixed["landings"][0]["observed_net_mg"]<0 and abs(mixed["landings"][1]["donor_residual_mg"]+.001)<1e-10
    assert mixed["second_to_first_donor_mass_ratio"]["measured"] is None
    with np.load(folder/"first.npz") as f:
        partial={k:f[k].copy() for k in f}
    partial["valid"][:,:25]=False
    np.savez_compressed(folder/"partial.npz",**partial)
    extra["landings"][0]["registered_donor_map"]="partial.npz"
    incomplete=score(extra)["landings"][0]["spatial"]
    assert not incomplete["complete_coupon"] and abs(incomplete["scored_area_fraction"]-2/3)<1e-14
    extra["landings"][0]["map_window_since_release_s"]=[30,31]
    mistimed=score(extra)["landings"][0]
    assert "spatial" not in mistimed and mistimed["spatial_timing"]=="outside_acquisition_window"
    bad=copy.deepcopy(manifest)
    bad["calibration_sample_ids"].append(bad["landings"][0]["sample_id"])
    try:
        score(bad)
    except ValueError as error:
        assert "independent" in str(error)
    else:
        raise AssertionError("development coupon counted as held out")
    save(folder/"controls.json",dict(kernel=engine.NATIVE_ID,partial=incomplete,
        unmeasured_donor_is_missing=True,development_specimen_rejected=True,
        signed_balance_change_retained=True,mistimed_spatial_comparison_skipped=True,
        known_assay_residual_mg=mixed["landings"][1]["donor_residual_mg"],
        shifted_map_aligned_mass_mg=b["net_residual_mg"],shifted_map_shape_tv=b["spatial"]["normalized_shape_tv"]))


if __name__=="__main__":
    verify()
