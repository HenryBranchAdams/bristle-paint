"""Follow donor actually exchanged by each bristle into registered bands of the two landing coupons."""
import argparse
import numpy as np
from interchange import ROOT, GROUND, coupons, engine, prepare, settings, save

EVENTS=np.dtype([(k,"=f8") for k in engine.TRANSFER_FLOATS]+[(k,"=i4") for k in engine.TRANSFER_INTS])


def observe(mode, scale):
    dest=ROOT/"evidence/current/traces"
    dest.mkdir(exist_ok=True,parents=True)
    coupons.SETTINGS=settings("graph","faces")
    with np.load(GROUND/"evidence/cotton-grounds.npz") as f:
        doc=prepare(scale,coupons.atlas(f["plain_relief_um"],3),mode)
    raw={}
    measurements={}
    with engine.Engine(doc) as brush:
        for action in doc["actions"][:3]:
            brush.apply(action)
        for i,label in enumerate(("crossing","first","second")):
            state=np.asarray(brush.hair_states("flat")).reshape(-1,len(engine.HAIR_FIELDS))
            n=len(state)
            # Pair-fed prints are kept in their own slot. The data do not identify
            # an individual origin for every constituent of a shared meniscus.
            cube=np.zeros((len(engine.TRANSFER_KINDS),n+1,75),dtype=float)
            events=0
            def receive(block):
                nonlocal events
                r=np.frombuffer(block,EVENTS)
                events+=len(r)
                h=np.where(r["first_hair"]==r["second_hair"],r["first_hair"],n)
                np.add.at(cube,(r["kind"],h,r["y"]//scale),r["donor"])
            width=75*scale
            brush.apply(doc["actions"][3+i],transfer_sink=receive,transfer_crop=(i*width,0,width,width))
            raw[label]=cube
            raw[label+"_before"]=state
            after=np.asarray(brush.hair_states("flat")).reshape(-1,len(engine.HAIR_FIELDS))
            raw[label+"_after"]=after
            totals=cube.sum((1,2))
            stats=brush.stats()["tracer"]
            if i:
                # The receiving gesture is entirely inside this crop.
                assert abs(totals[0]-stats["last_picked_up"])<1e-5
                assert abs(totals[1:].sum()-stats["last_deposited"])<1e-5
            measurements[label]=dict(events=events,donor_by_kind=totals.tolist(),
                final_on_brush=stats["on_brushes"]["flat"],gross_paired_donor=cube[:,n,:].sum())
    base=f"{mode}-{scale}x"
    np.savez_compressed(dest/(base+".npz"),**raw)
    save(dest/(base+".json"),dict(kernel=engine.NATIVE_ID,mode=mode,scale=scale,kinds=engine.TRANSFER_KINDS,
        axis_order=["transfer kind","bristle ordinal or shared pair","cross-coupon 200 µm row"],stages=measurements))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode",choices=("center","cell_integral"))
    p.add_argument("scale",type=int,choices=(1,2,4))
    a=p.parse_args()
    observe(a.mode,a.scale)
