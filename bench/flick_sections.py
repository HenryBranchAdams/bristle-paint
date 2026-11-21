"""Register depositing hairs, film height and source-camera contrast across a moving flat."""
import argparse
import ctypes as ct
import hashlib
import json
from pathlib import Path

import numpy as np

from filmed_paths import MARKS, movie, observe
from flick_registration import FOURTH, OUT as REGISTERED
from flick_surface import DONOR
from lift_gesture_replay import receiver_actions
from live_squeeze import EVENT
from pressed_flank import path
from prepared_ground import geometry
from sliding_release import recovery_kernel
from support_handoff import check_ledger, surface
from wet_tile import Engine, NATIVE_ID, ROOT, baseline, save
from engine import HAIR_FIELDS

OUT = ROOT / "outputs/paint-physics/evidence/flick-sections"
CROP = (0, 0, 182, 200)
ROWS = (75, 90, 105)
MODES = ("starter", "no squeeze", "round wet tips", "release bundle compression", "exterior share")


def controls():
    # Reuse the standard overlapping-hair crossing with charged exteriors.
    # In this coupon the pair has one uniform outside-to-total fraction.
    fixture=Path(__file__).with_name("swept_transfer.cpp").read_text()
    return recovery_kernel(fixture+'extern "C" void section_mode(int mode){section_trial=mode;}', [
        ("struct Tables {", "static int section_trial=0;\nstruct Tables {"),
        ("if (squeeze_depth>0) squeeze(solids", "if (squeeze_depth>0 && section_trial!=1) squeeze(solids"),
        ("inventory_tip_shape ? std::sqrt(a.exterior_share) : 1.f",
         "(inventory_tip_shape || section_trial==4) ? std::sqrt(a.exterior_share) : (section_trial==2 ? 0.f : 1.f)"),
        ("(center - a.u * root_scale) * close, response",
         "(center - a.u * root_scale) * (section_trial==3 ? 0.f : close), response"),
    ])


def run(phys, mark, support, law, select, refinement=1):
    doc = geometry(baseline(), support, True)
    doc["brushes"]["flat"] = 50
    doc["canvas"]["paper"] = mark["paper"]
    doc["wet_rework"]["contact_boundary"] = "lift_off"
    stroke, fork, _ = path(doc, mark, "late")
    select(0, refinement)
    with Engine(doc) as b:
        width, height = CROP[2:]
        def rgb():
            return np.frombuffer(b.pixels(CROP)[2], np.uint8).reshape(height,width,3)
        bare = rgb().astype(float)
        b.apply(dict(doc["actions"][3], amount=.86, tracer=1, color="#dfc2b3"))
        prefix = None
        frames = []
        def sample(ms):
            nonlocal prefix
            hair = b.hair_states("flat")
            if abs(fork-ms)<1e-6:
                h = hashlib.sha256(hair)
                h.update(surface(b, "amount").tobytes())
                h.update(surface(b, "tracer").tobytes())
                prefix = h.hexdigest()
                select(law, refinement)
            frames.append(np.asarray(hair).reshape(-1,len(HAIR_FIELDS))[:,2:6].copy())
        chunks = []
        b.apply(stroke, observer=sample, interval_ms=.1, transfer_crop=CROP,
                transfer_sink=lambda chunk: chunks.append(bytes(chunk)))
        assert prefix
        events = np.frombuffer(b"".join(chunks),dtype=EVENT)
        exchange = np.zeros((height,width))
        np.add.at(exchange,(events["y"],events["x"]),
                  np.where(events["kind"]==0,-1.,1.)*events["volume"]*b.pixels_per_unit**2)
        # Trace in volume units; convert to depth before comparing with the material grid.
        depth = surface(b,"amount",CROP)
        ground = surface(b,"ground_um",CROP)
        free = surface(b,"free_surface_um",CROP)
        unit = doc["canvas"]["ground_map"]["paint_unit_um"]
        np.testing.assert_allclose(free-ground,depth*unit,atol=.0001)
        image = rgb()
        signal = (image.astype(float)-bare)@phys[3]/(phys[3]@phys[3])
        stats = b.stats()
        error = check_ledger(b)[1]
        arrivals = np.full((len(ROWS),len(frames[0])),np.nan)
        for old,new in zip(frames,frames[1:]):
            for k,y in enumerate(ROWS):
                hit = (old[:,1]<y+.5)&(new[:,1]>=y+.5)&(old[:,2]==1)&(new[:,2]==1)&np.isnan(arrivals[k])
                f = (y+.5-old[hit,1])/(new[hit,1]-old[hit,1])
                arrivals[k,hit] = old[hit,0]+f*(new[hit,0]-old[hit,0])
        select(0,refinement)
        prints=[]
        for action in receiver_actions(doc):
            before=b.canvas_amount()
            b.apply(action)
            prints.append(b.canvas_amount()-before)
            error=max(error,check_ledger(b)[1])
        row=dict(support=support,law=MODES[law],refinement=refinement,prefix=prefix,
                 native_sha256=hashlib.sha256(image.tobytes()).hexdigest(),ledger_error=error,
                 held=stats["brushes"]["flat"]["load"],prints=prints,
                 rms=float(np.mean((signal[phys[5]]-phys[4][phys[5]])**2)**.5))
        return row,dict(image=image,signal=signal,depth=depth*unit,direct=exchange*unit,
                        ground=ground,free=free,arrivals=arrivals)


