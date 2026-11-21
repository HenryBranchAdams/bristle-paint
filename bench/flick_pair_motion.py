"""Compare shared and hair-specific bend limits on the same loaded flick and two prints."""
import argparse
import ctypes as ct
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from filmed_paths import MARKS, movie, observe, setup
from bend_path import match_tip_path
from flick_groove_direction import directions, region_interior
from flick_closeup import FULL, design, sample
from filmed_lift import frame
from flick_sections import FOURTH, OUT as SECTIONS, REGISTERED
from flick_surface import DONOR
from flick_track_duration import STRIPS, contributions, traced_deposits
from lift_gesture_replay import receiver_actions
from pressed_flank import path
from prepared_ground import geometry
from sliding_release import recovery_kernel
from support_handoff import check_ledger
from wet_tile import Engine, NATIVE_ID, ROOT, save

OUT = ROOT / "outputs/paint-physics/evidence/pair-motion"
# Use the shipping per-hair flex as a relative compliance. Normalize by its actual
# mean on this particular flat so the two trials have the same mean offset limit.
HOOK = """
extern "C" void motion_track_steps(int factor) { motion_track_factor = factor; }
extern "C" void motion_trial(Engine *engine, int tool, bool vary) {
    auto &hairs = engine->brushes[tool].hairs;
    double total = 0;
    for (const Hair &hair : hairs) total += hair.flex;
    for (Hair &hair : hairs)
        hair.motion_factor = vary ? float(hair.flex * hairs.size() / total) : 1.f;
}
"""
MODES = (("starter", 0., False), ("common 0.2 mm", .2, False),
         ("per hair 0.2 mm", .2, True), ("common 0.6 mm", .6, False),
         ("per hair 0.6 mm", .6, True))


def motion_kernel(extra_source="", extra_swaps=()):
    swaps = [("struct Hair {","static int motion_track_factor=0;\nstruct Hair {"),
             ("(.78f/recovery_refine)","(.78f/(motion_track_factor ? motion_track_factor : recovery_refine))"),
             ("float bend_across = 0,", "float motion_factor=1; float bend_across = 0,"),
             ("b.bend_indent,b.bend_limit);","b.bend_indent,b.bend_limit*a.motion_factor);")]
    return recovery_kernel(HOOK+extra_source,[*swaps,*extra_swaps])


def bend(brush, limit, name="flat"):
    ground = brush.config["canvas"]["ground_map"]
    mm = ground["mm_per_unit"]
    brush.lib.bp_set_retained_bend(brush.handle, brush.brushes[name], limit/mm,
                                   ground["full_indent_um"]/(1000*mm))


def pair_motion(events, crossings):
    """Compare only identical ordinal neighbors crossing both registered sections."""
    i, j = STRIPS.index(75), STRIPS.index(105)
    usable = np.isfinite(crossings[[i,j]]).all(axis=0)
    neighbors = usable[1:] & usable[:-1]
    if not neighbors.any():
        return None
    spacing = np.diff(crossings[[i,j]], axis=1)[:,neighbors]
    dx = crossings[j,usable] - crossings[i,usable]
    change = spacing[1] - spacing[0]
    supply = contributions(events,crossings)["overlap"]
    shared = next((r for r in supply if r["y0"]==75 and r["y1"]==105), {})
    return dict(pairs=int(neighbors.sum()), pair_indices=np.flatnonzero(neighbors).tolist(),
                spacing_change_px=change.tolist(), spacing_rms_px=float(np.mean(change**2)**.5),
                reversed_order=int((spacing.prod(axis=0)<0).sum()), centroid_travel_px=float(dx.mean()),
                common_tip_supply=shared.get("common_share"))


