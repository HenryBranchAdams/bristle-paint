"""Vary only time spent moving out of the same pressed state, then print twice."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from filmed_lift import color_text, contrast, score
from flick_loading import widths
from lift_gesture_replay import receiver_actions
from live_squeeze import EVENT
from press_impression import OUT, ROOT, Engine, action, geometry, save
from press_reveal import filmed, STRIPS


def main(video):
    _,_,_,_,after,paper,paint,ref=filmed(video)
    axis=paint-paper
    refbody=np.array([ref[y-2:y+3,116:137].mean() for y in STRIPS])
    doc0=json.loads((ROOT/"studies/contact-clock-flat.json").read_text())
    sheet=Image.new("RGB",(4*204,2*181),"#f8f6f0")
    draw=ImageDraw.Draw(sheet)
    rows=[]
    for support in ("smooth","prepared"):
        doc=geometry(doc0,support,True)
        doc["brushes"]["flat"]=50
        doc["canvas"]["paper"]=color_text(paper)
        for i,charge in enumerate((.2,.86)):
            snapshots=set()
            for j,factor in enumerate((.5,1,2),1):
                with Engine(doc) as b:
                    b.apply(dict(doc["actions"][3],amount=charge,color=color_text(paint),tracer=1))
                    rect=(0,0,200,160)
                    blank=np.array(Image.frombytes("RGB",(200,160),b.pixels(rect)[2]))
                    stroke=action("filmed","moving")
                    for pose in stroke["points"]:
                        if pose[0]>430:pose[0]=430+(pose[0]-430)*factor
                    def observe(ms):
                        if ms==430:
                            h=hashlib.sha256(b.surface("amount"));h.update(b.hair_states("flat"))
                            snapshots.add(h.hexdigest())
                    b.apply(stroke,observer=observe,interval_ms=.1)
                    s=b.stats()
                    rgb=np.array(Image.frombytes("RGB",(200,160),b.pixels(rect)[2]))
                    sig=contrast(blank,rgb,axis)
                    mean=[float(sig[y-2:y+3,116:137].mean()) for y in STRIPS]
                    prints=[]
                    for a in receiver_actions(doc):
                        bed=np.asarray(b.surface("amount")).reshape(b.height,b.width)
                        def clean(data):
                            e=np.frombuffer(data,dtype=EVENT)
                            assert not bed[e["y"],e["x"]].any()
                        b.apply(a,transfer_sink=clean)
                        end=b.stats()
                        prints.append(end["tracer"]["last_deposited"]-end["tracer"]["last_picked_up"])
                    held=s["tracer"]["on_brushes"]["flat"]
                    final=end["tracer"]["on_brushes"]["flat"]
                    assert max(abs(held-sum(prints)-final),abs(end["balance_error"]))<.0015
                    rows.append(dict(support=support,charge=charge,release_ms=132*factor,
                        held_state=next(iter(snapshots)),body=mean,core_mae=float(np.abs(refbody-mean).mean()),
                        width_error=widths(sig,ref,score(ref)["peak95"]),lift=s["last_stroke"],held=held,
                        prints=prints,remaining=final,tail=score(sig)["tail_pixels"]))
                    if support=="smooth":
                        for col,name,pic in ((0,"Filmed oil",after),(j,f"{int(132*factor)} ms / {charge:.0%}",rgb)):
                            x,y=3+col*204,3+181*i
                            draw.text((x,y),name,fill="black");sheet.paste(Image.fromarray(pic),(x,y+17))
            assert len(snapshots)==1
    save(OUT/"release-speed.json",dict(real_body=refbody.tolist(),rows=rows))
    sheet.save(OUT/"Release-speed.png")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video",type=Path)
    main(parser.parse_args().video)
