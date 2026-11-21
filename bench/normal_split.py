"""Test two-sided film splitting at the last wetted end face during withdrawal."""
import ctypes as ct
import hashlib
import json
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw
from live_squeeze import EVENT
from lift_supply import ROOT, NATIVE_ID, GESTURE, geometry, measure, save
from relief_displacement import kernel
from rework_trials import Engine
from lift_gesture_replay import receiver_actions

OUT=ROOT/"outputs/paint-physics/evidence/normal-split"
PTR=ct.POINTER(ct.c_double)


def trial_kernel(extra_api="", substitutions=()):
    subs=[
        ("struct Tables {","""static bool split_on=false, receding_on=false;
static double split_unit_um=200;
static float split_to_ground=.5f,split_tip_step=.78f;
static double split_pose_step=.72;
struct Tables {"""),
        ("ceil(sweep / .72)","ceil(sweep / split_pose_step)"),
        ("ceil(travel / .78f)","ceil(travel / split_tip_step)"),
        ("    void sample(Brush",Path(__file__).with_suffix(".inc").read_text()+
         Path(__file__).with_name("receding_contact.inc").read_text()+"\n    void sample(Brush"),
        ("    double current_pose_ms=0;", "    double current_pose_ms=0,split_deposit=0,split_uptake=0,receding_area=0;"),
        ("        moving_film={};","        split_deposit=split_uptake=receding_area=0;\n        moving_film={};"),
        ("        std::vector<Sweep> sweeps;","        std::vector<LeavingTip> leaving;\n        std::vector<Sweep> sweeps;"),
        ("                auto surfaces = interfaces_at(px, py, t);", """                float last_approach=a.nominal_approach, last_overlap=a.tip_overlap;
                auto surfaces = interfaces_at(px, py, t);"""),
        ("                a.tip_overlap = std::max(0.f, -gap);","""                if (receding_on && p.ms>0 && last_approach>a.nominal_approach) {
                    double rise=(last_approach-a.nominal_approach)*full_indent_um;
                    double advance=split_unit_um*std::hypot(px-a.x,py-a.y);
                    float end=pressure>0 ? a.nominal_approach : -1e6f;
                    leaving.push_back({&a,.5f*(a.x+px),.5f*(a.y+py),last_approach,0,
                                       float(rise/std::hypot(rise,advance)),end});
                } else if (split_on && prior_solid && last_overlap>0 && (gap>=0 || pressure<=0)) {
                    double rise=(last_approach-a.nominal_approach)*full_indent_um;
                    if (rise>0) {
                        // These mapped coupons use 200 micrometers per native length unit.
                        double advance=200.*std::hypot(px-a.x,py-a.y);
                        leaving.push_back({&a,a.x,a.y,last_approach,last_overlap,float(rise/std::hypot(rise,advance))});
                    }
                }
                a.tip_overlap = std::max(0.f, -gap);"""),
        ("        for (Hair &a : b.hairs)\n            if (a.foot.breaking)",
         "        if (!leaving.empty()) {\n            if (receding_on) recede(b,leaving,t,distance);\n            else split_departing(b,leaving,t,distance);\n        }\n        for (Hair &a : b.hairs)\n            if (a.foot.breaking)")]
    api="""
extern "C" void lift_settings(int mode,float tip,double pose) {
    receding_on=mode==4; split_on=mode>0 && mode<4; split_to_ground=mode==1 ? .25f : (mode==3 ? .75f : .5f);
    split_pose_step=pose; split_tip_step=tip;
}
extern "C" void split_amounts(Engine *e,double *out) {
    out[0]=e->split_deposit; out[1]=e->split_uptake;
}
"""
    return kernel(extra_api+api+Path(__file__).with_name("normal_split_control.cpp").read_text(),[*subs,*substitutions])


def amounts(lib,engine):
    a=(ct.c_double*2)()
    lib.split_amounts(engine.handle,a)
    return list(a)