def replay(phys, mark, mode, fine, lib, *, support="prepared", bed="bare", charge=.86, reset=False, corrected=False, matched_paths=None, tip_maps=None, stage_probe=None, track_steps=None, squeeze=True, leveling=True, contact_trial=None):
    doc = geometry(setup(mark["paper"]),support,True)
    doc.update(bundle_contact={"drive":"previous_contact"},wet_tip_shape="exterior_fraction")
    # Match the existing photographed gesture for bare panels. For fresh/set strata
    # freeze leveling so the two donor geometries survive the different delays.
    if bed != "bare" or not leveling:
        del doc["leveling"]
    if not squeeze:
        doc["wet_rework"]["squeeze_depth"]=0
    gesture, _, _ = path(doc,mark,"late")
    label, limit, vary = mode
    hops = fine if track_steps is None else track_steps
    load = dict(doc["actions"][3],amount=charge,color="#dfc2b3",tracer=int(bed=="bare"))
    rms_path = None
    if corrected:
        key = (mark["mark"], label)
        if key not in matched_paths:
            assert bed=="bare" and support=="prepared" and charge==.86 and fine==1
            lib.recovery_settings(0,1)
            lib.motion_track_steps(1)
            original = dict(doc,actions=[load,gesture])
            bent = dict(original,retained_bend_mm={"flat":limit})
            def configure(brush):
                lib.motion_trial(brush.handle,brush.brushes["flat"],vary)
            matched,rms_path = match_tip_path(original,bent,Engine,configure)
            matched_paths[key] = (matched["actions"][-1], rms_path)
            if mark["mark"]==4 and not vary:
                save(OUT/"matched-tip-path.json",dict(matched,actions=[load,matched["actions"][-1],*receiver_actions(doc)]))
        gesture,rms_path = matched_paths[key]
    h,w = phys[4].shape
    rect = (0,0,w,h)
    with Engine(doc) as brush:
        if contact_trial:
            contact_trial(brush,False)
        def rgb():
            return np.frombuffer(brush.pixels(rect)[2],np.uint8).reshape(h,w,3)
        if lib:
            lib.recovery_settings(0,1)
            lib.motion_track_steps(1)
        if bed != "bare":
            for action in (doc["actions"][0], DONOR, doc["actions"][2]):
                brush.apply(action)
            if bed=="set":
                brush.apply(dict(op="wait",seconds=13*doc["open_seconds"]))
        brush.apply(load)
        before = rgb().astype(float)
        inspect_band = (stage_probe is not None and mark["mark"]==4 and bed=="bare" and charge==.86
                        and support=="prepared" and (limit==0 or corrected))
        if inspect_band:
            albedo_before = np.frombuffer(brush.pixels(rect,albedo=True)[2],np.uint8).reshape(h,w,3).astype(float)
        initial = hashlib.sha256(brush.hair_states("flat"))
        for plane in ("free_surface_um","amount","tracer","mobile"):
            initial.update(brush.surface(plane))
        if lib:
            lib.recovery_settings(0,fine)
            lib.motion_track_steps(hops)
            lib.motion_trial(brush.handle,brush.brushes["flat"],vary)
        bend(brush,limit)
        if contact_trial:
            contact_trial(brush,True)
        pair_time = np.zeros(2)
        previous_ms = gesture["points"][0][0]
        def overlap(ms, hairs):
            nonlocal previous_ms
            firm = hairs[:,4]==1
            both = firm[:-1] & firm[1:]
            separation = np.linalg.norm(np.diff(hairs[:,2:4],axis=0),axis=1)
            touching = separation < hairs[:-1,5] + hairs[1:,5]
            pair_time[:] += (ms-previous_ms)*np.array([both.sum(),(both & touching).sum()])
            previous_ms = ms
        events, crossings = traced_deposits(brush,gesture,on_sample=overlap)
        if tip_maps is not None and mark["mark"]==4 and support=="prepared" and bed=="bare" and charge==.86 and fine==hops==1:
            if corrected or limit==0:
                tips=events[events["kind"]==1]
                height=doc["canvas"]["ground_map"]["paint_unit_um"]
                depth=np.zeros((crossings.shape[1],brush.height,brush.width))
                np.add.at(depth,(tips["first_hair"],tips["y"],tips["x"]),
                          tips["volume"]*height*brush.pixels_per_unit**2)
                tip_maps[label]=depth
        image = rgb()
        signal = (image.astype(float)-before)@phys[3]/(phys[3]@phys[3])
        valid = phys[5]
        if inspect_band:
            unit=doc["canvas"]["ground_map"]["paint_unit_um"]
            final_depth=np.asarray(brush.surface("amount",rect)).reshape(h,w)*unit
            albedo=np.frombuffer(brush.pixels(rect,albedo=True)[2],np.uint8).reshape(h,w,3)
            albedo_signal=(albedo-albedo_before)@phys[3]/(phys[3]@phys[3])
        stats = brush.stats()
        held, error = check_ledger(brush)
        def stocks():
            return hashlib.sha256(brush.hair_states("flat")).hexdigest()
        post = stocks()
        if reset:
            bend(brush,0)  # Bypass the bending term only on the receiver strokes.
        prints = []
        for action in receiver_actions(doc):
            brush.apply(action)
            state = brush.stats()
            tag = state["tracer"]
            prints.append(dict(net=state["last_stroke"]["deposited"]-state["last_stroke"]["picked_up"],
                               tagged=tag["last_deposited"]-tag["last_picked_up"]))
            error = max(error,check_ledger(brush)[1])
        row = dict(mark=mark["mark"],mode=label,refinement=fine,tip_track_steps=hops,support=support,bed=bed,charge=charge,
                   disable_bend_on_prints=reset,matched_path_rms=rms_path,initial=initial.hexdigest(),post_stroke=post,
                   image_sha256=hashlib.sha256(image).hexdigest(),ledger_error=error,
                   held=stats["brushes"]["flat"]["load"],tagged_held=held,prints=prints,
                   firm_pair_ms=pair_time[0], overlapping_firm_pair_ms=pair_time[1],
                   pair_motion=pair_motion(events,crossings) if mark["mark"]==4 else None)
        if bed=="bare":
            row["whole_rms"]=float(np.mean((signal[valid]-phys[4][valid])**2)**.5)
            row["tail_rows"]=phys[7](signal)["tail"]
        if inspect_band:
            x,y,cw,ch,mask = stage_probe
            region = np.s_[y:y+ch,x:x+cw]
            band = events[(events["x"]>=x)&(events["x"]<x+cw)&(events["y"]>=y)&(events["y"]<y+ch)]
            signed = np.where(band["kind"]==0,-1.,1.)*band["volume"]
            exchange=np.zeros((ch,cw))
            np.add.at(exchange,(band["y"]-y,band["x"]-x),
                      signed*brush.pixels_per_unit**2*doc["canvas"]["ground_map"]["paint_unit_um"])
            # The clean receiver prints land outside this patch, but their elapsed
            # time can move a wet ridge. Use only fields captured at the first lift.
            direct=np.zeros((ch,cw))
            tips=band[band["kind"]==1]
            np.add.at(direct,(tips["y"]-y,tips["x"]-x),tips["volume"]*brush.pixels_per_unit**2*unit)
            row["redistribution_rms_um"]=float(np.mean((exchange-final_depth[region])[mask]**2)**.5)
            row["stages"]={name:directions(field,mask,.75) for name,field in (
                ("direct_tip_um",direct),
                ("net_contact_um",exchange),("final_depth_um",final_depth[region]),
                ("albedo_contrast",albedo_signal[region]),("visible_contrast",signal[region]))}
        if bed=="set":
            assert held==0 and all(p["tagged"]==0 for p in prints)
        return row,image,signal,crossings


