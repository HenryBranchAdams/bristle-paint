"""Return through the same wet trail, with and without a lift at the turn."""
import argparse
import hashlib
import json

import numpy as np
from PIL import Image, ImageDraw

from lift_gesture_replay import receiver_actions
from live_squeeze import EVENT
from prepared_ground import geometry
from wet_tile import Engine, NATIVE_ID, ROOT, baseline, save
from support_handoff import check_ledger, surface

OUT=ROOT/"outputs/paint-physics/evidence/return-contact"
TURN=240
# Keep the handle in the same place while bringing the flat up at the turn.
# The smooth reversal retains some pressure throughout that interval.
def path(leg, lift, offset=0, straight=False):
    p=0 if lift else .58
    first=[[0,155-leg,95,.12,90],[50,155-leg+3,95,.62,90],
           [200,155,95,.62,90],[TURN,155,95,p,90]]
    end=155+leg if straight else 155-leg
    second=[[0,155,95,p,90],[36,155,95,.58,90],[170,end,95+offset,.58,90],
            [220,end+(4 if straight else -4),96+offset,0,90]]
    return [dict(op="stroke",brush="flat",points=s) for s in
            (first,second,first+[[TURN+t,*v] for t,*v in second[1:]])]


def simulate(doc,leg,kind,offset=0,inspect=None):
    lift=kind not in ("continuous","straight")
    first,second,both=path(leg,lift,offset,kind=="straight")
    parts=[first,second] if kind=="two strokes" else [both]
    events=[]
    shared=[]
    with Engine(doc) as b:
        # The left and right halves carry different paints. Tagged blue
        # printed by one hair can be recovered by another on reversal.
        blue,red=doc["actions"][0],doc["actions"][3]
        b.apply(dict(blue,amount=.72,range=[0,.5],tracer=1))
        b.apply(dict(red,amount=.72,range=[.5,1],tracer=0))
        for i,act in enumerate(parts):
            def observe(ms):
                if i==0 and ms==TURN:
                    h=hashlib.sha256(surface(b,"tracer"))
                    h.update(b.hair_states("flat"))
                    shared.append(h.hexdigest())
            blocks=[]
            b.apply(act,observer=observe,interval_ms=.1,transfer_sink=lambda data:blocks.append(bytes(data)))
            e=np.frombuffer(b"".join(blocks),dtype=EVENT).copy()
            e["ms"]+=TURN*i
            events.append(e)
        assert len(shared)==1
        all_events=np.concatenate(events)
        picked=all_events[(all_events["kind"]==0) & (all_events["ms"]>TURN)]
        visits=all_events[(all_events["kind"]==1) & (all_events["ms"]<=TURN)]
        visits=np.unique(visits[["x","y","first_hair"]])
        _,counts=np.unique(visits[["x","y"]],return_counts=True)
        mat=surface(b,"amount");tag=surface(b,"tracer")
        image=np.frombuffer(b.pixels()[2],np.uint8).reshape(b.height,b.width,3).copy()
        held,err=check_ledger(b)
        probe=inspect(b) if inspect else None
        prints=[]
        for act in receiver_actions(doc):
            bed=surface(b,"amount")
            def clean(data):
                e=np.frombuffer(data,dtype=EVENT)
                assert not bed[e["y"],e["x"]].any()
            b.apply(act,transfer_sink=clean)
            remain,error=check_ledger(b)
            state=b.stats()["tracer"]
            note=state["last_deposited"]-state["last_picked_up"]
            prints.append(note)
            assert abs(held-remain-sum(prints))<.001
            err=max(err,error)
        row=dict(case=kind,leg_px=leg,turn_ms=TURN,return_y_offset=offset,prefix=shared[0],
                 gross_return=float(picked["volume"].sum()), gross_blue=float(picked["donor"].sum()),
                 positive_pickups=len(picked),overlapping_deposit_sites=int((counts>1).sum()),
                 transfer_sha256=hashlib.sha256(all_events.tobytes()).hexdigest(),blue_held=held, prints=prints,max_ledger_error=err,
                 return_by_x=[float(picked["donor"][(picked["x"]>=x)&(picked["x"]<x+5)].sum()) for x in range(20,200,5)])
        if probe is not None:
            row["protected_sites"]=probe
    return row,(mat,tag,image)


def compare(a,b):
    rows={}
    for field,aa,bb in zip(("depth","blue","rgb"),a,b):
        delta=abs(aa.astype(float)-bb)
        rows[field]=dict(maximum=float(delta.max()),mean=float(delta.mean()),different=int(np.count_nonzero(delta)))
    return rows


