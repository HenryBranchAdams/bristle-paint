"""Measure the continuity of a held brush as lateral handle travel tends to zero."""
import json

import numpy as np
from PIL import Image, ImageDraw

from press_impression import NATIVE_ID, OUT, ROOT, action, geometry, run, save


def drift(dx):
    stroke=action("pinned","moving")
    for p in stroke["points"][2:]:
        p[1]+=dx
    return stroke


def main():
    s=json.loads((ROOT/"studies/artist-oil.json").read_text())
    rows=[]
    sheet=Image.new("RGB",(4*204,2*184),"#f8f6f0")
    draw=ImageDraw.Draw(sheet)
    for surface in ("smooth","prepared"):
        doc=geometry(s,surface,True)
        doc["brushes"]["flat"]=50
        for i,clock in enumerate((False,True)):
            d=dict(doc,pose_sampling="contact_clock") if clock else doc
            for donor in (False,True):
                baseline={}
                for dx in (0,1e-5,-1e-5,.001,.01,.1,.5,3):
                    r,pics=run(d,.86,"pinned","moving",donor=donor,stroke=drift(dx))
                    diffs={}
                    for key in ("pressed","held","lifted"):
                        native=np.array(pics[key],dtype=int)
                        if dx==0:baseline[key]=native
                        delta=np.abs(native-baseline[key])
                        diffs[key]=dict(maximum=int(delta.max()),changed=int((delta.max(axis=2)>0).sum()),
                                        rms=float(np.sqrt(np.mean(delta**2))))
                    assert diffs["pressed"]["maximum"]==0
                    rows.append(dict(support=surface,clock=clock,drift_px=dx,rgb_delta=diffs,**r))
                    if clock and abs(dx)==1e-5: assert diffs["held"]["maximum"]<=1
                    if not donor and surface=="prepared" and dx in (0,1e-5):
                        j=int(dx!=0)*2
                        for k,key in enumerate(("held","lifted")):
                            x,y=3+204*(k+j),3+184*i
                            draw.text((x,y),("Clock" if clock else "Legacy")+f" / {dx:g} px / {key}",fill="black")
                            sheet.paste(pics[key],(x,y+18))
    save(OUT/"hold-clock.json",dict(kernel=NATIVE_ID,rows=rows))
    sheet.save(OUT/"Hold-clock.png")


if __name__=="__main__":
    main()
