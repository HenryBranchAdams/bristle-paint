"""Freeze one physical scale and replay a straight pull and a crossing with two landings."""
import argparse
import copy
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

import numpy as np

import contact_film
import contact_trials
import crossing_relief
import registered_backing
import volume_scale
from score_landings import identity

DEFAULT_RELEASE = "flat-oil-layers"
CHARGE_RELEASE = "flat-oil-charge"
CONTACT_RELEASE = "flat-oil-contact-film"
FEED_RELEASE = "flat-oil-feed"
TIP_RELEASE = "flat-oil-tip-load"
DIP_RELEASE = "flat-oil-dip"
ACTIVE_RELEASE = "engine"
OUTPUTS = Path(__file__).resolve().parents[2]


def engine_release(design):
    default = CHARGE_RELEASE if "reservoir_calibration" in design else DEFAULT_RELEASE
    if "normal_force_calibration" in design:
        default = ACTIVE_RELEASE
    name = design.get("engine_release", default)
    weighed_releases = (CHARGE_RELEASE, CONTACT_RELEASE, FEED_RELEASE, TIP_RELEASE, DIP_RELEASE, ACTIVE_RELEASE)
    if name not in (DEFAULT_RELEASE, *weighed_releases):
        raise ValueError("unknown flat-brush engine release")
    if "reservoir_calibration" in design and name not in weighed_releases:
        raise ValueError("use the weighed-charge engine for an independent reservoir calibration")
    if "normal_force_calibration" in design and name != ACTIVE_RELEASE:
        raise ValueError("normal force prediction requires the current engine")
    return name


def engine_path(name):
    return OUTPUTS.parent/"engine" if name==ACTIVE_RELEASE else OUTPUTS/name/"agent"


if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("design",type=Path)
    p.add_argument("output",type=Path)
    args=p.parse_args()
    release=engine_release(json.loads(args.design.read_bytes()))
else:
    release=DEFAULT_RELEASE
AGENT = engine_path(release)
sys.path.insert(0,str(AGENT))
from engine import Engine, ENGINE_ID, NATIVE_ID, ROOT as ENGINE_ROOT, config_of, encode
from measurement import entry, write_measurement
from paint import revision_id


MATERIAL_KEYS = ("brush_id","paint_lot","support_id","formulation","donor_paint_lot","donor_formulation")
INVENTORY_MASSES = ("total_mg", "donor_mg")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def snapshot(study, depth):
    result = copy.deepcopy(study)
    result["canvas"]["ground_map"]["paint_unit_um"] = float(depth)
    if "paint_unit_um" in result.get("charge_calibration",{}):
        result["charge_calibration"]["paint_unit_um"] = float(depth)
    if result.get("leveling",{}).get("curvature") == "graph":
        result["leveling"].pop("depth_to_length",None)  # Derived from the same physical length and depth.
    return result


def common(study, brush, include_response=False):
    config = config_of(study)
    canvas = config["canvas"]
    g = canvas["ground_map"]
    result = dict(brush_width_mm=config["brushes"][brush] * g["mm_per_unit"] / canvas.get("pixels_per_unit",1),
                seed=config["seed"],open_seconds=config["open_seconds"],footprint=config.get("footprint","center"),
                paper=canvas["paper"],support=canvas.get("support","paper"),mm_per_unit=g["mm_per_unit"],
                full_indent_um=g["full_indent_um"],paint_unit_um=g["paint_unit_um"],
                contact_sampling=g.get("contact_sampling","center"),leveling=config.get("leveling"))
    if "charge_calibration" in config:
        profile=dict(config["charge_calibration"])
        if "capacity_mm3" in profile:
            profile["capacity_mm3"]={brush:profile["capacity_mm3"][brush]}
        result["charge_calibration"] = profile
    if "wet_exchange" in config:
        result["wet_exchange"] = config["wet_exchange"]
    if "wet_rework" in config:
        result["wet_rework"] = config["wet_rework"]
    if "brush_feed" in config:
        feed = config["brush_feed"]
        effective_feed = feed["by_brush"].get(brush) if "by_brush" in feed else feed
        if effective_feed is not None:
            result["brush_feed"] = effective_feed
    if include_response:
        for name in ("optical_depth_scale","pose_sampling","wet_tip_shape","bundle_contact"):
            if name in config:
                result[name] = config[name]
        for name in ("tip_recession_um","retained_bend_mm"):
            if brush in config.get(name,{}):
                result[name] = config[name][brush]
        for name in ("tuft_surface","tip_transfer","surface_response"):
            if name in g:
                result[name] = g[name]
    return result


