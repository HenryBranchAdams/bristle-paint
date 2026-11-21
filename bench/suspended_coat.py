"""Observe a wet return, a suspended interval and two clean prints on the same flat."""
import argparse
import base64
import json
from pathlib import Path
import hashlib

import numpy as np
from PIL import Image, ImageDraw

from print_pressure import measure, study
from print_contact import Engine, EVENT, ROOT, instrument, save, top_up
from engine import NATIVE_ID

OUT = ROOT / "outputs/paint-physics/evidence/suspended-coat"
CASES = {"previous": None, "resolved": {}, "rest 0.25 s": {"rest_seconds": .25}}
PRINTS = ((275,105,170,100), (423,190,170,100))


def panel(lower=True):
    doc = study()
    ground = doc["canvas"]["ground_map"]
    raw = base64.b64decode(ground["height_um_f32le"])
    heights = np.frombuffer(raw,"<f4").copy().reshape(ground["height"],ground["width"])
    heights[170:,:225] = -1000. if lower else 0.
    ground["height_um_f32le"] = base64.b64encode(heights.tobytes()).decode()
    ground["sample_id"] += " / separate smooth clearance coupon at " + ("-1000" if lower else "0") + " um"
    return doc


def gesture(ms, travel, peak, brush="flat"):
    return dict(op="stroke", brush=brush,
                points=[[ms*t,40+150*travel*t,230.,p*peak,90] for t,p in
                        ((0.,0.),(.2,1.),(.8,1.),(1.,0.))])


def run(doc, model, condition, ms, peak, lib, pigment, refinement, interval_tau, conditioning):
    if model is not None:
        doc=dict(doc,bundle_contact=dict(drive="previous_contact",**model))
    if condition=="spare":
        doc=dict(doc,brushes=dict(doc["brushes"],spare=doc["brushes"]["flat"]))
    with Engine(doc) as brush:
        for action in doc["actions"][:3]:
            brush.apply(action)
        assert brush.lib.bp_begin_origin(brush.handle,*brush.rectangle(),pigment)
        for action in doc["actions"][3:5]:
            brush.apply(action)
        brush.apply(top_up(.1))

        def stores():
            return np.array([s["native_donor_volume"] for s in brush.brush_inventory("flat")["stores"].values()])*brush.volume_unit_mm3

        if conditioning:
            # One genuine contact before the timed hold puts more of the recovered
            # coat between hairs. Both measured prints still land on fresh ground.
            brush.apply(gesture(265,1.,.62))
        entry=stores()
        incoming=hashlib.sha256(brush.hair_states("flat").tobytes()).hexdigest()
        if interval_tau is not None:
            brush.lib.bp_bundle_contact(brush.handle,interval_tau)
        events=[]
        def collect(block):
            events.append(np.frombuffer(block, dtype=EVENT).copy())

        lib.print_mode(0)
        lib.print_refine(refinement)
        try:
            if condition in ("wait","split wait"):
                count=8 if condition=="split wait" else 1
                for _ in range(count):
                    brush.apply(dict(op="wait",seconds=ms/1000/count))
            else:
                action=gesture(ms,0. if condition=="still" else 1.,peak,
                               "spare" if condition=="spare" else "flat")
                brush.apply(action,transfer_sink=collect)
            contacts=lib.print_reached_samples()
        finally:
            lib.print_refine(1)
            lib.print_mode(0)
        if interval_tau is not None:
            brush.lib.bp_bundle_contact(brush.handle,0)
        after=stores()
        intervening=sum(e["donor"].sum(dtype=float) for e in events)*brush.volume_unit_mm3
        prints=[]
        images=[]
        for action,rect in zip(doc["actions"][5:7],PRINTS):
            assert not max(brush.surface("amount",rect))
            events.clear()
            brush.apply(action,transfer_sink=collect)
            for e in events:
                assert not np.any(e["kind"]==0)
                assert np.all((e["x"]>=rect[0]) & (e["x"]<rect[0]+rect[2])
                              & (e["y"]>=rect[1]) & (e["y"]<rect[1]+rect[3]))
            prints.append(sum(e["donor"].sum(dtype=float) for e in events)*brush.volume_unit_mm3)
            images.append(brush.pixels(rect)[2])
        final=stores().sum()
        assert abs(entry.sum()-after.sum()-intervening)<1e-6
        assert abs(after.sum()-sum(prints)-final)<1e-6
        brush.apply(doc["actions"][-1])
        assert stores().sum()==0
        return np.r_[entry,after,intervening,prints,final],contacts,images,incoming


