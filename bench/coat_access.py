"""Separate paint supplied by the exterior from its effect on tip contact."""
import argparse
import ctypes as ct
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from blue_lanes import chroma
from feed_retention import prefix
from flick_loading import stocks
from lift_gesture_replay import receiver_actions
from relief_displacement import kernel
from second_pull import image_at, metrics, study
from selective_wipe import BODY, wipe_across
from support_handoff import check_ledger
from wet_tile import Engine, NATIVE_ID, ROOT, save
from wiped_transport import profile_persistence

OUT=ROOT/"outputs/paint-physics/evidence/coat-access"
CONTROL=OUT.parent/"selective-wipe/comparison.json"
ARMS=(("Recommended",0,1),("Hold outer paint",0,0),("Omit wet grain boost",1,1),
      ("Hold outer + omit boost",1,0),("Geometric contact",2,1),("Exterior-only wet area",3,1))
HOOKS=[
    ("struct Engine {","""static int grain_trial=0;
static bool print_exterior=true;
struct Engine {
    int access_row=0, access_width=0, access_height=0;
    double *access_volumes=nullptr;"""),
    ("if (coated_contact)\n                    contact_grain", "float core_grain=contact_grain;\n                if (coated_contact && grain_trial!=1)\n                    contact_grain"),
    ("float demand = wanted * shape * contact_grain", "if (grain_trial==2) contact_grain=1;\n                float demand = wanted * shape * contact_grain"),
    ("                    swept_tip += qt;", """                    if (grain_trial==3 && contact_grain>0) qt *= core_grain/contact_grain;
                    swept_tip += qt;"""),
    ("                qs += std::min(skin_left - qs, uncovered);","""                if (!contact_feed.active() && grain_trial==3 && contact_grain>0) qt *= core_grain/contact_grain;
                qs += std::min(skin_left - qs, uncovered);"""),
    ("qs *= 1.f - flank;", """qs *= 1.f - flank;
                if (!print_exterior) qs=0;
                if (access_volumes && ix<access_width && iy>=access_row && iy<access_row+access_height) {
                    auto *v=access_volumes+3*((iy-access_row)*access_width+ix);
                    v[0]+=qt; v[1]+=qs; v[2]+=double(qt)*a.tip.color.tracer+double(qs)*a.skin.color.tracer;
                }""")]
ABI="""
extern "C" void access_mode(int grain,int outside){grain_trial=grain; print_exterior=outside!=0;}
extern "C" void access_window(Engine *e,int row,int width,int height,double *out) {
    e->access_row=row; e->access_width=width; e->access_height=height; e->access_volumes=out;
}
"""
POINTER=np.ctypeslib.ndpointer(np.float64,flags="C_CONTIGUOUS")


def arm(lib, controls):
    lib.access_mode(*controls)


