"""Trace the first arriving paint and test when a receiving film can conduct pressure."""
import argparse
import ctypes as ct
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from flick_surface import PATCHES
from flick_loading import gesture
from prepared_ground import geometry
from relief_displacement import kernel
from pair_sweep import OUT as PREVIOUS, run as pair_run
from wet_tile import Engine, NATIVE_ID, ROOT, save

OUT=PREVIOUS.parent/"first-wetting"
ARMS=(("endpoint",False,-1,False),("swept",True,-1,False),
      ("empty interior",True,0,True),("outer 0.1",True,.1,False),
      ("all 0.01",True,.01,True),("all 0.1",True,.1,True),("all 1",True,1,True))
FIELDS=("first_route","pose_ms","first_um","source_rms_distance_px","source_mean_wet_um",
        "nearest_tip_edge_px","tip_depth_at_site","prior_wet_um")
ABI="""
extern "C" void front_rule(double um,int interior){front_um=um; front_interior=interior;}
extern "C" void front_receiver(Engine *e,double um,int interior){
    e->conduct_um=um; e->conduct_interior=interior;
    bp_min_conducting_film(e,interior ? 0. : std::max(0.,um));
}
extern "C" void front_observe(Engine *e,int x,int y,int w,int h,double *out){
    auto &f=e->front; f.left=x; f.top=y; f.width=w; f.height=h; f.records=out;
}
"""


def instrument(extra_source="", substitutions=(), *, header_overrides=None):
    additions=Path(__file__).with_suffix(".hpp").read_text()
    swaps=[
        ("double min_conducting_film_um=0;", "double min_conducting_film_um=front_interior ? 0. : std::max(0.,front_um);"),
        ("struct Engine {",additions+"\nstatic double front_um=-1; static bool front_interior=false;\nstruct Engine {\n    mutable FirstWetting front; double conduct_um=front_um; bool conduct_interior=front_interior;"),
        ("if (deposition_clock && added > 0)", """if (front.records && added>0) {
            auto i=&c-canvas.data();
            front.direct(int(i%w),int(i/w),added*paint_unit_um,current_pose_ms);
        }
        if (deposition_clock && added > 0)"""),
        ("if (radius>0) squeeze_by_pressure", "front.tips=&tips;\n            if (radius>0) squeeze_by_pressure"),
        ("field.reset(nx,ny);\n        bool outlet", """field.reset(nx,ny);
        if (front.records) {
            front.moments.assign(nx*ny,{});
            front.wet.resize(nx*ny);
        }
        bool outlet"""),
        ("if (closing>0 && wet>0) {","""if (front.records) front.wet[k]=wet;
            // A terminal site receives its incoming parcel. A directly squeezed
            // wet source still supplies pressure. No volume or pigment is clipped.
            if (conduct_interior && conduct_um>=0 && wet*paint_unit_um<=conduct_um && !(closing>0 && wet>0))
                field.dry_edge[k]=true;
            if (closing>0 && wet>0) {"""),
        ("field.source[i]=p.older.amount+p.fresh.amount;", """field.source[i]=p.older.amount+p.fresh.amount;
            if (front.records) {
                double x=x0+i%nx,y=y0+i/nx,q=field.source[i];
                front.moments[i]={x*q,y*q,(x*x+y*y)*q,front.wet[i]*q};
            }"""),
        ("batches[j].older.add_fraction(batches[i].older,share);","""if (front.records)
                for (int k=0;k<4;++k) front.moments[j][k]+=front.moments[i][k]*share;
            batches[j].older.add_fraction(batches[i].older,share);"""),
        ("receive_displacement(x,y,batches[i].older,share,false,t,distance,width);","""if (front.records)
                front.arrival(x,y,i,batches[i].older.amount+batches[i].fresh.amount,share,
                              paint_unit_um,current_pose_ms,current_patch.at(x,y));
            receive_displacement(x,y,batches[i].older,share,false,t,distance,width);""")]
    coupon=Path(__file__).with_name("pair_sweep.cpp").read_text()
    anchor="bp_rework_depth(&e,2);"
    assert coupon.count(anchor)==1
    return kernel(ABI + coupon.replace(anchor, anchor + " e.paint_unit_um=40;") + extra_source,
                  [*swaps, *substitutions], header_overrides=header_overrides)