def trial(doc, model, condition, ms, peak, lib, refinement=1, interval_tau=None, conditioning=False):
    volume,n,images,initial=run(doc,model,condition,ms,peak,lib,False,refinement,interval_tau,conditioning)
    donor,n2,other,tagged=run(doc,model,condition,ms,peak,lib,True,refinement,interval_tau,conditioning)
    assert n==n2 and images==other
    mass=1.1*volume+.5*donor
    return dict(interval=condition,duration_ms=ms,peak=peak,refinement=refinement,
                reached_hair_samples=n,incoming_hairs=[initial,tagged],entry_stores_mg=mass[:4].tolist(),exit_stores_mg=mass[4:8].tolist(),
                intervening_mg=mass[8],prints_mg=mass[9:11].tolist(),wipe_mg=mass[11],
                rgb_sha256=[hashlib.sha256(i).hexdigest() for i in images]),images


def main():
    OUT.mkdir(exist_ok=True,parents=True)
    sheet=Image.new("RGB",(718,506),"#faf8f4")
    pen=ImageDraw.Draw(sheet)
    rows=[]
    with instrument() as lib:
        for col,(name,model) in enumerate(CASES.items()):
            doc=panel()
            x=6+col*237
            pen.text((x,5),name+" / first, then second print",fill="black")
            waits={}
            def compare_wait(row,images):
                base,reference=waits[row["duration_ms"]]
                diffs=[abs(np.frombuffer(a,np.uint8).astype(int)-np.frombuffer(b,np.uint8)).reshape(-1,3)
                       for a,b in zip(images,reference)]
                row["wait_pixel_deltas"]=[dict(max_channel=int(d.max()),different_pixels=int(d.any(axis=1).sum())) for d in diffs]
                if model is not None:
                    np.testing.assert_allclose(row["prints_mg"],base["prints_mg"],atol=1e-7,rtol=0)
                    np.testing.assert_allclose(row["exit_stores_mg"],base["exit_stores_mg"],atol=2e-7,rtol=0)
            for ms in (65,265,1060):
                for condition in ("wait","still","travel"):
                    row,images=trial(doc,model,condition,ms,.62,lib)
                    assert row["reached_hair_samples"]==0 and row["intervening_mg"]==0
                    if condition=="wait":
                        waits[ms]=(row,images)
                    compare_wait(row,images)
                    rows.append(dict(model=name,support="recessed",**row))
                    if ms==265 and condition in ("wait","travel"):
                        y=24+(0 if condition=="wait" else 240)
                        for idx,rgb in enumerate(images):
                            sheet.paste(Image.frombytes("RGB",PRINTS[idx][2:],rgb),(x,y+idx*95))
                        pen.text((x,y+190),f"{condition}, 265 ms / "+", ".join(f"{v:.4f}" for v in row["prints_mg"])+" mg",fill="black")
            for condition,peak,n in (("travel",1e-9,1),("travel",.62,4),("split wait",0.,1),("spare",.62,1)):
                row,images=trial(doc,model,condition,265,peak,lib,n)
                compare_wait(row,images)
                assert row["reached_hair_samples"]==0 and row["intervening_mg"]==0
                rows.append(dict(model=name,support="recessed",**row))
            for n in (1,2,4):
                row,_=trial(panel(False),model,"travel",265,.62,lib,n)
                assert row["intervening_mg"]>0 and row["reached_hair_samples"]>0
                rows.append(dict(model=name,support="smooth at datum",**row))
    sheet.save(OUT/"Two-prints.png")
    save(OUT/"replays.json",dict(kernel=NATIVE_ID,store_order=["tip","belly","skin","pocket"],rows=rows))


def matched_rest():
    """Switch the time constant on only for the hold, then use ordinary resolved contact."""
    rows=[]
    with instrument() as lib:
        for conditioning in (False,True):
            doc=panel(lower=not conditioning)
            for ms in (65,265,1060):
                for tau in (0.,.08,.25,1.):
                    row,_=trial(doc,{},"wait",ms,0,lib,interval_tau=tau,conditioning=conditioning)
                    rows.append(dict(interval_tau=tau,conditioning_pass=conditioning,**row))
            starts={tuple(r["incoming_hairs"]) for r in rows if r["conditioning_pass"]==conditioning}
            assert len(starts)==1
    save(OUT/"matched-rest.json",dict(kernel=NATIVE_ID,rows=rows))