def apply_weighing(studies, row, brush, material, rho, donor_rho):
    for key in ("brush_id","paint_lot"):
        if identity(row,key) != material[key]:
            raise ValueError("the capacity weighing must use the trial brush and base paint lot")
    tare,charged = (float(row[k]) for k in ("tare_mg","charged_mg"))
    if not math.isfinite(tare) or tare < 0:
        raise ValueError("supply a finite brush tare")
    capacity = volume_scale.positive(charged-tare)/rho
    densities = dict(base_density_mg_per_mm3=rho,donor_density_mg_per_mm3=donor_rho)
    for study in studies:
        config=config_of(study)
        profile=dict(study.get("charge_calibration",{}))
        capacities=dict(profile.get("capacity_mm3",{}))
        if (any(k in profile and not math.isclose(profile[k],v,rel_tol=1e-9) for k,v in densities.items()) or
            (brush in capacities and not math.isclose(capacities[brush],capacity,rel_tol=1e-9))):
            raise ValueError("study capacity or densities disagree with the independent weighing")
        capacities[brush]=capacity
        study["charge_calibration"] = {**profile,**densities,"capacity_mm3":capacities}
        configured=config["brushes"]
        if brush not in configured:
            raise ValueError("identify the calibrated brush in each native study")
        default = "flat" if "flat" in configured else next(iter(configured))
        for action in study["actions"]:
            if action["op"]=="load" and action.get("brush",default)==brush and "mass_mg" not in action:
                raise ValueError("identify the active brush's fresh paint dose in milligrams")
    return dict(**row,capacity_mm3=capacity,net_charge_mg=charged-tare)


def checkpoint(study, spec, name, brush):
    rev = spec[name]
    if type(rev) is not int or not 1 <= rev <= len(study["actions"]):
        raise ValueError(f"{name} must index a recorded stroke")
    action = study["actions"][rev-1]
    configured = config_of(study)["brushes"]
    default = "flat" if "flat" in configured else next(iter(configured))
    if action["op"] != "stroke" or action.get("brush",default) != brush:
        raise ValueError(f"{name} must end with the stated brush on the specified specimen")
    return rev


def walk(engine, actions, observed=None):
    chain = revision_id(ENGINE_ID,encode(engine.config))
    yield 0,chain
    for rev,action in enumerate(actions,1):
        if observed and rev in observed:
            observed[rev](action)
        else:
            engine.apply(action)
        chain = revision_id(chain,encode(action))
        yield rev,chain


def last_revision(engine, actions):
    for _,chain in walk(engine,actions):
        pass
    return chain


