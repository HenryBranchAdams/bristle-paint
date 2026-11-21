"""Test which source of paint produces the dense ending of a lightly loaded flat."""
import ctypes as ct
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from live_squeeze import EVENT
from lift_gesture_replay import receiver_actions
from prepared_ground import GESTURE, geometry
from rework_trials import Engine, NATIVE_ID, ROOT, save
from engine import HAIR_FIELDS, TRANSFER_KINDS, config_of
from orientation import turn_lift_stroke
from pose_clock import taper_stroke
from relief_displacement import kernel

OUT = ROOT/"outputs/paint-physics/evidence/lift-supply"
MODES = ("starter", "omit peeling sheet", "omit pinned foot", "share tip feed")
PATCH = (209, 239)
BODY = (155, 185)


def trial_kernel():
    # The first two edits withhold one outlet. Paint stays on the hair and
    # can still use other outlets on the same or either subsequent stroke.
    before = "        // An external coat is already outside the hairs."
    allocation = """
        if (lift_trial==1) sheet_flux=0;
        float sheet_tip_share=1, sheet_tip_budget=0, used_sheet_tip=0;
        if (lift_trial==3 && sheet_flux>0 && contact_feed.active()) {
            float capacity=float(BrushFeed::swept_volume(a.tip.amount,travel*contact,
                                    width*contact_feed.wet_length_widths));
            float tip_request=wanted*(1.f-.97f*peel);
            float total=tip_request+sheet_flux;
            sheet_tip_share=std::min(1.f,capacity/total);
            sheet_tip_budget=sheet_flux*sheet_tip_share;
            tip_budget=std::min(tip_request,capacity*tip_request/total);
            tip_share=tip_request>0 ? tip_budget/tip_request : 0;
        }
"""
    subs = [
        ("struct Tables {","static int lift_trial=0; static double lift_pose_step=.72; static float lift_tip_step=.78f;\n"
         "struct Tables {"),
        ("ceil(sweep / .72)","ceil(sweep / lift_pose_step)"),
        ("ceil(travel / .78f)","ceil(travel / lift_tip_step)"),
        (before,allocation+before),
        ("                    qb = contact_feed.active()", """
                    if (lift_trial==3 && contact_feed.active()) {
                        film_tip=std::min(film_tip*sheet_tip_share,std::max(0.f,sheet_tip_budget-used_sheet_tip));
                        used_sheet_tip+=film_tip;
                    }
                    qb = contact_feed.active()"""),
        ("            print_foot(b, i, distance, t);",
         "            if (lift_trial!=2) print_foot(b, i, distance, t);")]
    api = """
extern "C" void lift_settings(int mode,float tip,double pose) {
    lift_trial=mode; lift_tip_step=tip; lift_pose_step=pose;
}
"""
    return kernel(api+Path(__file__).with_name("lift_supply_control.cpp").read_text(),subs)


