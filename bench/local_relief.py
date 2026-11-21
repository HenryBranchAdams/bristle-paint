"""Compare common and individual lateral response to the relief beneath contacting tips."""
import argparse
import base64
from pathlib import Path
import ctypes as ct
import hashlib
import json

import numpy as np
from PIL import Image, ImageDraw

from accepted_feed import coat
from lean_pull import profiles
from live_squeeze import EVENT
from relief_displacement import kernel
from track_ownership import observations
from wet_tile import Engine, NATIVE_ID, ROOT, save

OUT=ROOT/"outputs/paint-physics/evidence/local-relief"
MODES=("recommended","shared firm slope","individual firm slope","individual wet slope","film-screened firm slope")
HOOKS=[
    ("struct Engine {","struct Engine {\n    int slope_trial=0;"),
    ("            float close = force * film", """            std::vector<float> local_drag;
            double shared_drag=0;
            if (slope_trial && full_indent_um>0 && group_supported && force>0) {
                for (size_t j=start;j<=end;++j) {
                    const Hair &hair=hairs[j];
                    float value=drag;
                    if (hair.down && hair.mechanical_contact) {
                        float r=std::max(hair.radius,pitch*.5f);
                        auto low=interfaces_at(hair.x-r*cs,hair.y-r*sn,float(current_pose_ms*.001));
                        auto high=interfaces_at(hair.x+r*cs,hair.y+r*sn,float(current_pose_ms*.001));
                        double diff=slope_trial==3 ? high.second-low.second : high.first-low.first;
                        // Compare the local gradient over the same six-unit span as the old bed.
                        float local_grade=float(diff/full_indent_um*(3./r));
                        value=-std::clamp(local_grade*32.f+1.4f*side_velocity,-3.4f,3.4f)*grip*flex;
                        if (slope_trial==4) {
                            auto center_surface=interfaces_at(hair.x,hair.y,float(current_pose_ms*.001));
                            double firm=hair.nominal_approach*full_indent_um+center_surface.first;
                            double total=hair.nominal_approach*full_indent_um+center_surface.second;
                            float share=total>0 ? unit(float(firm/total)) : 0.f;
                            value=blend(drag,value,share);
                        }
                    }
                    local_drag.push_back(value);
                    shared_drag+=value;
                }
                shared_drag/=local_drag.size();
            }
            float close = force * film"""),
    ("a.deflection = blend(a.deflection, drag, response);",
     "float target_drag=local_drag.empty() ? drag : (slope_trial==1 ? float(shared_drag) : local_drag[j-start]);\n                a.deflection = blend(a.deflection, target_drag, response);"),
]
ABI='extern "C" void trial_slope(Engine *e,int mode) {e->slope_trial=mode;}'


def select(brush,mode):
    brush.lib.trial_slope.argtypes=[ct.c_void_p,ct.c_int]
    brush.lib.trial_slope.restype=None
    brush.lib.trial_slope(brush.handle,mode)


def path_error(a,b):
    use=(a[:,:,4]==1)&(b[:,:,4]==1)
    x=(a[:,:,2]+b[:,:,2])*.5
    use&=(x>=76)&(x<208)
    delta=np.where(use,(b[:,:,3]-a[:,:,3])*.05,0)
    centers=delta.sum(axis=1)/np.maximum(1,use.sum(axis=1))
    def overlap(trace):
        distance=np.linalg.norm(np.diff(trace[:,:,2:4],axis=1),axis=2)
        return distance<trace[:,:-1,5]+trace[:,1:,5]
    pairs=use[:,:-1]&use[:,1:]&overlap(a)&overlap(b)
    spacing_change=np.diff(delta,axis=1)
    return dict(overlapping_pair_samples=int(pairs.sum()),
                overlap_spacing_rms_mm=float(np.sqrt(np.mean(spacing_change[pairs]**2))) if pairs.any() else None,
                samples=int(use.sum()),total_rms_mm=float(np.sqrt(np.mean(delta[use]**2))),
                common_rms_mm=float(np.sqrt(np.average(centers**2,weights=use.sum(axis=1)))),
                relative_rms_mm=float(np.sqrt(np.mean((delta-centers[:,None])[use]**2))))