def prior_gesture():
    """Replay the original discontinuity using each public configuration throughout."""
    rows=[]
    for name,model in CASES.items():
        start=None
        for smooth in (False,True):
            doc=study(smooth)
            if model is not None:
                doc["bundle_contact"]=dict(drive="previous_contact",**model)
            for peak in (0.,1e-9,.155,.62):
                row,_=measure(doc,.1,peak)
                if start is None: start=row["incoming_hairs"]
                assert start==row["incoming_hairs"]
                rows.append(dict(model=name,support="smooth" if smooth else "prepared",**row))
            if smooth and model is not None:
                air,miss=rows[-4:-2]
                assert air["first_mg"]==miss["first_mg"]==0
                assert abs(air["second_mg"]-miss["second_mg"])<1e-7
    save(OUT/"original-gesture.json",dict(kernel=NATIVE_ID,rows=rows))


def filmed(video):
    from flick_sections import FOURTH, OUT as SECTIONS, REGISTERED, followthrough
    from flick_closeup import FULL, design, sample
    from filmed_lift import frame
    from flick_groove_direction import directions, region_interior
    mark=json.loads((REGISTERED/"comparison.json").read_text())["marks"][3]
    registration=json.loads((SECTIONS/"closeup.json").read_text())
    reference=json.loads((SECTIONS/"groove-directions.json").read_text())
    sections=json.loads((SECTIONS/"sections.json").read_text())["windows_y_x0_x1"]
    detail=tuple(registration["detail_box"])
    width,height=detail[2]-detail[0],detail[3]-detail[1]
    v,u=np.mgrid[:2*height,:2*width]
    x0,y0=FOURTH[0][:2]
    coords=np.column_stack((x0+detail[0]+(u.ravel()+.5)/2-.5,y0+detail[1]+(v.ravel()+.5)/2-.5))
    zoom=frame(video,registration["time_seconds"],FULL)
    zoom_rgb=sample(zoom,design(coords)@np.array(registration["transform"]))
    zoom_crop=Image.fromarray(np.uint8(np.clip(zoom_rgb,0,255).reshape(2*height,2*width,3)))
    plate=Image.new("RGB",(798,378),"#faf8f4")
    pen=ImageDraw.Draw(plate)
    fine=[]
    def collect(number,model,phys,before,output):
        if number!=4: return
        x,y,w,h,_,_,mask=region_interior(np.asarray(sections),phys[5])
        assert [x,y,w,h]==reference["crop_xywh"] and mask.sum()==reference["sites"]
        axis=phys[3]
        signal=(output-before)@axis/(axis@axis)
        for ref in reference["values"]:
            sigma=ref["filter_sigma_px"]
            measured=directions(signal[y:y+h,x:x+w],mask,sigma)
            fine.append(dict(model=model,sigma=sigma,simulated=measured,
                             registered_camera=ref["views"]["registered close-up"]))
        for col,label,array in ((0,"Filmed oil",phys[1]),(1+list(CASES).index(model),model,output)):
            left=6+col*197
            pen.text((left,5),label,fill="black")
            image=Image.fromarray(np.asarray(array,dtype=np.uint8))
            plate.paste(image,(left,23))
            pen.text((left,225),"Later camera close-up" if col==0 else "Same native window at 2x",fill="black")
            inset=image.crop(detail).resize((2*width,2*height),Image.Resampling.NEAREST) if col else zoom_crop
            plate.paste(inset,(left,244))
    data=followthrough(video,mark,lambda law,n: None,bundle_trial=True,collect_image=collect)
    OUT.mkdir(parents=True,exist_ok=True)
    data["fourth_mark_native_detail"]=fine
    save(OUT/"flicks.json",data)
    plate.save(OUT/"Filmed-lift.png")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--film",type=Path,help="compare the four registered oil flicks and support controls")
    args=parser.parse_args()
    if args.film: filmed(args.film)
    else:
        main()
        prior_gesture()
        matched_rest()
