"""Score two held-out receiving coupons against cropped headless paint measurements."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import zipfile

import numpy as np
from score_profile import store
from volume_scale import positive


def number(value, key):
    value=float(value)
    if not np.isfinite(value):
        raise ValueError(f"{key} must be finite")
    return value


def identity(record,key):
    value=record.get(key)
    if not isinstance(value,str) or not value.strip():
        raise ValueError(f"identify {key}")
    return value


def registered_field(path, native, origin, pitch):
    with np.load(path,allow_pickle=False) as f:
        obs=f["donor_mg_per_mm2"].astype(float)
        mask=f["valid"]
        observed_pitch=f["pitch_xy_mm"]
        observed_origin=f["origin_xy_mm"]
    if obs.ndim!=2 or min(obs.shape)<1 or mask.shape!=obs.shape or mask.dtype!=bool or not mask.any():
        raise ValueError("the measured map needs a nonempty two-dimensional valid mask")
    if not np.isfinite(obs[mask]).all() or (obs[mask]<0).any():
        raise ValueError("use a calibrated, nonnegative donor assay for the spatial comparison")
    if observed_origin.shape!=(2,) or not np.allclose(observed_origin,origin,rtol=0,atol=1e-8):
        raise ValueError("register the two coupon origins and axes before scoring")
    if observed_pitch.shape!=(2,) or not np.isfinite(observed_pitch).all() or np.any(observed_pitch<=0):
        raise ValueError("missing measured map pitch")
    # Compare whole common cells. This allows a finer measured or simulated map
    # independently along either axis and never invents material in missing cells.
    common=np.minimum(native.shape,obs.shape)
    def blocks(a):
        if np.any(np.asarray(a.shape)%common):
            raise ValueError("input grids need nested pixel edges")
        h,w=common
        return a.reshape(h,a.shape[0]//h,w,a.shape[1]//w)
    if not np.allclose(np.array(native.shape[::-1])*pitch,np.array(obs.shape[::-1])*observed_pitch,
                       rtol=1e-8,atol=1e-10):
        raise ValueError("registered maps must cover the same physical rectangle")
    valid=blocks(mask).all(axis=(1,3))
    if not valid.any():
        raise ValueError("no complete measured cells at the shared resolution")
    predicted=blocks(native).mean(axis=(1,3))[valid]
    actual=blocks(np.where(mask,obs,0)).mean(axis=(1,3))[valid]
    area=pitch*pitch*native.size/valid.size
    a,b=actual.sum(),predicted.sum()
    return dict(common_cell_xy_mm=np.maximum(pitch,observed_pitch).tolist(),
        scored_area_fraction=float(valid.mean()),complete_coupon=bool(valid.all()),
        measured_on_scored_area_mg=float(a*area),predicted_on_scored_area_mg=float(b*area),
        absolute_areal_error_mg=float(np.abs(predicted-actual).sum()*area),
        normalized_shape_tv=float(.5*np.abs(predicted/b-actual/a).sum()) if a>0 and b>0 else None)


def score(manifest, scale, first, second, directory, *, allow_missing_mass=False):
    fit_ids=manifest["calibration_sample_ids"]
    if not isinstance(fit_ids,list) or not fit_ids or any(not isinstance(x,str) or not x.strip() for x in fit_ids):
        raise ValueError("record the physical specimens used for calibration")
    for key in ("brush_id","paint_lot","support_id","formulation","crossing_id"):
        identity(manifest,key)
    if scale["format"]!="bristle-wet-volume-scale/1" or scale["formulation"]!=manifest["formulation"]:
        raise ValueError("the frozen scale must identify the target formulation")
    volume=positive(scale["mm3_per_volume_unit"])
    density=positive(scale["density_mg_per_mm3"])
    donor_density=positive(manifest["donor_density_mg_per_mm3"])
    other_density=positive(manifest.get("untagged_density_mg_per_mm3",density))
    unit_mm=positive(scale["mm_per_material_unit"])
    rows=manifest["landings"]
    if not isinstance(rows,list) or [r.get("stage") for r in rows]!=["first","second"]:
        raise ValueError("identify both receiving coupons in stroke order")
    specimen_ids={identity(r,"sample_id") for r in rows}
    if len(specimen_ids)!=2 or manifest["crossing_id"] in specimen_ids or (specimen_ids|{manifest["crossing_id"]}) & set(fit_ids):
        raise ValueError("use independent development and evaluation specimens and distinct receiving coupons")
    results=[]
    identified_views=set()
    for path,row in zip((first,second),rows):
        with zipfile.ZipFile(path) as bundle:
            meta=json.loads(bundle.read("metadata.json"))
            amount=np.load(io.BytesIO(bundle.read("amount.npy")),allow_pickle=False).astype(float)
            donor=np.load(io.BytesIO(bundle.read("tracer.npy")),allow_pickle=False).astype(float)
        if meta["format"]!="bristle-measurement/1" or meta["engine"]!=scale["engine"]:
            raise ValueError("prediction and calibration must use the same engine")
        if meta["revision_id"]==scale["calibration_revision"]:
            raise ValueError("the calibration replay is already in the fit")
        x,y,w,h=meta["crop_xywh"]
        if amount.shape!=(h,w) or donor.shape!=amount.shape or not np.isfinite(amount).all() or not np.isfinite(donor).all():
            raise ValueError("invalid native material fields")
        if (amount<0).any() or (donor<0).any() or (donor>amount+2e-6*np.maximum(1.,amount)).any():
            raise ValueError("invalid passive donor inventory")
        ppu=positive(meta["pixels_per_unit"])
        pitch=unit_mm/ppu
        origin=np.array([x,y])*pitch
        bounds=np.array([*origin,w*pitch,h*pitch])
        stated=np.asarray(row["coupon_xywh_mm"],dtype=float)
        if stated.shape!=(4,) or not np.allclose(stated,bounds,rtol=1e-9,atol=1e-8):
            raise ValueError("use the full registered rectangle for each weighed coupon")
        view=meta["revision_id"],tuple(meta["crop_xywh"])
        if view in identified_views:
            raise ValueError("the same native coupon view was supplied twice")
        identified_views.add(view)
        donor_field=donor*volume*donor_density/unit_mm**2
        donor_mass=float(donor_field.sum()*pitch*pitch)
        other_mass=float((amount-donor).sum()*volume*other_density/ppu**2)
        predicted=donor_mass+other_mass
        has_weights = ("mass_before_mg" in row, "mass_after_mg" in row)
        if any(has_weights) and not all(has_weights):
            raise ValueError("both readings are needed for a net mass")
        if not any(has_weights) and not allow_missing_mass:
            raise ValueError("supply the receiving coupon weighings")
        gain = (number(row["mass_after_mg"],"after mass")-number(row["mass_before_mg"],"before mass")
                if all(has_weights) else None)
        record=dict(stage=row["stage"],sample_id=row["sample_id"],revision_id=meta["revision_id"],
                    crop_xywh_mm=bounds.tolist(),observed_net_mg=gain,predicted_net_mg=predicted,
                    net_residual_mg=predicted-gain if gain is not None else None,predicted_donor_mg=donor_mass,
                    model_clock_s=meta["time_seconds"])
        if "net_mass_standard_uncertainty_mg" in row:
            if gain is None:
                raise ValueError("a net uncertainty requires both weighings")
            record["net_residual_in_standard_uncertainties"]=(predicted-gain)/positive(row["net_mass_standard_uncertainty_mg"])
        basis=row["donor_basis"]
        if basis=="single_source":
            if not np.allclose(donor,amount,rtol=2e-6,atol=2e-6):
                raise ValueError("single-source coupons require one donor material")
            measured=gain
        elif basis=="independent_assay":
            measured=number(row["donor_mass_mg"],"measured donor mass")
            identity(row,"assay_id")
        elif basis=="total_only":
            measured=None
        else:
            raise ValueError("declare single_source, independent_assay or total_only")
        record.update(donor_basis=basis,observed_donor_mg=measured,
                      donor_residual_mg=donor_mass-measured if measured is not None else None)
        if "registered_donor_map" in row:
            identity(row,"assay_id")
            timing="unregistered_clock"
            if "model_release_time_s" in row and "map_window_since_release_s" in row:
                lo,hi=(number(x,"map acquisition time") for x in row["map_window_since_release_s"])
                t=meta["time_seconds"]-number(row["model_release_time_s"],"model release time")
                if lo<0 or hi<lo or t < -1e-6:
                    raise ValueError("inconsistent receiving coupon release times")
                record["model_elapsed_since_release_s"]=t
                record["map_window_since_release_s"]=[lo,hi]
                timing="within_acquisition_window" if lo-1e-6<=t<=hi+1e-6 else "outside_acquisition_window"
            record["spatial_timing"]=timing
            if timing!="outside_acquisition_window":
                record["spatial"]=registered_field(directory/row["registered_donor_map"],donor_field,origin,pitch)
        results.append(record)
    observed=[r["observed_donor_mg"] for r in results]
    modeled=[r["predicted_donor_mg"] for r in results]
    return dict(crossing_id=manifest["crossing_id"],brush_id=manifest["brush_id"],paint_lot=manifest["paint_lot"],
        support_id=manifest["support_id"],formulation=manifest["formulation"],calibration_sample_ids=fit_ids,
        engine=scale["engine"],calibration_revision=scale["calibration_revision"],landings=results,
        second_to_first_donor_mass_ratio=dict(predicted=modeled[1]/modeled[0] if modeled[0]>0 else None,
            measured=observed[1]/observed[0] if None not in observed and observed[0]>0 and observed[1]>=0 else None))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("manifest","frozen_scale","first_coupon","second_coupon","output"):
        p.add_argument(name,type=Path)
    a=p.parse_args()
    if a.output.resolve() in {file.resolve() for file in (a.manifest,a.frozen_scale,a.first_coupon,a.second_coupon)}:
        p.error("write the score to a separate file")
    result=score(json.loads(a.manifest.read_text()),json.loads(a.frozen_scale.read_text()),
                 a.first_coupon,a.second_coupon,a.manifest.parent)
    result["scale_sha256"]=hashlib.sha256(a.frozen_scale.read_bytes()).hexdigest()
    result["capture_manifest_sha256"]=hashlib.sha256(a.manifest.read_bytes()).hexdigest()
    store(a.output,result)