def swapped_delivery(starter,trial,crop,mask):
    """Use one run's per-hair deposition footprints and the other run's rowwise weights."""
    x,y,w,h=crop
    starter=starter[:,y:y+h]
    trial=trial[:,y:y+h]
    base_mass=starter.sum(axis=2)
    trial_mass=trial.sum(axis=2)
    # Compare distributions at the same total tip delivery on each row.
    base_total=base_mass.sum(axis=0)
    trial_total=trial_mass.sum(axis=0)
    assert np.all(base_total>0) and np.all(trial_total>0)
    trial=trial*(base_total/trial_total)[None,:,None]
    rows=[]
    for shape_name,shape in (("starter",starter),("trial",trial)):
        for supply_name,supply in (("starter",starter),("trial",trial)):
            mass=shape.sum(axis=2)
            wanted=supply.sum(axis=2)
            scale=np.divide(wanted,mass,out=np.zeros_like(mass),where=mass>0)
            reassigned=shape*scale[:,:,None]
            # A missing stamp has no measurable shape on this row. Keep its source
            # stamp in place and disclose its share of the compared band's volume.
            missing=mass==0
            reassigned[missing]=supply[missing]
            np.testing.assert_allclose(reassigned.sum(axis=2),wanted,rtol=1e-10,atol=1e-10)
            field=reassigned.sum(axis=0)[:,x:x+w]
            fraction=float(supply[missing].sum()/supply.sum())
            gradient=directions(field,mask,.75)
            minor=gradient["gradient_rms"]*np.sqrt(gradient["off_axis_fraction"])
            rows.append(dict(footprints=shape_name,delivery=supply_name,
                             fallback_share=fraction,texture=gradient,minor_gradient_um_per_px=minor))
    return dict(unscaled_trial_to_starter_total=float(trial_total.sum()/base_total.sum()),rows=rows)


