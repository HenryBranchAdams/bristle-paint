"""Replay matched flat-brush gestures on a scanned cotton coupon and its quarter-turn."""
import argparse
import json
from pathlib import Path

import numpy as np

from pack_ground import ROOT, attach
from engine import Engine, NATIVE_ID, png

MM_PER_UNIT = .2
PAINT_UM = 40.
SETTINGS = dict(capillary_rate=.003, yield_threshold=.025)


def load(amount, tracer=1, color="#2847a4"):
    return dict(op="load", brush="flat", amount=amount, tracer=tracer, color=color)


def stroke(points):
    return dict(op="stroke", brush="flat", points=points)


def pull(x0=9, x1=66, y=37.5, pressure=.16):
    return stroke([[0,x0,y,pressure,90],[10*(x1-x0),x1,y,pressure,90]])


def document(z, sample, scale, actions, width=75, indent=500.):
    doc = dict(format="bristle-paint/1", seed=2026, open_seconds=60., leveling=SETTINGS,
               canvas=dict(width=width*scale, height=75*scale, support="primed_canvas", paper="#eee8dc",
                           pixels_per_unit=scale), brushes={"flat":75*scale}, actions=[])
    for action in actions:
        if action["op"] == "stroke":
            action = dict(action, points=[[ms,x*scale,y*scale,*pose] for ms,x,y,*pose in action["points"]])
        doc["actions"].append(action)
    if z is not None:
        doc = attach(doc,z,sample,(width*MM_PER_UNIT/z.shape[1],15/z.shape[0]),MM_PER_UNIT,0.,indent,PAINT_UM)
    return doc


def atlas(tile, repeats):
    # Alternate a patch and its reflection so joined boundaries have the same height.
    return np.concatenate([tile if i%2==0 else tile[:,::-1] for i in range(repeats)], axis=1)


def plane(engine, field):
    return np.asarray(engine.surface(field), dtype=float).reshape(engine.height,engine.width)


def audit(engine):
    stats = engine.stats()
    tag = stats["tracer"]
    paint = plane(engine,"amount").sum() / engine.pixels_per_unit**2
    donor = plane(engine,"tracer").sum() / engine.pixels_per_unit**2
    paint_err = stats["supplied"] - stats["wiped"] - sum(b["load"] for b in stats["brushes"].values()) - paint
    donor_err = tag["supplied"] - tag["wiped"] - sum(tag["on_brushes"].values()) - donor
    assert max(abs(paint_err), abs(donor_err)) < max(.002,2e-6*stats["supplied"])
    return dict(paint_on_canvas=float(paint), donor_on_canvas=float(donor), remaining_brush=stats["brushes"]["flat"]["load"],
                paint_error=float(paint_err), donor_error=float(donor_err), seconds=stats["time_seconds"])


