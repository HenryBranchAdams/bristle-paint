"""How much of the window can the ridges on her cuff catch?"""

import argparse
import json
from pathlib import Path
import numpy as np
from PIL import Image
from .easel import archive
from .viewer import HERE, load


def take(source, out):
    out.mkdir(parents=True,exist_ok=True)
    eye=(342,333,40,38)
    wrist=(484,805,60,60)
    name="quill"
    controls: dict=dict(blade=name,head="spring",blade_width=22,
                  skim=[[360,337],[364,368]],skim_pressure=[.39,.97,1,.67],
                  skim_lean=[.11,-.08],clearance_um=[26,0,0,27],
                  lay=[[499,815],[523,852]],lay_lean=[.38,-.29])

    def body(q,area,what="white"):
        return np.asarray(q.window(area).surface(what),dtype=float)

    def white(q):
        return 1000*sum(sum(t[3:7]) for t in q.filaments(name,tube="white"))

    def light(q,box,key):
        for suffix,az in (("west",203),("east",23)):
            w,h,rgb=q.window(box).pixels(size=(544,round(544*box[3]/box[2])),
                      azimuth=az,elevation=8,radius=3,fill=.49,gloss=.47,samples=5)
            Image.frombytes("RGB",(w,h),rgb).save(out/(key+"-"+suffix+".png"))

    v=source.pitch_um**2/1e6
    scale=source.scale
    amount=body(source,eye).sum()*v
    heights=body(source,wrist,"free_surface_um")
    yy,xx=np.mgrid[:60*scale,:60*scale]
    dx,dy=(xx+.5)/scale-15,(yy+.5)/scale-10
    plan=(dx*24+dy*37)/(24**2+37**2)
    across=(dx*37-dy*24)/np.hypot(24,37)
    footprint=((plan>=0)&(plan<1)&(np.abs(across)<11)).ravel()
    threshold=np.quantile(heights[footprint],.75)
    results={}
    with source.fork() as q:
        q.brush(name,22,"spring")
        lift=q.skim(*controls["skim"],brush=name,pressure=controls["skim_pressure"],
                    lean=controls["skim_lean"],clearance_um=controls["clearance_um"])
        still=body(q,eye).sum()*v
        steel=white(q)
        assert abs(amount-still-steel)<1.e-5
        results["skim"]=dict(skim_nl=1000*lift,eye_nl=amount,left_nl=still,held_nl=steel)
        print(results,flush=True)

        for key,force in (("light",[.12,.35,.19]),("heavy",[.64,1,.78])):
            with q.fork() as f:
                moved=f.lay(*controls["lay"],brush=name,pressure=force,lean=controls["lay_lean"])
                arrival=body(f,wrist)
                landed=arrival.sum()*v
                assert abs(steel-landed-white(f))<1.e-5
                crest=arrival[heights>=threshold].sum()*v
                results[key]=dict(lay_nl=1000*moved,crest=crest/max(1.e-10,landed),
                                   landed_nl=landed,spent_nl=white(f))
                print(key,results[key],flush=True)
                archive(f,out/(key+".json.gz"))
                route=json.loads((HERE/"scene.json").read_text())
                route.pop("echo",None)
                route.update(controls,title="The selvedge",lay_pressure=force,journal="original.json.gz")
                (out/(key+".json")).write_text(json.dumps(route,indent=2)+"\n")
                light(f,wrist,key)
                if key=="light":
                    light(f,eye,"cut")
    archive(source,out/"original.json.gz")
    (out/"transfer.json").write_text(json.dumps(results,indent=2)+"\n")


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--base",type=Path)
    cli.add_argument("--out",type=Path,default=Path("work/voice/selvedge"))
    a=cli.parse_args()
    with load(HERE.parent/"gallery"/"Before-the-Second-Syllable.json.gz",base=a.base) as p:
        take(p,a.out)