def gaussian(profile, sigma):
    radius=int(4*sigma+.5)
    offsets=np.arange(-radius,radius+1)
    weights=np.exp(-.5*(offsets/sigma)**2)
    return np.convolve(np.pad(profile,radius,mode="symmetric"),weights/weights.sum(),mode="valid")


def band(profile):
    return profile-gaussian(profile.astype(float),3.)


def rms(values):
    return float(np.mean(values**2)**.5)


def correlation(a,b):
    return float(np.corrcoef(a,b)[0,1]) if min(a.std(),b.std())>1e-7 else None


def profiles(planes, windows, physical, valid):
    out=[]
    for k,(y,x0,x1) in enumerate(windows):
        x=np.arange(x0,x1)
        observed=physical[y,x]
        usable=valid[y,x]
        # Keep neighboring pixels from a previously filmed mark out of any filtered comparison.
        if not usable.all():
            raise ValueError(f"old paint enters section y={y}: {x[~usable]}")
        data={key:planes[key][y,x].astype(float) for key in ("signal","depth","direct","ground","free")}
        data["transport"]=data["depth"]-data["direct"]
        data["filmed"]=observed
        centers=planes["arrivals"][k]
        centers=centers[np.isfinite(centers)]
        density=np.histogram(centers,bins=np.arange(x0,x1+1))[0].astype(float)
        density=gaussian(density,1.)
        peak=band(data["depth"])
        fine={name:rms(band(a)) for name,a in data.items()}
        out.append(dict(y=y,x0=x0,x1=x1,tip_crossings_x=centers.tolist(),fine_rms=fine,
            fine_correlations_to_depth={key:correlation(peak,band(a)) for key,a in
                (("tip_density",density),("direct",data["direct"]),("transport",data["transport"]),
                 ("ground",data["ground"]),("visible",data["signal"]))},
            visible_mean=float(data["signal"].mean()),observed_mean=float(observed.mean()),
            profile_error=rms(data["signal"]-observed),fine_error=rms(band(data["signal"])-band(observed)),
            samples={key:a.tolist() for key,a in data.items()}))
    return out