def dry(lib, support, case, controls, peak):
    doc,paint=study(.86,support)
    load,*actions=doc["actions"]
    with Engine(doc) as brush:
        brush.apply(dict(load,amount=.2))
        target=stocks(brush).sum()
    arm(lib,(0,1))
    with Engine(doc) as brush:
        brush.apply(load)
        if case=="wiped":
            wipe_across(brush,"Even",target)
        assert lib.bp_begin_store_origin(brush.handle,brush.brushes["flat"],2,0)
        start=prefix(brush)
        arm(lib,controls)
        steps=[]
        images=[]
        for i,a in enumerate(actions[:2]):
            rect=(0,100*i,300,100)
            raw=np.zeros((100,300,3))
            lib.access_window(brush.handle,rect[1],300,100,raw)
            z=np.array(brush.surface("ground_um",rect)).reshape(100,300)[BODY]
            blank=image_at(brush,rect)
            assert not np.any(brush.surface("amount",rect))
            path=a if peak==.58 else dict(a,points=[[t,x,y,p*peak/.58,ang] for t,x,y,p,ang in a["points"]])
            brush.apply(path)
            state=brush.stats()
            _,err=check_ledger(brush)
            rgb=image_at(brush,rect)
            depth=np.array(brush.surface("amount",rect)).reshape(100,300)*doc["canvas"]["ground_map"]["paint_unit_um"]
            ground={"whole":np.ones_like(z,bool)}
            if z.max()>z.min():
                ground.update(valleys=z<=np.quantile(z,.25),crowns=z>=np.quantile(z,.75))
            footprint={}
            for region,mask in ground.items():
                v=raw[BODY][mask]
                footprint[region]=dict(cells=int(mask.sum()),tip_store=float(v[:,0].sum()),
                    exterior_store=float(v[:,1].sum()),from_initial_exterior=float(v[:,2].sum()),
                    directly_printed=int(np.count_nonzero(v[:,:2].sum(axis=1))))
            tip,skin,origin=raw.sum(axis=(0,1))
            assert tip+skin<=state["last_stroke"]["deposited"]+.0001
            assert origin<=state["tracer"]["last_deposited"]+.0001
            if not controls[1]:
                assert skin==0
            profiles=chroma(rgb[BODY])
            varying=np.ptp(profiles,axis=0)>0
            persistence=profile_persistence(profiles,20) if np.any(varying[:-20]&varying[20:]) else None
            steps.append(dict(deposit=state["last_stroke"]["deposited"],tip_store_in_footprint=tip,
                exterior_store_in_footprint=skin,original_exterior_in_footprint=origin,
                original_exterior_deposited=state["tracer"]["last_deposited"],
                regions=footprint,displaced=state["last_stroke"]["displaced_volume"],
                remaining=state["brushes"]["flat"]["load"], balance=err,
                visible_corr_1mm=persistence,
                p95_um=float(np.percentile(depth[BODY],95)),**metrics(rgb,blank,paint,depth)))
            images.append(Image.fromarray(rgb))
    return dict(support=support,case=case,peak=peak,prefix=start,steps=steps),images


def wet(lib,controls):
    doc=json.loads((ROOT/"studies/artist-flat.json").read_text())
    arm(lib,(0,1))
    with Engine(doc) as brush:
        for a in doc["actions"][:4]:
            brush.apply(a)
        start=prefix(brush)
        arm(lib,controls)
        steps=[]
        for i,a in enumerate([doc["actions"][4],*receiver_actions(doc)]):
            brush.apply(a)
            state=brush.stats()
            tag=state["tracer"]
            held,err=check_ledger(brush)
            if i:
                assert not tag["last_picked_up"]
            steps.append(dict(deposit=state["last_stroke"]["deposited"],blue_picked=tag["last_picked_up"],
                blue_deposited=tag["last_deposited"],blue_left=held,balance=err,
                displaced=state["last_stroke"]["displaced_volume"]))
    return dict(prefix=start,steps=steps)


