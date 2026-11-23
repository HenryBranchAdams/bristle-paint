"""Compare a frozen flat-brush trial to independent wet weights, film scans and donor assays."""
import argparse
import hashlib
import io
import json
from pathlib import Path
from statistics import mean, stdev
import zipfile

import numpy as np

import contact_film
import contact_trials
import crossing_relief
import registered_backing
import score_landings
import score_profile
from trial_prediction import INVENTORY_MASSES, MATERIAL_KEYS, digest


def identities(actual, expected):
    for key,value in expected.items():
        if str(actual[key]) != str(value):
            raise ValueError(f"the observed {key} does not match the frozen trial")


def projection_at(history, t):
    times=history["model_time_s"]
    if not np.isfinite(t) or t<times[0] or t>times[-1]:
        raise ValueError("the observed snapshot must fall inside the predicted time interval")
    j=np.searchsorted(times,t)
    z=history["paint_height_um"]
    if times[j]==t:
        return z[j]
    w=(t-times[j-1])/(times[j]-times[j-1])
    return (1-w)*z[j-1]+w*z[j]


def block_view(field,shape):
    if np.any(np.asarray(field.shape)%shape):
        raise ValueError("width comparison needs nested cell edges along each axis")
    h,w=shape
    return field.reshape(h,field.shape[0]//h,w,field.shape[1]//w)


def profile_grid(history,scan,shape,sampling):
    if sampling not in ("native_grid","cell_area_mean"):
        raise ValueError("identify the ridge instrument sampling as native_grid or cell_area_mean")
    fields=history["paint_height_um"]
    if fields.shape[1:]==shape:
        return history
    native=np.asarray(fields.shape[1:])
    target=np.asarray(shape)
    pitch=np.asarray(scan["painted_pitch_xy_mm"],float)
    if sampling!="cell_area_mean" or np.any(native%target) or np.any(native<target):
        raise ValueError("different ridge rasters require nested native cells and an explicit area-mean measurement")
    if not np.allclose(native[::-1]*history["pitch_xy_mm"],target[::-1]*pitch,rtol=1e-9,atol=1e-10):
        raise ValueError("ridge rasters must cover the same registered physical area")
    h,w=shape
    block=fields.reshape(len(fields),h,native[0]//h,w,native[1]//w)
    return dict(sample_id=history["sample_id"],time_origin=history["time_origin"],model_time_s=history["model_time_s"],
                pitch_xy_mm=pitch,paint_height_um=block.mean(axis=(2,4),dtype=np.float64))


def clipped_area(vertices,dx,dy):
    polygon=list(vertices)
    for axis,bound,sign in ((0,0,1),(0,dx,-1),(1,0,1),(1,dy,-1)):
        if not polygon:
            return 0.
        clipped=[]
        p=polygon[-1]
        for q in polygon:
            dp=(p[axis]-bound)*sign
            dq=(q[axis]-bound)*sign
            if (dp>=0)!=(dq>=0):
                clipped.append(p+(q-p)*(dp/(dp-dq)))
            if dq>=0:
                clipped.append(q)
            p=q
        polygon=clipped
    if len(polygon)<3:
        return 0.
    x,y=np.asarray(polygon).T
    return min(dx*dy, .5*abs(np.dot(x,np.roll(y,-1))-np.dot(y,np.roll(x,-1))))


def ribbon_cells(start,u,normal,lo,hi,width,pitch,shape):
    # Integrate partial edge cells as well as whole cells. Four mm of painted
    # width has the same area even when its edge cuts through a row of centers.
    a,b=start+u*lo,start+u*hi
    side=normal*width/2
    vertices=np.array([a-side,b-side,b+side,a+side])
    pitch=np.asarray(pitch)
    lower=np.maximum(0,np.floor(vertices.min(axis=0)/pitch).astype(int))
    upper=np.minimum(shape[::-1],np.ceil(vertices.max(axis=0)/pitch).astype(int))
    l,t=lower
    r,bottom=upper
    view=np.s_[t:bottom,l:r]
    dx,dy=pitch
    x=np.arange(l,r)*dx
    y=np.arange(t,bottom)*dy
    if u[0]==0 or u[1]==0:
        left,top=vertices.min(axis=0)
        right,base=vertices.max(axis=0)
        widths=np.maximum(0,np.minimum(x+dx,right)-np.maximum(x,left))
        heights=np.maximum(0,np.minimum(y+dy,base)-np.maximum(y,top))
        return view,heights[:,None]*widths
    cx,cy=x[None,:]+dx/2-a[0],y[:,None]+dy/2-a[1]
    z=cx*u[0]+cy*u[1]
    n=cx*normal[0]+cy*normal[1]
    du=np.dot(abs(u),pitch)/2
    dn=np.dot(abs(normal),pitch)/2
    inside=(z-du>=0)&(z+du<=hi-lo)&(abs(n)+dn<=width/2)
    maybe=(z+du>0)&(z-du<hi-lo)&(abs(n)-dn<width/2)&~inside
    area=inside.astype(float)*(dx*dy)
    for iy,ix in np.argwhere(maybe):
        area[iy,ix]=clipped_area(vertices-[x[ix],y[iy]],dx,dy)
    return view,area


def width_score(history, spec, capture, expected):
    with np.load(capture,allow_pickle=False) as data:
        identities(data,dict(**expected,time_origin="end_of_stroke",basis="wet_height_above_threshold"))
        if not np.isclose(float(data["threshold_um"]),spec["threshold_um"],rtol=1e-10,atol=0):
            raise ValueError("use the same wet-film detection threshold in prediction and observation")
        if np.shape(data["origin_xy_mm"])!=(2,) or not np.allclose(data["origin_xy_mm"],[0,0],rtol=0,atol=1e-9):
            raise ValueError("align the coverage capture to the study edge origin and axes")
        t=float(data["elapsed_s"])
        model=projection_at(history,t)>spec["threshold_um"]
        observed=data["covered_fraction"].astype(float)
        valid=data["valid"]
        pitch=data["pitch_xy_mm"]
    if observed.ndim!=2 or min(observed.shape)<1 or valid.dtype!=bool or valid.shape!=observed.shape or not valid.any():
        raise ValueError("the measured coverage needs a valid two-dimensional mask")
    if not np.isfinite(observed[valid]).all() or np.any((observed[valid]<0)|(observed[valid]>1)):
        raise ValueError("supply a measured area fraction between zero and one")
    extent=np.array(model.shape[::-1])*history["pitch_xy_mm"]
    if np.shape(pitch)!=(2,) or np.any(pitch<=0) or not np.allclose(np.array(observed.shape[::-1])*pitch,extent,rtol=1e-9):
        raise ValueError("the coverage capture and prediction must span the same physical rectangle")
    shape=np.minimum(model.shape,observed.shape)
    actual=block_view(np.where(valid,observed,0),shape).mean(axis=(1,3))
    mask=block_view(valid,shape).all(axis=(1,3))
    pred=block_view(model,shape).mean(axis=(1,3))
    dx,dy=extent/shape[::-1]
    start=np.asarray(spec["start_xy_mm"])
    end=np.asarray(spec["end_xy_mm"])
    length=float(np.linalg.norm(end-start))
    u=(end-start)/length
    normal=np.array([-u[1],u[0]])
    corners=np.array([q+d*spec["width_mm"]*normal/2 for q in (start,end) for d in (-1,1)])
    if np.any(corners< -1e-8) or np.any(corners>extent+1e-8):
        raise ValueError("the prescribed width corridor extends beyond the registered scan")
    n=spec["bins"]
    delta=length/n
    bins=[]
    for i in range(n):
        view,areas=ribbon_cells(start,u,normal,i*delta,(i+1)*delta,spec["width_mm"],(dx,dy),shape)
        total=float(areas.sum())
        compared=np.where(mask[view],areas,0)
        measured_area=float(compared.sum())
        if not np.isclose(total,delta*spec["width_mm"],rtol=1e-8,atol=1e-10):
            raise ValueError("coverage cells do not span the physical width bin")
        fraction=measured_area/total
        if np.all(mask[view][areas>0]):
            fraction=1.
        row=dict(distance_mm=[i*delta,(i+1)*delta],sampled_area_mm2=total,scored_area_fraction=fraction)
        for name,field in (("measured",actual),("predicted",pred)):
            covered=float((field[view]*compared).sum())
            row[name+"_effective_width_mm"]=covered/delta if measured_area else None
            row[name+"_gap_fraction"]=max(0.,1-covered/measured_area) if measured_area else None
        bins.append(row)
    def onset(which):
        for b in bins:
            if np.mean(b["distance_mm"]) < length*spec["search_from_fraction"]:
                continue
            if b["scored_area_fraction"]!=1:
                return None
            if b[which+"_gap_fraction"]>=spec["depletion_gap_fraction"]:
                return b["distance_mm"]
        return None
    residuals=[b["predicted_effective_width_mm"]-b["measured_effective_width_mm"] for b in bins if b["scored_area_fraction"]==1]
    return dict(elapsed_s=t,threshold_um=spec["threshold_um"],cell_xy_mm=[dx,dy],bins=bins,
                fully_scored_bins=len(residuals),width_mae_mm=float(np.mean(np.abs(residuals))) if residuals else None,
                first_measured_depletion_bin_mm=onset("measured"),first_predicted_depletion_bin_mm=onset("predicted"))


def mass_comparison(predicted, measured):
    residual = predicted - measured if measured is not None else None
    return dict(predicted_mg=predicted, measured_mg=measured, residual_mg=residual)


def net_mass(row,predicted):
    pair=[k in row for k in ("mass_before_mg","mass_after_mg")]
    if any(pair) and not all(pair):
        raise ValueError("the straight specimen needs both balance readings")
    gain=None
    if all(pair):
        gain=score_landings.number(row["mass_after_mg"],"after mass")-score_landings.number(row["mass_before_mg"],"before mass")
    return mass_comparison(predicted, gain)


def on_brush(row,straight):
    values={}
    for when in ("before","after"):
        predicted=straight[f"predicted_on_brush_{when}_mg"]
        key=f"paint_on_brush_{when}_mg"
        found=score_landings.number(row[key],key) if key in row else None
        values[when]=mass_comparison(predicted, found)
        if "brush_mass_roles" in straight:
            values[when]["role"]=straight["brush_mass_roles"][when]
    return values


def pull_interval(recorded, frozen):
    predicted = frozen.get("since_previous_release_s")
    measured = recorded.get("air_interval_s")
    if measured is not None:
        if predicted is None:
            raise ValueError("freeze an interval after a previous pull before scoring air_interval_s")
        measured = score_landings.number(measured, "air_interval_s")
        if measured < 0:
            raise ValueError("air_interval_s must be nonnegative")
    if predicted is None:
        return None
    return dict(predicted_s=predicted, measured_s=measured,
                residual_s=predicted-measured if measured is not None else None)


def score_crossing_inventory(prediction, observations):
    phases = ("before", "release")
    places = ("brush", "canvas")
    scored = {}
    if not isinstance(observations, dict) or observations.keys() - set(phases):
        raise ValueError("crossing inventory observations use before and release phases")
    for phase in phases:
        model = prediction[phase]
        readings = observations.get(phase, {})
        if not isinstance(readings, dict) or readings.keys() - set(places):
            raise ValueError("put crossing inventory readings on the brush or canvas")
        output = {k: model[k] for k in ("revision", "revision_id", "time_s")}
        for place in places:
            masses = readings.get(place, {})
            if not isinstance(masses, dict) or masses.keys() - set(INVENTORY_MASSES):
                raise ValueError("crossing inventory accepts total_mg and independent donor_mg readings")
            output[place] = {}
            for kind in INVENTORY_MASSES:
                expected = model[place][kind]
                measured = score_landings.number(masses[kind], f"{phase} {place} {kind}") if kind in masses else None
                output[place][kind] = mass_comparison(expected, measured)
        scored[phase] = output

    change = {place: {} for place in places}
    for place in places:
        for kind in INVENTORY_MASSES:
            before, release = (scored[phase][place][kind] for phase in phases)
            expected = release["predicted_mg"] - before["predicted_mg"]
            first, last = before["measured_mg"], release["measured_mg"]
            measured = last - first if first is not None and last is not None else None
            change[place][kind] = mass_comparison(expected, measured)
    closure = {}
    for kind in INVENTORY_MASSES:
        closure[kind] = {}
        for quantity in ("predicted_mg", "measured_mg"):
            transfers = [change[place][kind][quantity] for place in places]
            closure[kind][quantity] = sum(transfers) if None not in transfers else None
    return dict(**scored, net_change=change, brush_and_canvas_closure=closure,
                gross_transport_native=prediction["gross_transport_native"])


def backing_score(spec, recorded, expected, observation_path, ground_scan_id, member):
    if "registered_backing" not in recorded:
        return None
    if "backing" not in spec:
        raise ValueError("freeze the backing comparison before scoring registered backing observations")
    if not ground_scan_id:
        raise ValueError("identify the registered ground in the frozen backing trial")
    frozen = spec["backing"]
    path = observation_path(recorded["registered_backing"])
    with np.load(member(frozen["member"]), allow_pickle=False) as model, np.load(path, allow_pickle=False) as lab:
        return registered_backing.compare(frozen, model, lab, dict(
            expected, sample_id=spec["sample_id"], ground_scan_id=ground_scan_id))


def pull_score(history, spec, recorded, expected, observation_path, ground_scan_id, member):
    expected={**expected,"sample_id":spec["sample_id"]}
    identities(history,{"sample_id":spec["sample_id"]})
    width=None
    profiles=[]
    registered=[]
    joined=spec.get("contact_film")
    for file in recorded.get("registered_profiles",[]):
        path=observation_path(file)
        with zipfile.ZipFile(path) as capture:
            scan=json.loads(capture.read("relief.json"))
            with capture.open("valid_coupon.npy") as mask:
                shape=np.load(mask,allow_pickle=False).shape
        identities(scan["identity"],expected)
        registration = scan.get("profile_registration")
        if registration is None and (spec.get("require_profile_registration") or joined is not None):
            raise ValueError("supply the profile registration for this frozen pull")
        if registration is not None:
            identities(registration, {"ground_scan_id": ground_scan_id})
            origin = np.asarray(registration["origin_xy_mm"], dtype=float)
            frozen_origin = spec.get("coupon_xywh_mm", (0., 0.))[:2]
            if origin.shape != (2,) or not np.allclose(origin, frozen_origin, rtol=0., atol=1e-8):
                raise ValueError("the profile origin does not match the frozen coupon")
        if scan.get("time_origin")!="end_of_stroke":
            raise ValueError("relate the ridge acquisition times to brush release")
        sampling=recorded.get("profile_sampling","native_grid")
        profiles_at_pitch=profile_grid(history,scan,shape,sampling)
        summary,samples=score_profile.compare(path,profiles_at_pitch)
        profiles.append(dict(file=file,sampling=sampling,**summary,samples=samples))
        if joined is not None:
            registered.append((origin,scan["painted_pitch_xy_mm"],samples))
    if "registered_coverage" in recorded:
        width=width_score(history,spec["width"],observation_path(recorded["registered_coverage"]),expected)
    result = dict(sample_id=spec["sample_id"],mass=net_mass(recorded,spec["predicted_wet_mass_mg"]),
                  paint_on_brush=on_brush(recorded,spec),width_and_depletion=width,ridge_profiles=profiles)
    if "registered_contact" in recorded:
        if not ground_scan_id:
            raise ValueError("identify the registered ground scan in the frozen contact trial")
        capture = json.loads(observation_path(recorded["registered_contact"]).read_bytes())
        identities(capture, dict(expected, ground_scan_id=ground_scan_id))
        result["contact"] = contact_trials.score(history, spec, capture)
    if joined is not None:
        result["contact_film"] = contact_film.score(joined,result.get("contact"),registered)
    backing = backing_score(spec, recorded, expected, observation_path, ground_scan_id, member)
    if backing is not None:
        result["registered_backing"] = backing
    return result


def by_specimen(observed, frozen):
    if not isinstance(observed,list):
        raise ValueError("supply the observations as an array of identified specimens")
    observed_by_id={row["sample_id"]:row for row in observed}
    if len(observed_by_id)!=len(observed) or set(observed_by_id)-{row["sample_id"] for row in frozen}:
        raise ValueError("use only the distinct specimen identities in the frozen prediction")
    return observed_by_id


def coverage_repeats(pulls, corridors):
    groups = {}
    for pull in pulls:
        scored = pull["width_and_depletion"]
        if scored is None:
            continue
        spec = corridors[pull["sample_id"]]
        key = (tuple(spec["start_xy_mm"]), tuple(spec["end_xy_mm"]), spec["width_mm"], spec["bins"],
               scored["threshold_um"], scored["elapsed_s"])
        groups.setdefault(key, []).append((pull["sample_id"], scored["bins"]))
    comparisons = []
    for (start, end, width, count, threshold, elapsed), group in groups.items():
        bins = []
        for index in range(count):
            observed = [(sample, rows[index]) for sample, rows in group if rows[index]["scored_area_fraction"] == 1.]
            widths = [row["measured_effective_width_mm"] for _, row in observed]
            gaps = [row["measured_gap_fraction"] for _, row in observed]
            residuals = [row["predicted_effective_width_mm"]-row["measured_effective_width_mm"]
                         for _, row in observed]
            bins.append(dict(distance_mm=group[0][1][index]["distance_mm"],
                             sample_ids=[sample for sample, _ in observed], n=len(observed),
                             mean_width_mm=mean(widths) if widths else None,
                             repeat_sd_width_mm=stdev(widths) if len(widths)>1 else None,
                             mean_gap_fraction=mean(gaps) if gaps else None,
                             repeat_sd_gap_fraction=stdev(gaps) if len(gaps)>1 else None,
                             mean_width_residual_mm=mean(residuals) if residuals else None))
        comparisons.append(dict(start_xy_mm=start, end_xy_mm=end, width_mm=width, threshold_um=threshold,
                                elapsed_s=elapsed, sample_ids=[sample for sample, _ in group], bins=bins))
    return comparisons


def repeat_summary(runs, corridors):
    groups={}
    for run in runs:
        key=(run["support_id"],run["condition_id"])
        groups.setdefault(key,[]).append(run)
    summaries, contacts, coverage, backings = [], [], [], []
    for (support,condition),group in groups.items():
        pulls=[]
        for stage in range(3):
            summary={}
            for metric in ("coupon_mass_mg","returned_brush_mass_mg"):
                values=[r["pulls"][stage] for r in group]
                masses=[r["mass"] if metric=="coupon_mass_mg" else r["paint_on_brush"]["after"] for r in values]
                matched=[r for r in masses if r["measured_mg"] is not None]
                measured=[r["measured_mg"] for r in matched]
                summary[metric]=dict(n=len(measured),mean_mg=mean(measured) if measured else None,
                                     repeat_sd_mg=stdev(measured) if len(measured)>1 else None,
                                     mean_residual_mg=mean(r["residual_mg"] for r in matched) if matched else None)
            pulls.append(summary)
        identity = dict(support_id=support, condition_id=condition, sample_ids=[r["sample_id"] for r in group])
        summaries.append(dict(**identity, pulls=pulls))
        if any("contact" in pull for run in group for pull in run["pulls"]):
            contacts.append(dict(**identity, pulls=[contact_trials.repeats([run["pulls"][i] for run in group])
                                                   for i in range(3)]))
        measured = [coverage_repeats([run["pulls"][i] for run in group], corridors) for i in range(3)]
        if any(measured):
            coverage.append(dict(**identity, pulls=measured))
        hiding = [registered_backing.repeats([run["pulls"][i] for run in group]) for i in range(3)]
        if any(hiding):
            backings.append(dict(**identity, pulls=hiding))
    return summaries, contacts, coverage, backings


def score(prediction_path, observations_path):
    observation_bytes=observations_path.read_bytes()
    observations=json.loads(observation_bytes)
    if observations["format"]!="flat-brush-observations/1":
        raise ValueError("expected flat-brush-observations/1")
    base=observations_path.parent
    with prediction_path.open("rb") as source, zipfile.ZipFile(source) as pack:
        source.seek(0)
        frozen_hash=hashlib.sha256()
        for block in iter(lambda:source.read(1024*1024),b""):
            frozen_hash.update(block)
        meta=json.loads(pack.read("prediction.json"))
        if meta["format"]!="flat-brush-prediction/1":
            raise ValueError("expected a frozen prediction")
        def member(name):
            b=pack.read(name)
            if digest(b)!=meta["member_sha256"][name]:
                raise ValueError(f"the frozen prediction member {name} changed")
            return io.BytesIO(b)
        material=meta["material"]
        identities(observations["material"],{k:material[k] for k in MATERIAL_KEYS})
        straight=meta["straight"]
        recorded=observations.get("straight",{})
        if recorded:
            identities(recorded,{"sample_id":straight["sample_id"]})
        expected={k:material[k] for k in ("brush_id","paint_lot","support_id")}
        measured_digests={}
        def observation_path(name):
            path=base/name
            measured_digests[name]=digest(path.read_bytes())
            return path
        with np.load(member("straight.npz"),allow_pickle=False) as history:
            ground_scan_id = meta.get("ground_scans", {}).get("straight")
            straight_score=pull_score(history,straight,recorded,expected,observation_path,ground_scan_id,member)
        frozen_runs=meta.get("successive_pulls",[])
        observed_runs=by_specimen(observations.get("successive_pulls",[]),frozen_runs)
        scored_runs=[]
        for run in frozen_runs:
            measured=observed_runs.get(run["sample_id"],{})
            run_identity={k:run[k] for k in ("sample_id","support_id","condition_id","ground_scan_id")}
            if measured:
                identities(measured,run_identity)
            observed_pulls=by_specimen(measured.get("pulls",[]),run["pulls"])
            support={**expected,"support_id":run["support_id"]}
            pulls=[]
            for pull in run["pulls"]:
                measured_pull=observed_pulls.get(pull["sample_id"],{})
                with np.load(member(pull["member"]),allow_pickle=False) as history:
                    result=pull_score(history,pull,measured_pull,support,observation_path,
                                      run["ground_scan_id"], member)
                interval=pull_interval(measured_pull,pull)
                if interval is not None:
                    result["air_interval"]=interval
                pulls.append(result)
            scored_runs.append(dict(**run_identity,pulls=pulls))
        cross=meta["crossing"]
        inputs=observations.get("crossing",{})
        if inputs:
            identities(inputs,{"sample_id":cross["sample_id"]})
        if "inventory" in inputs and "inventory" not in cross:
            raise ValueError("freeze crossing inventory with record_inventory before scoring these observations")
        if "registered_relief" in inputs and "relief" not in cross:
            raise ValueError("freeze crossing relief before scoring a registered relief scan")
        observed_rows=inputs.get("landings",[])
        if not isinstance(observed_rows,list):
            raise ValueError("observed landings must be identified by stage")
        observed_by_stage={r["stage"]:r for r in observed_rows}
        if len(observed_by_stage)!=len(observed_rows) or set(observed_by_stage)-{"first","second"}:
            raise ValueError("supply at most one observation for each receiving stage")
        rows=[]
        members=[]
        for row in cross["landings"]:
            stage=row["stage"]
            observed=observed_by_stage.get(stage,{})
            if observed:
                identities(observed,{"sample_id":row["sample_id"]})
            for owned in ("release_revision","read_revision","revision_id","model_release_time_s","model_read_time_s","coupon_xywh_mm"):
                if owned in observed and observed[owned]!=row[owned]:
                    raise ValueError("an observed landing contradicts the frozen replay or coupon geometry")
            if "registered_donor_map" in observed:
                observation_path(observed["registered_donor_map"])
            rows.append({"donor_basis":"total_only",**observed,**row})
            buf=member(stage+".zip")
            with zipfile.ZipFile(buf) as z:
                native=json.loads(z.read("metadata.json"))
            expected_read=(row["revision_id"],row.get("read_revision",row["release_revision"]),row.get("model_read_time_s",row["model_release_time_s"]))
            if (native["revision_id"],native["revision"],native["time_seconds"])!=expected_read:
                raise ValueError("the coupon bundle comes from a different stroke or release time")
            buf.seek(0)
            members.append(buf)
        manifest=dict(**material,calibration_sample_ids=meta["development_sample_ids"],crossing_id=cross["sample_id"],
                      donor_density_mg_per_mm3=meta["donor_density_mg_per_mm3"],landings=rows)
        landings=score_landings.score(manifest,meta["scale"],*members,base,allow_missing_mass=True)
        for frozen, result in zip(cross["landings"], landings["landings"], strict=True):
            observed = observed_by_stage.get(frozen["stage"], {})
            backing = backing_score(frozen, observed, expected, observation_path,
                                    meta.get("ground_scans", {}).get("crossing"), member)
            if backing is not None:
                result["registered_backing"] = backing
        if "inventory" in cross:
            landings["inventory"] = score_crossing_inventory(cross["inventory"], inputs.get("inventory", {}))
        if "relief" in cross:
            relief = cross["relief"]
            capture = inputs.get("registered_relief")
            if capture is not None:
                identities(capture, {"ground_scan_id":relief["ground_scan_id"]})
            with np.load(member(relief["member"]),allow_pickle=False) as frozen_relief:
                landings["relief"] = crossing_relief.compare(relief, frozen_relief, capture, observation_path)
    if any(digest((base/name).read_bytes())!=value for name,value in measured_digests.items()):
        raise ValueError("a measurement changed during scoring. Retry with the finalized capture")
    result=dict(format="flat-brush-trial-score/1",prediction_sha256=frozen_hash.hexdigest(),
                observations_sha256=digest(observation_bytes),observed_files_sha256=measured_digests,
                kernel=meta["kernel"],scale=meta["scale"],material=material,straight=straight_score,crossing=landings)
    if scored_runs:
        corridors = {p["sample_id"]: p["width"] for run in frozen_runs for p in run["pulls"]}
        mass, contact, coverage, backings = repeat_summary(scored_runs, corridors)
        result["successive_pulls"] = dict(runs=scored_runs, repeat_mass=mass)
        if contact:
            result["successive_pulls"]["repeat_contact"] = contact
        if coverage:
            result["successive_pulls"]["repeat_coverage"] = coverage
        if backings:
            result["successive_pulls"]["repeat_backing"] = backings
    return result


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("prediction","observations","output"):
        p.add_argument(name,type=Path)
    a=p.parse_args()
    if a.output.resolve() in (a.prediction.resolve(),a.observations.resolve()):
        p.error("write the score to a separate file")
    result=score(a.prediction,a.observations)
    if a.output.resolve() in {(a.observations.parent/name).resolve() for name in result["observed_files_sha256"]}:
        p.error("write the score separately from the measured captures")
    score_profile.store(a.output,result)
