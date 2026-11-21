"""Follow internal feed into a second oil pull and vary which tips deliver its measured dose."""
import argparse
import ctypes as ct
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image,ImageDraw

from blue_lanes import chroma,lane_study
from flick_loading import stocks
from live_squeeze import EVENT
from relief_displacement import kernel
from wet_tile import Engine,ROOT,NATIVE_ID,save
from engine import HAIR_FIELDS,TRANSFER_KINDS

OUT=ROOT/"outputs/paint-physics/evidence/second-pull"
SOURCE=OUT.parent/"first-wetting"
FULL=(0,100,300,100)
WINDOW=(76,140,132,21)
PTR=np.ctypeslib.ndpointer(np.float64,flags="C_CONTIGUOUS")
ABI="""
extern "C" void choose_tips(Engine *e,int period,int active,int offset,double gain){
    e->selected_period=period; e->selected_width=active; e->selected_offset=offset; e->selected_gain=gain;
}
extern "C" void read_feed(Engine *e,double *out){
    out[0]=e->into_tips; out[1]=e->into_belly;
}
extern "C" void read_capacity(Engine *e,int tool,double *out){
    for(const auto &a:e->brushes[tool].hairs) {
        *out++=a.tip_capacity; *out++=a.belly_capacity; *out++=a.skin_capacity;
    }
}
// Render an isolated, single-color deposit on the actual receiving ground.
// This readout has no moving brush or post-deposit pressure and resting flow.
extern "C" void isolated_coat(Engine *e,int x,int y,int w,int h,const double *body,const double *film,uint32_t rgb24) {
    Color blue=pigment(rgb(rgb24)); blue.tracer=1;
    for(int j=0;j<h;++j) for(int i=0;i<w;++i){
        int k=j*w+i;
        auto &c=e->canvas[(y+j)*e->w+x+i];
        c.pass.amount=float(body[k]+film[k]); c.pass.color=blue; c.pass_film=float(film[k]);
    }
}
"""


def instrument():
    return kernel(ABI,[
        ("struct Engine {","""struct Engine {
        int selected_period=0,selected_width=0,selected_offset=0;
        double selected_gain=1,into_tips=0,into_belly=0;"""),
        ("for (auto &a : b.hairs)\n                BrushFeed::exchange(a.belly, a.tip, a.belly_capacity, a.tip_capacity, fraction);",
         """for (auto &a : b.hairs) {
                float before=a.tip.amount;
                BrushFeed::exchange(a.belly, a.tip, a.belly_capacity, a.tip_capacity, fraction);
                double change=double(a.tip.amount)-before;
                into_tips+=std::max(0.,change); into_belly+=std::max(0.,-change);
            }"""),
        ("float tip_budget = a.tip.amount", """float weight=1.f;
        if (selected_period>0)
            weight=(a.ordinal+selected_offset)%selected_period<selected_width ? float(selected_gain) : 0.f;
        wanted*=weight;
        float tip_budget = a.tip.amount"""),
        ("tip_share = std::min(1.f, tip_budget / wanted);","""tip_budget=std::min(a.tip.amount,tip_budget*weight);
            tip_share = std::min(1.f, tip_budget / wanted);""")])


def bind(lib):
    for fn,args in ((lib.choose_tips,[ct.c_void_p,ct.c_int,ct.c_int,ct.c_int,ct.c_double]),
                    (lib.read_feed,[ct.c_void_p,PTR]),(lib.read_capacity,[ct.c_void_p,ct.c_int,PTR]),
                    (lib.isolated_coat,[ct.c_void_p,*[ct.c_int]*4,PTR,PTR,ct.c_uint32])):
        fn.argtypes=args
        fn.restype=None


def study(charge=.2,support="prepared"):
    paint=json.loads((SOURCE/"photographed-ground.json").read_text())["rows"][0]["blue_ref_rgb"]
    base=json.loads((ROOT/"studies/artist-flat.json").read_text())
    return lane_study(base,support,"recommended",charge,paint),np.array(paint)


def image_at(brush,rect):
    return np.frombuffer(brush.pixels(rect)[2],np.uint8).reshape(rect[3],rect[2],3)


def metrics(im,blank,paint,depth):
    roi=np.s_[40:61,76:208]
    back=chroma(blank[roi]); blue=(chroma(im[roi])-back)/(chroma(paint)-back)
    return dict(ground_like=float((blue<.25).mean()),blue_rich=float((blue>.75).mean()),
                empty=float((depth[roi]==0).mean()),mean_um=float(depth[roi].mean()),
                chroma_percentiles=np.percentile(blue,[10,50,90,99]).tolist())


