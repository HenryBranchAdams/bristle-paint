"""Redistribute a fixed charge with ordinary range loads and follow the paint onto clean receivers."""
import argparse
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image,ImageDraw

from filmed_lift import DIGEST, SOURCE, frame, color_text, contrast, score
from flick_reach import gesture
from lift_gesture_replay import receiver_actions
from lift_supply import ROOT, geometry, save, Engine
from live_squeeze import EVENT
from engine import HAIR_FIELDS,TRANSFER_KINDS
from regression import cli

OUT=ROOT/"outputs/paint-physics/evidence/flick-loading"


def stocks(brush):
    return np.asarray(brush.hair_states("flat"),dtype=float).reshape(-1,len(HAIR_FIELDS))[:,6::2].copy()


def loading(doc,charge,color):
    base=dict(doc["actions"][3],amount=charge,color=color)
    with Engine(doc) as b:
        b.apply(base)
        uniform=stocks(b)
        profile=np.array(b.tip_profile("flat"))
    with Engine(doc) as b:
        b.apply(dict(base,amount=1,coat_fraction=0))
        cap=stocks(b)
    with Engine(doc) as b:
        b.apply(dict(base,amount=1,coat_fraction=1))
        cap[:,2]=stocks(b)[:,2]
    n=len(profile)
    ends=np.r_[0,(profile[:-1,0]+profile[1:,0])/2,1]
    groups=[np.argsort(profile[:,1])[:3],np.argsort(profile[:,1])[-3:]]
    # Choose the same feasible change in each direction. Isolate exterior paint.
    skin=uniform[:,2]
    movable=min(min((cap[g,2]-skin[g]).sum(),skin.sum()-skin[g].sum()) for g in groups)
    def actions(plan):
        result=[]
        for j in range(n):
            capacity=cap[j,:2].sum()
            internal=plan[j,:2].sum()
            interval=ends[j:j+2].tolist()
            result.append(dict(base,range=interval,amount=internal/capacity,coat_fraction=0,
                               tip_fraction=plan[j,0]/internal,tracer=0))
            if plan[j,2]>0:
                result.append(dict(base,range=interval,mode="topup",amount=plan[j,2]/capacity,
                                   coat_fraction=1,tip_fraction=1,tracer=1))
        return result
    variants={"stock":(actions(uniform),uniform)}
    for name,g in zip(("longest","shortest"),groups):
        plan=uniform.copy()
        others=np.ones(n,bool)
        others[g]=False
        room=cap[g,2]-skin[g]
        plan[g,2]+=movable*room/room.sum()
        plan[others,2]*=max(0,1-movable/skin[others].sum())
        variants[name]=(actions(plan),plan)
    return variants,groups,float(movable)


def assay(doc,load_actions,plan,groups,axis,delayed,*,at_release=None,after_flick=None,reference_peak=None):
    with Engine(doc) as b:
        for a in load_actions: b.apply(a)
        start=stocks(b)
        np.testing.assert_allclose(start,plan,atol=2e-5,rtol=2e-6)
        np.testing.assert_allclose(b.stats()["tracer"]["on_brushes"]["flat"],start[:,2].sum(),atol=1e-5)
        blank=np.asarray(Image.frombytes("RGB",(200,160),b.pixels((0,0,200,160))[2]))
        observations={}
        fork=[]
        channels=np.zeros((len(TRANSFER_KINDS),2))
        by_hair=np.zeros((len(start),2))
        def collect(chunk):
            e=np.frombuffer(chunk,dtype=EVENT)
            tail=e[(e["x"]>=45)&(e["x"]<181)&(e["y"]>=113)&(e["y"]<133)]
            for k,field in enumerate(("volume","donor")):
                np.add.at(channels[:,k],tail["kind"],tail[field])
                direct=tail[(tail["kind"]==1)|(tail["kind"]==2)|(tail["kind"]==3)]
                np.add.at(by_hair[:,k],direct["first_hair"],direct[field])
        def observe(ms):
            if abs(ms-529)<1e-7:
                state=hashlib.sha256(b.surface("amount"))
                state.update(b.hair_states("flat"))
                fork.append(state.hexdigest())
                if at_release: at_release()
            if any(abs(ms-t)<1e-7 for t in (0,430,529,562)):
                hairs=np.asarray(b.hair_states("flat"),dtype=float).reshape(-1,len(HAIR_FIELDS))
                observations[str(round(ms))]=[dict(skin=float(hairs[g,10].sum()),
                    tagged_anywhere=float(hairs[g,7::2].sum()),tip=float(hairs[g,6].sum())) for g in groups]
        stroke=gesture(doc,delayed)
        b.apply(stroke,transfer_sink=collect,observer=observe,interval_ms=.1)
        assert len(fork)==1
        if after_flick: after_flick()
        im=Image.frombytes("RGB",(200,160),b.pixels((0,0,200,160))[2])
        response=contrast(blank,np.asarray(im),axis)
        result=score(response)
        surface={}
        if reference_peak is not None:
            # Keep the window in film coordinates. This counts the bare margin
            # of the mark as well as the gaps between its surviving tracks.
            rect=(45,113,136,20)
            film=np.asarray(b.surface("amount",rect))
            covered=film>1e-7
            ground=np.asarray(b.surface("ground_um",rect))
            top=np.asarray(b.surface("free_surface_um",rect))
            visible=response[113:133,45:181].ravel()>=.10*reference_peak
            wet_depth=film[covered]*doc["canvas"]["ground_map"]["paint_unit_um"]
            surface=dict(sites=film.size,covered=int(covered.sum()),visible=int(visible.sum()),
                         covered_and_visible=int((covered&visible).sum()),
                         median_covered_depth_um=float(np.median(wet_depth)) if covered.any() else None,
                         ground_span_um=float(np.ptp(np.percentile(ground,[5,95]))),
                         final_span_um=float(np.ptp(np.percentile(top,[5,95]))))
        end=b.stats()
        held=end["brushes"]["flat"]["load"]
        blue=end["tracer"]["on_brushes"]["flat"]
        original_held=held
        prints=[]
        for action in receiver_actions(doc):
            bed=np.asarray(b.surface("amount")).reshape(b.height,b.width)
            def clean(chunk):
                e=np.frombuffer(chunk,dtype=EVENT)
                assert not bed[e["y"],e["x"]].any()
            b.apply(action,transfer_sink=clean)
            end=b.stats()
            mass=end["brushes"]["flat"]["load"]
            tag=end["tracer"]["on_brushes"]["flat"]
            received=end["tracer"]["last_deposited"]-end["tracer"]["last_picked_up"]
            assert abs(blue-tag-received)<.0003
            prints.append(dict(paint=held-mass,exterior_tag=received))
            held,blue=mass,tag
        tag_error=end["tracer"]["supplied"]-b.lib.bp_canvas_donor(b.handle)-blue
        assert max(abs(tag_error),abs(end["balance_error"]))<.001
        return dict(**result,terminal_surface=surface,rgb_sha256=hashlib.sha256(im.tobytes()).hexdigest(),at_529_digest=fork[0],initial_stores=start.sum(axis=0).tolist(),selected_at_poses=observations,
                    tail_routes=channels.tolist(),tail_direct_by_hair=by_hair.tolist(),at_lift=original_held,
                    prints=prints,remaining=held,mass_error=end["balance_error"],tag_error=tag_error),im,response