def run():
    rows=[]
    plate=Image.new("RGB",(600,len(MODES)*140),"#faf8f4")
    draw=ImageDraw.Draw(plate)
    with kernel(ABI,HOOKS):
        for support in ("prepared","mirror","smooth"):
            doc,paint=coat.study(.86,"prepared" if support=="mirror" else support)
            g=doc["canvas"]["ground_map"]
            if support=="mirror":
                z=np.frombuffer(base64.b64decode(g["height_um_f32le"]),"<f4").reshape(-1,100,g["width"])
                g["height_um_f32le"]=base64.b64encode(z[:,::-1,:].tobytes()).decode()
            load,first,second=doc["actions"][:3]
            with Engine(doc) as brush:
                brush.apply(dict(load,amount=.2))
                target=coat.stocks(brush).sum()
            for case,peak in (("loaded",.58),("wiped",.2)):
                for sweep_um in (0,25,12.5):
                    ref={}
                    for mode,label in enumerate(MODES):
                        with Engine(doc) as brush:
                            select(brush,mode)
                            brush.lib.bp_swept_pressure(brush.handle,sweep_um/(1000*g["mm_per_unit"]/brush.pixels_per_unit))
                            brush.apply(load)
                            if case=="wiped":coat.wipe_across(brush,"Even",target)
                            prefix=coat.prefix(brush)
                            for n,action in enumerate((first,second)):
                                path=action if peak==.58 else dict(action,points=[[t,x,y,p*peak/.58,ang] for t,x,y,p,ang in action["points"]])
                                rect=(0,100*n,300,100)
                                blank=coat.image_at(brush,rect)
                                trace=[];blocks=[]
                                def read(ms):
                                    trace.append(np.asarray(brush.hair_states("flat")).reshape(-1,14).copy())
                                brush.apply(path,observer=read,interval_ms=4,transfer_sink=lambda b:blocks.append(bytes(b)))
                                positions=np.array(trace)
                                tape=np.frombuffer(b"".join(blocks),EVENT)
                                source,_,_=observations(tape,(76,40+100*n,132,21),positions.shape[1],
                                    g["paint_unit_um"]*brush.pixels_per_unit**2,.1)
                                rgb=coat.image_at(brush,rect)
                                depth=np.array(brush.surface("amount",rect)).reshape(100,300)*g["paint_unit_um"]
                                state=brush.stats()
                                if mode==0:ref[n]=(positions,prefix)
                                assert prefix==ref[n][1]
                                _,err=coat.check_ledger(brush)
                                rows.append(dict(rule=label,support=support,case=case,sweep_um=sweep_um,pull=n+1,
                                    deposit=state["last_stroke"]["deposited"],remaining=state["brushes"]["flat"]["load"],
                                    displaced=state["last_stroke"]["displaced_volume"],balance=err,
                                    rgb_sha256=hashlib.sha256(rgb).hexdigest(),**coat.metrics(rgb,blank,paint,depth),
                                    **profiles(tape,n*100),**source,**path_error(ref[n][0],positions)))
                                if support=="prepared" and n==0 and sweep_um==0:
                                    x=300*(case=="loaded");y=mode*140
                                    im=Image.fromarray(rgb);plate.paste(im,(x,y+15))
                                    draw.text((x+3,y+2),f"{label} / {case}",fill="black")
                                    plate.paste(im.crop((92,43,186,55)).resize((188,24),Image.Resampling.NEAREST),(x+3,y+115))
    save(OUT/"pulls.json",dict(kernel=NATIVE_ID,rows=rows))
    plate.save(OUT/"Pulls.png")


def crossings_and_painting():
    from leveling_cost import passage
    from lift_gesture_replay import receiver_actions

    doc=json.loads((ROOT/"studies/artist-flat.json").read_text())
    rows=[]
    sheet=Image.new("RGB",(len(MODES)*125,170),"#faf8f4")
    draw=ImageDraw.Draw(sheet)
    with kernel(ABI,HOOKS):
        for mode,label in enumerate(MODES):
            for sweep in (0,25,12.5):
                with Engine(doc) as brush:
                    for event in doc["actions"][:4]:brush.apply(event)
                    start=coat.prefix(brush)
                    select(brush,mode)
                    pitch=1000*doc["canvas"]["ground_map"]["mm_per_unit"]/brush.pixels_per_unit
                    brush.lib.bp_swept_pressure(brush.handle,sweep/pitch)
                    for n,a in enumerate([doc["actions"][4],*receiver_actions(doc)]):
                        brush.apply(a)
                        state=brush.stats()
                        held,err=coat.check_ledger(brush)
                        rows.append(dict(rule=label,sweep_um=sweep,stroke=n,prefix=start,
                            donor_picked=state["tracer"]["last_picked_up"],donor_printed=state["tracer"]["last_deposited"],
                            remaining_donor=held,displaced=state["last_stroke"]["displaced_volume"],balance=err))
            part=passage()
            with Engine(part) as brush:
                select(brush,mode)
                for action in part["actions"]:brush.apply(action)
                img=Image.fromarray(coat.image_at(brush,(79,74,125,150)))
                sheet.paste(img,(125*mode,17))
                draw.text((125*mode+2,2),("Recommended","Bundle slope","Firm tip slope","Wet tip slope","Screened firm slope")[mode],fill="black")
    assert len({r["prefix"] for r in rows})==1
    save(OUT/"crossing.json",dict(kernel=NATIVE_ID,rows=rows))
    sheet.save(OUT/"Squall-detail.png")


