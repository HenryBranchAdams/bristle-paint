"""Trace the last loaded bristles on registered thick and regular oil endings."""
import argparse
import ctypes as ct
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from matplotlib import font_manager

from brush_exchange import trial_library
from terminal_turn import registered_end, appearance
from ferrule_turn import source_image
from ferrule_prints import document
from measurement import region_mass
from track_ground import (Engine, GROUND, OLD, ROOT, experiment, fit, gesture, on_ground,
                          prepare_mark, rgb_samples, save, smudges)
from engine import HAIR_FIELDS, NATIVE_ID, TRANSFER_KINDS
from lift_inputs import EVENT

OUT = ROOT/"outputs/paint-physics/evidence/last-tips"
CASES = ("nominal","raised","three longer","last three","all longer")


def profile(doc, amount, selected, brush_name="flat", last_ids=None):
    with Engine(doc) as brush:
        samples = np.array(brush.tip_profile(brush_name))
    ids = np.argsort(abs(samples[:,0]-.5))[:3]
    if selected=="last three":
        ids=np.asarray(last_ids,dtype=int)
    if selected=="all longer":
        samples[:,1] -= amount
    if selected in ("three longer","last three"):
        samples[ids,1] -= amount
    knots = [[0.,samples[0,1]], *samples.tolist(), [1.,samples[-1,1]]]
    return {brush_name:knots}, ids.tolist()


def dark_track_location(depth, target, valid):
    # Grant the diagnostic the actual number of dark sites on each transect.
    # A monotone film response can favor thicker sites. Ties at the cutoff
    # receive equal fractional credit, including ties among bare locations.
    hits = chance = 0.
    for levels, dark, allowed in zip(depth,target,valid):
        values = levels[allowed]
        count = int(dark.sum())
        if not count:
            continue
        threshold = np.partition(values,-count)[-count]
        above = allowed & (levels > threshold)
        tied = allowed & (levels == threshold)
        hits += float(dark[above].sum()) + (count-above.sum())*dark[tied].sum()/tied.sum()
        chance += count**2/len(values)
    return dict(correct_at_observed_count=hits, expected_random_at_observed_count=chance,
                physical_dark_sites=int(target.sum()))