def compare_pull(out, scale, name, z, reference, indent=500., pressure=.16):
    doc=document(z, name, scale, [load(.14),pull(pressure=pressure)], indent=indent)
    with Engine(doc) as engine:
        engine.apply(doc["actions"][0])
        contacts=[]
        engine.apply(doc["actions"][1], observer=lambda ms: contacts.append(engine.contact("flat")[0]),interval_ms=15)
        amount=plane(engine,"amount")
        rect=np.s_[18*scale:57*scale,13*scale:63*scale]
        local=amount[rect]
        relief = reference.reshape(75*scale,4//scale,75*scale,4//scale).mean(axis=(1,3))[rect]
        # Rank relief within each local cross-section. Load depletion along x is shared by both quartiles.
        high = relief >= np.quantile(relief,.75,axis=0)
        low = relief <= np.quantile(relief,.25,axis=0)
        top, bottom = local[high].sum(), local[low].sum()
        result=dict(**audit(engine), mean_pressed_tips=float(np.mean(contacts)), sampled_contacts=len(contacts),
                    occupied_fraction=float((local>0).mean()), fraction_at_least_one_assumed_um=float((local*PAINT_UM>=1).mean()),
                    crest_quartile_donor_fraction=float(top/local.sum()), valley_quartile_donor_fraction=float(bottom/local.sum()),
                    crest_to_valley_mean_depth=float(local[high].mean()/local[low].mean()) if bottom else None)
        if scale == 4 and name in ("procedural","flat","plain","plain_90","abraded","abraded_90"):
            (out/f"pull-{name}.png").write_bytes(png(engine.pixels()))
            np.savez_compressed(out/f"pull-{name}.npz", amount=amount.astype("<f4"),
                                reference_relief_um=reference, raw_contact_count=contacts)
        if scale == 1 and name=="plain":
            (out/"scanned-pull.json").write_text(json.dumps(doc, separators=(",",":"))+"\n")
        return result


def contact_studies(z, scale):
    gestures={
        "pressure_and_lift": [[0,6,35,0,90],[220,28,35,.78,90],[420,47,35,.45,75],[630,68,35,0,55]],
        "turn_and_reversal": [[0,9,39,.35,90],[180,27,39,.35,90],[330,41,39,.35,12],
                              [530,49,26,.35,0],[760,26,31,.35,83],[910,19,35,0,90]]}
    return {name:document(z, "plain", scale, [load(.55),stroke(points)]) for name, points in gestures.items()}


def contact_actions(out, z, scale):
    result={}
    for name, doc in contact_studies(z, scale).items():
        with Engine(doc) as engine:
            engine.apply(doc["actions"][0])
            trace=[]
            def observe(ms):
                contact=engine.contact("flat")
                trace.append([round(ms,3),*contact])
            engine.apply(doc["actions"][1],observer=observe,interval_ms=15)
            result[name]=dict(ledger=audit(engine), samples=trace)
    return result


def landing_study(z, scale, case):
    wipe=dict(op="wipe",brush="flat")
    actions=[load(0 if case=="absent" else .8),stroke([[0,35,11,.64,90],[530,35,64,.64,90]])]
    if case=="set":
        actions.append(dict(op="wait",seconds=900))
    if case=="skim":
        actions.extend([wipe,load(.10,0,"#ce7848"),stroke([[0,32,12,.44,90],[510,32,63,.44,90]])])
    actions += [wipe,pull(6,67,pressure=.36)]
    if case=="wipe":
        actions.append(wipe)
    actions.extend([pull(84,137,pressure=.36),pull(159,212,pressure=.36)])
    return document(atlas(z,3),"three adjoining cotton coupons",scale,actions,width=225)


def two_landings(z, scale, case):
    doc=landing_study(z, scale, case)
    records=[]
    with Engine(doc) as e:
        for act in doc["actions"]:
            e.apply(act)
            if act["op"]=="stroke":
                tag=plane(e,"tracer")
                records.append(dict(**audit(e),first_landing=float(tag[:,75*scale:150*scale].sum()/scale**2),
                                    second_landing=float(tag[:,150*scale:].sum()/scale**2)))
    end=records[-1]
    if case in ("absent","wipe","set"):
        assert end["first_landing"]==end["second_landing"]==0
    else:
        assert end["first_landing"]>0 and end["second_landing"]>0
    return records


def rest(z, scale):
    doc=document(z,"plain",scale,[load(.75),pull(pressure=.58)])
    history=[]
    inside=None
    with Engine(doc) as e:
        for a in doc["actions"]:
            e.apply(a)
        for delay in (0,10,50):
            if delay:
                e.apply(dict(op="wait",seconds=delay))
            raw=plane(e,"amount")
            free=plane(e,"free_surface_um")
            ground=plane(e,"ground_um")
            assert np.max(abs(free-ground-PAINT_UM*raw))<.0003
            profile=raw[:,37*scale]
            if inside is None:
                inside=raw>0
            pitch_um=1000*MM_PER_UNIT/scale
            dx=np.diff(free,axis=1)/pitch_um
            dy=np.diff(free,axis=0)/pitch_um
            wet_slopes=np.r_[dx[inside[:,:-1]&inside[:,1:]],dy[inside[:-1,:]&inside[1:,:]]]
            history.append(dict(**audit(e),elapsed_rest_s=sum((0,10,50)[:len(history)+1]),
                                section_max=float(profile.max()),section_depth=profile.tolist(),
                                wet_free_surface_rms_slope=float(np.sqrt(np.mean(wet_slopes**2))),
                                wet_links_steeper_than_one=float((abs(wet_slopes)>1).mean()),
                                whole_coupon_slope_energy_mm2=float(.5*((pitch_um/1000)**2)*(np.sum(dx*dx)+np.sum(dy*dy)))))
    return history


def depletion_study(z, scale):
    tiled=atlas(z,10)
    return document(tiled,"ten reflected copies of the measured square",scale,
                    [load(.25),pull(3,747,pressure=.32)],width=750)


def run_dry(z, scale):
    doc=depletion_study(z, scale)
    with Engine(doc) as e:
        for a in doc["actions"]:
            e.apply(a)
        a=plane(e,"amount").reshape(75*scale,10,75*scale)
        return dict(**audit(e),cell_area_units2=scale**-2,
                    deposit_per_15mm=(a.sum(axis=(0,2))/scale**2).tolist(),
                    occupied_fraction_in_central_8mm=(a[17*scale:57*scale]>0).mean(axis=(0,2)).tolist())


def run(out, scale, group, surfaces):
    out.mkdir(parents=True, exist_ok=True)
    with np.load(surfaces) as f:
        plain, worn=(f[n+"_relief_um"] for n in ("plain","abraded"))
    report=dict(kernel=NATIVE_ID, scale=scale)
    if group=="pulls":
        report["pulls"]={}
        for name,z in (("procedural",None),("flat",np.zeros_like(plain)),("plain",plain),("plain_90",np.rot90(plain)),
                       ("abraded",worn),("abraded_90",np.rot90(worn))):
            ref=plain if name in ("procedural","flat") else z
            report["pulls"][name]=compare_pull(out,scale,name,z,ref)
        for indentation in (250,1000):
            report["pulls"][f"indent_{indentation}"]=compare_pull(out,scale,f"indent_{indentation}",plain,plain,indentation)
        report["contacts"]=contact_actions(out,plain,scale)
    elif group=="rest":
        report["rest"]=rest(plain,scale)
    elif group=="landings":
        report["cases"]={k:two_landings(plain,scale,k) for k in ("wet","skim","absent","wipe","set")}
    else:
        report["no_reload"]=run_dry(plain,scale)
    (out/f"{group}-{scale}x.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    parser.add_argument("group",choices=("pulls","landings","depletion","rest"))
    parser.add_argument("--scale",type=int,choices=(1,2,4),required=True)
    parser.add_argument("--surfaces",type=Path,default=ROOT/"evidence/cotton-grounds.npz")
    args=parser.parse_args()
    run(args.output,args.scale,args.group,args.surfaces)
