"""Wipe a matched charge, then follow direct landings and relief through two pulls."""
import ctypes as ct
import hashlib
import json

import numpy as np
from PIL import Image, ImageDraw

from blue_lanes import chroma
from flick_loading import stocks
from live_squeeze import EVENT
from relief_displacement import kernel
from second_pull import image_at, metrics, study
from support_handoff import check_ledger
from wet_tile import Engine, NATIVE_ID, ROOT, save
from wiped_transport import profile_persistence
from engine import TRANSFER_KINDS

OUT = ROOT/"outputs/paint-physics/evidence/selective-wipe"
BODY = np.s_[40:61,76:208]
MODES = ("Even", "Exposed stores", "Belly first", "Protruding tips", "Wipe left", "Wipe right")
ABI = """
// On a fresh single-color load, give only the exterior a passive origin tag.
extern "C" void label_loaded_exterior(Engine *e, int tool) {
    e->supplied_tracer=0.;
    for (Hair &a : e->brushes[tool].hairs) {
        a.tip.color.tracer=a.belly.color.tracer=a.pocket.color.tracer=0;
        a.skin.color.tracer=1;
        e->supplied_tracer+=a.skin.amount;
    }
}
extern "C" void wipe_profile(Engine *e, int tool, const double *fraction) {
    for (Hair &a : e->brushes[tool].hairs) {
        for (Paint *p : {&a.tip, &a.belly, &a.skin, &a.pocket})
            e->discard(*p, float(*fraction++));
    }
}
"""


def retention(amount, weights, target):
    """Every store loses paint monotonically. Solve for the shared wiping exposure."""
    if amount.sum() == 0:
        return np.ones_like(amount)
    low, high = 0., 1.
    while np.sum(amount*np.exp(-high*weights)) > target:
        high *= 2
    for _ in range(60):
        middle = (low+high)*.5
        if np.sum(amount*np.exp(-middle*weights)) > target:
            low = middle
        else:
            high = middle
    return np.exp(-high*weights)


def wipe_across(brush, mode, target):
    actions=[]
    if mode in ("Wipe left","Wipe right"):
        interval = [0.,.5] if mode=="Wipe left" else [.5,1.]
        action = dict(op="wipe", brush="flat", range=interval, fraction=1., feather=.08)
        brush.apply(action)
        actions.append(action)
    fraction=1.-target/stocks(brush).sum()
    action=dict(op="wipe",brush="flat",fraction=float(fraction))
    brush.apply(action)
    actions.append(action)
    return actions


def wipe(brush, lib, mode, target):
    before = stocks(brush)
    actions = []
    if mode in ("Even", "Wipe left", "Wipe right"):
        actions = wipe_across(brush, mode, target)
    else:
        weights = np.array([4.,1.,8.,1.] if mode!="Belly first" else [1.,4.,1.,4.])
        keep = np.broadcast_to(retention(before,weights,target),before.shape)
        if mode == "Protruding tips":
            # Same retained volume in each store as the exposed-stores case.
            # Wipe the least recessed hairs more heavily within that budget.
            recess = np.asarray(brush.tip_profile("flat"))[:,1]
            access = np.exp2(1.-2.*(recess-recess.min())/np.ptp(recess))
            totals = (before*keep).sum(axis=0)
            keep = np.column_stack([retention(before[:,i],access,q) for i,q in enumerate(totals)])
        lib.wipe_profile(brush.handle,brush.brushes["flat"],np.ascontiguousarray(1.-keep))
    after = stocks(brush)
    assert abs(after.sum()-target)<.0002 and np.all(after<=before)
    check_ledger(brush)
    return actions, after


