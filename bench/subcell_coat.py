"""Reconstruct a 50 µm oil film from its coarser volume and known fine ground."""
import json

import numpy as np

from firm_touchdown import Engine, NATIVE_ID, OUT, ROOT, save, surface
from support_handoff import with_firm_bed


def blocks(field, side):
    h,w=field.shape
    return field[:h//side*side,:w//side*side].reshape(h//side,side,w//side,side).transpose(0,2,1,3).reshape(-1,side**2)


def estimates(z, depth):
    volume=depth.sum(axis=1,keepdims=True)
    conform=np.broadcast_to(depth.mean(axis=1,keepdims=True),depth.shape)
    sorted_z=np.sort(z,axis=1)
    count=np.arange(1,1+z.shape[1])
    waterline=np.min((volume+np.cumsum(sorted_z,axis=1))/count,axis=1,keepdims=True)
    filled=np.maximum(waterline-z,0)
    np.testing.assert_allclose(filled.sum(axis=1,keepdims=True),volume,rtol=1e-11,atol=1e-9)
    return conform,filled


def score(z, actual, side):
    ground,depth=blocks(z,side),blocks(actual,side)
    conform,filled=estimates(ground,depth)
    result={}
    for name,include in (("thin",(depth.mean(axis=1)>0)&(depth.mean(axis=1)<2)),
                         ("body",depth.mean(axis=1)>=2)):
        truth=depth[include]
        if not truth.size: continue
        metrics={}
        for law,model in (("conforming",conform[include]),("valleys first",filled[include])):
            metrics[law]=dict(height_rms_um=float(np.sqrt(np.mean((model-truth)**2))),
                              bare_fraction=float((model<=1e-6).mean()))
        result[name]=dict(tiles=int(include.sum()),true_bare_fraction=float((truth<=1e-6).mean()),rows=metrics)
    return result


def main():
    doc=with_firm_bed(json.loads((ROOT/"studies/contact-clock-flat.json").read_text()))
    unit=doc["canvas"]["ground_map"]["paint_unit_um"]
    charge,stripe,wipe,red,cross=doc["actions"][:5]
    rows=[]
    for name in ("light","loaded","fresh overpainting","set overpainting"):
        with Engine(doc) as b:
            if "overpainting" in name:
                for act in (charge,stripe,wipe): b.apply(act)
                if name=="set overpainting":
                    b.apply(dict(op="wait",seconds=13*doc["open_seconds"]))
                    assert not surface(b,"mobile_tracer").any()
            b.apply(dict(red,amount=.20 if name=="light" else .86))
            b.apply(cross)
            z=surface(b,"ground_um").astype(float)
            depth=surface(b,"amount").astype(float)*unit
            for side in (2,4):
                rows.append(dict(case=name,pitch_um=50*side,groups=score(z,depth,side)))
    # Independent analytic limits on alternating heights. Both reconstructions
    # must retain the same coarse mass while recovering their own known case.
    z=np.array([[-24.,24.]])
    a,b=estimates(z,np.array([[64.,16.]]))
    np.testing.assert_array_equal(a,[[40,40]])
    np.testing.assert_array_equal(z+b,[[40,40]])
    save(OUT/"subcell-coat.json",dict(kernel=NATIVE_ID,minimum_body_depth_um=2,
                                      bare_threshold_um=1e-6,rows=rows))


if __name__=="__main__":
    main()