def pairs(lib):
    rows=[]
    # Reuse the overlapping two-tip crossing, with a neutral-ground tooth
    # and a charged, active wet contact. The measured quantities include
    # all routes, including uptake and redistribution of the wet stripe.
    lib.trial_coated_pair.argtypes=[ct.c_int,ct.c_int,ct.c_double,ct.c_int,POINTER]
    lib.trial_coated_pair.restype=None
    for label,grain,source in ARMS:
        arm(lib,(grain,source))
        for hairs in (1,2):
            for step in (.4,.2,.1,.05):
                for reverse in (False,True):
                    values=np.zeros(6)
                    lib.trial_coated_pair(4,hairs,step,reverse,values)
                    picked,printed,held,tag_error,volume_error,_=values
                    assert abs(tag_error)<2e-5 and abs(volume_error)<2e-4
                    rows.append(dict(arm=label,hairs=hairs,step=step,reverse=reverse,blue_picked=picked,
                        blue_printed_downstream=printed,blue_remaining=held,tag_error=tag_error,volume_error=volume_error))
    return rows


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    prior=json.loads(CONTROL.read_text())
    results=[]
    crossing=[]
    sheet=Image.new("RGB",(600,164*len(ARMS)),"#faf8f4")
    draw=ImageDraw.Draw(sheet)
    coupon=Path(__file__).with_name("swept_transfer.cpp").read_text()
    coupon=coupon.replace("c.tooth=.8f;", "c.tooth=.5f;")
    coupon=coupon.replace("e.split_wet_film=true;", "e.split_wet_film=e.coated_contact=true; e.contact_feed.wet_length_widths=1;")
    # The pair coupon uses a real per-tip feed budget and a non-saturated
    # tooth response. Its stroke function otherwise remains the shared control.
    with kernel(ABI+coupon,HOOKS) as lib:
        lib.access_mode.argtypes=[ct.c_int,ct.c_int]
        lib.access_mode.restype=None
        lib.access_window.argtypes=[ct.c_void_p,ct.c_int,ct.c_int,ct.c_int,POINTER]
        lib.access_window.restype=None
        for j,(label,grain,source) in enumerate(ARMS):
            for case in ("wiped","loaded"):
                for support in ("prepared","smooth"):
                    peak=.2 if case=="wiped" else .58
                    if grain in (0,1,3) and source:
                        other,_=dry(lib,support,case,(grain,source),.58 if case=="wiped" else .2)
                        results.append(dict(arm=label,**other))
                    r,images=dry(lib,support,case,(grain,source),peak)
                    if case=="wiped" and support=="prepared" and j==0:
                        old=next(x for x in prior["store_controls"] if x["rest_s"]==0 and x["tip"]==x["exterior"]=="even")
                        for p,q in zip(r["steps"],old["pulls"]):
                            assert abs(p["deposit"]-q["deposit"])<1e-4
                            assert abs(p["original_exterior_in_footprint"]-q["tagged_by_route"]["tip"])<1e-4
                    if support=="prepared":
                        x=300*int(case=="loaded")
                        y=164*j
                        draw.text((x+3,y+2),f"{label} / {case}",fill="black")
                        sheet.paste(images[0],(x,y+15))
                        box=images[0].crop((102,40,172,61))
                        sheet.paste(box.resize((140,42),Image.Resampling.NEAREST),(x+3,y+119))
                    results.append(dict(arm=label,**r))
            crossing.append(dict(arm=label,**wet(lib,(grain,source))))
        pair_rows=pairs(lib)
    for case in ("wiped","loaded"):
        for support in ("prepared","smooth"):
            assert len({r["prefix"] for r in results if r["case"]==case and r["support"]==support})==1
    assert len({r["prefix"] for r in crossing})==1
    sheet.save(OUT/"Tip-access.png")
    save(OUT/"comparison.json",dict(kernel=NATIVE_ID,store_unit="native volume",window_xywh=[76,40,132,21],
        dry=results,wet=crossing,pairs=pair_rows))