def painting_context(original):
    """Locate the six replayed gestures in the artist's finished painting."""
    src=json.loads((ROOT/"bench/fixtures/squall-turning-lip.json").read_text())
    dx,dy=src["offset_px"]
    x,y,w,h=79-dx,74-dy,125,150
    with Image.open(original) as im:
        if im.size!=(2560,1600):
            raise ValueError("expected the 2560 by 1600 finished Squall painting")
        full=im.convert("RGB")
    overview=full.resize((384,240),Image.Resampling.LANCZOS)
    ImageDraw.Draw(overview).rectangle(tuple(round(v*.15) for v in (x,y,x+w,y+h)),outline="white",width=1)
    marks=Image.open(OUT/"Squall-detail.png")
    plate=Image.new("RGB",(665,263),"#faf8f4")
    draw=ImageDraw.Draw(plate)
    for left,title in ((0,"A Break in the Squall"),(394,"Finished detail"),(530,"Six gestures alone")):
        draw.text((left+2,3),title,fill="black")
    plate.paste(overview,(0,20))
    plate.paste(full.crop((x,y,x+w,y+h)),(394,20))
    plate.paste(marks.crop((0,17,w,17+h)),(530,20))
    plate.save(OUT/"Squall-context.png")


def filmed(video):
    from filmed_paths import movie,observe
    from flick_groove_direction import region_interior
    from flick_pair_motion import FOURTH,MODES as BEND,REGISTERED,SECTIONS,replay
    mark=json.loads((REGISTERED/"comparison.json").read_text())["marks"][3]
    phys=observe(video,movie(video),4,FOURTH)[2]
    windows=json.loads((SECTIONS/"sections.json").read_text())["windows_y_x0_x1"]
    x,y,w,h,_,_,mask=region_interior(np.array(windows),phys[5])
    rows=[]
    images=[("Filmed oil",Image.fromarray(phys[1]))]
    with kernel(ABI,HOOKS):
        for mode,label in enumerate(MODES):
            for step in (0,25,12.5):
                def configure(b,enabled):
                    select(b,mode if enabled else 0)
                    pitch=1000*b.config["canvas"]["ground_map"]["mm_per_unit"]/b.pixels_per_unit
                    b.lib.bp_swept_pressure(b.handle,step/pitch if enabled else 0)
                row,rgb,_,_=replay(phys,mark,BEND[0],1,None,stage_probe=(x,y,w,h,mask),contact_trial=configure)
                rows.append(dict(rule=label,sweep_um=step,**row))
                if step==0 and mode in (0,2,4):images.append((label,Image.fromarray(rgb)))
    assert len({r["initial"] for r in rows})==1
    save(OUT/"filmed.json",dict(kernel=NATIVE_ID,rows=rows))
    W,H=images[0][1].size
    col=max(2*w,W)+5
    sheet=Image.new("RGB",(len(images)*col,H+2*h+24),"#faf8f4")
    draw=ImageDraw.Draw(sheet)
    for j,(label,im) in enumerate(images):
        draw.text((j*col+2,2),label,fill="black")
        sheet.paste(im,(j*col,16))
        sheet.paste(im.crop((x,y,x+w,y+h)).resize((2*w,2*h),Image.Resampling.NEAREST),(j*col,H+22))
    sheet.save(OUT/"Filmed-lift.png")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    group=parser.add_mutually_exclusive_group()
    group.add_argument("--film",type=Path)
    group.add_argument("--crossing",action="store_true")
    group.add_argument("--painting",type=Path,help="original full-resolution Squall PNG for the context plate")
    args=parser.parse_args()
    if args.film:filmed(args.film)
    elif args.painting:painting_context(args.painting)
    elif args.crossing:crossings_and_painting()
    else:run()