def run(lib,doc,paint,selection=(0,0,0,1),*,detail=False,continuations=False):
    with Engine(doc) as brush:
        actions=doc["actions"]
        brush.apply(actions[0])
        n=len(stocks(brush))
        capacities=np.empty((n,3))
        lib.read_capacity(brush.handle,0,capacities)
        times=[]; snapshots=[]; feeds=[]; events=[]; deposits=[]; images=[]; states=[]
        def record(ms):
            snapshots.append(np.asarray(brush.hair_states("flat")).reshape(n,-1).copy())
            times.append([i,float(ms)])
            feed=np.empty(2);lib.read_feed(brush.handle,feed)
            feeds.append(feed)
        prefix=None
        for i,a in enumerate(actions[1:5 if continuations else 3],1):
            rect=(0,(i-1)*100,300,100)
            blank=image_at(brush,rect)
            if i==2:
                prefix=hashlib.sha256(brush.hair_states("flat"))
                prefix.update(brush.surface("amount"));prefix.update(brush.surface("tracer"))
                lib.choose_tips(brush.handle,*selection)
            if i==3: lib.choose_tips(brush.handle,0,0,0,1)
            chunks=[]
            if detail:
                record(-1)
                brush.apply(a,observer=record,interval_ms=.1,transfer_sink=lambda b:chunks.append(bytes(b)))
                ev=np.frombuffer(b"".join(chunks),EVENT)
                events.append(ev)
            else:
                brush.apply(a)
            s=brush.stats();q=s["last_stroke"]; tag=s["tracer"]
            assert max(abs(s["balance_error"]),abs(tag["supplied"]-tag["wiped"]-
                       sum(tag["on_brushes"].values())-brush.lib.bp_canvas_donor(brush.handle)))<.003
            deposits.append(q["deposited"])
            if detail:
                np.testing.assert_allclose(ev["volume"][ev["kind"]>0].sum(),deposits[-1],atol=.002,rtol=0)
                assert not ev["volume"][ev["kind"]==0].sum()
            if detail or i>=2:
                im=image_at(brush,rect)
                depth=np.asarray(brush.surface("amount",rect)).reshape(100,300)*doc["canvas"]["ground_map"]["paint_unit_um"]
                images.append(im)
                states.append(dict(pull=i,**metrics(im,blank,paint,depth),remaining=s["brushes"]["flat"]["load"],
                                   deposit=q["deposited"],squeezed=q["displaced_volume"],balance=s["balance_error"]))
        result=dict(prefix=prefix.hexdigest(),deposits=deposits,states=states)
        if detail:
            result.update(events=events,times=np.array(times),snapshots=np.array(snapshots),
                          feed=np.array(feeds),capacities=capacities)
        return result,images


def diagnosis(r):
    reports=[]
    fields=r["snapshots"];times=r["times"];feed=r["feed"]
    for pull in (1,2):
        sel=np.flatnonzero(times[:,0]==pull)
        ev=r["events"][pull-1]
        total=r["deposits"][pull-1]
        first_ms=np.min(ev["ms"][ev["kind"]>0])
        indices=[sel[0],sel[np.searchsorted(times[sel,1],first_ms)],*(sel[np.argmin(abs(times[sel,1]-ms))] for ms in (50,120,250,400)),sel[-1]]
        for j in dict.fromkeys(indices):
            hairs=fields[j]
            reports.append(dict(pull=pull,ms=times[j,1],stores=hairs[:,6::2].sum(axis=0,dtype=float).tolist(),
                tip_to_belly=feed[j,1],belly_to_tip=feed[j,0],firm=int((hairs[:,4]==1).sum()),
                median_tip_fullness=float(np.median(hairs[:,6]/r["capacities"][:,0])),
                deposited_fraction=ev["volume"][(ev["kind"]>0)&(ev["ms"]<=times[j,1])].sum()/total))
    return reports


