"""Compare the interior of two published linen strokes with persistent flat-brush pulls."""
import argparse
import base64
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image

from brush_exchange import trial_library
from support_handoff import Engine, NATIVE_ID, bind_handoff, save, surface
from wet_tile import OUT, baseline

FIGURE="https://www.amajournal.com/f/fulltexts/214516/j_ama-2025-0050_fig_012.jpg"
DIGEST="09be89ce021000fea3e107190cb22520a5f93eb5188559cb6fe6b316aeb4ed3e"
BINS=10


def read_band(signal, y0, y1, x0, x1, scale, depth=None):
    """Find the band independently in each axial bin and sample its middle half."""
    rows=[]
    for left,right in zip(np.linspace(x0,x1,BINS+1,dtype=int)[:-1],np.linspace(x0,x1,BINS+1,dtype=int)[1:]):
        col=(left+right)/2
        low,high=int(y0(col)),int(y1(col))
        region=signal[low:high,left:right]/scale
        mask=region>.10
        detected=np.flatnonzero(mask.mean(axis=1)>.10)
        if len(detected)<3:
            rows.append(dict(width=0))
            continue
        a,b=int(detected[0]),int(detected[-1]+1)
        width=b-a
        core=slice(a+width//4,b-width//4)
        values=region[core]
        pale=values<.25
        # Neighbor variation is dimensionless, in normalized signal per pixel.
        # The directional ratio tests for long tracks versus interrupted ones.
        dx=float(np.abs(np.diff(values,axis=1)).mean())
        dy=float(np.abs(np.diff(values,axis=0)).mean()) if values.shape[0]>1 else 0.
        r=dict(width=width,core_mean=float(values.mean()),pale=float(pale.mean()),
               pale_sensitivity=[float((values<t).mean()) for t in (.15,.35)],
               along_change=dx,across_change=dy)
        if depth is not None:
            wet=depth[low+a+width//4:low+b-width//4,left:right]
            assert wet.shape==values.shape
            r.update(bare=float((wet<=1e-8).mean()),mean_depth_um=float(wet.mean()*40))
        rows.append(r)
    return rows


def physical(fig):
    assert hashlib.sha256(fig.read_bytes()).hexdigest()==DIGEST
    rgb=np.asarray(Image.open(fig).convert("RGB"),dtype=float)
    orange=rgb[:,:,0]-rgb[:,:,2]
    factor=np.median(orange[99:142,85:180])
    dense=np.median(rgb[99:142,85:180],axis=(0,1))
    scan=rgb[:,:,0]-np.maximum(rgb[:,:,1],rgb[:,:,2])
    scan_peak=np.median(scan[1365:1395,90:180])
    profiles={}
    for name,bottom,top in (("upper",lambda x:65,lambda x:194-.016*x),
                            ("lower",lambda x:194-.016*x,lambda x:309-.025*x)):
        profiles[name]=read_band(orange,bottom,top,45,965,factor)
    for name,bottom,top in (("upper mesh",lambda x:1333,lambda x:1448-.007*x),
                            ("lower mesh",lambda x:1448-.007*x,lambda x:1550-.02*x)):
        profiles[name]=read_band(scan,bottom,top,34,955,scan_peak)
    return profiles,factor,dense


def canvas(starter):
    # Preserve 50 µm sampling while extending the same prepared-ground patch.
    doc=json.loads(json.dumps(starter))
    doc.pop("leveling")
    doc["brushes"]["flat"]=90
    g=doc["canvas"]["ground_map"]
    z=np.frombuffer(base64.b64decode(g["height_um_f32le"]),"<f4").reshape(g["height"],g["width"])
    z=np.pad(z,((0,120),(0,440)),mode="symmetric")
    g.update(width=1040,height=420,height_um_f32le=base64.b64encode(z.tobytes()).decode(),
             sample_id=g["sample_id"]+" / mirrored to 52 mm")
    doc["canvas"].update(paper="#ffffff",width=1040,height=420)
    return doc


def pull(pressure, speed):
    pts=[[0,44,143,.15,90],[55,62,143,pressure,90],[1150,905,133,pressure,90],
         [1215,955,132,.7*pressure,90],[1260,981,132,0,90]]
    return dict(op="stroke",brush="flat",points=[[t/speed,x,y,p,a] for t,x,y,p,a in pts])


def series(lib,doc,dense,factor,amount,pressure,speed,n):
    color="#%02x%02x%02x"%tuple(np.rint(dense).astype(int))
    stroke=pull(pressure,speed)
    b=Engine(doc)
    try:
        b.apply(dict(doc["actions"][3],amount=amount,color=color))
        for i in range(n):
            if i:
                next_brush=Engine(doc)
                try:
                    assert lib.trial_import_receiver(next_brush.handle,b.handle,b.brushes["flat"])
                except BaseException:
                    next_brush.close()
                    raise
                b.close()
                b=next_brush
            initial=b.stats()["brushes"]["flat"]["load"]
            b.apply(stroke)
        state=b.stats()
        remain=state["brushes"]["flat"]["load"]
        assert abs(initial-remain-b.canvas_amount())<.002 and abs(state["balance_error"])<.002
        img=np.array(Image.frombytes("RGB",(b.width,b.height),b.pixels()[2]))
        raw=img[:,:,0].astype(float)-img[:,:,2]
        profile=read_band(raw,lambda x:50,lambda x:225,45,965,factor,surface(b,"amount"))
        return dict(charge=amount,pressure=pressure,speed_multiplier=speed,pull=n,
                    load_before=initial,load_after=remain,profile=profile,points=stroke["points"])
    finally:
        b.close()


def main(fig):
    reference,factor,dense=physical(fig)
    doc=canvas(baseline())
    rows=[]
    with trial_library() as lib:
        bind_handoff(lib)
        for amount,pressure,speed,n in ((.86,.74,1,1),(.2,.74,1,1),(.2,.74,1,4),
                                       (.2,.74,2,1),(.2,.25,1,1),(.2,.25,2,4)):
            row=series(lib,doc,dense,factor,amount,pressure,speed,n)
            rows.append(row)
    save(OUT/"linen-profiles.json",dict(kernel=NATIVE_ID,source=FIGURE,sha256=DIGEST,
         scale=float(factor),body_srgb=dense.tolist(),physical=reference,replays=rows))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("figure",type=Path)
    main(parser.parse_args().figure)
