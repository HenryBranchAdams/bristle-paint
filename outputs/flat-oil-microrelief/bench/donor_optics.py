"""Fit optical response on donor-before scans, freeze it, then predict two oil crossings."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import zipfile

import numpy as np
from PIL import Image
from physical_marks import EVIDENCE, document, engine, save, swipes
from radiometry import km, weights
from stripe_texture import contrast_band, interior, metrics

OUT=EVIDENCE/"donor-optics"
HELD=(8,11)
DEVELOPMENT=tuple(i for i in range(12) if i not in HELD)
PIGMENT="Lapis Lazuli from chile"


def light(rgb):
    v=np.asarray(rgb,dtype=float)/255.
    v=np.where(v<=.04045,v/12.92,((v+.055)/1.055)**2.4)
    return v@np.array([.2126,.7152,.0722])


def capture(index):
    sm=swipes.smudges
    assert hashlib.sha256(sm.ARCHIVE.read_bytes()).hexdigest()==sm.EXPECTED_ARCHIVE
    with zipfile.ZipFile(sm.ARCHIVE) as archive:
        swipe=swipes.Swipe(archive,index)
        key=sm.FOLDER+"smudge"+str(index)+"_before.png"
        prior=sm.read_image(archive,key,"RGB").resize(swipe.size,Image.Resampling.LANCZOS)
        sha=hashlib.sha256(archive.read(key)).hexdigest()
    doc=document(swipe.gesture(1,.85,.85),swipe.width,"source_area")
    with engine.Engine(doc) as brush:
        for act in doc["actions"][:2]:
            brush.apply(act)
        depth=swipes.base_plane(brush,"amount",1,swipe.size)
        native=sm.raster(brush,swipe.rect,1).astype("u1")
    observed=light(prior)
    backing=float(np.median(observed[~swipe.mask]))
    mask=interior(swipe.mask,max(1,math.ceil(.03*swipe.width)))
    if index in HELD:
        with np.load(EVIDENCE/"texture"/f"swipe-{index:02d}-source_area-1x.npz") as other:
            assert np.array_equal(depth,other["donor_before"]) and np.array_equal(native,other["before"])
    OUT.mkdir(parents=True,exist_ok=True)
    np.savez_compressed(OUT/f"source-{index:02d}.npz",depth=depth.astype("<f4"),photo=(observed/backing).astype("<f4"),
                        optical=light(native).astype("<f4"),mask=mask,occupied_fraction=float((depth[mask]>0).mean()),
                        source_sha256=sha,kernel=engine.NATIVE_ID,white=backing)


def training_samples(indices):
    groups=[]
    for i in indices:
        with np.load(OUT/f"source-{i:02d}.npz") as z:
            assert str(z["kernel"])==engine.NATIVE_ID
            d=z["depth"]
            mask=z["mask"] & (d>0)
            groups.append((d[mask].astype(float),z["photo"][mask].astype(float)))
    # Each development stripe contributes the same weight.
    return tuple(np.concatenate(values) for values in zip(*[
        (d,y,np.full(len(d),1./(len(groups)*len(d)))) for d,y in groups]))


def reference_pigment():
    wave,_,coeff=km.data()
    w,band=weights(wave)
    k,s=coeff[PIGMENT]
    grid=np.r_[0.,np.geomspace(1e-8,1e6,8192)]
    def exact(z):
        r,t=km.layer(k[None,:],s[None,:],z[:,None])
        return km.over(r,t,1.)@w
    response=exact(grid)
    mid=(grid[:-1]+grid[1:])*.5
    table_error=float(np.max(abs(exact(mid)-np.interp(mid,grid,response))))
    opaque=float(w@(s/(s+k+np.sqrt(k*(k+2*s)))))
    assert table_error<4e-6 and abs(response[0]-1)<2e-14 and abs(response[-1]-opaque)<2e-14
    return lambda x:np.interp(x,grid,response),opaque,dict(pigment=PIGMENT,illuminant="CIE D65",
        observer="CIE 1931, two degrees",opaque_relative_luminance=opaque,photopic_band_fraction=band,
        max_checked_lookup_error=table_error)


def fit_scale(d,y,w,curve,opaque):
    # The dilute and opaque limits are candidates in their own right.
    order=np.argsort(d,kind="stable")
    d,y,w=d[order],y[order],w[order]
    def error(logq):
        return float(w@(curve(d*np.exp(logq))-y)**2)
    ratios=np.linspace(-8,14,49)
    losses=np.array([error(t) for t in ratios])
    best=int(losses.argmin())
    lo,hi=ratios[max(0,best-1)],ratios[min(len(ratios)-1,best+1)]
    for _ in range(32):
        a=(2*lo+hi)/3;b=(lo+2*hi)/3
        if error(a)<error(b): hi=b
        else: lo=a
    t=.5*(lo+hi)
    candidates={"finite":error(t),"opaque":float(w@(y-opaque)**2),"clear":float(w@(y-1.)**2)}
    regime=min(candidates,key=candidates.get)
    if candidates["opaque"]<=candidates[regime]+1e-12: regime="opaque"
    q=float(np.exp(t)) if regime=="finite" else None
    return dict(regime=regime,scale=q,training_rmse=math.sqrt(candidates[regime]),
                losses_mse=candidates,finite_search_log_bracket=ratios[[0,-1]].tolist())


def monotone_fit(d,y,w,bins=48):
    # Equal-probability depth bins followed by weighted, decreasing isotonic regression.
    order=np.argsort(d,kind="stable");d,y,w=d[order],y[order],w[order]
    group=np.minimum(bins-1,(np.cumsum(w)*bins).astype(int))
    mass=np.bincount(group,weights=w,minlength=bins)
    used=mass>0
    x=np.bincount(group,weights=w*d,minlength=bins)[used]/mass[used]
    sumy=np.bincount(group,weights=w*y,minlength=bins)[used]
    blocks=[]
    for index,(weight,total) in enumerate(zip(mass[used],sumy)):
        blocks.append((index,index+1,weight,total))
        while len(blocks)>1 and blocks[-2][3]/blocks[-2][2] < blocks[-1][3]/blocks[-1][2]:
            a,b=blocks[-2:]
            blocks[-2:]=[(a[0],b[1],a[2]+b[2],a[3]+b[3])]
    values=np.zeros(len(x))
    for begin,end,mass,amount in blocks: values[begin:end]=amount/mass
    x=np.r_[0.,x];values=np.r_[1.,np.clip(values,0,1)]
    assert (np.diff(values)<=1e-12).all()
    return x,values


def held_score(i,models):
    from stripe_texture import band
    sm=swipes.smudges
    with zipfile.ZipFile(sm.ARCHIVE) as archive:
        swipe=swipes.Swipe(archive,i)
    def fields(key):
        with np.load(EVIDENCE/"texture"/f"swipe-{i:02d}-{key}-1x.npz") as z:
            return {k:z[k] for k in z}
    real=fields("photo");native=fields("source_area")
    with np.load(OUT/f"source-{i:02d}.npz") as z:
        core,white=z["mask"],float(z["white"])
        assert np.array_equal(z["depth"],native["donor_before"])
    d0,d1=native["donor_before"],native["donor_after"]
    y0,y1=(light(real[k])/white for k in ("before","after"))
    n0,n1=(light(native[k]) for k in ("before","after"))
    native_white=float(np.median(n0[~swipe.mask]))
    n0,n1=n0/native_white,n1/native_white
    region=core & (d0>0)
    mask=real["crossed"];control=real["untouched"]
    profiles={}
    def summarize(pre,post,label):
        contrast=np.percentile(abs(1-pre)[swipe.mask],90)
        signal=np.clip(abs(post-pre)/contrast,0,1)
        path=sm.sample(signal,swipe.xy);path[swipe.donor]=np.nan
        profiles[label]=path
        width=sm.measurements(path,swipe.distance)["near"]["occupied_width"]["0.12"]
        a,b=(contrast_band(v,swipe.width) for v in (pre,post))
        return dict(donor_before_joint_rmse=float(np.sqrt(np.mean((pre[region]-y0[region])**2))),
                    donor_before_full_core_rmse=float(np.sqrt(np.mean((pre[core]-y0[core])**2))),
                    donor_before_mean_luma=float(pre[region].mean()),donor_normalizer=float(contrast),
                    near_width_brush_units=width,near_profile_error=sm.profile_errors(profiles["photo"],path,swipe.distance)["near"],
                    crossed_texture=metrics(a,b,mask),untouched_texture=metrics(a,b,control))
    results={"photo":summarize(y0,y1,"photo")}
    results["native"]=summarize(n0,n1,"native")
    for name,predict in models.items():
        results[name]=summarize(predict(d0),predict(d1),name)
    np.savez_compressed(OUT/f"held-{i:02d}.npz",**{k:v.astype("<f4") for k,v in profiles.items()},
                        distance=swipe.distance,across=sm.ACROSS)
    return dict(occupied_share_of_real_core=float(region.sum()/core.sum()),observed_core_pixels=int(core.sum()),
                relative_luminance_of_source_white=white,results=results)


def evaluate():
    d,y,w=training_samples(DEVELOPMENT)
    curve,opaque,source=reference_pigment()
    fit=fit_scale(d,y,w,curve,opaque)
    def learned(depth):
        if fit["regime"]=="opaque": return np.where(depth>0,opaque,1.)
        if fit["regime"]=="clear": return np.ones_like(depth,dtype=float)
        return curve(depth*fit["scale"])
    x,g=monotone_fit(d,y,w)
    def empirical(depth): return np.interp(depth,x,g)
    models=dict(prior_lapis=lambda v:curve(25.*v),donor_fitted_lapis=learned,donor_fitted_monotone=empirical)
    results={}
    for index in HELD: results[index]=held_score(index,models)
    ids=[]
    for i in (*DEVELOPMENT,*HELD):
        with np.load(OUT/f"source-{i:02d}.npz") as z:ids.append(str(z["source_sha256"]))
    assert len(set(ids))==len(ids)
    # Check both fitting routines against data generated from a known diffuse film.
    known=np.geomspace(.015,2.,96)
    expected_q=7.
    control=fit_scale(known,curve(known*expected_q),np.full(len(known),1/len(known)),curve,opaque)
    assert control["regime"]=="finite" and abs(control["scale"]/expected_q-1)<2e-5
    xx,yy=monotone_fit(known,1/(1+known),np.full(len(known),1/len(known)),24)
    assert abs(np.interp(known,xx,yy)-1/(1+known)).mean()<.003
    save(OUT/"held-crossings.json",dict(kernel=engine.NATIVE_ID,development=DEVELOPMENT,held=HELD,
        input="donor-before luminance over eroded observed donor with positive native thickness; equal weight per mark",
        distinct_before_file_digests=ids,training_pixels=len(d),reference=source,lapis_fit=fit,
        monotone=dict(depth=x.tolist(),relative_luminance=g.tolist(),training_rmse=float(np.sqrt(w@(empirical(d)-y)**2))),
        generated_scale_control=control,scoring="relative linear sRGB luminance; common 0.12 contrast cutoff after donor exit",
        marks=results))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("action",choices=["capture","score"])
    p.add_argument("marks",type=int,nargs="*")
    a=p.parse_args()
    if a.action=="capture":
        for mark in a.marks or range(12): capture(mark)
    else: evaluate()