def config(starter,support,charge,swept):
    doc=geometry(starter,support,True)
    doc["brushes"]["flat"]=50
    del doc["leveling"]
    if swept:
        doc["wet_rework"]["swept_pressure_um"]=25
    doc["actions"]=[dict(doc["actions"][3],amount=charge),gesture(doc,False)]
    return doc


def marked(doc,lib,patch):
    x,y,w,h=patch
    raw=np.zeros((h,w,len(FIELDS)))
    with Engine(doc) as brush:
        source,stroke=doc["actions"]
        brush.apply(source)
        lib.front_observe(brush.handle,x,y,w,h,raw)
        brush.apply(stroke)
        def field(plane):
            return np.asarray(brush.surface(plane,(x,y,w,h))).reshape(h,w)
        end=field("amount")*doc["canvas"]["ground_map"]["paint_unit_um"]
        ground=field("ground_um")
        stats=brush.stats()
        assert abs(stats["balance_error"])<.003
        # Every remaining painted site has a recorded route into the initially bare patch.
        assert np.all((end==0)|(raw[:,:,0]!=0))
        assert not np.any(raw[:,:,7][raw[:,:,0]==2])
        cw,ch=min(200,brush.width),min(160,brush.height)
        image=Image.frombytes("RGB",(cw,ch),brush.pixels((0,0,cw,ch))[2])
    return raw,end,ground,image,stats


def quantiles(array):
    return np.percentile(array,[10,50,90]).tolist() if array.size else []


def configure(brush,name):
    _,swept,um,inside=next(v for v in ARMS if v[0]==name)
    pitch=1000*brush.config["canvas"]["ground_map"]["mm_per_unit"]/brush.pixels_per_unit
    brush.lib.bp_swept_pressure(brush.handle,25/pitch if swept else 0)
    call=brush.lib.front_receiver
    call.argtypes=[ct.c_void_p,ct.c_double,ct.c_int]
    call.restype=None
    call(brush.handle,um,inside)


def filmed(video):
    from filmed_paths import observe,movie
    from flick_pair_motion import FOURTH,MODES,REGISTERED,SECTIONS,replay
    from flick_groove_direction import region_interior
    mark=json.loads((REGISTERED/"comparison.json").read_text())["marks"][3]
    regions=np.array(json.loads((SECTIONS/"sections.json").read_text())["windows_y_x0_x1"])
    phys=observe(video,movie(video),4,FOURTH)[2]
    x,y,w,h,_,_,mask=region_interior(regions,phys[5])
    prior=json.loads((PREVIOUS/"coupling-0p5.json").read_text())["rows"]
    rows=[]
    with instrument():
        for bed in ("bare","wet","set"):
            for name in ("endpoint","swept","all 0.01","outer 0.1","all 1"):
                def select(brush,enabled):
                    configure(brush,name if enabled else "endpoint")
                row,_,_,_=replay(phys,mark,MODES[0],1,None,bed=bed,stage_probe=(x,y,w,h,mask),contact_trial=select)
                if bed=="bare" and name in ("endpoint","swept"):
                    control=next(r for r in prior if r["bed"]==bed and r["refinement"]==r["tip_track_steps"]==1
                                 and r["order"]==("shipping" if name=="endpoint" else "physical step"))
                    assert row["image_sha256"]==control["image_sha256"] and row["prints"]==control["prints"]
                rows.append(dict(arm=name,**row))
            assert len({r["initial"] for r in rows if r["bed"]==bed})==1
    save(OUT/"flick.json",dict(kernel=NATIVE_ID,rows=rows))


def crossings(archive):
    from flick_section_crossings import main as replay
    arms=["endpoint","swept","outer 0.1","all 0.01"]
    with instrument():
        replay(archive,arms=[(name,4,0.) for name in arms],configure_receiver=configure,destination=OUT)
    prior=json.loads((PREVIOUS/"loaded-crossings.json").read_text())["rows"]
    for r in json.loads((OUT/"loaded-crossings.json").read_text())["rows"]:
        if r["law"] in ("swept","endpoint"):
            label="starter" if r["law"]=="endpoint" else "swept"
            assert dict(r,law=label)==next(old for old in prior if old["law"]==label and old["mark"]==r["mark"])