def filmed_contacts(trace, frames):
    """Keep the moving silhouette in context at the original source sampling."""
    indices = (0, 3, 6, 9, 12)
    plate = Image.new("RGB",(len(indices)*185,170),"#faf8f4")
    pen = ImageDraw.Draw(plate)
    windows = []
    for j,index in enumerate(indices):
        location = trace[index]
        image = Image.fromarray(frames[index])
        # observe() pads the registered painting window by 32 source pixels.
        x = int(np.clip(round(location["x"])+32-44,0,image.width-88))
        y = int(np.clip(round(location["y"])+32-32,0,image.height-72))
        box = (x,y,x+88,y+72)
        plate.paste(image.crop(box).resize((176,144),Image.Resampling.NEAREST),(j*185+3,22))
        pen.text((j*185+3,4),f'Frame {location["frame"]} / {location["ms"]:.0f} ms',fill="black")
        windows.append(dict(frame=location["frame"],ms=location["ms"],padded_crop=box))
    plate.save(OUT/"Moving-tuft.png")
    return windows


def main(video):
    OUT.mkdir(exist_ok=True,parents=True)
    specs = [*MARKS,FOURTH]
    marks = json.loads((REGISTERED/"comparison.json").read_text())["marks"]
    clock = movie(video)
    physical = []
    for mark,spec in zip(marks,specs,strict=True):
        trace,frames,observed = observe(video,clock,mark["mark"],spec)
        physical.append(observed)
        if mark["mark"]==4:
            film_windows = filmed_contacts(trace,frames)
    windows = json.loads((SECTIONS/"sections.json").read_text())["windows_y_x0_x1"]
    reference = json.loads((SECTIONS/"groove-directions.json").read_text())
    x,y,w,h,_,_,mask = region_interior(np.array(windows),physical[-1][5])
    assert [x,y,w,h]==reference["crop_xywh"] and mask.sum()==reference["sites"]
    old = json.loads((ROOT/"outputs/paint-physics/evidence/suspended-coat/flicks.json").read_text())
    stock = replay(physical[-1],marks[-1],MODES[0],1,None)[0]
    rows = []
    images = {"Filmed oil":Image.fromarray(physical[-1][1])}
    controls = {}
    matched_paths = {}
    tip_maps = {}
    with motion_kernel() as lib:
        lib.motion_track_steps.argtypes=[ct.c_int]
        lib.motion_track_steps.restype=None
        lib.motion_trial.argtypes=[ct.c_void_p,ct.c_int,ct.c_bool]
        lib.motion_trial.restype=None
        lib.recovery_settings.argtypes=[ct.c_float,ct.c_int]
        lib.recovery_settings.restype=None
        def test(i, mode, fine=1, **settings):
            row,image,signal,crossings = replay(physical[i],marks[i],mode,fine,lib,matched_paths=matched_paths,tip_maps=tip_maps,
                                               stage_probe=(x,y,w,h,mask),**settings)
            if i==3 and row["bed"]=="bare":
                row["direction"] = directions(signal[y:y+h,x:x+w],mask,.75)
                # Align the whole tuft horizontally from the simulated crossings alone.
                # Subpixel linear interpolation itself attenuates fine detail. Shift the
                # baseline by the same fractions as a separate interpolation control.
                key = (row["support"], row["charge"], fine, row["tip_track_steps"])
                if mode == MODES[0]:
                    controls[key] = (crossings, signal)
                original, baseline_signal = controls[key]
                offsets = []
                for initial, current in zip(original[:3], crossings[:3], strict=True):
                    shared = np.isfinite(initial) & np.isfinite(current)
                    assert shared.any()
                    offsets.append(float(np.median(current[shared]-initial[shared])))
                shift = np.interp(np.arange(y,y+h),STRIPS[:3],offsets)
                xx = np.arange(x,x+w)
                def aligned(field, displacements):
                    patch = np.array([np.interp(xx+delta,np.arange(field.shape[1]),field[y+j])
                                      for j,delta in enumerate(displacements)])
                    return directions(patch,mask,.75)
                row["median_shift_px_by_section"] = offsets
                row["aligned_direction"] = aligned(signal,shift)
                row["baseline_fractional_shift"] = aligned(baseline_signal,shift-np.rint(shift))
                if row["charge"]==.86 and row["support"]=="prepared" and fine==row["tip_track_steps"]==1:
                    images[mode[0]+(" / tip match" if row["matched_path_rms"] else "")]=Image.fromarray(image)
            rows.append(row)
            return row
        for i in range(4):
            for mode in MODES:
                row=test(i,mode)
                if mode==MODES[0]:
                    prior=next(r for r in old["filmed"] if r["mark"]==i+1 and r["law"]=="resolved")
                    assert abs(row["whole_rms"]-prior["rms"])<1e-10
                    if i==3:
                        assert all(row[k]==v for k,v in stock.items())
        for i in range(4):
            for mode in MODES[-2:]:
                test(i,mode,corrected=True)
        for mode in MODES:
            test(3,mode,2)
            test(3,mode,support="smooth")
            test(3,mode,charge=.2)
            for bed in ("wet","set"):
                persistent=test(3,mode,bed=bed)
                if bed=="wet" and mode[1]:
                    bypass=test(3,mode,bed=bed,reset=True)
                    for k in ("post_stroke","initial","image_sha256","tagged_held","held"):
                        assert persistent[k]==bypass[k]
        for mode in MODES[-2:]:
            test(3,mode,2,corrected=True)
            test(3,mode,support="smooth",corrected=True)
            test(3,mode,charge=.2,corrected=True)
            wet = test(3,mode,bed="wet",corrected=True)
            bypass = test(3,mode,bed="wet",reset=True,corrected=True)
            assert wet["post_stroke"]==bypass["post_stroke"] and wet["tagged_held"]==bypass["tagged_held"]
            test(3,mode,bed="set",corrected=True)
        for pose,foot in ((1,2),(2,1),(1,4),(4,1),(4,4),(8,8)):
            test(3,MODES[0],pose,track_steps=foot)
            test(3,MODES[-1],pose,corrected=True,track_steps=foot)
    groups={}
    for row in rows:
        key=(row["mark"],row["bed"],row["support"],row["charge"])
        groups.setdefault(key,set()).add(row["initial"])
    assert all(len(values)==1 for values in groups.values())
    swaps={name:swapped_delivery(tip_maps["starter"],depth,(x,y,w,h),mask)
           for name,depth in tip_maps.items() if name!="starter"}
    save(OUT/"delivery-swap.json",dict(kernel=NATIVE_ID,analysis_crop=list(map(int,(x,y,w,h))),results=swaps))
    metric=next(v for v in reference["values"] if v["filter_sigma_px"]==.75)
    save(OUT/"comparisons.json",dict(kernel=NATIVE_ID,source_filter_px=.75,
        closeup=metric["views"]["registered close-up"], moving_source=film_windows,
        filmed_tail_rows=physical[-1][7](physical[-1][4])["tail"],rows=rows))
    registration=json.loads((SECTIONS/"closeup.json").read_text())
    detail=registration["detail_box"]
    height,width=detail[3]-detail[1],detail[2]-detail[0]
    v,u=np.mgrid[:2*height,:2*width]
    left,top=FOURTH[0][:2]
    coords=np.column_stack((left+detail[0]+(u.ravel()+.5)/2-.5,top+detail[1]+(v.ravel()+.5)/2-.5))
    zoom=frame(video,registration["time_seconds"],FULL)
    close=sample(zoom,design(coords)@np.asarray(registration["transform"]))
    zoom_image=Image.fromarray(np.clip(close.reshape(2*height,2*width,3),0,255).astype(np.uint8))
    chosen=["Filmed oil","starter","common 0.6 mm","common 0.6 mm / tip match","per hair 0.6 mm / tip match"]
    plate=Image.new("RGB",(len(chosen)*192,248+2*(detail[3]-detail[1])),"#faf8f4")
    draw=ImageDraw.Draw(plate)
    for j,label in enumerate(chosen):
        left=3+j*192
        im=images[label]
        draw.text((left,3),label,fill="black")
        plate.paste(im,(left,19))
        inset=im.crop(detail)
        draw.text((left,224),"Later registered close-up" if j==0 else "Native detail at 2x",fill="black")
        plate.paste(zoom_image if j==0 else inset.resize((2*width,2*height),Image.Resampling.NEAREST),(left,243))
    plate.save(OUT/"Loaded-flick.png")