def budgets():
    """Bound how much the same accepted cell demands could draw from each moving tip."""
    # Do not change demand, feed, scan order, stock or paint on the surface.
    # Accumulate demand after allocating the skin share, before throttling the tip.
    hooks=[
        ("struct Engine {", "struct Engine {\n    double feed_totals[4]{};"),
        ("double moving_deposit=0;", "double accepted_core=0, moving_deposit=0;"),
        ("float qt = std::min(tip_left, demand - qs);",
         "float qt = std::min(tip_left, demand - qs);\n                accepted_core+=qt;"),
        ("        moving_film.record(moving_deposit,", """        if (contact_feed.active() && wanted>0) {
            feed_totals[0]+=accepted_core;
            feed_totals[1]+=tip_budget;
            feed_totals[2]+=swept_tip;
            feed_totals[3]+=std::min(double(tip_budget),accepted_core);
        }
        moving_film.record(moving_deposit,""")]
    abi='extern "C" void feed_bounds(Engine *e,double *out){std::copy_n(e->feed_totals,4,out);}'
    rows=[]
    with kernel(abi,hooks) as lib:
        lib.feed_bounds.argtypes=[ct.c_void_p,POINTER]
        lib.feed_bounds.restype=None
        for support in ("prepared","smooth"):
            doc,_=study(.86,support)
            load,*actions=doc["actions"]
            with Engine(doc) as light:
                light.apply(dict(load,amount=.2))
                target=stocks(light).sum()
            for case in ("loaded","wiped"):
                for peak in (.2,.58):
                    with Engine(doc) as brush:
                        brush.apply(load)
                        if case=="wiped":
                            wipe_across(brush,"Even",target)
                        before=np.zeros(4)
                        for n,action in enumerate(actions[:2],1):
                            path=dict(action,points=[[t,x,y,p*peak/.58,ang] for t,x,y,p,ang in action["points"]]) if peak!=.58 else action
                            brush.apply(path)
                            after=np.zeros(4)
                            lib.feed_bounds(brush.handle,after)
                            demand,budget,printed,bound=after-before
                            assert printed<=bound+1e-4 and bound<=min(demand,budget)+1e-4
                            rows.append(dict(support=support,case=case,peak=peak,pull=n,accepted_core=demand,
                                swept_budget=budget,direct_tip=printed,matched_stamp_upper_bound=bound))
                            before=after
    OUT.mkdir(exist_ok=True,parents=True)
    save(OUT/"feed-bounds.json",dict(kernel=NATIVE_ID,rows=rows))


def filmed(video):
    from filmed_paths import MARKS, movie, observe
    from flick_groove_direction import region_interior
    from flick_pair_motion import FOURTH, MODES, REGISTERED, SECTIONS, replay

    OUT.mkdir(parents=True,exist_ok=True)
    clock=movie(video)
    marks=json.loads((REGISTERED/"comparison.json").read_text())["marks"]
    regions=np.array(json.loads((SECTIONS/"sections.json").read_text())["windows_y_x0_x1"])
    previous=json.loads((OUT.parent/"first-wetting/flick.json").read_text())["rows"]
    baseline=next(r for r in previous if r["arm"]=="endpoint" and r["bed"]=="bare")
    rows=[]
    with kernel(ABI,HOOKS) as lib:
        lib.access_mode.argtypes=[ct.c_int,ct.c_int]
        lib.access_mode.restype=None
        for mark,spec in zip(marks,[*MARKS,FOURTH],strict=True):
            phys=observe(video,clock,mark["mark"],spec)[2]
            probe=None
            if mark["mark"]==4:
                x,y,w,h,_,_,mask=region_interior(regions,phys[5])
                probe=(x,y,w,h,mask)
            for label,grain,source in ARMS:
                if not source:
                    continue
                def select(brush,enabled):
                    arm(lib,(grain,source) if enabled else (0,1))
                row,_,_,_=replay(phys,mark,MODES[0],1,None,stage_probe=probe,contact_trial=select)
                if mark["mark"]==4 and grain==0:
                    assert row["image_sha256"]==baseline["image_sha256"] and row["prints"]==baseline["prints"]
                rows.append(dict(arm=label,**row))
            assert len({r["initial"] for r in rows if r["mark"]==mark["mark"]})==1
    save(OUT/"filmed.json",dict(kernel=NATIVE_ID,rows=rows))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    group=parser.add_mutually_exclusive_group()
    group.add_argument("--budgets",action="store_true",help="measure the per-stamp direct-tip delivery bound")
    group.add_argument("--film",type=Path,help="run the matched filmed gestures using the original MP4")
    args=parser.parse_args()
    if args.budgets:
        budgets()
    elif args.film:
        filmed(args.film)
    else:
        main()