def trial(study, sites, valid, observed, params, ids, unmeter=None):
    points = np.array(study["actions"][-1]["points"])
    width = study["brushes"]["flat"]
    length = np.r_[0.,np.cumsum(np.linalg.norm(np.diff(points[:,1:3],axis=0),axis=1))]
    cutoff = np.interp(length[-1]-.25*width,length,points[:,0])
    release_ms = np.interp(length[-1]-.5*width,length,points[:,0])
    switch = {}
    transfers = np.zeros(len(TRANSFER_KINDS))
    late_ids = set()
    traces = []
    def receive(data):
        events = np.frombuffer(data,dtype=EVENT)
        late = events[events["ms"] >= cutoff]
        transfers[:] += np.bincount(late["kind"],weights=late["volume"],minlength=len(transfers))
        deposits = late[(late["kind"]!=0)&(late["volume"]>0)]
        for field in ("first_hair","second_hair"):
            late_ids.update(deposits[field].tolist())

    with Engine(study) as brush:
        def observe(ms):
            if not switch and ms >= release_ms:
                switch.update(ms=ms, brush=brush.brush_inventory("flat"), on_canvas=brush.canvas_amount())
                if unmeter:
                    unmeter(brush.handle)
            if ms < cutoff:
                return
            hairs = np.array(brush.hair_states("flat")).reshape(-1,len(HAIR_FIELDS))
            pressed = np.flatnonzero(hairs[:,4]==1)
            traces.append(dict(ms=ms, pressed=pressed.tolist(),tip_total=float(hairs[:,6].sum()),
                               tip_on_pressed=float(hairs[pressed,6].sum()),
                               tip_on_three=float(hairs[ids,6].sum())))
        brush.apply(study["actions"][0])
        # Only the late-time part of the event stream is counted. Include the
        # complete canvas because detached liquid can print behind the handle.
        brush.apply(study["actions"][1],observer=observe,interval_ms=2,transfer_sink=receive)
        w,h,raw = brush.pixels()
        frame = Image.frombytes("RGB",(w,h),raw)
        rgb = rgb_samples(np.asarray(frame,dtype=float),sites)
        paper = np.array(params["paper"])
        span = max(abs(paper-params["pigment"]))
        dark = np.max(abs(rgb-paper),axis=2)/span >= .65
        q = np.array_split(np.arange(len(valid)),4)[-1]
        source_dark = (np.max(abs(observed-paper),axis=2)/span>=.65)&valid
        depth = smudges.sample(np.array(brush.surface("amount")).reshape(h,w),sites[q])
        assert np.isfinite(depth[valid[q]]).all()
        target = source_dark[q]
        matched = np.count_nonzero(dark[q] & target)
        painted = np.count_nonzero(dark[q] & valid[q])
        stock = brush.brush_inventory("flat")
        before = brush.canvas_amount()
        x = .61*width
        landing = dict(op="stroke",points=[[0,x,x,.48,0],[60,x,x,.48,0]])
        brush.apply(landing)
        stats = brush.stats()
        assert abs(stats["balance_error"]) < stats["supplied"]*4e-6
        print_volume = brush.canvas_amount()-before
        np.testing.assert_allclose(print_volume,stats["tracer"]["last_deposited"]-stats["tracer"]["last_picked_up"],atol=.00001)
    return frame,dict(before_switch=switch,appearance=appearance(rgb,valid,paper,span),late_transfers=dict(zip(TRANSFER_KINDS,transfers.tolist())),
                      contributing_hairs=sorted(late_ids),observations=traces,terminal_begin_ms=float(cutoff),
                      depth_ranking=dark_track_location(depth,target,valid[q]),
                      physical_dark=int(target.sum()), predicted_dark=int(painted), coincident_dark=int(matched),
                      sites_without_paint=int(np.count_nonzero(depth[target]==0)),registered_sites=int(valid[q].sum()),
                      mean_depth_on_physical_dark=float(np.mean(depth[target])) if target.any() else None,
                      brush_stores=stock["stores"],receiver_volume=print_volume,balance_error=stats["balance_error"])