def coupled_fit(study, rev, spec, density, formulation, scratch):
    before,after = [float(spec[k]) for k in ("mass_before_mg","mass_after_mg")]
    mass = volume_scale.positive(after-before)
    length = study["canvas"]["ground_map"]["mm_per_unit"]
    if "fixed_depth_um" in spec:
        if "depth_bounds_um" in spec:
            raise ValueError("choose a measured depth unit or a fit bracket")
        depth=volume_scale.positive(spec["fixed_depth_um"])
        mm3=depth*length**2/1000
        with Engine(snapshot(study,depth)) as brush:
            chain=last_revision(brush,study["actions"][:rev])
            amount=brush.canvas_amount()
            net=brush.weigh()["on_canvas"]["total_mg"] if "charge_calibration" in study else amount*mm3*density
        scale=dict(format="bristle-wet-volume-scale/1",engine=ENGINE_ID,formulation=formulation,
                   calibration_revision=chain,calibration_volume_units=amount,calibration_mass_mg=mass,
                   density_mg_per_mm3=density,mm_per_material_unit=length,mm3_per_volume_unit=mm3,
                   sample_id=spec["sample_id"],paint_unit_um=depth,development_mass_residual_mg=net-mass,
                   method="fixed_independent_depth",depth_reference_id=identity(spec,"depth_reference_id"))
        return scale,[dict(depth_unit_um=depth,predicted_mg=net)]
    low,high = [volume_scale.positive(v) for v in spec["depth_bounds_um"]]
    if not 1e-3 <= low < high <= 1e7:
        raise ValueError("bound the depth calibration within the units accepted by the ground model")
    trials = []
    def residual(depth):
        with Engine(snapshot(study,depth)) as brush:
            last_revision(brush,study["actions"][:rev])
            if "charge_calibration" in study:
                net = brush.weigh()["on_canvas"]["total_mg"]
            else:
                field = np.asarray(brush.surface("amount"),dtype=np.float64)
                net = float(field.sum() * (length / brush.pixels_per_unit)**2 * depth / 1000 * density)
        trials.append(dict(depth_unit_um=depth,predicted_mg=net))
        return net-mass

    a,b = residual(low),residual(high)
    tolerance = mass * 1e-7
    if "charge_calibration" in study and abs(b-a)<=max(2*tolerance,1e-12):
        raise ValueError("depth is unidentifiable from this weighed dose; supply an independent depth reference")
    if min(abs(a),abs(b)) <= tolerance:
        chosen = low if abs(a)<=abs(b) else high
    else:
        if a*b >= 0:
            raise ValueError(f"development mass {mass:g} mg is not bracketed by {a+mass:g} and {b+mass:g} mg")
        for _ in range(48):
            chosen = (low+high)/2
            error = residual(chosen)
            if abs(error)<=tolerance:
                break
            if (a<0)==(error<0):
                low,a = chosen,error
            else:
                high = chosen
        else:
            raise ValueError("the native response did not reach a consistent mass and depth within the stated bracket")
    used = snapshot(study,chosen)
    with Engine(used) as brush:
        chain = last_revision(brush,used["actions"][:rev])
        if "charge_calibration" in study:
            net=brush.weigh()["on_canvas"]["total_mg"]
            return dict(format="bristle-wet-volume-scale/1",engine=ENGINE_ID,formulation=formulation,
                        calibration_revision=chain,calibration_volume_units=brush.canvas_amount(),calibration_mass_mg=mass,
                        density_mg_per_mm3=density,mm_per_material_unit=length,mm3_per_volume_unit=chosen*length**2/1000,
                        sample_id=spec["sample_id"],paint_unit_um=chosen,development_mass_residual_mg=net-mass,
                        method="coupled_brush_and_coupon"),trials
        write_measurement(scratch,brush,rev,chain)
    scale = volume_scale.fit(scratch,mass,density,length,formulation)
    inferred = 1000 * scale["mm3_per_volume_unit"] / length**2
    if not math.isclose(inferred,chosen,rel_tol=1.1e-7):
        raise ValueError("mass-to-depth conversion disagrees with the development replay")
    # Freeze precisely the depth used by native contact/curvature. Keep its tiny residual visible.
    scale.update(mm3_per_volume_unit=chosen*length**2/1000, sample_id=spec["sample_id"],
                 paint_unit_um=chosen, development_mass_residual_mg=mass*(chosen/inferred-1))
    return scale,trials


def profile_times(values):
    t = np.asarray(values,float)
    if t.ndim!=1 or len(t)==0 or t[0]!=0 or not np.isfinite(t).all() or not (np.diff(t)>0).all():
        raise ValueError("record release at zero and list any later profile times in increasing order")
    return t


def ribbon(spec):
    start,end = [np.asarray(spec[k],float) for k in ("start_xy_mm","end_xy_mm")]
    if start.shape!=(2,) or end.shape!=(2,) or not np.isfinite([start,end]).all() or np.linalg.norm(end-start)==0:
        raise ValueError("identify a straight handle axis in millimetres")
    for key in ("width_mm","threshold_um"):
        volume_scale.positive(spec[key])
    if type(spec["bins"]) is not int or not 1<=spec["bins"]<=4096:
        raise ValueError("use a positive number of longitudinal bins")
    for key in ("search_from_fraction","depletion_gap_fraction"):
        if not 0 <= float(spec[key]) <= 1:
            raise ValueError("supply depletion fractions between zero and one")
    return spec


