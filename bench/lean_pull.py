"""Move the flat's weight between its edges during a straight pull, then print level."""
import argparse
import hashlib
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from accepted_feed import OUT, coat
from live_squeeze import EVENT
from track_ownership import observations
from wet_tile import Engine, NATIVE_ID, ROOT, save


def gesture(action,peak,lean,refinement):
    points=np.array(action["points"],float)
    # Five knots express opposite edge loads within the body and restore neutral
    # lean before lift. All arms have exactly the same sampled path and pressure.
    knots=[0,.2,.475,.75,1.]
    xs=points[0,1]+np.asarray(knots)*(points[-1,1]-points[0,1])
    samples=np.unique(np.r_[points[:,1],xs])
    samples=np.r_[np.concatenate([np.linspace(a,b,refinement,endpoint=False) for a,b in zip(samples,samples[1:])]),samples[-1]]
    path=[]
    for x in samples:
        t,y,p,angle=[float(np.interp(x,points[:,1],points[:,j])) for j in (0,2,3,4)]
        path.append([t,x,y,p*peak/.58,angle,float(np.interp(x,xs,[0,-lean,0,lean,0]))])
    return dict(action,points=path)


def profiles(events,y):
    events=events[(events["kind"]==1)&(events["x"]>=76)&(events["x"]<208)]
    band=np.zeros((100,132))
    np.add.at(band,(events["y"]-y,events["x"]-76),events["volume"])
    lateral=np.arange(100)
    centers=lateral@band/band.sum(axis=0)
    # Align each transverse section by its centroid. This separates translation
    # of the entire band from changes to its track pattern. No optical threshold.
    centered=np.column_stack([np.interp(lateral+offset-50,lateral,profile,left=0,right=0)
                             for offset,profile in zip(centers,band.T)])
    return dict(center_shift_mm=.05*(centers[-12:].mean()-centers[:12].mean()),
                raw_direct_correlation=coat.profile_persistence(band,20),
                centered_direct_correlation=coat.profile_persistence(centered,20))


def run(refinement):
    rows=[]
    plate=Image.new("RGB",(600,6*116),"#faf8f4")
    draw=ImageDraw.Draw(plate)
    for support in ("prepared","smooth"):
        doc,paint=coat.study(.86,support)
        load,one,two=doc["actions"][:3]
        with Engine(doc) as brush:
            brush.apply(dict(load,amount=.2))
            target=coat.stocks(brush).sum()
        for j,(case,peak) in enumerate((("wiped",.2),("loaded",.58))):
            for k,(label,magnitude) in enumerate((("level",0.),("lean toward + edge",.45),("lean toward - edge",-.45))):
                with Engine(doc) as brush:
                    brush.apply(load)
                    actions=[load]
                    if case=="wiped":
                        actions.extend(coat.wipe_across(brush,"Even",target))
                    start=coat.prefix(brush)
                    for n,action in enumerate((gesture(one,peak,magnitude,refinement),gesture(two,peak,0.,refinement))):
                        rect=(0,n*100,300,100)
                        blank=coat.image_at(brush,rect)
                        blocks=[]
                        brush.apply(action,transfer_sink=lambda b:blocks.append(bytes(b)))
                        actions.append(action)
                        events=np.frombuffer(b"".join(blocks),EVENT)
                        stats=brush.stats()
                        rgb=coat.image_at(brush,rect)
                        unit=doc["canvas"]["ground_map"]["paint_unit_um"]
                        depth=np.array(brush.surface("amount",rect)).reshape(100,300)*unit
                        detail=coat.metrics(rgb,blank,paint,depth)
                        source,_,_=observations(events,(76,40+100*n,132,21),len(coat.stocks(brush)),
                            brush.pixels_per_unit**2*unit,.1)
                        _,err=coat.check_ledger(brush)
                        rows.append(dict(support=support,case=case,lean=magnitude,pull=n+1,prefix=start,
                            deposit=stats["last_stroke"]["deposited"],remaining=stats["brushes"]["flat"]["load"],
                            balance=err,**detail,**source,**profiles(events,n*100)))
                        if support=="prepared":
                            x=300*n
                            y=116*(3*j+k)
                            plate.paste(Image.fromarray(rgb),(x,y+16))
                            draw.text((x+2,y+2),f"{case} / {label}, pull 1" if n==0 else "Same brush, level second pull",fill="black")
                    if refinement==1 and support=="prepared" and case=="wiped" and magnitude==.45:
                        save(OUT/"lean-and-return.json",dict(doc,actions=actions))
                        digest=hashlib.sha256(brush.pixels()[2]).hexdigest()
                assert len({r["prefix"] for r in rows if r["case"]==case and r["support"]==support})==1
    report=dict(kernel=NATIVE_ID,rows=rows,gesture_subdivision=refinement)
    if refinement==1:
        plate.save(OUT/"Lean-and-return.png")
        with tempfile.TemporaryDirectory() as folder:
            rendered=Path(folder)/"paint.png"
            subprocess.run([sys.executable,str(ROOT/"paint.py"),"render",str(OUT/"lean-and-return.json"),str(rendered)],
                           capture_output=True,check=True)
            with Image.open(rendered) as image:
                replay=hashlib.sha256(image.convert("RGB").tobytes()).hexdigest()
        assert replay==digest
        report["replay_pixels_sha256"]=replay
    save(OUT/("lean.json" if refinement==1 else f"lean-subdivision-{refinement}.json"),report)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--subdivision",type=int,choices=(1,2,4),default=1)
    run(parser.parse_args().subdivision)