def pull(brush, action, paint, index):
    rect=(0,100*index,300,100)
    blank=image_at(brush,rect)
    assert not np.any(brush.surface("amount",rect))
    blocks=[]
    brush.apply(action,transfer_sink=lambda b:blocks.append(bytes(b)))
    events=np.frombuffer(b"".join(blocks),EVENT)
    assert not np.any(events["kind"]==0)
    hits=events[events["kind"]>0]
    landed=np.zeros((100,300))
    np.add.at(landed,(hits["y"]-rect[1],hits["x"]),hits["volume"])
    pitch=1000*brush.config["canvas"]["ground_map"]["mm_per_unit"]/brush.pixels_per_unit
    units=brush.config["canvas"]["ground_map"]["paint_unit_um"]
    direct=landed*units*brush.pixels_per_unit**2
    final=np.asarray(brush.surface("amount",rect)).reshape(100,300)*units
    rgb=image_at(brush,rect)
    state=brush.stats()
    deposit=state["last_stroke"]["deposited"]
    assert abs(landed.sum()-deposit)<.001
    _,error=check_ledger(brush)
    weight=landed[:,76:208].sum(axis=1)
    offset=np.average(np.arange(100)-50.,weights=weight)*pitch/1000.
    routes=np.bincount(hits["kind"],weights=hits["volume"],minlength=len(TRANSFER_KINDS))
    tagged=np.bincount(hits["kind"],weights=hits["donor"],minlength=len(TRANSFER_KINDS))
    assert abs(tagged.sum()-state["tracer"]["last_deposited"])<1e-4
    record=dict(deposit=deposit,tagged_by_route=dict(zip(TRANSFER_KINDS[1:],tagged[1:].tolist())),route_volumes=dict(zip(TRANSFER_KINDS[1:],routes[1:].tolist())),
        exit_stores=stocks(brush).sum(axis=0).tolist(),remaining=state["brushes"]["flat"]["load"],balance=error,
        direct_centroid_offset_mm=float(offset),direct_corr_1mm=profile_persistence(direct[BODY],round(1000/pitch)),
        film_corr_1mm=profile_persistence(final[BODY],round(1000/pitch)),
        visible_corr_one_twelfth=profile_persistence(chroma(rgb[BODY]),round(1000/pitch)),
        above_5um=float((final[BODY]>5.).mean()),p95_um=float(np.percentile(final[BODY],95)),
        **metrics(rgb,blank,paint,final))
    return record,Image.fromarray(rgb)


def store_controls(lib):
    doc,paint=study(.86,"prepared")
    load=doc["actions"][0]
    with Engine(doc) as brush:
        brush.apply(dict(load,amount=.20))
        target=stocks(brush).sum()
    result=[]
    for tip in ("even","stripped"):
        for skin in ("even","stripped"):
            for rest in (0.,.64):
                with Engine(doc) as brush:
                    brush.apply(load)
                    lib.label_loaded_exterior(brush.handle,brush.brushes["flat"])
                    original=stocks(brush)
                    total=original.sum(axis=0)
                    even=target/total.sum()
                    stripped=retention(original,np.array([4.,1.,8.,1.]),target)
                    keep=np.ones(4)
                    keep[0]=even if tip=="even" else stripped[0]
                    keep[2]=even if skin=="even" else stripped[2]
                    keep[1]=(target-keep[0]*total[0]-keep[2]*total[2])/total[1]
                    fractions=np.ascontiguousarray(np.broadcast_to(1.-keep,original.shape))
                    assert np.all((fractions>=0)&(fractions<=1))
                    lib.wipe_profile(brush.handle,brush.brushes["flat"],fractions)
                    assert abs(stocks(brush).sum()-target)<.0002
                    if rest:
                        brush.apply(dict(op="wait",seconds=rest))
                    entry=stocks(brush).sum(axis=0)
                    steps=[]
                    for i,action in enumerate(doc["actions"][1:3]):
                        stroke=dict(action,points=[[t,x,y,p*.20/.58,a] for t,x,y,p,a in action["points"]])
                        steps.append(pull(brush,stroke,paint,i)[0])
                    result.append(dict(tip=tip,exterior=skin,rest_s=rest,entry_stores=entry.tolist(),pulls=steps))
    return result