def save_trace():
    doc,paint=study()
    old=json.loads((SOURCE/"blue-lanes.json").read_text())["rows"]
    with instrument() as lib:
        bind(lib)
        r,_=run(lib,doc,paint,detail=True,continuations=True)
        for s in r["states"]:
            ref=next(v for v in old if v["model"]=="recommended" and v["charge"]==.2 and
                     v["support"]=="prepared" and v["pull"]==s["pull"])
            assert all(s[k]==ref[k] for k in ("ground_like","blue_rich","remaining"))
        data={k:r[k] for k in ("times","feed","snapshots","capacities")}
        np.savez_compressed(OUT/"brush-history.npz",**data)
        summary=[]
        for i,ev in enumerate(r["events"],1):
            direct=ev[ev["kind"]>0]
            counts=np.bincount(direct["kind"],weights=direct["volume"],minlength=len(TRANSFER_KINDS))
            summary.append(dict(pull=i,by_route=dict(zip(TRANSFER_KINDS,counts.tolist()))))
        save(OUT/"history.json",dict(kernel=NATIVE_ID,states=r["states"],transfer=summary,
             stages=diagnosis(r),prefix=r["prefix"],hair_fields=HAIR_FIELDS))
        counterfactual(lib,doc,paint,r)


def field(ev,weights,kind):
    group=np.zeros((100,300))
    mask=np.isin(ev["kind"],kind)
    np.add.at(group,(ev["y"][mask]-100,ev["x"][mask]),weights[mask])
    return group


