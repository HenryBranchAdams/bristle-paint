"""Locate bearing losses and subsequent deposits on recorded painting gestures."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import traceback
from time import perf_counter

import numpy as np
from PIL import Image, ImageDraw

import contact_audit as audit
from engine import Engine, NATIVE_ID
from group_release_replay import profile
from lift_gesture_replay import receiver_actions
from material_grid import regrid
from relief_displacement import kernel
from terminal_lift import donor_balance
from tip_support_loss import footprint
from thaw_shoreline import FIXTURES, REFERENCE, read_study, score


CASES = {
    "thaw": ("thaw-shoreline.json.gz", 133, (155,423,331,197)),
    "thaw-ii": ("thaw-ii-shoreline.json.gz", 161, (160,455,340,176)),
}
PHASES = ("Crossing", "First later pull", "Second later pull")
# Body positions are compared along the unchanged handle path, with a
# relative pressure gate to exclude the main ramp and terminal unloading.
BODY_PRESSURE = .55
STOCK = "Stock"
TILT = "Tilt alone"
HINGE = "Pressure and tilt"
HARD_HINGE = "Stronger pressure and tilt"
NO_PUSH = "Pressure and tilt, no displacement"
SHORT_TILT = "Short tilt"
SHORT_PRESS = "Short tilt and press"
SHORT_NO_PUSH = "Short tilt, no displacement"
SHORT_SET_RELIEF = "Short tilt, set underpaint"
ARMS = (STOCK, TILT, HINGE, HARD_HINGE, NO_PUSH, SHORT_TILT, SHORT_PRESS, SHORT_NO_PUSH)


def path_length(action):
    path = np.asarray(action["points"])
    return path[:,0],np.r_[0.,np.linalg.norm(np.diff(path[:,1:3],axis=0),axis=1).cumsum()]


def crop_fields(brush, crop, fields=("amount","mobile","tracer","free_surface_um")):
    return {key: np.asarray(brush.surface(key,crop)).reshape(crop[3],crop[2]) for key in fields}


def image(brush, crop):
    w,h,raw = brush.pixels(crop)
    return np.frombuffer(raw,np.uint8).reshape(h,w,3)


def digest(brush, name):
    return dict(rgb=sha256(brush.pixels()[2]).hexdigest(), amount=sha256(brush.surface("amount")).hexdigest(),
                tracer=sha256(brush.surface("tracer")).hexdigest(), hair=sha256(brush.hair_states(name)).hexdigest(),
                stats=brush.stats())


def transfer_at(e, key, start, end):
    mask = (e["first_hair"] == key) & (e["ms"] >= start) & (e["ms"] < end)
    parcel = e[mask]
    return [float(parcel["volume"][parcel["kind"]==k].sum()) for k in (audit.CORE_ID,audit.EXTERIOR_ID)]


def transitions(action, contact, direct, width_pixels, scale):
    hair_ids = np.unique(contact["hair"]).astype(int)
    times,length = path_length(action)
    limit = BODY_PRESSURE*max(row[3] for row in action["points"])
    groups=[]
    steady=[]
    for i in hair_ids:
        hair=contact[contact["hair"]==i]
        arc=np.interp(hair["ms"],times,length)
        pressure=hair["pressure"]
        central=(arc>=.12*length[-1]) & (arc<.79*length[-1])
        body=central & (pressure>=limit)
        start,stop=np.flatnonzero(np.diff(np.r_[False,hair["supported"]==0,False])).reshape(-1,2).T
        weights=np.r_[np.diff(arc),0.]
        bearing=hair["bearing"][body & (hair["supported"]>0)]
        steady.append(dict(hair=int(i), body_bearing_median_um=float(np.median(bearing)) if bearing.size else None,
                           travel_above_body_pressure_mm=float(weights[body].sum()*scale),
                           unsupported_travel_mm=float(weights[body & (hair["supported"]==0)].sum()*scale),
                           core_at_body_median=float(np.median(hair["core"][body])) if body.any() else None,
                           exterior_at_body_median=float(np.median(hair["exterior"][body])) if body.any() else None))
        for lo,hi in zip(start,stop,strict=True):
            if lo==0 or hi==len(arc):
                continue
            span=(arc[hi]-arc[lo])/width_pixels
            if span < .06:
                continue
            before_ms=float(np.interp(arc[lo]-.20*width_pixels,arc,hair["ms"]))
            after_ms=float(np.interp(arc[hi]+.20*width_pixels,arc,hair["ms"]))
            groups.append(dict(hair=int(i), start_ms=float(hair["ms"][lo]), resume_ms=float(hair["ms"][hi]),
                               span_widths=span, start_pressure=float(pressure[lo]), resume_pressure=float(pressure[hi]),
                               starts_and_resumes_in_body=bool(body[lo] and body[hi]),
                               both_in_middle_of_path=bool(central[lo] and central[hi]),
                               start_mm=float(arc[lo]*scale), resume_mm=float(arc[hi]*scale),
                               bearing_at_recontact_um=float(hair["bearing"][hi]),
                               continuing_neighbors=continuing(contact,direct,int(i),hair["ms"][lo],hair["ms"][hi]),
                               core_at_recontact=float(hair["core"][hi]), exterior_at_recontact=float(hair["exterior"][hi]),
                               dry=self_footprint(hair,lo,hi),
                               own_before=transfer_at(direct,i,before_ms,hair["ms"][lo]),
                               own_after=transfer_at(direct,i,hair["ms"][hi],after_ms)))
    return steady,groups


def continuing(contact, direct, hair, start, end):
    before_recontact=(contact["ms"]>=start) & (contact["ms"]<end)
    names=np.unique(contact["hair"]).astype(int)
    found=[]
    for neighbor in names[(np.abs(names-hair)>0) & (np.abs(names-hair)<=3)]:
        live=contact[before_recontact & (contact["hair"]==neighbor)]
        if len(live) and (live["bearing"]>0).all():
            core,exterior=transfer_at(direct,neighbor,start,end)
            found.append(dict(hair=int(neighbor),min_bearing_um=float(live["bearing"].min()),
                              direct_core=core,direct_exterior=exterior))
    return found


def lane_attribution(spans, before, end, net, residual, events, crop, unit):
    x,y,w,h=crop
    event_sites=(events["y"]-y)*w+events["x"]-x
    for gap in spans:
        projection=gap.pop("dry")
        track=np.asarray(projection["xy"])
        if not gap["both_in_middle_of_path"] or not gap["continuing_neighbors"]:
            continue
        count=len(track)
        track=track[count//4:max(count//4+1,count*3//4)]-[x,y]
        yy,xx=footprint(track,.33*projection["radius"],w,h)
        if not len(xx):
            continue
        window=events[np.isin(event_sites,yy*w+xx)]
        touch=(window["kind"]==1) | (window["kind"]==2)
        during=touch & (window["ms"]>=gap["start_ms"]) & (window["ms"]<gap["resume_ms"])
        same=window["first_hair"]==gap["hair"]
        layer_gain=net[yy,xx]*unit
        contrast=np.abs(end[yy,xx].astype(np.int16)-before[yy,xx]).max(axis=1)
        gap["lane"]=dict(sites=len(xx), median_net_gain_um=float(np.median(layer_gain)),
                         sites_below_1um=int((layer_gain<1.).sum()), median_rgb_change=float(np.median(contrast)),
                         own_direct=float(window["volume"][touch & same].sum()),
                         other_direct_while_unloaded=float(window["volume"][during & ~same].sum()),
                         pressure_net_units=float(residual[yy,xx].sum()),
                         sites_xy=np.column_stack((xx+x,yy+y)).tolist())


def self_footprint(hair, lo, hi):
    return dict(xy=np.column_stack([hair["x"][lo:hi],hair["y"][lo:hi]]).tolist(),
                radius=float(np.median(hair["radius"][lo:hi])))


def plane(e, values, crop):
    x,y,w,h=crop
    return np.bincount((e["y"]-y)*w+e["x"]-x,weights=values,minlength=w*h).reshape(h,w)


def audit_stroke(brush, action, crop, step, scale, tape_path=None):
    width=brush.config["brushes"][action["brush"]]
    old=crop_fields(brush,crop)
    before=image(brush,crop)
    ground=brush.config["canvas"]["ground_map"]
    scale_mm=ground["mm_per_unit"]/brush.pixels_per_unit
    t=perf_counter()
    contact,events,direct=audit.collect(brush,action,crop,step)
    elapsed=perf_counter()-t
    stats=brush.stats()
    end=image(brush,crop)
    after=crop_fields(brush,crop)
    tip=events[events["kind"]==1]
    np.testing.assert_allclose(tip["volume"].sum(),direct["volume"].sum(),rtol=0,atol=.0002)
    np.testing.assert_allclose(tip["donor"].sum(),direct["donor"].sum(),rtol=0,atol=.0002)
    if "tracer" in stats:
        assert abs(donor_balance(brush))<.01
    assert abs(stats["balance_error"])<.05
    scores=score(before,end,old["amount"],after["amount"],action,scale,width,crop)
    steady,spans=transitions(action,contact,direct,width,scale_mm)
    net_transfer=plane(events,events["volume"]*np.where(events["kind"]==0,-1.,1.),crop)
    delta=after["amount"].astype(float)-old["amount"]
    net=delta/brush.pixels_per_unit**2
    residual=net-net_transfer
    lane_attribution(spans,before,end,delta,residual,events,crop,ground["paint_unit_um"])
    classify=np.select([old["amount"]==0,old["mobile"]==0],[0,1],default=2)
    surfaces={}
    for i,label in enumerate(("bare primer","set paint","wet paint")):
        sites=classify==i
        mask=sites[direct["y"]-crop[1],direct["x"]-crop[0]]
        vol=np.bincount(direct["kind"][mask]-audit.CORE_ID,weights=direct["volume"][mask],minlength=2)
        deposited=sites & (net>0)
        surfaces[label]=dict(direct_core=float(vol[0]),direct_exterior=float(vol[1]),
                             net_new_units=float(net[sites].sum()),
                             positive_pressure_residual=float(np.maximum(0.,residual[sites]).sum()),
                             receiving_sites=int(deposited.sum()))
    if tape_path:
        np.savez_compressed(tape_path,contact=contact,events=events,direct=direct,after=after["amount"],
                            before=old["amount"],residual=residual,before_rgb=before,after_rgb=end)
    return dict(rgb_sha256=sha256(end).hexdigest(), elapsed_s=elapsed, width_px=width, pitch_um=1000*scale_mm,
                stats=stats, brush=brush.brush_inventory(action["brush"])["stores"], scores=scores,
                bearing=steady, actual_losses=spans, surface_routes=surfaces,
                positive_pressure_residual=float(np.maximum(0.,residual).sum())), end


def render_report(output, panels):
    crop_height,crop_width=next(iter(panels.values()))[0].shape[:2]
    width=(crop_width+12)*len(panels)+12
    height=(crop_height+23)*len(next(iter(panels.values())))+8
    result=Image.new("RGB",(width,height),"#f3ebdc")
    pen=ImageDraw.Draw(result)
    for i,(label,images) in enumerate(panels.items()):
        x=10+i*(crop_width+12)
        for j,im in enumerate(images):
            y=8+j*(crop_height+23)
            pen.text((x,y),label+" · "+PHASES[j],fill="#23363d")
            result.paste(Image.fromarray(im),(x,y+15))
    result.save(output)


def rock(action, width, tilt, compensate, short=False, reseat=False):
    """Transfer pressure toward the other side of the ferrule, then return."""
    raw=np.asarray([list(row)+[0.] if len(row)==5 else row for row in action["points"]],dtype=float)
    times,arc=path_length(action)
    center=(.34 if short else .43)*arc[-1]
    span=(.34 if short else .67)*width
    hold=(.10 if short else .25)*width
    if reseat:
        press_center=center+.40*width
        press_extent=.23*width
    else:
        press_center,press_extent=center,0.
    end=max(center+span,press_center+press_extent)
    t=np.unique(np.r_[arc,np.arange(max(0.,center-span),min(arc[-1],end),width/12),
                      center-span,center-hold,center+hold,center+span,
                      press_center-press_extent,press_center,press_center+press_extent])
    t=t[(t>=0.) & (t<=arc[-1])]
    lean=np.interp(t,arc,raw[:,5])
    pressure=np.interp(t,arc,raw[:,3])
    signal=np.clip((span-np.abs(t-center))/(span-hold),0,1)
    signal=signal**2*(3-2*signal)
    changed=lean+signal*(-tilt-lean)
    # The current contact law evaluates normalized pressure as p + .56*u*lean.
    # Keep its value fixed at u=-.55, on the side kept down.
    if compensate:
        pressure=np.maximum(.04*signal, pressure-.56*.55*(lean-changed))
    if reseat:
        raised=np.clip(1.-np.abs(t-press_center)/press_extent,0,1)
        pressure=np.minimum(1., pressure+.105*raised**2*(3-2*raised))
    yaw=np.rad2deg(np.unwrap(np.deg2rad(raw[:,4])))
    adjusted=np.column_stack((np.interp(t,arc,times),np.interp(t,arc,raw[:,1]),
                              np.interp(t,arc,raw[:,2]),pressure,np.interp(t,arc,yaw),changed))
    assert min(pressure)>=0. and max(pressure)<=1.
    return dict(action,points=adjusted.tolist())


def case_actions(commands, arm, width):
    if arm==STOCK:
        return commands
    short=arm in (SHORT_TILT,SHORT_PRESS,SHORT_NO_PUSH,SHORT_SET_RELIEF)
    tilt=.96 if arm==HARD_HINGE else (.9 if short else .78)
    return [commands[0],*(rock(command,width,tilt,arm in (HINGE,HARD_HINGE,NO_PUSH),short,arm==SHORT_PRESS)
                          for command in commands[1:])]


def select_pressure(brush, arm):
    if arm in (NO_PUSH,SHORT_NO_PUSH):
        brush.config["wet_rework"]["squeeze_depth"]=0.
    if arm==SHORT_SET_RELIEF:
        brush.lib.bp_pressure_set_underpaint(brush.handle,1)


def measure_arm(brush, actions, crop, arm, step, scales, directory, keep_tapes):
    width=brush.config["brushes"][actions[0]["brush"]]
    commands=case_actions(actions,arm,width)
    rows,frames=[],[]
    for i,action in enumerate(commands):
        if i:
            select_pressure(brush,arm)
        path=directory/f"tape-{i}.npz" if keep_tapes else None
        row,frame=audit_stroke(brush,action,crop,step,scales[i],path)
        scales[i]=row["scores"]["scale"]
        rows.append(row)
        frames.append(frame)
    return rows,frames,commands


def forked(brush, commands, crop, arm, step, scales, directory, keep_tapes, quiet=False):
    process=os.fork()
    if process==0:
        try:
            if quiet:
                rows=[]
                gestures=case_actions(commands,arm,brush.config["brushes"][commands[0]["brush"]])
                brush.lib.bp_audit_contact_step(brush.handle, step)
                for i,action in enumerate(gestures):
                    if i:
                        select_pressure(brush,arm)
                    t=perf_counter()
                    brush.apply(action)
                    elapsed=perf_counter()-t
                    rows.append(dict(elapsed_s=elapsed, rgb_sha256=sha256(image(brush,crop)).hexdigest(),
                                     stats=brush.stats()))
            else:
                rows,frames,gestures=measure_arm(brush,commands,crop,arm,step,scales,directory,keep_tapes)
                np.save(directory/"images.npy",frames)
            (directory/"rows.json").write_text(json.dumps(dict(rows=rows,scales=scales,gestures=gestures))+"\n")
        except BaseException:
            traceback.print_exc()
            os._exit(1)
        os._exit(0)
    _,status=os.waitpid(process,0)
    if status:
        raise RuntimeError(f"{arm} failed with status {status}")
    return json.loads((directory/"rows.json").read_text()), None if quiet else np.load(directory/"images.npy")


def run(case, output, arms, steps, keep_tapes):
    file,prefix,crop=CASES[case]
    source=FIXTURES/file
    doc=read_study(source)
    commands=doc["actions"]
    assert len(commands)>=prefix+3 and all(a["op"]=="stroke" for a in commands[prefix:prefix+3])
    output.mkdir(parents=True,exist_ok=True)
    with kernel(audit.ABI,audit.HOOKS) as lib,Engine(doc) as brush,TemporaryDirectory() as scratch:
        audit.bind(lib)
        t=perf_counter()
        for a in commands[:prefix]:
            brush.apply(a)
        initial=digest(brush,commands[prefix]["brush"])
        preparation=perf_counter()-t
        print("Common prefix",prefix,"seconds",round(preparation,2),flush=True)
        samplings={}
        for step in steps:
            rows,panels,scales={}, {}, [None]*3
            for i,arm in enumerate(arms):
                directory=(output if keep_tapes else Path(scratch))/f"step-{step:g}-arm-{i}"
                directory.mkdir(exist_ok=True)
                results,panels[arm]=forked(brush,commands[prefix:prefix+3],crop,arm,step,scales,directory,keep_tapes)
                if arm==STOCK:
                    scales=results["scales"]
                    if case=="thaw" and step==1.:
                        assert [r["rgb_sha256"] for r in results["rows"]]==REFERENCE["stroke_rgb_sha256"]
                else:
                    assert results["rows"][0]["rgb_sha256"]==rows[STOCK]["rows"][0]["rgb_sha256"]
                timings=[[] for _ in results["rows"]]
                for repetition in range(3 if arm in (STOCK,SHORT_TILT,SHORT_SET_RELIEF) else 1):
                    reference,_=forked(brush,commands[prefix:prefix+3],crop,arm,step,scales,directory,False,quiet=True)
                    for timing,observed,ordinary in zip(timings,results["rows"],reference["rows"],strict=True):
                        assert observed["rgb_sha256"]==ordinary["rgb_sha256"] and observed["stats"]==ordinary["stats"]
                        timing.append(ordinary["elapsed_s"])
                for timing,observed in zip(timings,results["rows"],strict=True):
                    observed["ordinary_s"]=float(np.median(timing))
                    observed["ordinary_samples_s"]=timing
                rows[arm]=results
                info=[(len(s["actual_losses"]),s["scores"]["body"]["0.65"]["break_then_resume"],
                       round(s["stats"]["tracer"]["last_deposited"],3)) for s in results["rows"]]
                print(case,step,arm,info,flush=True)
            samplings[str(step)]=rows
            render_report(output/f"contact-{step:g}.png",panels)
    result=dict(kernel=NATIVE_ID,case=case,prefix=prefix,crop=crop,source_hash=sha256(source.read_bytes()).hexdigest(),
                initial=initial,samplings=samplings,body_min_peak_fraction=BODY_PRESSURE,preparation_s=preparation)
    (output/"contact.json").write_text(json.dumps(result,indent=2)+"\n")
    return result


def compare_lanes(output):
    result=json.loads((output/"contact.json").read_text())
    crop=result["crop"]
    comparisons={}
    for step, arms in result["samplings"].items():
        names=(STOCK,SHORT_TILT,SHORT_NO_PUSH)
        assert all(arm in arms for arm in names)
        if SHORT_SET_RELIEF in arms:
            names=(*names,SHORT_SET_RELIEF)
        marks=[]
        for index in (1,2):
            stroke=arms[SHORT_TILT]["rows"][index]
            probes=[r for r in stroke["actual_losses"] if "lane" in r and r["span_widths"]>=.20]
            common=[]
            for probe in probes:
                common.append(dict(hair=probe["hair"], span_widths=probe["span_widths"],
                                   start_ms=probe["start_ms"], resume_ms=probe["resume_ms"], arms={}))
            for arm in names:
                directory=output/f"step-{float(step):g}-arm-{list(arms).index(arm)}"
                with np.load(directory/f"tape-{index}.npz") as data:
                    for row,probe in zip(common,probes,strict=True):
                        row["arms"][arm]=fixed_lane(data,probe,crop)
            marks.append(common)
        comparisons[step]=marks
    (output/"fixed-lanes.json").write_text(json.dumps(dict(case=result["case"],crop=crop,comparisons=comparisons),
                                                     indent=2)+"\n")


def fixed_lane(data, probe, crop):
    x,y=(np.asarray(probe["lane"]["sites_xy"])-crop[:2]).T
    layer=(data["after"][y,x].astype(float)-data["before"][y,x])*40.
    residual=data["residual"][y,x]
    delta=np.abs(data["after_rgb"][y,x].astype(np.int16)-data["before_rgb"][y,x]).max(axis=1)
    tape=data["events"]
    sites=(tape["y"]-crop[1])*crop[2]+tape["x"]-crop[0]
    on_lane=np.isin(sites,y*crop[2]+x)
    print_at=(tape["kind"]>0)&on_lane
    direct=print_at&((tape["kind"]==1)|(tape["kind"]==2))
    own=tape["first_hair"]==probe["hair"]
    while_off=(tape["ms"]>=probe["start_ms"])&(tape["ms"]<probe["resume_ms"])
    neighboring=tape[direct&~own&while_off]
    by_hair={str(i):float(neighboring["volume"][neighboring["first_hair"]==i].sum())
             for i in np.unique(neighboring["first_hair"])}
    return dict(sites=len(x), sites_below_1um=int((layer<1.).sum()),
                median_prior_um=float(np.median(data["before"][y,x])*40.),
                median_net_gain_um=float(np.median(layer)), median_rgb_delta=float(np.median(delta)),
                pressure_net_units=float(residual.sum()),
                own_direct=float(tape["volume"][direct&own].sum()),
                other_hair_direct=float(tape["volume"][direct&~own].sum()),
                other_hair_direct_during_loss=float(neighboring["volume"].sum()),
                direct_during_loss_by_neighbor=by_hair,
                film_print=float(tape["volume"][print_at&~direct].sum()))


def run_controls(output, arm):
    base=read_study(FIXTURES.parents[1]/"studies/artist-flat.json")
    base.pop("leveling")
    profile(base)
    base["actions"]=base["actions"][:5]+receiver_actions(base)
    output.mkdir(parents=True,exist_ok=True)
    rows={}
    with kernel(audit.ABI,audit.HOOKS) as lib,TemporaryDirectory() as scratch:
        audit.bind(lib)
        directory=Path(scratch)
        for test,pitch,step in (("50um",4,1.),("half-movement",4,.5),("25um",8,1.)):
            doc=regrid(base,pitch)
            actions=doc["actions"]
            crop=(0,0,doc["canvas"]["width"],doc["canvas"]["height"])
            rows[test]={}
            with Engine(doc) as brush:
                for action in actions[:4]:
                    brush.apply(action)
                common=digest(brush,actions[4]["brush"])
                scales=[None]*3
                for selected in (STOCK,arm):
                    result,_=forked(brush,actions[4:7],crop,selected,step,scales,directory,False)
                    if selected==STOCK:
                        scales=result["scales"]
                    plain,_=forked(brush,actions[4:7],crop,selected,step,scales,directory,False,quiet=True)
                    for audit_row,quiet_row in zip(result["rows"],plain["rows"],strict=True):
                        assert audit_row["rgb_sha256"]==quiet_row["rgb_sha256"] and audit_row["stats"]==quiet_row["stats"]
                        audit_row["ordinary_s"]=quiet_row["elapsed_s"]
                    rows[test][selected]=result
                assert rows[test][STOCK]["rows"][0]["rgb_sha256"]==rows[test][arm]["rows"][0]["rgb_sha256"]
                rows[test]["common_state"]=common
            with Engine(doc) as loaded:
                loaded.apply(actions[0])
                audit_row,_=audit_stroke(loaded,actions[1],crop,step,None)
                rows[test]["loaded_draw"]=audit_row
            print(test,[(name,[round(x["stats"]["tracer"]["last_deposited"],3) for x in rows[test][name]["rows"]])
                        for name in (STOCK,arm)],flush=True)
    (output/"controls.json").write_text(json.dumps(dict(kernel=NATIVE_ID,arm=arm,results=rows),indent=2)+"\n")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case",choices=CASES,default="thaw")
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--arms",nargs="+",choices=(*ARMS,SHORT_SET_RELIEF),default=ARMS)
    parser.add_argument("--standard-only",action="store_true")
    parser.add_argument("--keep-tapes",action="store_true")
    parser.add_argument("--controls",choices=ARMS[1:],help="test one frozen gesture on loaded and wet controls at two pitches")
    parser.add_argument("--compare-lanes",action="store_true",
                        help="compare fixed native sites after a three-arm run with --keep-tapes")
    a=parser.parse_args()
    if a.compare_lanes:
        compare_lanes(a.output)
    elif a.controls:
        run_controls(a.output,a.controls)
    else:
        run(a.case,a.output,dict.fromkeys((STOCK,*a.arms)),(1.,) if a.standard_only else (1.,.5),a.keep_tapes)