def public_study():
    from engine import config_of
    from lift_gesture_replay import receiver_actions
    starter=json.loads((ROOT/"studies/artist-flat.json").read_text())
    doc=config(starter,"prepared",.2,True)
    doc["wet_rework"]["min_conducting_film_um"]=.1
    doc["actions"][0]["tracer"]=1
    doc["actions"].extend(receiver_actions(starter))
    for overrides in ({"min_conducting_film_um":-1},{"min_conducting_film_um":True},
                      {"squeeze_routing":"gap"}):
        try:
            config_of(dict(doc,wet_rework={**doc["wet_rework"],**overrides}))
        except ValueError:
            continue
        raise AssertionError("accepted an invalid pressure-film configuration")
    save(OUT/"light-flat.json",doc)
    expected=next(r for r in json.loads((OUT/"results.json").read_text())["rows"]
                  if r["arm"]=="outer 0.1" and r["support"]=="prepared" and r["case"]=="light")
    steps=[]
    with Engine(doc) as brush:
        for i,a in enumerate(doc["actions"]):
            brush.apply(a)
            state=brush.stats()
            tag=state["tracer"]
            balance=tag["supplied"]-tag["wiped"]-sum(tag["on_brushes"].values())-brush.lib.bp_canvas_donor(brush.handle)
            assert max(abs(state["balance_error"]),abs(balance))<.003
            if i==1:
                tail=np.asarray(brush.surface("amount",PATCHES["tail"]))
                assert int((tail==0).sum())==expected["empty_at_lift"]
                assert state["brushes"]["flat"]["load"]==expected["remaining"]
            steps.append(dict(action=a["op"],remaining=state["brushes"]["flat"]["load"],
                              deposited=tag["last_deposited"],picked=tag["last_picked_up"],tag_error=balance))
        assert min(s["deposited"] for s in steps[2:])>0
    save(OUT/"public-prints.json",dict(kernel=NATIVE_ID,steps=steps,empty_tail_sites=expected["empty_at_lift"]))


