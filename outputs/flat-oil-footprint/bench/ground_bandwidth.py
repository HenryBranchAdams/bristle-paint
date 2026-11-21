"""Repeat the same crossing after removing measured cotton relief above a fixed physical frequency."""
import argparse
import numpy as np
from interchange import ROOT, GROUND, coupons, engine, prepare, settings, save


def filter_ground(tile, kind):
    if kind=="flat":
        return np.full(tile.shape,tile.mean(),dtype=float)
    # Reflect the physical coupon so opposite edges are not artificially joined.
    even=np.block([[tile,tile[:,::-1]],[tile[::-1],tile[::-1,::-1]]])
    dx=15/tile.shape[1];dy=15/tile.shape[0]
    u=np.fft.rfftfreq(even.shape[1],d=dx)[None,:]
    v=np.fft.fftfreq(even.shape[0],d=dy)[:,None]
    f=np.hypot(u,v)
    response=.5*(1+np.cos(np.pi*np.clip((f-1.)/(2.-1.),0,1)))
    smoothed=np.fft.irfft2(np.fft.rfft2(even)*response,s=even.shape,axes=(0,1))
    return smoothed[:tile.shape[0],:tile.shape[1]]


def test(kind,scale):
    output=ROOT/"evidence/current/terrain"
    output.mkdir(parents=True,exist_ok=True)
    coupons.SETTINGS=settings("graph","faces")
    with np.load(GROUND/"evidence/cotton-grounds.npz") as source:
        tile=source["plain_relief_um"].astype(float)
    ground=filter_ground(tile,kind)
    assert abs(ground.mean()-tile.mean())<1e-8
    doc=prepare(scale,coupons.atlas(ground,3),"cell_integral")
    records=[]
    raw={}
    with engine.Engine(doc) as brush:
        for a in doc["actions"]:
            brush.apply(a)
            if a["op"]=="stroke":
                records.append(coupons.audit(brush))
                if len(records)==2:
                    raw["pickup"]=np.asarray(brush.hair_states("flat")).reshape(-1,len(engine.HAIR_FIELDS))
        tag=coupons.plane(brush,"tracer")
    n=75*scale
    raw.update(first=tag[:,n:2*n].astype("<f4"),second=tag[:,2*n:3*n].astype("<f4"))
    np.savez_compressed(output/f"{kind}-{scale}x.npz",**raw)
    save(output/f"{kind}-{scale}x.json",dict(kernel=engine.NATIVE_ID,contact="cell_integral",condition=kind,
        native_ground_rms_um=float(tile.std()),test_ground_rms_um=float(ground.std()),stage_ledgers=records,
        filter="constant at same datum" if kind=="flat" else "cosine taper from 1 to 2 cycles/mm; reflected boundaries"))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("condition",choices=["flat","smoothed"])
    p.add_argument("scale",type=int,choices=[1,2,4])
    a=p.parse_args()
    test(a.condition,a.scale)
