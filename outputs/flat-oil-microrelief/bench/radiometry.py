"""Evaluate diffuse luminance on exactly the same blue deposits before and after a crossing."""
import hashlib
import json
import sys
import numpy as np
from replays import EVIDENCE, ROOT, engine, save
from stripe_texture import contrast_band, metrics

sys.path.insert(1,str(ROOT.parent/"paint-physics/bench"))
import backing_probe as km


def weights(wave):
    def table(name,digest):
        path=km.SOURCES/name
        assert hashlib.md5(path.read_bytes()).hexdigest()==digest
        return np.loadtxt(path,delimiter=",")
    light=table("CIE_std_illum_D65.csv","03d4eb9b837c60671627c946fb534deb")
    observer=table("CIE_xyz_1931_2deg.csv","17cca777db64b17170f06f67ce9d3ab7")
    def daylight(x):return np.interp(x,light[:,0],light[:,1])
    def ybar(x):return np.interp(x,observer[:,0],observer[:,2])
    sample_weights=np.interp(wave,light[:,0],light[:,1])*ybar(wave)
    dx=np.diff(wave)
    sample_weights*=.5*(np.r_[dx,0]+np.r_[0,dx])
    all_y=np.trapezoid(daylight(observer[:,0])*observer[:,2],observer[:,0])
    # The pigment measurements miss the ends of the photopic band.
    dense=np.r_[wave[0],np.arange(np.ceil(wave[0]),np.floor(wave[-1])+1),wave[-1]]
    fraction=np.trapezoid(daylight(dense)*ybar(dense),dense)/all_y
    assert .99<fraction<=1
    return sample_weights/sample_weights.sum(),float(fraction)


def lookup(k,s,w,limit,factor,ground):
    def reflectance(depth):
        r,t=km.layer(k[None,:],s[None,:],depth[:,None]*factor)
        return km.over(r,t,ground)@w
    # The lookup grid clusters near zero, where the finite-film law is steep.
    grid=limit*np.linspace(0,1,4097)**2
    value=reflectance(grid)
    mids=(grid[:-1]+grid[1:])*.5
    max_error=float(np.max(abs(reflectance(mids)-np.interp(mids,grid,value))))
    assert max_error<1e-5 and abs(value[0]-ground)<2e-14 and value.min()>=0 and value.max()<=1+2e-14
    return lambda z:np.interp(z,grid,value),max_error


def run():
    wave,_,coeff=km.data()
    w,fraction=weights(wave)
    pigment="Lapis Lazuli from chile"
    k,s=coeff[pigment]
    assert min(k.min(),s.min())>=0
    rows=[]
    for mark in (8,11):
        for scale,mode in ((1,"unmapped"),(1,"cell"),(1,"source_area"),(2,"source_area")):
            prefix=EVIDENCE/"texture"/f"swipe-{mark:02d}-{mode}-{scale}x"
            info=json.loads(prefix.with_suffix(".json").read_text())
            width=info["sigma_px"][0]/.01
            with np.load(prefix.with_suffix(".npz")) as z:
                a,b=z["donor_before"],z["donor_after"]
                masks={name:z[name] for name in ("crossed","untouched")}
            for factor in (12.5,25.,50.):
                for ground in (0.,1.):
                    render,err=lookup(k,s,w,max(a.max(),b.max()),factor,ground)
                    before,after=render(a),render(b)
                    assert np.allclose(before[a==0],ground,atol=2e-14,rtol=0)
                    h,width_px=masks["crossed"].shape
                    before,after=(v.reshape(h,scale,width_px,scale).mean((1,3)) for v in (before,after))
                    old=contrast_band(before,width);new=contrast_band(after,width)
                    rows.append(dict(mark=mark,scale=scale,contact=mode,backing=ground,relative_depth_scale=factor,
                        interpolation_check_max_error=err,regions={name:metrics(old,new,mask) for name,mask in masks.items()}))
    save(EVIDENCE/"frozen-optics.json",dict(kernel=engine.NATIVE_ID,pigment=pigment,
        illuminant="CIE D65",observer="CIE 1931 2 degree",wave_range_nm=[float(wave[0]),float(wave[-1])],
        fraction_of_D65_photopic_weight_in_range=fraction,comparison="same deposited donor, ideal diffuse backings",
        primary_depth_scale=25.,results=rows))


if __name__=="__main__":
    run()