def pitch_check():
    from material_grid import regrid
    starter=json.loads((ROOT/"studies/artist-flat.json").read_text())
    # The four borders of this nested tail window coincide across material grids.
    window=np.array([72,112,32,20])
    rows=[]
    with instrument() as lib:
        ptr=np.ctypeslib.ndpointer(np.float64,flags="C_CONTIGUOUS")
        lib.front_observe.argtypes=[ct.c_void_p,*[ct.c_int]*4,ptr]
        lib.front_observe.restype=None
        lib.front_rule.argtypes=[ct.c_double,ct.c_int]
        lib.front_rule.restype=None
        for support in ("smooth","prepared"):
            base=config(starter,support,.2,True)
            for material_scale in (2,4,8):
                doc=regrid(base,material_scale)
                pitch=200/material_scale
                for um in (-1,.01,.1):
                    lib.front_rule(um,int(um==.01))
                    for step in ((12.5,25,50) if material_scale==4 else (25,)):
                        doc["wet_rework"]["swept_pressure_um"]=step
                        raw,end,_,_,stats=marked(doc,lib,tuple(map(int,window*material_scale//4)))
                        # Average the exact same physical blocks to 100 µm.
                        factor=material_scale//2
                        common=end.reshape(end.shape[0]//factor,factor,end.shape[1]//factor,factor).mean(axis=(1,3))
                        rows.append(dict(support=support,conduct_um=um,pressure_step_um=step,cell_um=pitch,
                            remaining=stats["brushes"]["flat"]["load"],native_empty_fraction=float((end==0).mean()),
                            first_displaced_fraction=float((raw[:,:,0]==2).mean()),
                            common_empty_fraction=float((common==0).mean()),mean_um=float(common.mean()),
                            common_below_001um=float((common<.01).mean()),common_depth_um=common.tolist(),
                            balance=stats["balance_error"]))
    save(OUT/"pitch.json",dict(kernel=NATIVE_ID,tail_xywh_at_50um=window.tolist(),rows=rows))


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    starter=json.loads((ROOT/"studies/artist-flat.json").read_text())
    prior=json.loads((PREVIOUS/"tail-gaps.json").read_text())["rows"]
    rows=[]; piles=[]; arrays={}; faces={}
    with instrument() as lib:
        ptr=np.ctypeslib.ndpointer(np.float64,flags="C_CONTIGUOUS")
        lib.front_rule.argtypes=[ct.c_double,ct.c_int];lib.front_rule.restype=None
        lib.front_observe.argtypes=[ct.c_void_p,*[ct.c_int]*4,ptr];lib.front_observe.restype=None
        lib.pair_sweep.argtypes=[ct.c_int]*4+[ptr,ptr];lib.pair_sweep.restype=None
        for name,swept,um,inside in ARMS:
            lib.front_rule(um,inside)
            for support in ("smooth","prepared"):
                for case,charge,patch in (("light",.2,"tail"),("loaded",.86,"body")):
                    raw,end,ground,image,stats=marked(config(starter,support,charge,swept),lib,PATCHES[patch])
                    route=raw[:,:,0]; pushed=route==2
                    rows.append(dict(arm=name,support=support,case=case,sites=end.size,
                        first_direct=int((route==1).sum()),first_displaced=int(pushed.sum()),
                        never_wet=int((route==0).sum()),empty_at_lift=int((end==0).sum()),
                        first_displaced_um=quantiles(raw[:,:,2][pushed]),
                        donor_distance_px=quantiles(raw[:,:,3][pushed]),
                        donor_wet_um=quantiles(raw[:,:,4][pushed]),
                        tip_gap_px=quantiles(raw[:,:,5][pushed]),
                        depth_um=quantiles(end),sub_001um=int((end<.01).sum()),
                        remaining=stats["brushes"]["flat"]["load"],gross_displaced=stats["last_stroke"]["displaced_volume"],
                        balance=stats["balance_error"]))
                    if name in ("endpoint","swept") and case=="light":
                        old=next(r for r in prior if r["support"]==support and
                                 r["mode"]==("starter" if name=="endpoint" else "both"))
                        assert (end==0).mean()==old["tail"]["exactly_empty"] and rows[-1]["remaining"]==old["remaining"]
                    key=f"{name}/{support}/{case}"
                    arrays[key]=np.dstack((raw,end,ground))
                    faces[key]=image
            for film in ("wet","dry and fed"):
                for steps in (24,96,384):
                    # Fixture heights are assigned 40 µm/native unit. Set the
                    # Engine's height scale explicitly in the numerical coupon.
                    row,_,_=pair_run(lib,"overlap",film,steps,"after")
                    piles.append(dict(arm=name,**row))
    save(OUT/"results.json",dict(kernel=NATIVE_ID,cell_pitch_um=50,quantile_percent=[10,50,90],
         fields=list(FIELDS)+["lift_um","ground_um"],patches=PATCHES,rows=rows,piles=piles))
    np.savez_compressed(OUT/"first-arrivals.npz",**arrays)
    plate=Image.new("RGB",(4*204,2*246+26),"#faf8f4")
    draw=ImageDraw.Draw(plate)
    for row,support in enumerate(("smooth","prepared")):
        names=(("endpoint","recommended"),("swept","25-micron step"),
               ("empty interior","stop at bare sites"),("outer 0.1","receiving-film rule"))
        for col,(name,title) in enumerate(names):
            left=col*204+2; top=row*246
            key=f"{name}/{support}/light"
            draw.text((left,top),f"{support} / {title}",fill="black")
            im=faces[key]
            plate.paste(im,(left,top+16))
            x,y,w,h=PATCHES["tail"]
            draw.rectangle((left+x,top+16+y,left+x+w-1,top+16+y+h-1),outline="#476269")
            detail=im.crop((x,y,x+w,y+h))
            plate.paste(detail.resize((2*w,2*h),Image.Resampling.NEAREST),(left,top+180))
            route=arrays[key][:,:,0].astype(int)
            rgb=np.array([[237,231,213],[133,46,37],[52,95,154]],np.uint8)[route]
            plate.paste(Image.fromarray(rgb).resize((108,60),Image.Resampling.NEAREST),(left+80,top+180))
    draw.text((4,495),"Tail detail at left. First paint at right: red = brush deposit, blue = displaced paint, cream = no paint.",fill="black")
    plate.save(OUT/"First-arrival.png")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    group=parser.add_mutually_exclusive_group()
    group.add_argument("--video",type=Path)
    group.add_argument("--crossings",type=Path)
    group.add_argument("--pitch",action="store_true")
    group.add_argument("--public-study",action="store_true")
    args=parser.parse_args()
    OUT.mkdir(parents=True,exist_ok=True)
    if args.public_study:
        public_study()
    elif args.pitch:
        pitch_check()
    elif args.video:
        filmed(args.video)
    elif args.crossings:
        crossings(args.crossings)
    else:
        main()
