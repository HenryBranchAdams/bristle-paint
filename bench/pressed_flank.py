"""Trace oil on a moving flank at steady pressure and during a registered withdrawal."""
import argparse
import ctypes as ct
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from filmed_paths import MARKS, color_text, movie, observe, setup, starter_replay
from flick_registration import FOURTH, OUT as REGISTERED
from flick_surface import DONOR
from lift_gesture_replay import receiver_actions
from live_squeeze import EVENT
from pose_clock import move_stroke, shape_lift
from prepared_ground import geometry
from sliding_release import recovery_kernel
from support_handoff import check_ledger, surface
from wet_tile import Engine, NATIVE_ID, ROOT, baseline, save
from engine import HAIR_FIELDS, TRANSFER_KINDS

OUT = ROOT / "outputs/paint-physics/evidence/pressed-flank"
LAWS = ("starter","outside travel","pressed flank","both")
MATERIALS = ("belly","tip","skin","pocket")
# A painted bristle can sweep more ground than the wick supplies during that
# time. Only the pre-existing outside reservoir uses the alternate distance.
# The second switch tests whether still-pressed hairs retain a sliding flank.
def trial_kernel():
    coupon = Path(__file__).with_name("pressed_flank.cpp").read_text()
    interface = 'extern "C" void trial_flank(int mode){flank_mode=mode;}'
    return recovery_kernel(coupon+interface,[
        ("struct Tables {","static int flank_mode=0;\nstruct Tables {"),
        ("float flank = std::max", """float pressed = a.mechanical_contact ? contact*contact : 0.f;
        float flank_peel = (flank_mode & 2) ? peel*(1.f-pressed) : peel;
        float flank = std::max"""),
        ("ease(skin_fill / .12f) * (1.f - peel) * contact;",
         "ease(skin_fill / .12f) * (1.f - flank_peel) * contact;"),
        ("std::expm1(-fed_travel * flank", "std::expm1(-((flank_mode & 1) ? travel : fed_travel) * flank"),
    ])


def path(doc, mark, pressure, moving=True):
    stroke, _ = move_stroke(mark["stroke"], doc,
                            [v/doc["brushes"]["flat"] for v in mark["trials"][1]["offset_px"]])
    points = stroke["points"]
    begin = max(row[0] for row in points if row[3]==.76)
    end,x,y,_,angle = points[-1]
    if pressure=="held":
        points = [[t,x,y,p if t<=begin else .76,a] for t,x,y,p,a in points]
    if pressure=="late":
        edited,_=shape_lift(stroke,doc,end-begin,hold_fraction=.5)
        points=edited["points"]
    if not moving:
        x,y=next(row[1:3] for row in points if row[0]==begin)
        points=[[t,old_x if t<=begin else x,old_y if t<=begin else y,p,a] for t,old_x,old_y,p,a in points]
    return dict(stroke,points=[*points,[end+33.362,x,y,0,angle]]), begin, end


