"""Separate paint returned by the brush from any independently displaced surface mass."""
import json
import numpy as np
from rework_trials import DIP, OUT, Engine, NATIVE_ID, save, study
from engine import TRANSFER_FLOATS,TRANSFER_INTS


def run():
    scale=2
    template,labels=study(scale,"deep",True)
    stop=labels.index("rework underpaint")
    action=template["actions"][stop]
    first,last=action["points"][0],action["points"][-1]
    width=template["brushes"]["flat"]
    assert last[1]>first[1] and first[2]==last[2]
    h,w=template["canvas"]["height"],template["canvas"]["width"]
    yy,xx=np.mgrid[:h,:w]+.5
    transverse=(yy-last[2])/width
    along=(xx>=first[1])&(xx<last[1])
    regions={"whole":np.ones((h,w),bool),"front":(xx>=last[1])&(xx<75*scale)&(abs(transverse)<=.45),
             "upper_side":along&(transverse>=-.5)&(transverse<-.3),
             "lower_side":along&(transverse>.3)&(transverse<=.5)}
    event_type=np.dtype([(k,"=f8") for k in TRANSFER_FLOATS]+[(k,"=i4") for k in TRANSFER_INTS])
    reference=json.loads((DIP/f"evidence/joined/{scale}x/crossing.json").read_text())
    rows=[]
    for leveling in (False,True):
        doc=dict(template)
        if leveling: doc["leveling"]=reference["leveling"]
        for gesture in ("wait","rework"):
            with Engine(doc) as b:
                for a in doc["actions"][:stop]: b.apply(a)
                def inventories():
                    return np.stack([np.asarray(b.surface(k)).reshape(h,w) for k in ("amount","tracer")]).astype(float)/scale**2
                before=inventories()
                flows=np.zeros((2,2,h*w))
                def collect(block):
                    events=np.frombuffer(block,dtype=event_type)
                    pixel=events["y"]*w+events["x"]
                    for mode,mask in enumerate((events["kind"]==0,events["kind"]!=0)):
                        for band,field in enumerate(("volume","donor")):
                            np.add.at(flows[mode,band],pixel[mask],events[field][mask])
                if gesture=="rework":
                    b.apply(action,transfer_sink=collect)
                else:
                    b.apply(dict(op="wait",seconds=(last[0]-first[0])/1000))
                diff=inventories()-before
                pickup,returned=flows.reshape(2,2,h,w)
                residual=diff-(returned-pickup)
                regions_out={}
                for name,mask in regions.items():
                    regions_out[name]={k:arr[:,mask].sum(axis=1).tolist() for k,arr in (
                        ("net_surface_change",diff),("gross_positive_surface_change",np.maximum(diff,0)),
                        ("gross_negative_surface_change",-np.minimum(diff,0)),
                        ("brush_pickup",pickup),("brush_deposit",returned),("remaining_net",residual),
                        ("remaining_l1",abs(residual)))}
                if not leveling:
                    tolerance=3e-6*(1.+np.abs(pickup).sum()+np.abs(returned).sum())
                    assert abs(residual).sum()<tolerance,(abs(residual).sum(),tolerance)
                rows.append(dict(leveling=leveling,action=gesture,by_region=regions_out))
    save(OUT/"displacement.json",dict(kernel=NATIVE_ID,scale=scale,units="native extensive volume and tagged volume",
         note="The same wiped brush crosses blue under two fresh red passes. Regions sample ahead of the final handle position and both sides of the traversed strip in the first coupon. A net gain can be a bristle deposit. Surface change minus every recorded brush exchange measures the residual, including leveling when enabled. An idle control spends the same time on the ground without touching it.",
         rows=rows))
    print([(r["leveling"],r["action"],r["by_region"]["whole"]["remaining_l1"]) for r in rows])


if __name__=="__main__":
    run()
