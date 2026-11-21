"""Fork the registered diagonal crossing and replay one pressure-only edit."""
from contextlib import closing
from copy import deepcopy
import hashlib
from pathlib import Path
import shutil
import subprocess
import tempfile
import zipfile

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps
from physical_marks import EVIDENCE, ROOT, document, engine, save, swipes
import paint

OUT=EVIDENCE/"artist-lift-01"
FPS=24
EVENT_DTYPE=np.dtype([(f,"=f8") for f in engine.TRANSFER_FLOATS]+[(f,"=i4") for f in engine.TRANSFER_INTS])


def gesture():
    sm=swipes.smudges
    assert hashlib.sha256(sm.ARCHIVE.read_bytes()).hexdigest()==sm.EXPECTED_ARCHIVE
    with zipfile.ZipFile(sm.ARCHIVE) as archive:
        swipe=swipes.Swipe(archive,11)
    study=document(swipe.gesture(1,.85,.85),swipe.width,"source_area")
    original=study["actions"][-1]
    softer=deepcopy(original)
    pts=np.array(original["points"])
    start=float(pts[round(.70*(len(pts)-1)),0]);end=float(pts[-1,0])
    peak=float(pts[:,3].max())
    old_start=float(pts[pts[:,3]==peak][-1,0])
    for point in softer["points"]:
        if point[0]>start:
            u=(point[0]-start)/(end-start)
            point[3]=round(min(point[3],peak*(1-u)**2*(1+2*u)),7)
    q=np.asarray(softer["points"])
    assert np.array_equal(pts[:,[0,1,2,4]],q[:,[0,1,2,4]])
    assert np.array_equal(pts[pts[:,0]<=start],q[pts[:,0]<=start])
    assert np.all(q[:,3]<=pts[:,3]+1e-10) and pts[-1,3]==q[-1,3]==0
    return study,original,softer,dict(start_ms=start,old_start_ms=old_start,end_ms=end,nominal_width=swipe.width,
        unaltered_pose_points=len(pts),changed_pressure_points=int(np.count_nonzero(pts[:,3]!=q[:,3])))


def journal(tmp,study,original,softer):
    shared=tmp/"before-crossing.sqlite"
    paint.new_session(shared,dict(study,actions=study["actions"][:-1]))
    with closing(paint.Session(shared)) as base:
        base.sync()
        common=base.digest
        revision=base.revision
    assert revision==2
    receipts={}
    for name,stroke in (("original",original),("softer",softer)):
        db=tmp/(name+".sqlite")
        paint.fork(shared,revision,db)
        with closing(paint.Session(db)) as branch:
            result=branch.handle(dict(stroke,id=name+"-lift",if_revision_id=common,preview=False))
            export=paint.export_study(branch.db,None)
            image=engine.png(branch.engine.pixels())
            assert result["revision"]==3
            receipts[name]=dict(parent=common,revision_id=result["revision_id"],sha256=hashlib.sha256(image).hexdigest())
        with closing(paint.Session(db)) as fresh:
            fresh.sync()
            assert fresh.digest==result["revision_id"] and engine.png(fresh.engine.pixels())==image
        path=OUT/(name+"-lift.json")
        engine.atomic_write(path,engine.encode(export).encode()+b"\n")
        info=paint.render(export,OUT/(name+"-lift.png"))
        assert info["image_sha256"]==receipts[name]["sha256"]
        engine.atomic_write(OUT/(name+"-stroke.json"),engine.encode(stroke).encode()+b"\n")
    # The shared state is the point from which Henry can request another edit.
    shutil.copyfile(shared,OUT/"before-crossing.sqlite")
    return receipts


def playback(study,action,timing,pixel_crop):
    times=[];frames=[];late=np.zeros(2)
    def exchange(block):
        events=np.frombuffer(block,EVENT_DTYPE)
        held=events[events["ms"]>=timing["start_ms"]]
        late[0]+=held["donor"][held["kind"]==0].sum()
        late[1]+=held["donor"][held["kind"]!=0].sum()
    with engine.Engine(study) as brush:
        for op in study["actions"][:-1]: brush.apply(op)
        def frame(ms):
            w,h,rgb=brush.pixels(pixel_crop)
            img=Image.frombytes("RGB",(w,h),rgb)
            if times and ms==times[-1]: frames[-1]=img
            else:times.append(ms);frames.append(img)
        brush.apply(action,observer=frame,interval_ms=1000/(4*FPS),transfer_sink=exchange)
        frame(timing["end_ms"])
    return np.array(times),frames,late.tolist()


def font(size,bold=False):
    name="Arial Bold.ttf" if bold else "Arial.ttf"
    for path in (Path("/System/Library/Fonts/Supplemental")/name,
                 Path("/usr/share/fonts/truetype/dejavu")/("DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf")):
        if path.exists():return ImageFont.truetype(str(path),size)
    return ImageFont.load_default(size=size)


def panels():
    with Image.open(OUT/"original-lift.png") as a,Image.open(OUT/"softer-lift.png") as b:
        fields=[np.asarray(im.convert("RGB")).astype(int) for im in (a,b)]
    masks=[]
    for f in fields:
        bare=np.median(f[:12,:12].reshape(-1,3),axis=0)
        masks.append(np.max(abs(f-bare),axis=2)>12)
    y,x=np.where(masks[0]|masks[1])
    h,w=fields[0].shape[:2]
    return (max(0,int(x.min())-8),max(0,int(y.min())-8),min(w,int(x.max())+10),min(h,int(y.max())+10))