def counterfactual(lib,doc,paint,r):
    ev=r["events"][1]
    assert (ev["x"]<300).all() and (ev["y"]>=100).all() and (ev["y"]<200).all()
    tip=ev["kind"]==1
    original=ev["volume"]
    core=original[tip]
    t=ev[tip]
    # Preserve each pose's tip volume in each x column. Keep the scoring
    # strip's paint inside it, so a better score cannot draw in marginal paint.
    keys=np.stack([t["ms"],t["x"],(t["y"]>=140)&(t["y"]<161)],axis=1)
    _,bins=np.unique(keys,axis=0,return_inverse=True)
    bins=bins.ravel()
    total=np.bincount(bins,weights=core)
    results=[];images=[]
    with Engine(doc) as brush:
        blank=image_at(brush,FULL)
        for period,active,offset in ((1,1,0),(6,3,0),(6,3,3),(4,1,0),(8,1,0),(8,1,4)):
            use=(t["first_hair"]+offset)%period<active
            ready=np.bincount(bins,weights=core*use,minlength=len(total))
            gains=np.divide(total,ready,out=np.ones_like(total),where=ready>0)
            q=original.copy();q[tip]=core*np.where(ready[bins]>0,use*gains[bins],1)
            np.testing.assert_allclose(np.bincount(bins,weights=q[tip]),total,atol=1e-12,rtol=0)
            # Pinned-foot oil is written to the ordinary body channel.
            foot=ev["kind"]==5
            assert not np.any(foot & (ev["x"]>=76)&(ev["x"]<208)&(ev["y"]>=140)&(ev["y"]<161))
            body=field(ev,q,(1,5))*brush.pixels_per_unit**2
            film=field(ev,q,(2,3,4))*brush.pixels_per_unit**2
            rgb24=int(doc["actions"][0]["color"][1:],16)
            lib.isolated_coat(brush.handle,*FULL,body,film,rgb24)
            im=image_at(brush,FULL);images.append(im)
            depth=(body+film)*doc["canvas"]["ground_map"]["paint_unit_um"]
            results.append(dict(period=period,active=active,offset=offset,
                fallback_tip_volume_fraction=float(total[ready==0].sum()/core.sum()),
                max_weight=float(gains.max()),**metrics(im,blank,paint,depth)))
    save(OUT/"fixed-volume.json",dict(kernel=NATIVE_ID,rows=results,tip_fraction=core.sum()/original.sum()))
    sheet=Image.new("RGB",(3*300,2*118),"#faf8f4")
    draw=ImageDraw.Draw(sheet)
    for j,(im,row) in enumerate(zip(images,results)):
        x=(j%3)*300;y=(j//3)*118
        draw.text((x+3,y),f"{row['active']} of {row['period']} tips, phase {row['offset']}",fill="black")
        sheet.paste(Image.fromarray(im),(x,y+16))
    sheet.save(OUT/"Fixed-volume.png")


def optical_budget(lib,doc,paint):
    """Uniform drawdowns at fixed native lighting on the undisturbed test ground."""
    rgb24=int(doc["actions"][0]["color"][1:],16)
    unit=doc["canvas"]["ground_map"]["paint_unit_um"]
    rows=[]
    with Engine(doc) as brush:
        blank=image_at(brush,FULL)
        back=chroma(blank[40:61,76:208])
        # Uniform over the crop, including the halo used by native surface light.
        # All 2,772 scored sites lie well inside its border.
        blank_depth=np.ones((100,300))
        for film_share in (0.,.5,1.):
            crossed={cut:np.full(back.shape,np.inf) for cut in (.25,.75)}
            for um in np.arange(0,24.05,.05):
                height=blank_depth*(um/unit)
                lib.isolated_coat(brush.handle,*FULL,height*(1-film_share),height*film_share,rgb24)
                current=chroma(image_at(brush,FULL)[40:61,76:208])
                fraction=(current-back)/(chroma(paint)-back)
                for cut,heights in crossed.items():
                    np.minimum(heights,um,out=heights,where=fraction>cut)
                if all(np.isfinite(heights).all() for heights in crossed.values()):
                    break
            assert all(np.isfinite(heights).all() for heights in crossed.values())
            rows.append(dict(film_share=film_share,thresholds={
                str(cut):np.percentile(heights,[0,50,100]).tolist() for cut,heights in crossed.items()}))
    save(OUT/"drawdowns.json",dict(kernel=NATIVE_ID,thickness_step_um=.05,rows=rows))


def tune(lib,doc,paint,period,active,offset,target):
    samples={}
    def error(gain):
        if gain not in samples:
            result,_=run(lib,doc,paint,(period,active,offset,gain))
            samples[gain]=result["deposits"][1]
        return samples[gain]-target
    lo,hi=0.,1.
    while error(hi)<0 and hi<64:
        lo,hi=hi,2*hi
    if error(hi)>=0 and error(lo)<=0:
        for _ in range(24):
            if min(abs(error(lo)),abs(error(hi)))<.0005:
                break
            gain=(lo+hi)/2
            if error(gain)>0: hi=gain
            else: lo=gain
    gain=min(samples,key=lambda g:abs(samples[g]-target))
    return gain,sorted(samples.items())


def matched():
    doc,paint=study()
    summaries=[]; images=[]
    with instrument() as lib:
        bind(lib)
        baseline,im=run(lib,doc,paint,detail=True,continuations=True)
        target=baseline["deposits"][1]
        old=baseline["events"][1]
        for p,a,o in ((1,1,0),(6,3,0),(6,3,3),(4,1,0),(8,1,0),(8,1,4)):
            gain,sweep=(1.,[]) if p==1 else tune(lib,doc,paint,p,a,o,target)
            r,im=run(lib,doc,paint,(p,a,o,gain),detail=True,continuations=True)
            assert r["prefix"]==baseline["prefix"]
            if p==1: assert r["states"]==baseline["states"]
            ev=r["events"][1];tip=ev[ev["kind"]==1]
            weights=np.bincount(tip["first_hair"],weights=tip["volume"],minlength=len(r["capacities"]))
            # Native pose timestamps are fixed by this straight handle path.
            # A whole-stroke match can still move oil along it.
            def binned(events):
                return np.histogram(events["ms"],bins=np.linspace(0,490,11),weights=events["volume"])[0]
            stage=r["snapshots"][r["times"][:,0]==2]
            base_stage=baseline["snapshots"][baseline["times"][:,0]==2]
            assert stage.shape==base_stage.shape
            paired=(stage[:,:,4]==1)&(base_stage[:,:,4]==1)
            dx=stage[:,:,2:4]-base_stage[:,:,2:4]
            summaries.append(dict(period=p,active=a,offset=o,gain=gain,target=target,realized=r["deposits"][1],
                within_tolerance=abs(target-r["deposits"][1])<.0005,bracket=sweep,
                effective_delivering_tips=float(weights.sum()**2/(weights@weights)),
                timing_half_l1=float(np.abs(binned(ev)-binned(old)).sum()/(2*target)),
                firm_contact_agreement=float(np.mean((stage[:,:,4]==1)==(base_stage[:,:,4]==1))),
                shared_tip_rms_px=float(np.sqrt(np.mean(np.sum(dx[paired]**2,axis=1)))),
                states=r["states"],prefix=r["prefix"]))
            images.append(im[1])
        optical_budget(lib,doc,paint)
    save(OUT/"matched-pulls.json",dict(kernel=NATIVE_ID,rows=summaries))
    plate=Image.new("RGB",(900,236),"#faf8f4")
    draw=ImageDraw.Draw(plate)
    for j,(im,row) in enumerate(zip(images,summaries)):
        x=j%3*300;y=j//3*118
        draw.text((x+3,y),f"{row['active']} of {row['period']} tips, phase {row['offset']}",fill="black")
        plate.paste(Image.fromarray(im),(x,y+16))
    plate.save(OUT/"Matched-pulls.png")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--matched",action="store_true")
    OUT.mkdir(parents=True,exist_ok=True)
    if parser.parse_args().matched: matched()
    else: save_trace()