def measure(lib, doc, amount, mode, refined=False, lift_duration=1, stroke=GESTURE, common_print=False, transfer_observer=None, after_stroke=None):
    lib.lift_settings(mode, .195 if refined else .78, .18 if refined else .72)
    gesture=dict(stroke,points=[p.copy() for p in stroke["points"]])
    for p in gesture["points"]:
        if p[0]>395: p[0]=395+(p[0]-395)*lift_duration
    accum=np.zeros((3,len(TRANSFER_KINDS)))
    sheet_hairs=set()
    sheet_columns=np.zeros(doc["canvas"]["width"])
    def collect(s):
        e=np.frombuffer(s,dtype=EVENT)
        if transfer_observer is not None:
            transfer_observer(e)
        sheet=e[e["kind"]==3]
        np.add.at(sheet_columns,sheet["x"],sheet["volume"])
        for k,mask in enumerate((np.ones(len(e),bool), (e["x"]>=BODY[0])&(e["x"]<BODY[1]),
                                 (e["x"]>=PATCH[0])&(e["x"]<PATCH[1]))):
            part=e[mask]
            accum[k]+=np.bincount(part["kind"],weights=part["volume"],minlength=accum.shape[1])
            if k==2:
                # Foot events identify the bridge anchor. A pooled foot can
                # withdraw from neighboring hairs, so do not count it as tip paint.
                direct=part[part["kind"]==3]
                sheet_hairs.update(np.unique(direct["first_hair"]).tolist())
    with Engine(doc) as b:
        b.apply(dict(doc["actions"][3],amount=amount,tracer=1))
        inventory=[]
        def observe(ms):
            if ms>=395:
                h=np.asarray(b.hair_states("flat")).reshape(-1,len(HAIR_FIELDS))
                inventory.append([ms,int((h[:,4]==1).sum()),float(h[:,6].sum()),float(h[:,10].sum())])
        b.apply(gesture, transfer_sink=collect, observer=observe,interval_ms=15)
        if after_stroke is not None:
            after_stroke(b)
        state=b.stats()
        sources=state["last_stroke"]["peeling_sheet_sources"].values()
        np.testing.assert_allclose(sum(sources),accum[0,3],atol=2e-6,rtol=3e-6)
        np.testing.assert_allclose(accum[0,1:].sum(),state["last_stroke"]["deposited"],atol=2e-5)
        w,h,raw=b.pixels((0,0,256,112))
        image=Image.frombytes("RGB",(w,h),raw)
        dep=np.asarray(b.surface("amount",(0,0,w,h))).reshape(h,w)
        rgb=np.asarray(image,dtype=float)
        backing=np.array(image.getpixel((0,0)))
        metrics={}
        for label,(a,z) in (("body",BODY),("ending",PATCH)):
            # Same 2.6 mm interior swath through the hair tracks.
            region=dep[30:82,a:z]
            contrast=np.max(abs(rgb[30:82,a:z]-backing),axis=2)
            metrics[label]=dict(mean_depth=float(region.mean()), bare=float((region<=1e-8).mean()),
                                dark_fraction=float((contrast>=100).mean()),mean_contrast=float(contrast.mean()))
        held=state["tracer"]["on_brushes"]["flat"]
        prints=[]
        if common_print:
            lib.lift_settings(0,.195 if refined else .78,.18 if refined else .72)
        for action in receiver_actions(doc):
            before=np.asarray(b.surface("amount")).reshape(doc["canvas"]["height"],-1)
            def clean_contact(data):
                e=np.frombuffer(data,dtype=EVENT)
                prior=before[e["y"],e["x"]]
                assert not prior.any(), (action["points"][0], float(prior.max()), mode, amount)
            b.apply(action,transfer_sink=clean_contact)
            end=b.stats()["tracer"]["on_brushes"]["flat"]
            received=b.stats()["tracer"]["last_deposited"]-b.stats()["tracer"]["last_picked_up"]
            np.testing.assert_allclose(held-end,received,rtol=8e-6,atol=2e-4)
            prints.append(received)
            held=end
        final=b.stats()
        mass=final["tracer"]
        tagged_paper=float(np.asarray(b.surface("tracer")).sum(dtype=float))/b.pixels_per_unit**2
        donor_error=mass["supplied"]-mass["wiped"]-tagged_paper-held
        assert max(abs(final["balance_error"]),abs(donor_error))<2e-6*max(1,state["supplied"])
        return dict(release_timing=state["last_stroke"]["release_timing"],
                    channels=accum.tolist(), sheet_source=list(sources), contact_trace=inventory,
                    sheet_hairs_in_ending=len(sheet_hairs), effect=metrics, prints=prints,
                    sheet_centroid_x=float(sheet_columns@(np.arange(len(sheet_columns))+.5)/sheet_columns.sum()) if sheet_columns.any() else None,
                    at_lift=state["tracer"]["on_brushes"]["flat"],remaining=held,
                    ledger_error=final["balance_error"],donor_error=donor_error,
                    image_sha256=hashlib.sha256(raw).hexdigest()),image


def main():
    starter=json.loads((ROOT/"studies/artist-oil.json").read_text())
    rows=[]
    plate=Image.new("RGB",(4*268,2*189),"white")
    draw=ImageDraw.Draw(plate)
    edits=[]
    handoffs=[]
    with trial_kernel() as lib:
        lib.lift_settings.argtypes=[ct.c_int,ct.c_float,ct.c_double]
        for j,ground in enumerate(("smooth","prepared")):
            doc=geometry(starter,ground,large=True)
            for mode,label in enumerate(MODES):
                for load,refined,duration in ((.2,False,1),(.86,False,1),(.2,True,1),(.2,False,2)):
                    r,im=measure(lib,doc,load,mode,refined,duration)
                    rows.append(dict(support=ground,mode=label,load=load,refined=refined,lift_time_scale=duration,**r))
                    if load==.2 and not refined and duration==1:
                        x,y=mode*268+5,j*189+5
                        draw.text((x,y),ground+" / "+label,fill="black")
                        plate.paste(im,(x,y+16))
                        plate.paste(im.crop((165,40,245,65)).resize((160,50),Image.Resampling.NEAREST),(x,y+130))
            for amount in (.2,.86):
                common,_=measure(lib,doc,amount,3,common_print=True)
                original=next(r for r in rows if r["support"]==ground and r["mode"]==MODES[3] and
                              r["load"]==amount and not r["refined"] and r["lift_time_scale"]==1)
                assert common["at_lift"]==original["at_lift"] and common["image_sha256"]==original["image_sha256"]
                handoffs.append(dict(support=ground,load=amount,at_lift=common["at_lift"],
                                     common_prints=common["prints"],remaining=common["remaining"]))
            cfg=config_of(doc)
            for name,action in (("original",GESTURE),("earlier pressure",taper_stroke(GESTURE,cfg,3,.76)[0]),
                                ("turn onto edge",turn_lift_stroke(GESTURE,cfg,1,-90)[0])):
                r,_=measure(lib,doc,.2,0,stroke=action)
                edits.append(dict(support=ground,edit=name,points=action["points"],**r))
    OUT.mkdir(parents=True,exist_ok=True)
    plate.save(OUT/"Endings.png")
    save(OUT/"coupons.json",dict(kernel=NATIVE_ID,channels=TRANSFER_KINDS,region_order=["whole","body columns","ending columns"],
         sheet_source_order=["exterior","tip","belly"],contact_columns=["ms","pressed","tip","exterior"],rows=rows,gesture_edits=edits,common_receiver=handoffs))


if __name__=="__main__":
    main()