def main(video):
    _,_,phys=observe(video,movie(video),4,FOURTH)
    mark=json.loads((REGISTERED/"comparison.json").read_text())["marks"][3]
    native,base=run(phys,mark,"prepared",0,lambda law,fine: None)
    # Same ferrule-aligned transect (up to 30 pixels) for every model and both grounds.
    # Anchor to the shipping brush's mechanical centers, independently of camera brightness.
    windows=[]
    for y,arrivals in zip(ROWS,base["arrivals"]):
        start=int(np.floor(np.nanmedian(arrivals)))-15
        usable=np.flatnonzero(phys[5][y,start:start+30])+start
        runs=np.split(usable,np.where(np.diff(usable)>1)[0]+1)
        section=max(runs,key=len)
        assert len(section)>=15
        windows.append((y,int(section[0]),int(section[-1])+1))
    rows=[]
    pictures={}
    with controls() as lib:
        lib.section_mode.argtypes=[ct.c_int]
        lib.recovery_settings.argtypes=[ct.c_float,ct.c_int]
        lib.section_mode.restype=lib.recovery_settings.restype=None
        def select(law,fine):
            lib.recovery_settings(0,fine)
            lib.section_mode(law)
        for support in ("smooth","prepared"):
            for fine in (1,2):
                for law in range(len(MODES)):
                    row,planes=run(phys,mark,support,law,select,fine)
                    if support=="prepared" and law==0 and fine==1:
                        assert row==native
                    row["sections"]=profiles(planes,windows,phys[4],phys[5])
                    rows.append(row)
                    if fine==1:
                        pictures[support,law]=planes["image"]
                assert len({r["prefix"] for r in rows if r["support"]==support and r["refinement"]==fine})==1
        follow=followthrough(video,mark,select)
        lib.trial_coated_pair.argtypes=[ct.c_int,ct.c_int,ct.c_double,ct.c_int,
                                           np.ctypeslib.ndpointer(np.float64)]
        lib.trial_coated_pair.restype=None
        coupons=[]
        for law in (0,4):
            select(law,1)
            for hairs in (1,2):
                for pitch in (2,4,8):
                    for step in (.4,.1):
                        for mirror in (0,1):
                            result=np.empty(6)
                            lib.trial_coated_pair(pitch,hairs,step,mirror,result)
                            assert max(abs(result[3:5]))<.0002
                            coupons.append(dict(law=MODES[law],hairs=hairs,scale=pitch,step=step,mirror=mirror,
                                pickup=result[0],downstream_blue=result[1],held_blue=result[2],
                                tag_error=result[3],volume_error=result[4]))
        follow["overlapping_contacts"]=coupons
    save(OUT/"followthrough.json",follow)
    save(OUT/"sections.json",dict(kernel=NATIVE_ID,windows_y_x0_x1=windows,rows=rows))
    plate(pictures,phys,windows,rows)


def followthrough(video, mark, select, *, bundle_trial=False, collect_image=None):
    # Run the revised contact on the measured passage and both subsequent prints.
    # Donor preparation always uses the shipping rule, including its wipe.
    labels = ("previous","resolved","rest 0.25 s") if bundle_trial else MODES
    laws = (0,1,2) if bundle_trial else (0,2,4)
    def bundle_setup(brush,law):
        if bundle_trial and law:
            brush.lib.bp_bundle_contact(brush.handle,0 if law==1 else .25)
    clock=movie(video)
    marks=json.loads((REGISTERED/"comparison.json").read_text())["marks"]
    images=[]
    for m,spec in zip(marks,[*MARKS,FOURTH]):
        _,_,phys=observe(video,clock,m["mark"],spec)
        doc=geometry(baseline(),"prepared",True)
        if bundle_trial:
            doc["wet_tip_shape"]="exterior_fraction"
        doc["canvas"]["paper"]=m["paper"]
        doc["brushes"]["flat"]=50
        doc["wet_rework"]["contact_boundary"]="lift_off"
        stroke,_,_=path(doc,m,"late")
        rect=(0,0,phys[4].shape[1],phys[4].shape[0])
        for law in laws:
            select(law,1)
            with Engine(doc) as b:
                bundle_setup(b,law)
                before=np.frombuffer(b.pixels(rect)[2],np.uint8).reshape(*phys[4].shape,3).astype(float)
                b.apply(dict(doc["actions"][3],amount=.86,tracer=1,color="#dfc2b3"))
                b.apply(stroke)
                after=np.frombuffer(b.pixels(rect)[2],np.uint8).reshape(before.shape)
                if collect_image:
                    collect_image(m["mark"],labels[law],phys,before,after)
                signal=(after-before)@phys[3]/(phys[3]@phys[3])
                valid=phys[5]
                body=valid&(phys[4]>=.6*phys[6])
                images.append(dict(mark=m["mark"],law=labels[law],body=float(signal[body].mean()),
                    rms=rms(signal[valid]-phys[4][valid]),tail=phys[7](signal)["tail"],ledger=check_ledger(b)[1]))
    transfers=[]
    for support in ("smooth","prepared"):
        doc=geometry(baseline(),support,True)
        if bundle_trial:
            doc["wet_tip_shape"]="exterior_fraction"
        doc["canvas"]["paper"]=mark["paper"]
        doc["brushes"]["flat"]=50
        doc["wet_rework"]["contact_boundary"]="lift_off"
        del doc["leveling"]
        stroke,_,_=path(doc,mark,"late")
        for bed,charge in (("bare",.86),("bare",.2),("wet",.86),("wet",.2),("set",.2)):
            for law in laws:
                select(0,1)
                with Engine(doc) as b:
                    if bed!="bare":
                        for action in (doc["actions"][0],DONOR,doc["actions"][2]):
                            b.apply(action)
                        if bed=="set":
                            b.apply(dict(op="wait",seconds=13*doc["open_seconds"]))
                    b.apply(dict(doc["actions"][3],amount=charge,tracer=int(bed=="bare"),color="#dfc2b3"))
                    h=hashlib.sha256(b.hair_states("flat"))
                    for name in ("amount","tracer","mobile","bound"):
                        h.update(surface(b,name).tobytes())
                    select(law,1)
                    bundle_setup(b,law)
                    stages=[]
                    for i,action in enumerate([stroke,*receiver_actions(doc)]):
                        previous=b.canvas_amount()
                        bed_before=surface(b,"amount") if i else None
                        def clean(chunk):
                            e=np.frombuffer(chunk,EVENT)
                            assert not bed_before[e["y"],e["x"]].any()
                        b.apply(action,transfer_sink=clean if i else None)
                        stats=b.stats()
                        tag=stats["tracer"]
                        stages.append(dict(net=b.canvas_amount()-previous,held=stats["brushes"]["flat"]["load"],
                            tag_held=tag["on_brushes"]["flat"],tag_net=tag["last_deposited"]-tag["last_picked_up"],
                            error=check_ledger(b)[1]))
                    if bed=="set": assert all(z["tag_held"]==0 and z["tag_net"]==0 for z in stages)
                    transfers.append(dict(support=support,bed=bed,charge=charge,law=labels[law],
                                          prefix=h.hexdigest(),stages=stages))
            assert len({r["prefix"] for r in transfers[-3:]})==1
    return dict(kernel=NATIVE_ID,filmed=images,transfers=transfers)