def main():
    starter=json.loads((ROOT/"studies/artist-oil.json").read_text())
    rows=[]
    with trial_kernel() as lib:
        lib.lift_settings.argtypes=[ct.c_int,ct.c_float,ct.c_double]
        lib.split_amounts.argtypes=[ct.c_void_p,PTR]
        OUT.mkdir(parents=True,exist_ok=True)
        assert starter["canvas"]["ground_map"]["mm_per_unit"]==.2
        checks(lib)
        press_controls(lib,starter)
        sampling_forks(lib,starter)
        archive=json.loads((OUT.parent/"lift-width"/"travel.json").read_text())["rows"]
        for support in ("smooth","prepared"):
            doc=geometry(starter,support,large=True)
            for travel in (0,1):
                points=[p.copy() for p in GESTURE["points"]]
                for p in points:
                    if p[0]>395: p[1]=190+travel*(p[1]-190)
                stroke=dict(GESTURE,points=points)
                for mode in (0,2):
                    for refined in (False,True):
                        first=[]
                        r,img=measure(lib,doc,.2,mode,refined=refined,stroke=stroke,
                                      after_stroke=lambda b:first.extend(amounts(lib,b)))
                        rows.append(dict(support=support,mode=mode,travel_mm=travel*2.7,refined=refined,
                                         split_deposit=first[0],split_pickup=first[1],**r))
                        if mode==0 and not refined:
                            prior=next(row for row in archive if row["support"]==support and row["travel_mm"]==travel*2.7)
                            assert r["image_sha256"]==prior["image_sha256"]
                            np.testing.assert_allclose(r["prints"],prior["clean_prints"],atol=1e-7,rtol=0)
                        if not refined and support=="prepared":
                            if travel==0 and mode==0:
                                plate=Image.new("RGB",(528,296),"white")
                            x,y=4+264*(mode//2),4+travel*148
                            ImageDraw.Draw(plate).text((x,y),f"{travel*2.7:g} mm travel / "+("starter" if mode==0 else "split wet contact"),fill="black")
                            plate.paste(img,(x,y+18))
        plate.save(OUT/"Departures.png")
        save(OUT/"pulls.json",dict(kernel=NATIVE_ID,rows=rows))


def checks(lib):
    lib.split_coupon.argtypes=[ct.c_int,ct.c_int,*([ct.c_float]*5),ct.c_int,ct.c_float,ct.c_bool,PTR]
    rows=[]
    def coupon(grid=4,count=1,spacing=0,phase=.37,charge=0,room=8,depth=.2,bed=0,share=.5,reverse=False):
        out=(ct.c_double*5)()
        lib.split_coupon(grid,count,spacing,phase,charge,room,depth,bed,share,reverse,out)
        assert max(abs(out[2]),abs(out[3]))<1e-5
        return list(out)
    for grid in (1,2,4,8,16):
        for phase in (0,.37):
            for count,spacing in ((1,0),(2,0),(2,.75),(2,3)):
                result=coupon(grid,count,spacing,phase)
                backwards=coupon(grid,count,spacing,phase,reverse=True)
                np.testing.assert_allclose(result,backwards,atol=3e-6)
                expected=.1*np.pi*(.5 if count==1 else (.75 if spacing==0 else 1)) if spacing!=.75 else None
                if expected is not None and (grid==16 or count==1 or spacing==3):
                    np.testing.assert_allclose(result[1],expected,atol=.0005)
                rows.append(dict(grid=grid,phase=phase,tips=count,spacing=spacing,
                                 collected=result[1],expected=expected))
    for share in (.25,.5,.75):
        result=coupon(charge=2,depth=0,share=share)
        np.testing.assert_allclose(result[:2],[share*2/21,0],atol=.00001)
        result=coupon(share=share)
        np.testing.assert_allclose(result[:2],[0,(1-share)*.2*np.pi/2],atol=.00001)
    for bed in (1,2,3):
        assert coupon(bed=bed)[1]==0
    np.testing.assert_allclose(coupon(room=.01)[1],.01,atol=1e-7)
    assert coupon(room=0)[1]==0
    save(OUT/"contacts.json",dict(wet_pickup=rows,checks=["end-face dose","wet and set relief",
        "set cover above wet pigment, including folded cover","capacity","overlap and reversed tip order",
        "paint and blue balance"]))


def sampling_forks(lib,starter):
    # Change stepping precisely at the stopped ferrule, after taking a material snapshot.
    doc=geometry(starter,"prepared",large=True)
    points=[p.copy() for p in GESTURE["points"]]
    for p in points:
        if p[0]>395: p[1]=190
    stroke=dict(GESTURE,points=points)
    rows=[]
    for entry in (1,4):
        snapshots=set()
        for withdrawal in (1,2,4,8):
            lib.lift_settings(2,.78/entry,.72/entry)
            with Engine(doc) as b:
                b.apply(dict(doc["actions"][3],amount=.2,tracer=1))
                state=[]
                def switch(ms):
                    if abs(ms-395)<1e-6:
                        snapshot=hashlib.sha256()
                        snapshot.update(np.asarray(b.surface("amount")).tobytes())
                        snapshot.update(np.asarray(b.hair_states("flat")).tobytes())
                        state.append(snapshot.hexdigest())
                        lib.lift_settings(2,.78/withdrawal,.72/withdrawal)
                b.apply(stroke,observer=switch,interval_ms=.1)
                assert len(state)==1
                snapshots.add(state[0])
                deposit,pickup=amounts(lib,b)
                rows.append(dict(entry=entry,withdrawal=withdrawal,before_lift=state[0],
                                 deposit=deposit,pickup=pickup,net_to_panel=deposit-pickup))
        assert len(snapshots)==1
    save(OUT/"sampling.json",dict(pressure_release_ms=395,rows=rows))


def press_controls(lib,starter):
    plate=Image.new("RGB",(680,509),"#f6f4ee")
    draw=ImageDraw.Draw(plate)
    draw.text((12,7),"Red flat lifting from an 8 µm blue undercoat",fill="black")
    draw.text((12,27),"Each pair: final color | height change. Blue = loss, rust = gain, saturating at ±8 µm.",fill="black")
    for i,label in enumerate(("Smooth control","Prepared-cotton proxy")):
        draw.text((155+256*i,52),label,fill="black")
    lib.split_seed.argtypes=[ct.c_void_p,ct.c_bool]
    lib.split_seed.restype=None
    results=[]
    for support in ("smooth","prepared"):
        doc=geometry(starter,support,large=True)
        # Prescribe the initial film and keep it from leveling between tests.
        doc.pop("leveling")
        for fixed in (False,True):
            for duration in (40,160,640):
                cases=[(.2,0,False),(.2,2,False)]
                if duration==160:
                    cases.extend([(.86,0,False),(.86,2,False),(.2,0,True),(.2,2,True)])
                for charge,mode,refined in cases:
                    selected=duration==160 and mode==2 and not refined
                    def capture(rgb,dh):
                        y=78+int(fixed)*214+int(charge>.2)*107
                        x=155+256*int(support=="prepared")
                        draw.text((12,y+35),("Set" if fixed else "Wet")+" blue",fill="black")
                        draw.text((12,y+52),f"{round(charge*100)}% brush charge",fill="black")
                        unit=np.clip(np.abs(dh)/8,0,1)[:,None]
                        palette=np.where((dh<0)[:,None],[40,87,146],[169,68,36])
                        heat=np.uint8(np.rint(244*(1-unit)+palette*unit))
                        for j,array in enumerate((rgb,heat)):
                            image=Image.fromarray(array.reshape(76,64,3).astype(np.uint8))
                            # Native sampling, equal magnification in every panel.
                            plate.paste(image,(x+j*88,y+3))
                    row=press(lib,doc,fixed,duration,charge,mode,refined,capture if selected else None)
                    results.append(dict(support=support,set_blue=fixed,withdrawal_ms=duration,load=charge,
                                        mode=mode,refined=refined,**row))
    plate.save(OUT/"Undercoat.png")
    save(OUT/"undercoat.json",dict(depth_um=8,leveling=False,crop_px=[80,20,64,76],rows=results))


def press(lib,doc,fixed,duration,charge,mode,refined,capture=None):
    pose=.18 if refined else .72
    tip=.195 if refined else .78
    lib.lift_settings(mode,tip,pose)
    with Engine(doc) as b:
        lib.split_seed(b.handle,fixed)
        b.tracer_in_use=True
        b.apply(dict(doc["actions"][3],amount=charge,tracer=0))
        crop=(80,20,64,76)
        def plane(name): return np.asarray(b.surface(name,crop),dtype=float)
        prior=plane("free_surface_um")
        initial_rgb=np.frombuffer(b.pixels(crop)[2],np.uint8).astype(float)
        stroke=dict(op="stroke",brush="flat",points=[
            [0,112,56,0,90],[80,112,56,.76,90],[180,112,56,.76,90],[180+duration,112,56,0,90]])
        b.apply(stroke)
        outward,inward=amounts(lib,b)
        initial=b.stats()
        red=plane("amount")-plane("tracer")
        dh=plane("free_surface_um")-prior
        final_rgb=np.frombuffer(b.pixels(crop)[2],np.uint8).astype(float)
        if capture is not None:
            capture(final_rgb,dh)
        impression=dict(red_sites=int((red>1e-5).sum()),pixels=len(red),
                        wet_height_change_rms_um=float(np.sqrt(np.mean(dh**2))),
                        rgb_change_rms=float(np.sqrt(np.mean((final_rgb-initial_rgb)**2))))
        held=initial["tracer"]["on_brushes"]["flat"]
        prints=[]
        # Give every resulting brush the same downstream printing law.
        lib.lift_settings(0,tip,pose)
        for action in receiver_actions(doc):
            before=b.stats()["tracer"]["on_brushes"]["flat"]
            bed=np.asarray(b.surface("amount")).reshape(doc["canvas"]["height"],-1)
            def check_clean(chunk):
                events=np.frombuffer(chunk,dtype=EVENT)
                assert not bed[events["y"],events["x"]].any()
            b.apply(action,transfer_sink=check_clean)
            end=b.stats()
            blue=end["tracer"]["on_brushes"]["flat"]
            printed=end["tracer"]["last_deposited"]-end["tracer"]["last_picked_up"]
            np.testing.assert_allclose(before-blue,printed,atol=1e-5)
            prints.append(printed)
        tr=end["tracer"]
        tag_error=tr["supplied"]-tr["wiped"]-blue-b.lib.bp_canvas_donor(b.handle)
        mass_error=end["supplied"]-end["wiped"]-b.canvas_amount()-end["brushes"]["flat"]["load"]
        assert max(abs(tag_error),abs(mass_error))<.002
        if fixed: assert held==0 and prints==[0,0]
        return dict(deposited_by_split=outward,collected_by_split=inward,
                    blue_at_lift=held,brush_at_lift=initial["brushes"]["flat"]["load"],
                    blue_prints=prints,blue_remaining=blue,impression=impression,
                    mass_error=mass_error,tag_error=tag_error)


if __name__=="__main__":
    main()