def force_calibration(spec, study_path, capture_path, material, reference, scale, brush_name):
    study_bytes, capture_bytes = study_path.read_bytes(), capture_path.read_bytes()
    study = snapshot(json.loads(study_bytes), scale["paint_unit_um"])
    capture = json.loads(capture_bytes)
    scan = identity(spec, "ground_scan_id")
    if config_of(study)["canvas"].get("ground_map", {}).get("sample_id") != scan:
        raise ValueError("identify the registered ground in the force calibration study")
    contact = contact_trials.clock(spec)
    if contact is None:
        raise ValueError("record contact trace timing for the force calibration")
    sample = identity(spec, "sample_id")
    for key, value in dict(sample_id=sample, ground_scan_id=scan, brush_id=material["brush_id"]).items():
        if identity(capture, key) != value:
            raise ValueError(f"force calibration capture has a different {key}")
    if "support_id" in spec and identity(capture, "support_id") != identity(spec, "support_id"):
        raise ValueError("force calibration capture has a different support_id")
    geometry = ("brush_width_mm", "seed", "mm_per_unit", "full_indent_um", "contact_sampling", "pose_sampling",
                "tip_recession_um", "retained_bend_mm", "tuft_surface", "surface_response",
                "wet_tip_shape", "bundle_contact")
    calibration, held = (common(item, brush_name, include_response=True) for item in (study, reference))
    if any(calibration.get(key) != held.get(key) for key in geometry):
        raise ValueError("use the same flat, physical indentation scale and contact geometry in force calibration and held replay")
    rev = checkpoint(study, spec, "release_revision", brush_name)
    action = study["actions"][rev - 1]
    contact.update(include_normal_overlap=True, stroke_end_ms=float(action["points"][-1][0]))
    with Engine(study) as brush:
        last_revision(brush, study["actions"][:rev - 1])
        pitch = scale["mm_per_material_unit"] / brush.pixels_per_unit
        trace = contact_trials.apply(brush, action, brush_name, pitch, contact)
    fit = contact_trials.fit_normal_force(contact_trials.score(trace, {"contact_trace": contact}, capture))
    return dict(sample_id=sample, ground_scan_id=scan, support_id=identity(capture, "support_id"), revision=rev,
                study_sha256=digest(study_bytes), capture_sha256=digest(capture_bytes), contact_trace=contact, **fit)


def straight_fields(study,spec,rev,scale,folder,brush_name,member="straight.npz",*,stiffness=None):
    times = profile_times(spec["times_since_release_s"])
    width = ribbon(spec["width"])
    with Engine(study) as brush:
        parent = last_revision(brush,study["actions"][:rev-1])
        stroke_start_clock = brush.stats()["time_seconds"]
        mg_per_volume = scale["mm3_per_volume_unit"] * scale["density_mg_per_mm3"]
        weighed = "charge_calibration" in study
        incoming = brush.weigh() if weighed else None
        before = incoming["brushes"][brush_name]["total_mg"] if weighed else brush.stats()["brushes"][brush_name]["load"] * mg_per_volume
        pitch = scale["mm_per_material_unit"] / brush.pixels_per_unit
        crop = None
        if "coupon_xywh_mm" in spec:
            crop = coupon_crop(brush,spec["coupon_xywh_mm"],pitch)
            if any(brush.surface("amount",crop)):
                raise ValueError("a pull coupon must be clean before the selected release")
            previous = incoming["on_canvas"]["total_mg"] if weighed else brush.canvas_amount()*mg_per_volume
        action = study["actions"][rev-1]
        contact = contact_trials.clock(spec,stiffness)
        joined = None
        if "contact_film" in spec:
            joined = contact_film.freeze(spec["contact_film"], contact, brush.rectangle(crop), pitch,
                                         float(action["points"][-1][0]))
        traces = {}
        if contact is None:
            brush.apply(action)
        else:
            traces = contact_trials.apply(brush, action, brush_name, pitch, contact)
            contact["stroke_end_ms"] = float(action["points"][-1][0])
        chain = revision_id(parent,encode(action))
        stats = brush.stats()
        if weighed:
            masses=brush.weigh()
            after=masses["brushes"][brush_name]["total_mg"]
            mg=masses["on_canvas"]["total_mg"]
        else:
            after=stats["brushes"][brush_name]["load"] * mg_per_volume
        if crop is not None:
            amount = np.asarray(brush.surface("amount",crop)).sum(dtype=np.float64)/brush.pixels_per_unit**2
            if weighed:
                donor = np.asarray(brush.surface("tracer",crop)).sum(dtype=np.float64)/brush.pixels_per_unit**2
                mg -= previous
                outside = mg-brush.material_mass(amount,donor)["total_mg"]
            else:
                outside = (brush.canvas_amount()-amount)*mg_per_volume-previous
            if abs(outside)>max(.000001,before*.000001):
                raise ValueError("the pull changes net paint mass outside its measured coupon")
        release = stats["time_seconds"]
        backing = None
        if "backing" in spec:
            backing = backing_field(study, brush, spec["backing"], crop, pitch, scale["paint_unit_um"],
                                    rev, chain, 0., folder/(Path(member).stem+"-backing.npz"))
        _,_,w,h = brush.rectangle(crop)
        z = np.empty((len(times),h,w),dtype="<f4")
        for j,t in enumerate(times):
            if j:
                brush.apply(dict(op="wait",seconds=float(t-times[j-1])))
            z[j] = np.asarray(brush.surface("amount",crop)).reshape(h,w)*scale["paint_unit_um"]
    np.savez_compressed(folder/member, sample_id=spec["sample_id"],pitch_xy_mm=[pitch,pitch],
                        model_time_s=times,paint_height_um=z,time_origin="end_of_stroke",**traces)
    if not weighed:
        mg = float(z[0].sum(dtype=np.float64) * pitch**2 / 1000 * scale["density_mg_per_mm3"])
    result = dict(sample_id=spec["sample_id"],revision=rev,revision_id=chain,
                stroke_start_clock_s=stroke_start_clock,release_clock_s=release,
                grid_pitch_mm=pitch,predicted_wet_mass_mg=mg,width=width,
                predicted_on_brush_before_mg=before,predicted_on_brush_after_mg=after)
    if spec.get("require_profile_registration") or joined is not None:
        result["require_profile_registration"] = True
    if contact is not None:
        result["contact_trace"] = contact
    if joined is not None:
        result["contact_film"] = joined
    if backing is not None:
        result["backing"] = backing
    if weighed:
        result["brush_mass_roles"]={"before":"initial condition from loading history","after":"prediction after the held pull"}
    if crop is not None:
        result.update(member=member,coupon_xywh_mm=spec["coupon_xywh_mm"],
                      brush_mass_roles={"before":"prediction from the same charge history","after":"prediction after this pull"})
    return result