def plate(pictures,phys,windows,rows):
    import matplotlib.pyplot as plt
    fig,axes=plt.subplots(2,4,figsize=(12,6.8),gridspec_kw={"height_ratios":[1.75,1.]})
    views=[("Filmed oil",phys[1]),("Smooth control",pictures["smooth",0]),
           ("Prepared proxy",pictures["prepared",0]),("Prepared, exterior share",pictures["prepared",4])]
    for ax,(title,image) in zip(axes[0],views):
        ax.imshow(image,interpolation="nearest");ax.set_title(title);ax.axis("off")
        for y,left,right in windows:
            ax.plot([left-4,left-1],[y,y],color="white",lw=1)
            ax.plot([right,right+3],[y,y],color="white",lw=1)
    selected=[r for r in rows if r["refinement"]==1]
    def get(support,law):
        return next(r["sections"][1]["samples"] for r in selected if r["support"]==support and r["law"]==law)
    origin=windows[1][1]
    x=np.arange(origin,windows[1][2])+.5
    for ax,data in zip(axes[1,1:],[get("smooth","starter"),get("prepared","starter"),get("prepared","exterior share")]):
        for name,c in (("depth","#185980"),("direct","#b56223")):
            ax.plot(x,data[name],color=c,label="Final thickness" if name=="depth" else "Direct transfer")
        ax.set_ylim(bottom=0)
        ax.set_xlabel("Canvas x (pixels)")
    ymax=max(ax.get_ylim()[1] for ax in axes[1,1:])
    for ax in axes[1,1:]: ax.set_ylim(0,ymax)
    axes[1,1].set_ylabel("Equivalent thickness (µm)")
    axes[1,1].legend(fontsize=8)
    a=axes[1,0]
    for name,c,label in (("filmed","#30383a","Filmed"),("signal","#185980","Prepared")):
        a.plot(x,get("prepared","starter")[name],color=c,label=label)
    a.set_ylabel("Relative visible contrast");a.set_xlabel("Camera x (pixels)");a.legend(fontsize=8)
    fig.suptitle("Loaded moving flat  ·  middle transect at y = 90 px")
    fig.tight_layout();fig.savefig(OUT/"Sections.png",dpi=150);plt.close(fig)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video",type=Path)
    main(parser.parse_args().video)