def transport(video):
    """Separate the two mechanisms that can move a direct deposit after it arrives."""
    mark=json.loads((REGISTERED/"comparison.json").read_text())["marks"][3]
    phys=observe(video,movie(video),4,FOURTH)[2]
    windows=json.loads((SECTIONS/"sections.json").read_text())["windows_y_x0_x1"]
    x,y,w,h,_,_,mask=region_interior(np.array(windows),phys[5])
    rows=[]
    with motion_kernel() as lib:
        lib.motion_track_steps.argtypes=[ct.c_int]
        lib.motion_track_steps.restype=None
        lib.motion_trial.argtypes=[ct.c_void_p,ct.c_int,ct.c_bool]
        lib.motion_trial.restype=None
        lib.recovery_settings.argtypes=[ct.c_float,ct.c_int]
        lib.recovery_settings.restype=None
        for pose in (1,2,4):
            for squeeze,leveling in ((True,True),(False,True),(True,False),(False,False)):
                row,_,_,_=replay(phys,mark,MODES[0],pose,lib,track_steps=2,
                                 stage_probe=(x,y,w,h,mask),squeeze=squeeze,leveling=leveling)
                rows.append(dict(squeeze=squeeze,leveling=leveling,**row))
                if not squeeze and not leveling:
                    assert row["redistribution_rms_um"]<.001
    assert len({r["initial"] for r in rows})==1
    OUT.mkdir(parents=True,exist_ok=True)
    save(OUT/"transport.json",dict(kernel=NATIVE_ID,rows=rows))