def widths(signal,reference,peak):
    return [float(np.abs((signal[8:146,45:181]>=peak*t).sum(axis=1)-
                         (reference[8:146,45:181]>=peak*t).sum(axis=1)).mean()) for t in (.10,.6)]


def main(video,export=None):
    assert hashlib.sha256(video.read_bytes()).hexdigest()==DIGEST
    before,after=frame(video,3.5),frame(video,5.4)
    ground=np.median(before[16:100,:35],axis=(0,1))
    pigment=np.median(after[40:61,114:138],axis=(0,1))
    axis=pigment-ground
    real=contrast(before,after,axis)
    target=score(real)
    starter=json.loads((ROOT/"studies/artist-oil.json").read_text())
    rows=[]
    plate=Image.new("RGB",(4*206,2*255),"#f8f6f0")
    draw=ImageDraw.Draw(plate)
    def cell(im,j,k,name):
        x,y=3+k*206,4+j*255
        draw.text((x,y),name,fill="black")
        plate.paste(im,(x,y+20))
        plate.paste(im.crop((60,103,132,134)).resize((144,62),Image.Resampling.NEAREST),(x,y+184))
    for support in ("smooth","prepared"):
        doc=geometry(starter,support,large=True)
        doc["canvas"]["paper"]=color_text(ground)
        doc["brushes"]["flat"]=50
        for j,charge in enumerate((.2,.86)):
            variants,groups,moved=loading(doc,charge,color_text(pigment))
            for delayed in (False,True):
                stock=None
                for k,(name,(loads,plan)) in enumerate(variants.items(),1):
                    r,im,signal=assay(doc,loads,plan,groups,axis,delayed,reference_peak=target["peak95"])
                    if export and (support,charge,delayed,name)==("prepared",.2,False,"longest"):
                        save(export,dict(doc,actions=[*loads,gesture(doc,False),*receiver_actions(doc)]))
                        with TemporaryDirectory() as folder:
                            image=Path(folder)/"flick.png"
                            cli("render",export,image,"--at",len(loads)+1)
                            with Image.open(image) as public:
                                decoded=public.convert("RGB").crop((0,0,200,160)).tobytes()
                            assert hashlib.sha256(decoded).hexdigest()==r["rgb_sha256"]
                            final=cli("render",export,image)[0]
                            assert abs(final["brushes"]["flat"]["load"]-r["remaining"])<.001
                            save(OUT/"public-replay.json",dict(flick_revision=len(loads)+1,
                                 flick_rgb_sha256=r["rgb_sha256"],final_png_sha256=final["image_sha256"],
                                 final_revision=final["revision"],remaining=r["remaining"]))
                    total=np.array(r["initial_stores"])
                    if stock is None: stock=total
                    np.testing.assert_allclose(total,stock,rtol=1e-6,atol=3e-5)
                    rows.append(dict(support=support,charge=charge,delayed=delayed,placement=name,
                              moved=moved if name!="stock" else 0,groups=[g.tolist() for g in groups],
                              width_error_px=widths(signal,real,target["peak95"]),**r))
                    if support=="smooth" and not delayed:
                        cell(im,j,k,f"{name}   {charge:.0%} charge")
                        cell(Image.fromarray(after),j,0,"Oil footage")
                        if name=="stock":
                            archived=json.loads((OUT.parent/"receding-contact/flick-reach.json").read_text())
                            original=next(a for a in archived["rows"] if a["charge"]==charge and not (a["extended"] or a["later_pressure"]))
                            assert r["end_row"]==original["end_row"]
    save(OUT/"loads.json",dict(video=SOURCE,sha256=DIGEST,observed=target,
         transfer_kinds=TRANSFER_KINDS,route_columns=["volume","initial_exterior_tracer"],
         group_order=["three longest","three shortest"],rows=rows))
    plate.save(OUT/"Flick.png")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video",type=Path)
    parser.add_argument("--export-study",type=Path,help="write a prepared-ground light flick and both prints for paint.py render")
    args=parser.parse_args()
    main(args.video,args.export_study)