def rectangles_overlap(a,b):
    x,y,w,h=a
    X,Y,W,H=b
    return min(x+w,X+W)>max(x,X) and min(y+h,Y+H)>max(y,Y)


def coupon_crop(brush,bounds,pitch):
    cells = np.asarray(bounds,float)/pitch
    if cells.shape!=(4,) or not np.isfinite(cells).all() or not np.allclose(cells,np.rint(cells),rtol=0,atol=1e-7):
        raise ValueError("register the complete coupon to native cell edges")
    return list(brush.rectangle(np.rint(cells).astype(int).tolist()))


def backing_field(study, brush, spec, enclosing, pitch, depth, rev, chain, elapsed, path):
    if ENGINE_ROOT.resolve() != engine_path(ACTIVE_RELEASE).resolve():
        raise ValueError("freezing a backing pair requires engine_release engine")
    settings = registered_backing.settings(spec)
    crop = coupon_crop(brush, settings["crop_xywh_mm"], pitch)
    if enclosing is not None:
        x, y, w, h = enclosing
        bx, by, bw, bh = crop
        if bx < x or by < y or bx+bw > x+w or by+bh > y+h:
            raise ValueError("the backing crop must lie within the selected coupon")
    return registered_backing.freeze(study, brush, rev, chain, crop, settings, elapsed, pitch, depth, path)


def successive_fields(study,spec,brush_name,scale,folder,member_number,*,stiffness=None):
    actions=study["actions"]
    pulls=spec["pulls"]
    revisions=[checkpoint(study,row,"release_revision",brush_name) for row in pulls]
    strokes=[i for i,action in enumerate(actions[:revisions[-1]],1) if action["op"]=="stroke"]
    active=actions[revisions[0]-1:revisions[-1]]
    if revisions!=strokes or any(a["op"] not in ("stroke","wait") for a in active):
        raise ValueError("use three consecutive pulls on the same brush without reloading or wiping")
    setup=actions[:revisions[0]-1]
    charges=[a for a in setup if a["op"]=="load"]
    configured=config_of(study)["brushes"]
    default="flat" if "flat" in configured else next(iter(configured))
    if len(charges)!=1 or charges[0].get("brush",default)!=brush_name:
        raise ValueError("start the three pulls from one charge")
    bounds=[row["coupon_xywh_mm"] for row in pulls]
    if any(rectangles_overlap(a,b) for i,a in enumerate(bounds) for b in bounds[i+1:]):
        raise ValueError("the three pull coupons must have disjoint physical areas")
    results=[]
    for i,(row,rev) in enumerate(zip(pulls,revisions),1):
        member=f"sequence-{member_number}-pull-{i}.npz"
        result=straight_fields(study,row,rev,scale,folder,brush_name,member,stiffness=stiffness)
        if results:
            result["since_previous_release_s"]=result["stroke_start_clock_s"]-results[-1]["release_clock_s"]
        results.append(result)
    return {**{k:identity(spec,k) for k in ("sample_id","support_id","condition_id","ground_scan_id")},"pulls":results}