def hover_sampling(doc):
    rows=[]
    first,second,_=path(20,True)
    for intervals in (1,2,4,8,16):
        hover=[[TURN+64*k/intervals,155,95,0,90] for k in range(1,intervals+1)]
        points=first["points"]+hover+[[TURN+64+t,*v] for t,*v in second["points"][1:]]
        split=len(first["points"])-1+intervals//2
        runs=[]
        for cuts in ([0,len(points)-1],[0,split,len(points)-1]):
            with Engine(doc) as b:
                b.apply(dict(doc["actions"][0],amount=.72,range=[0,.5]))
                b.apply(dict(doc["actions"][3],amount=.72,range=[.5,1]))
                for start,stop in zip(cuts,cuts[1:]):
                    segment=[[t-points[start][0],*v] for t,*v in points[start:stop+1]]
                    b.apply(dict(first,points=segment))
                held,error=check_ledger(b)
                runs.append((held,error,b.pixels()[2]))
        assert runs[0]==runs[1]
        held,error,image=runs[0]
        if intervals==1:
            reference=image
        delta=np.abs(np.frombuffer(reference,np.uint8).astype(int)-np.frombuffer(image,np.uint8))
        rgb=dict(maximum=int(delta.max()),different_channels=int(np.count_nonzero(delta)))
        rows.append(dict(intervals=intervals,blue_on_brush=held,balance_error=error,
                         rgb_delta_vs_two_hover_endpoints=rgb))
    return rows


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--legacy",action="store_true",help="replay the preceding contact rule")
    legacy=parser.parse_args().legacy
    doc=baseline()
    if not legacy:
        doc["wet_rework"]["contact_boundary"]="lift_off"
    cases=[]
    prior=json.loads((OUT/"baseline.json").read_text())["rows"]
    out=Image.new("RGB",(3*202,2*140),"#f8f5ee")
    pen=ImageDraw.Draw(out)
    for i,support in enumerate(("smooth","prepared")):
        study=geometry(doc,support,True)
        study.pop("leveling")
        for leg in (8,20,100):
            for j,kind in enumerate(("continuous","one stroke","two strokes")):
                row,fields=simulate(study,leg,kind)
                if j==1:
                    joined=fields
                    first=row
                if j==2:
                    assert row["prefix"]==first["prefix"]
                    row["joined_difference"]=compare(joined,fields)
                    if not legacy:
                        assert all(v["maximum"]==0 for v in row["joined_difference"].values())
                        assert first["transfer_sha256"]==row["transfer_sha256"]
                        assert first["prints"]==row["prints"]
                old=next(r for r in prior if (r["support"],r["leg_px"],r["case"])==(support,leg,kind))
                if legacy or kind!="one stroke":
                    assert all(old[k]==row[k] for k in ("prefix","gross_blue","gross_return","prints"))
                cases.append(dict(support=support,**row))
                if leg==100:
                    x=202*j+2;y=140*i+2
                    pen.text((x,y),f"{support} / {kind}",fill="black")
                    out.paste(Image.fromarray(fields[-1]).crop((10,44,205,158)),(x,y+19))
    mode="legacy-replay" if legacy else "lift-off"
    save(OUT/(mode+".json"),dict(kernel=NATIVE_ID,rows=cases))
    out.save(OUT/(mode+".png"))
    if legacy:
        return
    # Double both the handle and per-hair travel resolution. The two
    # journal encodings should still agree even if the deposition changes.
    from relief_displacement import kernel
    prepared=geometry(doc,"prepared",True)
    prepared.pop("leveling")
    hover=hover_sampling(prepared)
    assert all(row["rgb_delta_vs_two_hover_endpoints"]["maximum"]==0 for row in hover)
    with kernel(substitutions=(("unloading, airborne ? dt : -1.f, dt);","unloading, -1.f, dt);"),)):
        per_sample=hover_sampling(prepared)
    save(OUT/"hover.json",dict(kernel=NATIVE_ID,elapsed_time=hover,per_sample_control=per_sample))
    refined=[]
    with kernel(substitutions=(("sweep / .72","sweep / .36"),("travel / .78f","travel / .39f"))):
        for support in ("smooth","prepared"):
            study=geometry(doc,support,True)
            study.pop("leveling")
            for offset in (0,18):
                first,joined=simulate(study,20,"one stroke",offset)
                second,split=simulate(study,20,"two strokes",offset)
                delta=compare(joined,split)
                assert all(v["maximum"]==0 for v in delta.values())
                assert first["transfer_sha256"]==second["transfer_sha256"] and first["prints"]==second["prints"]
                refined.append(dict(support=support,**first,joined_difference=delta))
    save(OUT/"movement-sampling.json",dict(kernel=NATIVE_ID,travel_step_multiplier=.5,rows=refined))


if __name__=="__main__":
    main()
