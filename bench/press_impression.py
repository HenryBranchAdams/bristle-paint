"""Branch the same loaded press into a vertical withdrawal and a filmed moving flick."""
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from flick_surface import CROP, DONOR
from flick_loading import ROOT, Engine, geometry, save
from filmed_lift import POINTS
from lift_gesture_replay import receiver_actions
from live_squeeze import EVENT
from engine import HAIR_FIELDS, NATIVE_ID, TRANSFER_KINDS

OUT = ROOT/"outputs/paint-physics/evidence/press-impression"


def action(press, release, dwell=330):
    # The original flick drifts four pixels during its approach and hold.
    # Pin those poses for the matched stationary press. Its moving branch uses
    # exactly the filmed post-hold displacements relative to that same point.
    pts = []
    for i, (ms, x, y, pressure, angle) in enumerate(POINTS):
        if press == "pinned":
            if i <= 2 or release == "vertical":
                x, y = POINTS[0][1:3]
            else:
                y += POINTS[0][2]-POINTS[2][2]
        elif release == "vertical" and i > 2:
            x, y = POINTS[2][1:3]
        if i>=2:
            ms += dwell-330
        if i==2 and dwell==0:
            continue
        pts.append([ms,x,y,pressure,angle])
    return dict(op="stroke",brush="flat",points=pts)


def run(doc, charge, press, release, dwell=330, donor=False, before_receivers=None, at_charge=None, stroke=None):
    with Engine(doc) as b:
        if donor:
            # Move the donor beneath the press. The later prints lie elsewhere.
            stripe=dict(DONOR,points=[[t,x,y-67,p,a] for t,x,y,p,a in DONOR["points"]])
            for step in [doc["actions"][0],stripe,doc["actions"][2]]:
                b.apply(step)
        b.apply(dict(doc["actions"][3],amount=charge,tracer=0 if donor else 1))
        if at_charge: at_charge()
        initial=b.stats()["brushes"]["flat"]["load"]
        phase={}
        deposit=np.zeros((3,len(TRANSFER_KINDS),2))
        colors={}
        base=b.canvas_amount()
        def observe(ms):
            for name,time in (("pressed",100),("held",100+dwell),("lifted",232+dwell)):
                if abs(ms-time)>1e-5: continue
                plane=b.surface("amount",CROP)
                hairs=b.hair_states("flat")
                material=hashlib.sha256(plane)
                material.update(hairs)
                active=np.array(hairs).reshape(-1,len(HAIR_FIELDS))
                rgb=Image.frombytes("RGB",CROP[2:],b.pixels(CROP)[2])
                colors[name]=rgb
                phase[name]=dict(material=material.hexdigest(),net_paint=b.canvas_amount()-base,
                    gross_area_px=int(np.count_nonzero(np.array(plane)>1e-7)),
                    touching=int(np.count_nonzero(active[:,4])),
                    brush_stores=active[:,6::2].sum(axis=0,dtype=float).tolist())
        def collect(data):
            e=np.frombuffer(data,dtype=EVENT)
            j=np.searchsorted([100.,100.+dwell],e["ms"])
            for k,field in enumerate(("volume","donor")):
                np.add.at(deposit[:,:,k],(j,e["kind"]),e[field])
        b.apply(stroke or action(press,release,dwell),observer=observe,interval_ms=.1,transfer_sink=collect)
        assert set(phase)=={"pressed","held","lifted"}
        before=b.stats()
        if before_receivers: before_receivers()
        prints=[]
        for stroke in receiver_actions(doc):
            bed=np.asarray(b.surface("amount")).reshape(b.height,b.width)
            def clean(data):
                e=np.frombuffer(data,dtype=EVENT)
                assert not bed[e["y"],e["x"]].any()
            b.apply(stroke,transfer_sink=clean)
            s=b.stats()
            prints.append(dict(paint=s["last_stroke"]["deposited"]-s["last_stroke"]["picked_up"],
                         donor=s["tracer"]["last_deposited"]-s["tracer"]["last_picked_up"]))
        tr=s["tracer"]
        held=tr["on_brushes"]["flat"]
        tag_error=tr["supplied"]-tr["wiped"]-b.lib.bp_canvas_donor(b.handle)-held
        assert max(abs(s["balance_error"]),abs(tag_error),
                   abs(before["tracer"]["on_brushes"]["flat"]-held-sum(r["donor"] for r in prints)))<.0015
        increments=[phase["pressed"]["net_paint"],phase["held"]["net_paint"]-phase["pressed"]["net_paint"],
                    phase["lifted"]["net_paint"]-phase["held"]["net_paint"]]
        np.testing.assert_allclose(increments,deposit[:,1:,0].sum(axis=1)-deposit[:,0,0],atol=.001)
        return dict(charge=charge,press=press,release=release,dwell_ms=dwell,donor=donor,
                    initial=initial,phase=phase,exchange=deposit.tolist(),prints=prints,
                    tracer_at_lift=before["tracer"]["on_brushes"]["flat"],
                    remaining=s["brushes"]["flat"]["load"],mass_error=s["balance_error"],tag_error=tag_error),colors


def main():
    starter=json.loads((ROOT/"studies/artist-oil.json").read_text())
    rows=[]
    plate=Image.new("RGB",(4*204,2*182),"#f8f6f0")
    draw=ImageDraw.Draw(plate)
    for support in ("smooth","prepared"):
        doc=geometry(starter,support,True)
        doc["brushes"]["flat"]=50
        for i,charge in enumerate((.2,.86)):
            for press in ("pinned","filmed"):
                for dwell in ((0,330,1000) if press=="pinned" else (330,)):
                    for donor in ((False,True) if dwell==330 else (False,)):
                        forks=[]
                        for release in ("vertical","moving"):
                            r,pics=run(doc,charge,press,release,dwell,donor)
                            forks.append(r["phase"]["held"]["material"])
                            rows.append(dict(support=support,**r))
                            if support=="prepared" and press=="pinned" and dwell==330 and not donor:
                                for j,key in ([(0,"pressed"),(1,"held"),(2,"lifted")] if release=="vertical" else [(3,"lifted")]):
                                    x,y=3+204*j,3+182*i
                                    title=["Full pressure","After hold","Vertical withdrawal","Moving flick"][j]
                                    draw.text((x,y),f"{title} / {charge:.0%}",fill="black")
                                    plate.paste(pics[key],(x,y+17))
                        assert forks[0]==forks[1]
    save(OUT/"impressions.json",dict(kernel=NATIVE_ID,phase_order=["press","hold","release"],
         routes=TRANSFER_KINDS,columns=["volume","tagged_volume"],rows=rows))
    plate.save(OUT/"Press-and-flick.png")


if __name__=="__main__":
    main()