def handle_enters(points,crop):
    low=np.asarray(crop[:2],float)
    high=low+crop[2:]
    poses=points if len(points)>1 else points*2
    for p,q in zip(poses,poses[1:]):
        if max(p[3],q[3])<=0:
            continue
        start=np.array(p[1:3],float)
        delta=np.array(q[1:3],float)-start
        moving=delta!=0
        if np.any(~moving & ((start<low)|(start>=high))):
            continue
        steps=np.vstack(((low[moving]-start[moving])/delta[moving],(high[moving]-start[moving])/delta[moving]))
        if steps.size==0 or max(0,steps.min(axis=0).max())<=min(1,steps.max(axis=0).min()):
            return True
    return False


def crossing_inventory(brush, name, revision, chain, time):
    weighed = brush.weigh()
    return dict(revision=revision, revision_id=chain, time_s=time,
                brush={k: weighed["brushes"][name][k] for k in INVENTORY_MASSES},
                canvas={k: weighed["on_canvas"][k] for k in INVENTORY_MASSES})


def landing_fields(study,spec,brush_name,scale,folder):
    crossing = checkpoint(study,spec,"crossing_revision",brush_name)
    record_inventory = spec.get("record_inventory", False)
    if type(record_inventory) is not bool:
        raise ValueError("record_inventory must be a boolean")
    if record_inventory and "charge_calibration" not in study:
        raise ValueError("record_inventory needs the independently calibrated brush charge and wet densities")
    inventory = {}
    first,second = spec["landings"]
    revisions = [checkpoint(study,l,"release_revision",brush_name) for l in (first,second)]
    if not crossing<revisions[0]<revisions[1] or [l["stage"] for l in (first,second)]!=["first","second"]:
        raise ValueError("select the next two landings after the crossing, in order")
    segment = study["actions"][crossing:revisions[1]]
    if any(a["op"] not in ("stroke","wait") for a in segment) or sum(a["op"]=="stroke" for a in segment)!=2:
        raise ValueError("use two consecutive landings of the brush that made the crossing, carrying the same paint")
    landings=(first,second)
    reads=[l.get("read_revision",rev) for l,rev in zip(landings,revisions)]
    if any(type(view) is not int or not rev<=view<=len(study["actions"]) for rev,view in zip(revisions,reads)):
        raise ValueError("a receiving-coupon reading must follow its landing on the recorded clock")
    if any(a["op"]!="wait" for a in study["actions"][revisions[1]:max(reads)]):
        raise ValueError("after the second landing use the recorded rest to observe these coupons")
    results = [{},{}]
    relief = None
    with Engine(study) as brush:
        pitch=scale["mm_per_material_unit"]/brush.pixels_per_unit
        crops=[coupon_crop(brush,l["coupon_xywh_mm"],pitch) for l in (first,second)]
        if rectangles_overlap(*crops):
            raise ValueError("the two receiving coupons must have disjoint physical areas")
        observers = {}
        if "relief" in spec:
            if ENGINE_ROOT.resolve() != engine_path(ACTIVE_RELEASE).resolve():
                raise ValueError("freezing crossing relief requires the current engine")
            settings = crossing_relief.settings(spec["relief"], study["actions"][crossing-1]["points"][-1][0])
            crop = coupon_crop(brush, settings["crop_xywh_mm"], pitch)

            def observe_relief(action):
                nonlocal relief
                relief = crossing_relief.freeze(brush, action, crop, pitch, scale["paint_unit_um"], settings,
                                                folder/crossing_relief.MEMBER)

            observers[crossing] = observe_relief
        for rev,chain in walk(brush,study["actions"][:max(reads)],observers):
            if record_inventory and rev in (crossing-1, crossing):
                stats = brush.stats()
                phase = "before" if rev < crossing else "release"
                inventory[phase] = crossing_inventory(brush, brush_name, rev, chain, stats["time_seconds"])
                if rev == crossing:
                    stroke = stats["last_stroke"]
                    tagged = stats.get("tracer", {})
                    inventory["gross_transport_native"] = dict(
                        brush_pickup=stroke["picked_up"], brush_deposit=stroke["deposited"],
                        donor_pickup=tagged.get("last_picked_up", 0.), donor_deposit=tagged.get("last_deposited", 0.),
                        pressure_displaced=stroke.get("displaced_volume"),
                        donor_pressure_displaced=stroke.get("displaced_donor"))
            if rev==crossing:
                crossing_chain=chain
            if rev in (revisions[0]-1,revisions[1]-1):
                idx = revisions.index(rev+1)
                if any(brush.surface("amount",crops[idx])):
                    raise ValueError("a receiving coupon already carries paint immediately before its landing")
            if rev in revisions:
                i=revisions.index(rev)
                row=landings[i]
                if not handle_enters(study["actions"][rev-1]["points"],crops[i]) and not any(brush.surface("amount",crops[i])):
                    raise ValueError("the recorded landing misses its receiving coupon")
                results[i]=dict(stage=row["stage"],sample_id=row["sample_id"],coupon_xywh_mm=row["coupon_xywh_mm"],
                                release_revision=rev,release_revision_id=chain,model_release_time_s=brush.stats()["time_seconds"])
            for i,read_rev in enumerate(reads):
                if rev!=read_rev:
                    continue
                row=landings[i]
                write_measurement(folder/(row["stage"]+".zip"),brush,rev,chain,crops[i])
                results[i].update(read_revision=rev,revision_id=chain,model_read_time_s=brush.stats()["time_seconds"])
                if "backing" in row:
                    elapsed = results[i]["model_read_time_s"] - results[i]["model_release_time_s"]
                    results[i]["backing"] = backing_field(
                        study, brush, row["backing"], crops[i], pitch, scale["paint_unit_um"], rev, chain,
                        elapsed, folder/(row["stage"]+"-backing.npz"))
    result = dict(sample_id=spec["sample_id"],crossing_revision=crossing,revision_id=crossing_chain,landings=results)
    if record_inventory:
        result["inventory"] = inventory
    if relief is not None:
        result["relief"] = dict(relief, ground_scan_id=spec["ground_scan_id"], member=crossing_relief.MEMBER)
    return result


