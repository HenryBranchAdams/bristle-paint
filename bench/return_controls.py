"""Test speed sensitivity and an existing filmed straight flick with contact-based re-entry."""
import argparse
import hashlib
import json
from pathlib import Path
import tempfile

import numpy as np
from PIL import Image,ImageDraw

from filmed_lift import SOURCE,DIGEST,frame,contrast,score,color_text
from flick_tracks import read_tracks
from press_impression import action
from return_color import cross_half,impression
from local_return import EXPORT,HOOKS,OUT,baseline,bind,geometry,kernel,path
from support_handoff import check_ledger,surface
from regression import cli,decode_engine_png
from engine import config_of,ENGINE_ID
from wet_tile import Engine,NATIVE_ID,save


def verify_public_replay(requests):
    expected=geometry(baseline(),"prepared",True)
    expected["wet_rework"]["contact_boundary"]="lift_off"
    with tempfile.TemporaryDirectory() as tmp:
        folder=Path(tmp)
        db=folder/"return.sqlite"
        replies=cli("serve",db,"--oil",requests=requests)
        study=folder/"study.json"
        cli("export",db,study)
        exported=json.loads(study.read_text())
        assert config_of(expected)==config_of(exported)
        fractions=[]
        with Engine(exported) as b:
            for i,act in enumerate(exported["actions"]):
                b.apply(act)
                if act["op"]=="stroke":
                    assert decode_engine_png(Path(replies[i+1]["image"]).read_bytes())==b.pixels()
                if i in (3,4):
                    x=304 if i==3 else 455
                    rect=[x+12,210,60,12]
                    fractions.append(surface(b,"tracer",rect).sum(dtype=float)/surface(b,"amount",rect).sum(dtype=float))
            save(OUT/"public-replay.json",dict(kernel=NATIVE_ID,engine=ENGINE_ID,revision=replies[-2]["revision"],
                 revision_id=replies[-2]["revision_id"],fractions_at_release=fractions,
                 decoded_sha256=hashlib.sha256(b.pixels()[2]).hexdigest()))


def main(video):
    assert hashlib.sha256(video.read_bytes()).hexdigest()==DIGEST
    before,after=frame(video,3.5),frame(video,5.4)
    paper=np.median(before[16:100,:35],axis=(0,1))
    paint=np.median(after[40:61,114:138],axis=(0,1))
    axis=paint-paper
    physical=contrast(before,after,axis)
    peak=score(physical)["peak95"]
    def evaluate(signal):
        region=np.s_[8:146,45:181]
        return dict(tracks=read_tracks(signal[region],peak),
                    contrast_rms=float(np.mean((signal[region]-physical[region])**2)**.5))
    out=Image.new("RGB",(618,250),"#fcf8f1")
    pen=ImageDraw.Draw(out)
    def panel(img,j,title):
        pen.text((206*j+3,4),title,fill="black")
        out.paste(img,(206*j+3,20))
        out.paste(img.crop((73,66,164,97)).resize((182,62),Image.Resampling.NEAREST),(206*j+3,184))
    panel(Image.fromarray(after),0,"Filmed natural-bristle flick")
    speeds=[];clearance=[];flicks=[]
    doc=geometry(baseline(),"prepared",True)
    doc["wet_rework"]["contact_boundary"]="lift_off"
    with kernel(EXPORT,HOOKS) as lib:
        bind(lib)
        for speed in (.5,1,2):
            for gap in (None,0,10,60,120):
                r,_=cross_half(lib,doc,-18,False,gap is not None,gap or 0,speed)
                speeds.append(dict(speed=speed,gap_ms=gap,**r))
            for scale in (1,2,3):
                r,_=cross_half(lib,doc,-18,False,True,-1,speed,scale)
                clearance.append(dict(speed=speed,guard_radius_multiple=scale,**r))
        doc["canvas"]["paper"]=color_text(paper)
        doc["brushes"]["flat"]=50
        for j,local in enumerate((False,True),1):
            with Engine(doc) as b:
                lib.trial_arrivals(b.handle,False)
                lib.trial_return(b.handle,local,True,60)
                rgb=lambda:np.frombuffer(b.pixels((0,0,200,160))[2],np.uint8).reshape(160,200,3)
                blank=rgb()
                b.apply(dict(doc["actions"][3],color=color_text(paint),amount=.86,tracer=1))
                b.apply(action("filmed","moving"))
                render=rgb()
                _,err=check_ledger(b)
                flicks.append(dict(local=local,promotions=lib.trial_promotions(b.handle),
                    pickup=b.stats()["last_stroke"]["picked_up"],ledger_error=err,
                    rgb=hashlib.sha256(render).hexdigest(),**evaluate(contrast(blank,render,axis))))
                panel(Image.fromarray(render),j,"Brush-contact trial" if local else "Oil starter")
    out.save(OUT/"Filmed-flick.png")
    save(OUT/"controls.json",dict(kernel=NATIVE_ID,speed_trials=speeds,clearance_trials=clearance,source=SOURCE,digest=DIGEST,
         before_s=3.5,after_s=5.4,observed=evaluate(physical),flicks=flicks))
    starter=baseline()
    _,_,gesture=path(20,False,offset=-18)
    actions=[dict(starter["actions"][0],amount=.72,range=[0,.5],tracer=1),
             dict(starter["actions"][3],amount=.72,range=[.5,1],tracer=0),
             gesture,impression(304),impression(455)]
    requests=[dict(a,id=f"return-{i+1}",if_revision=i) for i,a in enumerate(actions)]+[dict(op="quit")]
    (OUT/"split-load.jsonl").write_text("".join(json.dumps(r)+"\n" for r in requests))
    verify_public_replay(requests)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video",type=Path)
    main(parser.parse_args().video)