def compare(archive,series):
    out=OUT/series
    out.mkdir(parents=True,exist_ok=True)
    p=json.loads(OLD.read_text())
    group = p["group"] = f"Dataset/shape/{series}/{series}"
    marks=(4,9,14) if series=="oil2" else (7,21,36)
    smudges.ARCHIVE=archive
    with np.load(GROUND) as z:
        relief=z["plain_relief_um"]
    high=float(np.quantile(relief,.95))
    plate=Image.new("RGB",(975,452),"white")
    draw=ImageDraw.Draw(plate)
    font=lambda size: ImageFont.truetype(font_manager.findfont("DejaVu Sans"),size)
    draw.text((10,5),"Paint left by the last bristles",font=font(22),fill="#182c33")
    for i,name in enumerate(("Real oil","Original height","Raised brush","3 central tips","3 late contacts","All tips longer","Fast tip release")):
        draw.text((42+132*i,42),name,font=font(14),fill="#182c33")
    rows=[]
    with experiment.archive() as z, trial_library() as lib:
        unmeter = lib.trial_unmeter_active_tip
        unmeter.argtypes = [ct.c_void_p]
        unmeter.restype = None
        sheet=np.asarray(smudges.read_image(z,group+".png","RGB"),dtype=float)
        params=fit(z,p,sheet)
        for j,mark in enumerate(marks):
            base,center,length,_,_,low=prepare_mark(z,p,params,mark,sheet)
            doc=on_ground(gesture(base,1,2),relief,"cotton")
            scan=source_image(z,group,mark)
            xy,ref,valid,transform=registered_end(z,group,mark,sheet,scan,center,length,params)
            scale=p["scale"]*p["native_units_per_source_pixel"]
            left,top=np.floor(center[-1]@transform[:2]+transform[-1]-60).astype(int)
            inv=np.linalg.inv(np.vstack([transform.T,[0,0,1]]))
            matrix=scale*np.column_stack([inv[:2,:2],inv[:2,:2]@[left,top]+inv[:2,2]-low])
            y=61+129*j
            patch=Image.new("RGB",(120,120),tuple(params["paper"]))
            patch.paste(scan,(-left,-top))
            draw.text((8,y+50),f"{mark:02}",font=font(14),fill="#182c33")
            plate.paste(patch,(42,y))
            row=dict(mark=mark,trials={})
            for k,case in enumerate(CASES,1):
                datum = 0 if case=="nominal" else high
                ground=dict(doc["canvas"]["ground_map"],datum_um=datum)
                study=dict(doc,canvas=dict(doc["canvas"],ground_map=ground))
                knots,ids=profile(study,high,case,last_ids=row.get("last_hairs"))
                if case in ("three longer","last three","all longer"):
                    study["tip_recession_um"]=knots
                frame,reading=trial(study,(xy-low)*scale,valid,ref,params,ids)
                row["trials"][case]=reading
                if case=="nominal":
                    # Rank by the latest observed mechanical contact, then by
                    # number of late observations. Ferrule order breaks exact ties.
                    history={}
                    for obs in reading["observations"]:
                        for hair in obs["pressed"]:
                            times=history.setdefault(hair,[])
                            times.append(obs["ms"])
                    row["last_hairs"]=sorted(history,key=lambda h:(-history[h][-1],-len(history[h]),h))[:3]
                    assert len(row["last_hairs"])==3
                    row["central_hairs"]=ids
                if case in ("nominal","three longer"):
                    fast_frame,fast=trial(study,(xy-low)*scale,valid,ref,params,ids,unmeter)
                    assert fast["before_switch"] == reading["before_switch"]
                    row.setdefault("unmetered_lift",{})[case]=fast
                    if case=="nominal":
                        plate.paste(fast_frame.transform((120,120),Image.Transform.AFFINE,matrix.ravel(),
                                   Image.Resampling.BILINEAR,fillcolor=tuple(params["paper"])),(42+132*6,y))
                plate.paste(frame.transform((120,120),Image.Transform.AFFINE,matrix.ravel(),
                    Image.Resampling.BILINEAR,fillcolor=tuple(params["paper"])),(42+132*k,y))
                if mark==9 and case=="three longer":
                    save(out/"three-tips-09.json",study)
            rows.append(row)
            print(series,mark,flush=True)
    plate.save(out/"Last-bristles.png")
    save(out/"readings.json",dict(kernel=NATIVE_ID,source_sha256=experiment.sha(archive),group=group,
                                  params=params,height_change_um=high,rows=rows))


def receiver_prints():
    rows = []
    with np.load(GROUND) as data:
        extension = float(np.quantile(data["plain_relief_um"],.95))
    for scale in (1,2,4):
        for case in ("wet","set","wiped"):
            for geometry in ("nominal","three longer"):
                doc,revision = document(scale,case)
                doc["wet_rework"]["pickup_layers"] = "workable"
                if geometry=="three longer":
                    doc["tip_recession_um"],_ = profile(doc,extension,geometry,"receiver")
                with Engine(doc) as brush:
                    before = []
                    for i,action in enumerate(doc["actions"],1):
                        brush.apply(action)
                        if i==revision:
                            before = [region_mass(brush,[x*scale,0,75*scale,75*scale])["donor_mg"] for x in (100,200)]
                    prints = [region_mass(brush,[x*scale,0,75*scale,75*scale])["donor_mg"] for x in (100,200)]
                    weights = brush.weigh()
                    assert before==[0,0]
                    assert max(map(abs,weights["balance_error"].values())) < 1e-5
                    if case=="wet":
                        assert min(prints)>0
                    else:
                        assert max(prints)<1e-8
                rows.append(dict(scale=scale,case=case,geometry=geometry,prints_mg=prints,ledger=weights))
    save(OUT/"two-prints.json",dict(kernel=NATIVE_ID,extension_um=extension,rows=rows))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive",type=Path)
    parser.add_argument("--series",choices=("oil2","oil0"),required=True)
    args=parser.parse_args()
    compare(args.archive,args.series)