def run(lib, doc, mark, phys, pressure, law=0, refinement=1, bed="bare", load=.86, moving=True):
    before, _, paper, axis, signal, valid, peak, tracks = phys
    h,w = valid.shape
    body = valid & (signal>=.6*peak)
    rect = (0,0,w,h)
    stroke,start,end = path(doc,mark,pressure,moving)
    if lib is not None:
        lib.trial_flank(0)
        lib.recovery_settings(0,refinement)
    with Engine(doc) as b:
        bare = np.frombuffer(b.pixels(rect)[2],np.uint8).reshape(h,w,3).astype(float)
        if bed!="bare":
            for a in (doc["actions"][0],DONOR,doc["actions"][2]):
                b.apply(a)
            if bed=="set":
                b.apply(dict(op="wait",seconds=13*doc["open_seconds"]))
        charge = dict(doc["actions"][3], amount=load,color="#dfc2b3",tracer=int(bed=="bare"))
        b.apply(charge)
        snapshots = {}
        def snap(ms):
            if abs(ms-start)<1e-6: stage="start"
            elif abs(ms-end)<1e-6: stage="end_of_travel"
            else: return
            # Charge, canvas and bristle state are read before enabling a trial.
            hair=b.hair_states("flat")
            fields=np.asarray(hair).reshape(-1,len(HAIR_FIELDS))
            sig=hashlib.sha256(hair)
            depth=surface(b,"amount")
            sig.update(depth.tobytes())
            sig.update(surface(b,"tracer").tobytes())
            snapshots[stage]=dict(sha256=sig.hexdigest(),canvas=b.canvas_amount(),
                stock={k:float(fields[:,HAIR_FIELDS.index(k)].sum(dtype=float)) for k in MATERIALS},
                body=float(depth[:h,:w][body].sum(dtype=float)/b.pixels_per_unit**2))
            if stage=="start" and lib is not None:
                lib.trial_flank(law)
        chunks=[]
        b.apply(stroke,observer=snap,interval_ms=.1,transfer_sink=lambda z:chunks.append(bytes(z)))
        assert set(snapshots)=={"start","end_of_travel"}, (mark["mark"],pressure,snapshots.keys())
        e=np.frombuffer(b"".join(chunks),dtype=EVENT)
        travel=e[(e["ms"]>start+1e-6)&(e["ms"]<=end+1e-6)]
        net_by_route=np.bincount(travel["kind"],weights=travel["volume"],minlength=len(TRANSFER_KINDS))
        direct=np.zeros((b.height,b.width),float)
        depos=travel[travel["kind"]!=0]
        np.add.at(direct,(depos["y"],depos["x"]),depos["volume"])
        start_rec,stop=snapshots["start"],snapshots["end_of_travel"]
        net=stop["canvas"]-start_rec["canvas"]
        np.testing.assert_allclose(net_by_route.sum()-2*net_by_route[0],net,atol=.001)
        np.testing.assert_allclose(sum(start_rec["stock"].values())-sum(stop["stock"].values()),net,atol=.001)
        # Each native receiver starts clean and uses the shipping transfer rule.
        if lib is not None:
            lib.trial_flank(0)
        paint=surface(b,"amount",rect)
        rgb=np.frombuffer(b.pixels(rect)[2],np.uint8).reshape(h,w,3)
        visible=(rgb-bare)@axis/(axis@axis)
        final_volume=b.canvas_amount()
        stats=b.stats()
        err=check_ledger(b)[1]
        prints=[]
        for a in receiver_actions(doc):
            prestroke=surface(b,"amount")
            def clean(block):
                events=np.frombuffer(block,dtype=EVENT)
                assert not prestroke[events["y"],events["x"]].any()
            v=b.canvas_amount()
            b.apply(a,transfer_sink=clean)
            tag=b.stats()["tracer"]
            prints.append(dict(volume=b.canvas_amount()-v,tag=tag["last_deposited"]-tag["last_picked_up"]))
            err=max(err,check_ledger(b)[1])
        # Divide the filmed body along image rows. The three equal-count bands
        # distinguish coverage in the early press from the downstream passage.
        yy=np.indices(body.shape)[0]
        boundaries=np.quantile(yy[body],[1/3,2/3])
        regions=[]
        for band in range(3):
            mask=body & (np.searchsorted(boundaries,yy,side="left")==band)
            regions.append(dict(sites=int(mask.sum()),mean_depth_um=float(paint[mask].mean()*doc["canvas"]["ground_map"]["paint_unit_um"]),
                contrast=float(visible[mask].mean()),target=float(signal[mask].mean())))
        return dict(image_sha256=hashlib.sha256(rgb.tobytes()).hexdigest(),regions=regions,moving=moving,pressure=pressure,law=LAWS[law],refinement=refinement,bed=bed,load=load,
            snapshots=snapshots,moving_net=net, moving_body_net=stop["body"]-start_rec["body"],
            body_printed_fraction=float((direct[:h,:w][body]>0).mean()),routes=dict(zip(TRANSFER_KINDS,net_by_route.tolist())),
            stop_lift_net=final_volume-stop["canvas"],
            body_contrast=float(visible[body].mean()),rms=float(np.mean((visible[valid]-signal[valid])**2)**.5),
            tracks=tracks(visible),mean_depth=float(paint[body].mean()),held=stats["brushes"]["flat"]["load"],
            tag_held=stats["tracer"]["on_brushes"]["flat"],prints=prints,ledger_error=err),rgb