def prediction(design_path,output):
    design_bytes = design_path.read_bytes()
    design = json.loads(design_bytes)
    expected=engine_path(engine_release(design))
    if ENGINE_ROOT.resolve()!=expected.resolve():
        if __name__=="__main__":
            raise RuntimeError("engine selection changed during the trial")
        subprocess.run([sys.executable,__file__,str(design_path),str(output)],check=True)
        with zipfile.ZipFile(output) as pack:
            return json.loads(pack.read("prediction.json"))
    if design["format"]!="flat-brush-trial/1":
        raise ValueError("expected flat-brush-trial/1")
    material = {k:identity(design["material"],k) for k in MATERIAL_KEYS}
    names=("calibration","straight","crossing")
    specs=[design[k] for k in names]
    ids=[identity(r,"sample_id") for r in [*specs,*specs[2]["landings"]]]
    sequences=design.get("successive_pulls",[])
    if not isinstance(sequences,list):
        raise ValueError("supply each successive-pull run as a separate specimen")
    sequence_ids=[]
    for spec in sequences:
        pulls=spec["pulls"]
        if not isinstance(pulls,list) or len(pulls)!=3:
            raise ValueError("record three releases for each charge")
        sequence_ids.extend(identity(row,"sample_id") for row in (spec,*pulls))
    extra=design.get("other_development_sample_ids",[])
    if not isinstance(extra,list) or any(not isinstance(i,str) or not i.strip() for i in extra):
        raise ValueError("identify additional development specimens, if any")
    if "reservoir_calibration" in design:
        extra=[*extra,identity(design["reservoir_calibration"],"sample_id")]
    if "fixed_depth_um" in specs[0]:
        extra=[*extra,identity(specs[0],"depth_reference_id")]
    force = design.get("normal_force_calibration")
    force_paths = []
    if "normal_force_calibration" in design:
        if not isinstance(force, dict):
            raise ValueError("identify the independent normal-force calibration press")
        extra = [*extra, identity(force, "sample_id")]
        force_paths = [design_path.parent / identity(force, key) for key in ("study", "capture")]
    specimens=ids+extra+sequence_ids
    if len(set(specimens))!=len(specimens):
        raise ValueError("development and evaluation specimens must have distinct physical identities")
    all_specs=[*specs,*sequences]
    all_names=[*names,*(f"sequence-{number}" for number in range(1,len(sequences)+1))]
    source_paths=[design_path.parent/r["study"] for r in all_specs]
    if output.resolve() in {p.resolve() for p in [design_path,*source_paths,*force_paths]}:
        raise ValueError("write the prediction to a separate file")
    source_bytes=[path.read_bytes() for path in source_paths]
    source_hashes={n:digest(data) for n,data in zip(all_names,source_bytes)}
    studies=[json.loads(data) for data in source_bytes]
    del source_bytes
    brush=identity(design,"brush")
    scans=[identity(spec,"ground_scan_id") for spec in all_specs]
    if set(scans[:3])&set(scans[3:]) or len(set(scans[3:]))!=len(sequences):
        raise ValueError("register a separate ground scan for each independent successive-pull run")
    for study,spec in zip(studies,all_specs):
        cc=config_of(study)["canvas"]
        if cc.get("ground_map",{}).get("sample_id")!=identity(spec,"ground_scan_id"):
            raise ValueError("each native replay must identify its registered ground scan")
    rho=volume_scale.positive(design["density_mg_per_mm3"])
    donor_rho=volume_scale.positive(design["donor_density_mg_per_mm3"])
    reservoir=design.get("reservoir_calibration")
    if reservoir is not None:
        reservoir=apply_weighing(studies,reservoir,brush,material,rho,donor_rho)
    elif any("charge_calibration" in s for s in studies):
        raise ValueError("document the independent reservoir weighing in the joined design")
    rev=checkpoint(studies[0],specs[0],"release_revision",brush)
    straight_rev=checkpoint(studies[1],specs[1],"release_revision",brush)
    for s,r in zip(studies[:2],(rev,straight_rev)):
        if any(a["op"]=="stroke" for a in s["actions"][:r-1]):
            raise ValueError("a fresh straight coupon must contain one brush pull")
    output.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        folder=Path(tmp)
        scale,trials=coupled_fit(studies[0],rev,specs[0],rho,material["formulation"],folder/"fit.zip")
        effective=[snapshot(s,scale["paint_unit_um"]) for s in studies]
        controls=[common(s,brush,include_response=bool(sequences)) for s in effective]
        if any(control!=controls[0] for control in controls[1:]):
            raise ValueError("hold the active brush geometry, material, ground units and native settings fixed across specimens")
        fit = force_calibration(force, *force_paths, material, effective[1], scale, brush) if force_paths else None
        stiffness = fit["normal_stiffness_n_per_mm"] if fit else None
        straight=straight_fields(effective[1],specs[1],straight_rev,scale,folder,brush,stiffness=stiffness)
        crossing=landing_fields(effective[2],specs[2],brush,scale,folder)
        members=["straight.npz","first.zip","second.zip"]
        if "relief" in crossing:
            members.append(crossing["relief"]["member"])
        series=[successive_fields(study,spec,brush,scale,folder,i,stiffness=stiffness)
                for i,(study,spec) in enumerate(zip(effective[3:],sequences),1)]
        members.extend(row["member"] for run in series for row in run["pulls"])
        results = [straight, *crossing["landings"], *(row for run in series for row in run["pulls"])]
        members.extend(row["backing"]["member"] for row in results if "backing" in row)
        meta=dict(format="flat-brush-prediction/1",engine=ENGINE_ID,kernel=NATIVE_ID,material=material,scale=scale,
                  development_sample_ids=[ids[0],*extra],donor_density_mg_per_mm3=donor_rho,common_settings=controls[0],
                  straight=straight,crossing=crossing,fit_trials=trials,design_sha256=digest(design_bytes),
                  ground_scans=dict(zip(all_names,scans)),
                  input_sha256=source_hashes,
                  member_sha256={name:digest((folder/name).read_bytes()) for name in members})
        if reservoir is not None:
            meta["reservoir_calibration"]=reservoir
        if fit is not None:
            meta["normal_force_calibration"]=fit
        if series:
            meta["successive_pulls"]=series
        target=folder/"prediction.zip"
        with zipfile.ZipFile(target,"w") as archive:
            archive.writestr(entry("prediction.json"),encode(meta))
            for name in members:
                archive.writestr(entry(name),(folder/name).read_bytes())
        os.replace(target,output)
    return meta


if __name__=="__main__":
    prediction(args.design,args.output)
