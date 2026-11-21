"""Check slow contact sampling against the film, persistent artist strokes and finer movement steps."""
import argparse
import ctypes as ct
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from filmed_lift import color_text, contrast, score
from flick_loading import widths
from hold_clock import drift
from press_reveal import filmed, STRIPS
from press_impression import OUT, ROOT, Engine, action, geometry, run, save
from relief_displacement import kernel


def integrator_checks(starter):
    # Independently switch off the low-speed lag bound with the clock still
    # running. The second comparison refines the geometric quadrature only.
    subs=[("struct Tables {","static int test_refine=1;\nstatic bool unbounded_lag=false;\nstruct Tables {"),
          ("ceil(sweep / .72)","ceil(sweep / (.72/test_refine))"),
          ("ceil(travel / .78f)","ceil(travel / (.78f/test_refine))"),
          ("return contact_clock ? direction*","return contact_clock && !unbounded_lag ? direction*"),
          ("if (contact_clock) side_drive", "if (contact_clock && !unbounded_lag) side_drive")]
    api='extern "C" void drift_settings(int n,int unbounded){test_refine=n;unbounded_lag=unbounded!=0;}'
    d=geometry(starter,"prepared",True)
    d.update(pose_sampling="contact_clock")
    d["brushes"]["flat"]=50
    rows=[]
    with kernel(api,subs) as lib:
        lib.drift_settings.argtypes=[ct.c_int,ct.c_int]
        for refine,unbounded in ((1,True),(1,False),(4,False)):
            for dx in (0,.00001,.01,.1):
                lib.drift_settings(refine,unbounded)
                r,_=run(d,.86,"pinned","moving",stroke=drift(dx),before_receivers=lambda:lib.drift_settings(1,False))
                rows.append(dict(geometric_refinement=refine,unbounded_lag=unbounded,drift_px=dx,
                       held=r["phase"]["held"]["net_paint"],lifted=r["phase"]["lifted"]["net_paint"],prints=r["prints"]))
    return rows


def render_sequence(doc):
    strokes=[]
    with Engine(doc) as b:
        for a in doc["actions"]:
            b.apply(a)
            if a["op"]=="stroke":
                s=b.stats()
                strokes.append(dict(canvas=b.canvas_amount(),held=s["brushes"][a.get("brush",b.default_brush)]["load"],
                    tag_on_brush=s.get("tracer",{}).get("on_brushes",{}).get(a.get("brush",b.default_brush),0),
                    exchange=s["last_stroke"],mass_error=s["balance_error"]))
                assert abs(s["balance_error"])<4e-6*s["supplied"]
        px=b.pixels()
        return strokes,np.frombuffer(px[2],np.uint8).reshape(px[1],px[0],3)


def main(video):
    starter=json.loads((ROOT/"studies/artist-oil.json").read_text())
    # The legacy sampling arm is always explicit in this comparison.
    starter.pop("pose_sampling",None)
    recommended=json.loads((ROOT/"studies/contact-clock-flat.json").read_text())
    assert recommended==dict(starter,pose_sampling="contact_clock")
    clocks=integrator_checks(starter)
    oil=[]
    paths=[ROOT/"outputs/flat-oil-color-texture/studies"/(name+".json") for name in ("loaded-pull","dry-tail","wet-crossing")]
    for name,doc in [("artist-oil",starter),*((p.stem,json.loads(p.read_text())) for p in paths)]:
        before,old=render_sequence(doc)
        after,new=render_sequence(dict(doc,pose_sampling="contact_clock"))
        delta=np.abs(old.astype(int)-new)
        oil.append(dict(name=name,original=before,clock=after,changed=int((delta.max(axis=2)>0).sum()),
                         pixels=int(delta.shape[0]*delta.shape[1]),rms=float(np.sqrt(np.mean(delta**2))),
                         maximum=int(delta.max()),original_sha256=hashlib.sha256(old).hexdigest(),
                         clock_sha256=hashlib.sha256(new).hexdigest()))
    _,_,_,_,physical,paper,paint,reference=filmed(video)
    plate=Image.new("RGB",(3*204,2*180),"#f8f6f0")
    draw=ImageDraw.Draw(plate)
    film=[]
    for i,charge in enumerate((.2,.86)):
        for j,clock in enumerate((False,True),1):
            doc=geometry(starter,"smooth",True)
            doc["canvas"]["paper"]=color_text(paper)
            doc["brushes"]["flat"]=50
            if clock: doc["pose_sampling"]="contact_clock"
            with Engine(doc) as b:
                b.apply(dict(doc["actions"][3],amount=charge,color=color_text(paint)))
                blank=np.array(Image.frombytes("RGB",(200,160),b.pixels((0,0,200,160))[2]))
                b.apply(action("filmed","moving"))
                rgb=np.array(Image.frombytes("RGB",(200,160),b.pixels((0,0,200,160))[2]))
                sig=contrast(blank,rgb,paint-paper)
                core=[float(sig[y-2:y+3,116:137].mean()) for y in STRIPS]
                target=[float(reference[y-2:y+3,116:137].mean()) for y in STRIPS]
                film.append(dict(clock=clock,charge=charge,body=core,
                    core_mae=float(np.mean(np.abs(np.subtract(core,target)))),
                    width_error=widths(sig,reference,score(reference)["peak95"]),**score(sig)))
            for col,label,pic in ((0,"Filmed oil",physical),(j,"Contact clock" if clock else "Previous sampling",rgb)):
                x,y=3+204*col,3+180*i
                draw.text((x,y),label+(f" / {charge:.0%}" if col else ""),fill="black")
                plate.paste(Image.fromarray(pic),(x,y+18))
    save(OUT/"integration.json",dict(sequences=oil,clock_controls=clocks,film=film))
    plate.save(OUT/"Clock-and-oil.png")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video",type=Path)
    main(parser.parse_args().video)