def main(video):
    clock=movie(video)
    marks=json.loads((REGISTERED/"comparison.json").read_text())["marks"]
    rows=[]; coupons=[]
    sheet=Image.new("RGB",(204*5,224*4),"#faf8f4")
    pen=ImageDraw.Draw(sheet)
    def panel(i,j,label,im):
        x,y=j*204+2,(i-1)*224+2
        pen.text((x,y),label,fill="black");sheet.paste(Image.fromarray(im),(x,y+17))
    observations=[]
    native=[]
    for mark,spec in zip(marks,[*MARKS,FOURTH]):
        _,_,phys=observe(video,clock,mark["mark"],spec)
        observations.append(phys)
        doc=setup(color_text(phys[2]))
        native.append(run(None,doc,mark,phys,"falling")[0])
        original,_,_=path(doc,mark,"falling")
        with Engine(doc) as b:
            b.apply(dict(doc["actions"][3],amount=.86,color="#dfc2b3",tracer=1))
            b.apply(dict(original,points=original["points"][:-1]))
            h,w=phys[5].shape
            assert hashlib.sha256(b.pixels((0,0,w,h))[2]).hexdigest()==mark["trials"][1]["native_crop_sha256"]
    with trial_kernel() as lib:
        lib.trial_flank.argtypes=[ct.c_int]
        lib.trial_flank.restype=None
        lib.recovery_settings.argtypes=[ct.c_float,ct.c_int]
        lib.recovery_settings.restype=None
        lib.trial_line.argtypes=[ct.c_int,ct.c_int,ct.c_double,ct.c_float,ct.c_float,np.ctypeslib.ndpointer(np.float64)]
        lib.trial_line.restype=None
        for law in range(4):
            lib.trial_flank(law)
            for hairs in (1,2):
                for fed in (.25,1.):
                    for peel in (0.,.8):
                        for step in (.4,.1):
                            for mirror in (0,1):
                                result=np.empty(4)
                                lib.trial_line(hairs,mirror,step,fed,peel,result)
                                assert abs(result[2])<.00001
                                np.testing.assert_allclose(result[:2].sum(),hairs*1.2,atol=.00001)
                                coupons.append(dict(law=LAWS[law],hairs=hairs,fed=fed,peel=peel,step=step,mirror=mirror,deposit=result[0],centroid=result[3]))
        for mark,phys in zip(marks,observations):
            i=mark["mark"]
            doc=setup(color_text(phys[2]))
            panel(i,0,f"Filmed flick {i}",phys[1])
            for pressure in ("falling","held","late"):
                for law in ((0,3) if pressure=="late" else range(4)):
                    row,rgb=run(lib,doc,mark,phys,pressure,law)
                    rows.append(dict(mark=i,support="prepared",**row))
                    if law==0 or (pressure=="falling" and law==3):
                        col={"held":2,"late":3,"falling":1 if law==0 else 4}[pressure]
                        panel(i,col,("","Falling pressure","Hold then lift","Late lift / starter","Falling / flank trial")[col],rgb)
            if i==4:
                for pressure in ("held","falling"):
                    row,_=run(lib,doc,mark,phys,pressure,moving=False)
                    rows.append(dict(mark=i,support="prepared",**row))
        # Fourth gesture crosses a standard blue donor. Resting flow is disabled
        # for both aged and fresh arms to keep the initial stripe height fixed.
        for support in ("smooth","prepared"):
            d=geometry(baseline(),support,True)
            d["brushes"]["flat"]=50
            d["canvas"]["paper"]=mark["paper"]
            d["wet_rework"]["contact_boundary"]="lift_off"
            del d["leveling"]
            for bed in ("bare","wet","set"):
                for pressure,law in (("falling",0),("falling",3),("late",0)):
                    for refinement in ((1,2) if support=="prepared" else (1,)):
                        row,_=run(lib,d,mark,phys,pressure,law,refinement,bed,load=.20)
                        rows.append(dict(mark=4,support=support,**row))
    for i in range(1,5):
        cases=[r for r in rows if r["mark"]==i and r["load"]==.86]
        assert len({r["snapshots"]["start"]["sha256"] for r in cases})==1
        original=next(r for r in cases if r["moving"] and r["law"]=="starter" and r["pressure"]=="falling")
        assert all(original[k]==v for k,v in native[i-1].items())
    for support in ("smooth","prepared"):
        for bed in ("bare","wet","set"):
            for refinement in ((1,2) if support=="prepared" else (1,)):
                cases=[r for r in rows if r["support"]==support and r["bed"]==bed and
                       r["load"]==.20 and r["refinement"]==refinement]
                assert len(cases)==3 and len({r["snapshots"]["start"]["sha256"] for r in cases})==1
    for r in rows:
        if r["bed"]=="set":
            assert r["tag_held"]==0 and all(p["tag"]==0 for p in r["prints"])
    save(OUT/"comparison.json",dict(kernel=NATIVE_ID,coupons=coupons,rows=rows))
    sheet.save(OUT/"Film-split.png")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video",type=Path,nargs="?")
    parser.add_argument("--export",type=Path,help="export a registered starter gesture and its two clean landings")
    parser.add_argument("--mark",type=int,choices=range(1,5),default=4)
    parser.add_argument("--pressure",choices=("held","falling","late"),default="falling")
    args=parser.parse_args()
    if args.export:
        mark=json.loads((REGISTERED/"comparison.json").read_text())["marks"][args.mark-1]
        doc=starter_replay(mark["paper"],mark["stroke"])
        doc["actions"][1],begin,end=path(doc,mark,args.pressure)
        save(args.export,doc)
        print(json.dumps(dict(study=str(args.export),begin_ms=begin,end_ms=end,last_ms=end-begin)))
    elif args.video:
        main(args.video)
    else:
        parser.error("supply the source movie or --export STUDY")