def plate(images,detail,timing,duration_ms=None,pressures=None):
    width,height=1280,754
    sheet=Image.new("RGB",(width,height),"#f6f5f1")
    draw=ImageDraw.Draw(sheet)
    ink="#222d36";sub="#536067"
    names=("Original lift","Softer lift")
    releases=(timing["end_ms"]-timing["old_start_ms"],timing["end_ms"]-timing["start_ms"])
    for i,img in enumerate(images):
        x=30+i*630
        draw.text((x,20),names[i],font=font(30,True),fill=ink)
        draw.text((x,63),f"Pressure tapers over {releases[i]:.0f} ms",font=font(19),fill=sub)
        def place(pic,rect,detail_view=False):
            left,top,right,bottom=rect
            w,h=right-left,bottom-top
            if detail_view:
                sheet.paste(ImageOps.fit(pic,(w,h),Image.Resampling.LANCZOS),(left,top))
                return
            backdrop=Image.new("RGB",(w,h),"#eee9da")
            pic=ImageOps.contain(pic,(w,h),Image.Resampling.LANCZOS)
            backdrop.paste(pic,((w-pic.width)//2,(h-pic.height)//2))
            sheet.paste(backdrop,(left,top))
        place(img,(x,111,x+594,368))
        draw.text((x,387),"Lift detail",font=font(19,True),fill=ink)
        place(img.crop(detail),(x,420,x+594,696),detail_view=True)
        if duration_ms is not None:
            draw.text((x,710),f"{duration_ms/1000:.2f} s     Pressure {pressures[i]:.2f}",font=font(17),fill=sub)
    if duration_ms is None:
        draw.text((30,716),"Both details show the same area of the canvas at the same magnification.",font=font(16),fill=sub)
    return sheet


def media(study,actions,timing):
    left,top,right,bottom=panels()
    x,y=actions[0]["points"][-1][1:3];width=timing["nominal_width"]
    # The two detail views share the same physical window at the releasing end.
    detail=(round(x-.98*width)-left,round(y-.66*width)-top,
            round(x+.72*width)-left,round(y+.28*width)-top)
    # Include the detail window even where the final sheet stays blank.
    r=max(right,left+detail[2]);b=max(bottom,top+detail[3])
    box=[left,top,r-left,b-top]
    measured=[playback(study,a,timing,box) for a in actions]
    finals=[q[1][-1] for q in measured]
    for i,name in enumerate(("original","softer")):
        with Image.open(OUT/(name+"-lift.png")) as full:
            assert np.array_equal(np.asarray(full.crop((left,top,r,b))),np.asarray(finals[i]))
    plate(finals,detail,timing).save(OUT/"Original-and-softer-lift.png")
    inputs=[np.asarray(a["points"]) for a in actions]
    steps=list(np.arange(0,timing["end_ms"],1000/(4*FPS)))+[timing["end_ms"]]
    timeline=[0.]*9+steps+[timing["end_ms"]]*27
    cmd=["ffmpeg","-hide_banner","-loglevel","error","-y","-f","rawvideo","-pix_fmt","rgb24","-s","1280x754",
         "-r",str(FPS),"-i","pipe:0","-an","-c:v","libx264","-preset","fast","-crf","15","-pix_fmt","yuv420p",
         "-movflags","+faststart",str(OUT/"Lift-replay.mp4")]
    common_frames=0
    with subprocess.Popen(cmd,stdin=subprocess.PIPE) as proc:
        for ms in timeline:
            imgs=[]
            for times,frames,_ in measured:
                idx=max(0,int(np.searchsorted(times,ms+1e-7,side="right")-1))
                imgs.append(frames[idx])
            if ms<=timing["start_ms"] and np.array_equal(imgs[0],imgs[1]):common_frames+=1
            pressure=[np.interp(ms,p[:,0],p[:,3]) for p in inputs]
            proc.stdin.write(plate(imgs,detail,timing,ms,pressure).tobytes())
        proc.stdin.close()
        if proc.wait():raise RuntimeError("video encoder failed")
    # A still comparison before the edit tests that both branches start on the same wet paint.
    assert common_frames==sum(t<=timing["start_ms"] for t in timeline)
    return dict(duration_s=len(timeline)/FPS,video_frames=len(timeline),identical_prefix_frames=common_frames,
                crop_xywh=box,detail_in_crop=detail,late_donor_pickup_and_deposit={
                    k:v[2] for k,v in zip(("original","softer"),measured)})


def run():
    OUT.mkdir(parents=True,exist_ok=True)
    study,before,after,timing=gesture()
    with tempfile.TemporaryDirectory() as tmp:
        receipts=journal(Path(tmp),study,before,after)
    result=media(study,(before,after),timing)
    save(OUT/"trial.json",dict(kernel=engine.NATIVE_ID,fixture="Princeton RealBrush oil smudge 11, modeled blue donor",
         instruction="Make the lift softer.",timing=timing,branches=receipts,media=result,artist_feedback=None))


if __name__=="__main__":run()
