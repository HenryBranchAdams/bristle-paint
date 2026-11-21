"""Replay three moving tuft silhouettes and test one release rule across the flicks."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

import numpy as np
from PIL import Image,ImageDraw,ImageFilter

from filmed_lift import CROP,DIGEST,SOURCE,color_text,frame,score
from flick_tracks import read_tracks
from film_view import FilmView
from pickup_on_lift import pickup_kernel
from prepared_ground import geometry
from support_handoff import check_ledger
from wet_tile import ROOT,NATIVE_ID,Engine,baseline,save
from lift_gesture_replay import receiver_actions

OUT=ROOT/"outputs/paint-physics/evidence/filmed-paths"
PINK=ROOT/"outputs/paint-physics/evidence/flick-optics/flick-pink.json"
# Start of the approach proxy, settled press, start of withdrawal, final sweeping
# exposure. The following exposure bounds the assumed time of loss of contact.
MARKS=[
    (CROP,3.5,5.4,(126,130,138,143)),
    ((270,664,150,168),9.,10.6,(288,294,296,298)),
    ((326,664,182,186),10.6,11.9,(334,337,338,342))
]


def movie(video):
    assert hashlib.sha256(video.read_bytes()).hexdigest()==DIGEST
    data=json.loads(subprocess.check_output(["ffprobe","-v","error","-select_streams","v:0",
        "-show_entries","frame=best_effort_timestamp_time","-of","json",str(video)]))
    return np.array([1000*float(f["best_effort_timestamp_time"]) for f in data["frames"]])


def landmarks(image,background,chroma):
    # Time-varying orange tuft against the completed local scene. This suppresses
    # orange compression noise and the warm paint which is still visible after lift.
    a=image.astype(float)
    mask=(a[:,:,0]-a[:,:,2]>chroma)&(np.max(abs(a-background),axis=2)>23)
    yy,xx=np.nonzero(mask)
    if len(xx)<40: raise ValueError("too few visible brush pixels")
    # The shaft enters these three crops from the lower right. Estimate its
    # projected direction from two cross-sections, then bisect the distal edge.
    axis=np.array([.72,.69]);axis/=np.linalg.norm(axis)
    pts=np.column_stack((xx,yy))
    for _ in range(2):
        longitudinal=pts@axis
        v=longitudinal-np.quantile(longitudinal,.002)
        bands=[pts[(v>lo)&(v<lo+9)] for lo in (16,48)]
        if min(map(len,bands))<3: raise ValueError("insufficient shaft cross-section")
        sections=[np.median(points,axis=0) for points in bands]
        axis=sections[1]-sections[0]
        axis/=np.linalg.norm(axis)
    longitudinal=pts@axis
    side=np.array([axis[1],-axis[0]])
    depth=longitudinal-np.quantile(longitudinal,.002)
    cap=pts[(depth>=0)&(depth<=7)]
    if len(cap)<3: raise ValueError("insufficient visible tuft edge")
    across=cap@side
    edges=np.quantile(across,[.1,.9])
    center=axis*np.median(cap@axis)+side*edges.mean()
    return center,float(np.rad2deg(np.arctan2(side[1],side[0])))


def observe(video,clock,i,spec):
    (x,y,w,h),pre,post,phases=spec
    first,settled,slide,last=phases
    # Padding includes the brush as it sweeps beyond the eventual painted mark.
    pad=32
    rect=(x-pad,y-pad,w+2*pad,h+2*pad+48)
    raw=subprocess.check_output(["ffmpeg","-v","error","-i",str(video),"-an","-vf",
        f"select='between(n,{first},{last+1})',crop={rect[2]}:{rect[3]}:{rect[0]}:{rect[1]}",
        "-fps_mode","passthrough","-pix_fmt","rgb24","-f","rawvideo","-"])
    frames=np.frombuffer(raw,np.uint8).reshape(-1,rect[3],rect[2],3)
    assert len(frames)==last-first+2
    final=frame(video,post,rect).astype(float)
    trace=[]
    for index,im in enumerate(frames,first):
        samples=[landmarks(im,final,t) for t in (60,65,70)]
        xy,theta=samples[1]
        trace.append(dict(frame=index,ms=clock[index]-clock[first],x=xy[0]-pad,y=xy[1]-pad,
                          angle=theta,threshold_span_px=max(np.linalg.norm(pt-xy) for pt,_ in samples)))
    before=frame(video,pre,spec[0]);after=frame(video,post,spec[0])
    blank=np.s_[:,:35] if i==1 else np.s_[:16,:]
    paper=np.median(before[blank],axis=(0,1))
    if i==1:
        pigment=np.median(after[40:61,114:138],axis=(0,1))
    else:
        cx=95 if i==2 else 134
        pigment=np.median(after[43:60,cx-7:cx+7],axis=(0,1))
    axis=pigment-paper
    delta=after.astype(float)-before
    delta-=np.median(delta[blank],axis=(0,1))
    observed=delta@axis/(axis@axis)
    valid=np.ones((h,w),bool)
    if i==1:
        valid[:]=False;valid[8:146,45:181]=True
        peak=score(observed)["peak95"]
    else:
        old=np.linalg.norm(before.astype(float)-paper,axis=2)>.15*np.linalg.norm(axis)
        valid=np.asarray(Image.fromarray(old.astype(np.uint8)*255).filter(ImageFilter.MaxFilter(5)))==0
        peak=1.
    # Preserve the same native-region track scorer used on the earlier footage.
    def tracks(signal):
        masked=np.where(valid,signal,0)
        return read_tracks(masked[8:146,45:181] if i==1 else masked,peak)
    return trace,frames,(before,after,paper,axis,observed,valid,peak,tracks)


def gesture(trace,phases,end_fraction,angle_mode):
    first,settled,slide,last=phases
    stroke_time=[v["ms"] for v in trace]
    i0,i1=settled-first,slide-first
    zero=stroke_time[-2]*(1-end_fraction)+stroke_time[-1]*end_fraction
    # Only positions and image-plane directions came from the film. Anchor the
    # assumed pressure curve to the visible press and withdrawal of each flick.
    release=stroke_time[i1]
    fractions=[0,.25,.5,.75,1]
    knots=[0,stroke_time[i0],*[release+f*(zero-release) for f in fractions]]
    pressure=[0,.76,.76,.70,.55,.23,0]
    angle=float(np.median([p["angle"] for p in trace[i0:i1+1]])) if angle_mode=="shaft" else 0.
    times=[t for t in stroke_time if t<zero]+[zero]
    pts=[[t,float(np.interp(t,stroke_time,[p["x"] for p in trace])),
          float(np.interp(t,stroke_time,[p["y"] for p in trace])),float(np.interp(t,knots,pressure)),angle]
          for t in sorted(set(times+knots))]
    return dict(op="stroke",brush="flat",points=pts)


def render(doc,stroke,physical,select,recovery,refine=1):
    before,after,paper,axis,observed,valid,peak,tracks=physical
    h,w=valid.shape
    rect=(0,0,w,h)
    load=dict(doc["actions"][3],amount=.86,color="#dfc2b3",tracer=1)
    with Engine(doc) as b:
        select(recovery,0,3,refine)
        view=FilmView(b,PINK,[load,stroke])
        blank=np.frombuffer(b.pixels(rect)[2],np.uint8).reshape(h,w,3).astype(float)
        b.apply(load)
        b.apply(stroke)
        material=np.asarray(b.surface("amount",rect)).reshape(h,w)
        stats=b.stats()
        native=np.frombuffer(b.pixels(rect)[2],np.uint8).reshape(h,w,3)
        width,height,data=view.pixels()
        fitted=np.frombuffer(data,np.uint8).reshape(height,width,3)[:h,:w]
        results={}
        for key,image in (("native",native),("fitted",fitted)):
            sig=(image.astype(float)-blank)@axis/(axis@axis)
            dense=valid&(observed>=.60*peak)
            footprint=(sig>=.10*peak)&valid
            target=(observed>=.10*peak)&valid
            results[key]=dict(tracks=tracks(sig),contrast_rms=float(np.mean((sig[valid]-observed[valid])**2)**.5),
                dense_rgb_mae=float(abs(image.astype(float)-after)[dense].mean()),
                observed_body=float(observed[dense].mean()),body=float(sig[dense].mean()),
                visible_iou=float((footprint&target).sum()/(footprint|target).sum()),
                body_coverage=float((material[dense]>0).mean()),body_native_depth=float(material[dense].mean()))
        error=check_ledger(b)[1]
        prints=[]
        for print_action in receiver_actions(doc):
            b.apply(print_action)
            st=b.stats()
            prints.append(st["last_stroke"]["deposited"]-st["last_stroke"]["picked_up"])
            error=max(error,check_ledger(b)[1])
        return dict(views=results,native_crop_sha256=hashlib.sha256(native.tobytes()).hexdigest(),deposited=stats["last_stroke"]["deposited"],held=stats["brushes"]["flat"]["load"],
                    next_prints=prints,max_ledger_error=error),native,fitted


def setup(paper_color):
    doc=geometry(baseline(),"prepared",True)
    doc["wet_rework"]["contact_boundary"]="lift_off"
    doc["brushes"]["flat"]=50
    doc["canvas"]["paper"]=paper_color
    return doc


def starter_replay(paper_color, stroke):
    doc=setup(paper_color)
    load=dict(doc["actions"][3],amount=.86,color="#dfc2b3",tracer=1)
    doc["actions"]=[load,stroke,*receiver_actions(doc)]
    return doc


def export_study(destination,mark):
    observations=json.loads((OUT/"study.json").read_text())["observations"]
    strokes=json.loads((OUT/"gestures.json").read_text())
    action=next(row["action"] for row in strokes if row["mark"]==mark and
                row["end"]==.5 and row["angle"]=="horizontal")
    save(destination,starter_replay(observations[mark-1]["paper"],action))


def main(video):
    clock=movie(video)
    rows=[];observations=[];actions=[]
    panels=Image.new("RGB",(4*208,3*267),"#f9f7f2")
    pen=ImageDraw.Draw(panels)
    def panel(mark,col,title,img):
        x=208*col+3;y=267*(mark-1)+2
        pen.text((x,y),title,fill="black");panels.paste(img,(x,y+17))
        cx=[123,92,126][mark-1];cy=[65,84,90][mark-1]
        crop=img.crop((cx-46,cy-14,cx+46,cy+14))
        panels.paste(crop.resize((184,56),Image.Resampling.NEAREST),(x,y+207))
    overlay=Image.new("RGB",(6*132,3*148),"#f9f7f2")
    annotated=ImageDraw.Draw(overlay)
    exposures=[(126,138,140,141,143,144),(288,294,296,297,298,299),(334,338,339,340,342,343)]
    with pickup_kernel() as select:
        for i,spec in enumerate(MARKS,1):
            trace,frames,phys=observe(video,clock,i,spec)
            # Use a fixed window throughout each sequence to keep the motion visible.
            left=[65,39,75][i-1]; top=44
            for col,n in enumerate(exposures[i-1]):
                j=n-spec[3][0]
                tile=Image.fromarray(frames[j]).crop((left,top,left+132,top+128))
                draw=ImageDraw.Draw(tile)
                x=trace[j]["x"]+32-left; y=trace[j]["y"]+32-top
                rad=np.deg2rad(trace[j]["angle"])
                dx,dy=8*np.cos(rad),8*np.sin(rad)
                draw.line((x-dx,y-dy,x+dx,y+dy),fill="#00e6ed",width=2)
                draw.ellipse((x-1,y-1,x+1,y+1),fill="#ffee40")
                px,py=132*col,148*(i-1)
                overlay.paste(tile,(px,py+17))
                annotated.text((px+3,py+1),f"Flick {i} / frame {n}",fill="black")
            _,after,paper,_,signal,_,_,tracks=phys
            observations.append(dict(mark=i,source_crop=spec[0],phases=spec[3],paper=color_text(paper),trace=trace,observed=tracks(signal)))
            doc=setup(color_text(paper))
            panel(i,0,"Filmed mark "+str(i),Image.fromarray(after))
            for end in (0,.5,1):
                for angle in ("horizontal","shaft"):
                    stroke=gesture(trace,spec[3],end,angle)
                    actions.append(dict(mark=i,end=end,angle=angle,action=stroke))
                    for recovery in (0,1):
                        for refine in ((1,2) if end==.5 and angle=="shaft" else (1,)):
                            row,nat,fit=render(doc,stroke,phys,select,recovery,refine)
                            rows.append(dict(mark=i,end=end,angle=angle,recovery_widths=recovery,refinement=refine,**row))
                            if end==.5 and refine==1:
                                if angle=="horizontal" and recovery==0:panel(i,1,"Starter / horizontal flat",Image.fromarray(nat))
                                if angle=="shaft" and recovery==0:panel(i,2,"Rotated flat / fitted paint",Image.fromarray(fit))
                                if angle=="shaft" and recovery==1:panel(i,3,"Travel recovery / fitted",Image.fromarray(fit))
    save(OUT/"study.json",dict(kernel=NATIVE_ID,video=SOURCE,sha256=DIGEST,observations=observations,rows=rows))
    save(OUT/"gestures.json",actions)
    panels.save(OUT/"Three-flicks.png")
    overlay.save(OUT/"Tuft-positions.png")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video",type=Path,nargs="?")
    parser.add_argument("--export",type=Path,help="write a public starter replay including both clean prints")
    parser.add_argument("--mark",type=int,choices=(1,2,3),default=1)
    args=parser.parse_args()
    if args.export:
        export_study(args.export,args.mark)
    elif args.video:
        main(args.video)
    else:
        parser.error("supply the reference movie or --export STUDY")