def rotate_second(support, mode, target, expected):
    doc,paint=study(.86,support)
    load,first,second=doc["actions"][:3]
    with Engine(doc) as brush:
        brush.apply(load)
        wipe_across(brush,mode,target)
        check,image=pull(brush,first,paint,0)
        assert check==expected["pulls"][0]
        rotated=dict(second,points=[[t,x,y,p,a+180.] for t,x,y,p,a in second["points"]])
        result,_=pull(brush,rotated,paint,1)
        return dict(support=support,mode=mode,first_rgb_sha256=hashlib.sha256(image.tobytes()).hexdigest(),
                    second=result)


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    panels={s:Image.new("RGB",(600,len(MODES)*167),"#faf8f4") for s in ("smooth","prepared")}
    handled=Image.new("RGB",(600,3*167),"#faf8f4")
    rows=[]
    rotations=[]
    with kernel(ABI) as lib:
        lib.wipe_profile.argtypes=[ct.c_void_p,ct.c_int,np.ctypeslib.ndpointer(np.float64,flags="C_CONTIGUOUS")]
        lib.wipe_profile.restype=None
        lib.label_loaded_exterior.argtypes=[ct.c_void_p,ct.c_int]
        lib.label_loaded_exterior.restype=None
        for support,sheet in panels.items():
            doc,paint=study(.86,support)
            load,*pulls=doc["actions"]
            with Engine(doc) as brush:
                brush.apply(dict(load,amount=.20))
                target=stocks(brush).sum()
            for mode in MODES:
                for pressure in (.2,.58):
                    with Engine(doc) as brush:
                        brush.apply(load)
                        wipes,held=wipe(brush,lib,mode,target)
                        steps=[]
                        replay=[load,*wipes]
                        for i,a in enumerate(pulls[:2]):
                            stroke=dict(a,points=[[t,x,y,p*pressure/.58,ang] for t,x,y,p,ang in a["points"]])
                            step,im=pull(brush,stroke,paint,i)
                            steps.append(step)
                            replay.append(stroke)
                            shown = pressure==.2 or (support=="prepared" and mode in ("Even","Wipe left","Wipe right"))
                            if shown:
                                panel = sheet if pressure==.2 else handled
                                line = MODES.index(mode) if pressure==.2 else ("Even","Wipe left","Wipe right").index(mode)
                                x=i*300
                                y=line*167
                                ImageDraw.Draw(panel).text((x+4,y+3),f"{mode}   /   {support}, pull {i+1}",fill="black")
                                panel.paste(im,(x,y+15))
                                detail=im.crop((102,40,172,61))
                                panel.paste(detail.resize((140,42),Image.Resampling.NEAREST),(x+4,y+119))
                        rows.append(dict(support=support,mode=mode,peak=pressure,
                            stores=held.sum(axis=0).tolist(),pulls=steps))
                        if mode=="Wipe left" and pressure==.58 and support=="prepared":
                            save(OUT/"wipe-one-edge.json",dict(doc,actions=replay))
            for mode in ("Wipe left","Wipe right"):
                expected=next(r for r in rows if r["support"]==support and r["mode"]==mode and r["peak"]==.58)
                rotations.append(rotate_second(support,mode,target,expected))
            sheet.save(OUT/f"{support.capitalize()}-pulls.png")
        controls=store_controls(lib)
    calibrated={r["mode"]:r for r in rows if r["support"]=="prepared" and r["peak"]==.2}
    for r in controls:
        if r["tip"]==r["exterior"] and r["rest_s"]==0:
            compare=calibrated["Even" if r["tip"]=="even" else "Exposed stores"]
            np.testing.assert_allclose([p["deposit"] for p in r["pulls"]],[p["deposit"] for p in compare["pulls"]],atol=1e-4,rtol=0)
    handled.save(OUT/"Edge-wipe.png")
    for support in panels:
        cases={r["mode"]:r for r in rows if r["support"]==support and r["peak"]==.2}
        np.testing.assert_allclose(cases["Exposed stores"]["stores"],cases["Protruding tips"]["stores"],atol=.0002,rtol=0)
    save(OUT/"comparison.json",dict(kernel=NATIVE_ID,store_order=["tip","belly","exterior","between hairs"],
        pitch_um=1000*doc["canvas"]["ground_map"]["mm_per_unit"]/doc["canvas"]["pixels_per_unit"],
        body_xywh=[76,40,132,21],rows=rows,rotated_second_pull=rotations,store_control_tag="initial exterior paint only",store_controls=controls))


if __name__=="__main__":
    main()