def crossings(archive):
    from flick_section_crossings import main as score_crossings
    modes={name:(limit,vary) for name,limit,vary in MODES}
    with motion_kernel() as lib:
        lib.motion_track_steps.argtypes=[ct.c_int]
        lib.motion_track_steps.restype=None
        lib.motion_trial.argtypes=[ct.c_void_p,ct.c_int,ct.c_bool]
        lib.motion_trial.restype=None
        def configure(brush,name):
            limit,vary=modes[name]
            bend(brush,limit,"receiver")
            lib.motion_trial(brush.handle,brush.brushes["receiver"],vary)
        score_crossings(archive,arms=[(name,4,0.) for name in modes],
                        configure_receiver=configure,destination=OUT)
    previous=json.loads((OUT.parent/"suspended-coat"/"loaded-crossings.json").read_text())
    current=json.loads((OUT/"loaded-crossings.json").read_text())
    baseline=[r for r in current["rows"] if r["law"]=="starter"]
    reference=[r for r in previous["rows"] if r["law"]=="resolved"]
    assert len(baseline)==len(reference)==13
    for row,ref in zip(baseline,reference,strict=True):
        for key in ("mark","prefix","wake","receiver_tag","red_region_rgb_mae"):
            assert row[key]==ref[key]


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    source=parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--film",type=Path)
    source.add_argument("--crossings",type=Path)
    source.add_argument("--transport",type=Path)
    args=parser.parse_args()
    if args.film:
        main(args.film)
    elif args.transport:
        transport(args.transport)
    else:
        crossings(args.crossings)
