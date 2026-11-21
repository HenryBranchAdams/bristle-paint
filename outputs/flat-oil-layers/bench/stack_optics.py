"""Compare three optical readings of identical native paint at fixed camera locations."""
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

import numpy as np
from PIL import Image

from finite_cards import ROOT, BLUE, RED, cie, optics

PRIOR=ROOT.parent/"flat-oil-color-texture"
sys.path.insert(0,str(PRIOR/"bench"))
from loaded_reference import OUT as SCANS, PROTOCOL, Pair, archive, fitted, optical_blue, smudges
from loaded_results import clean_window, arrays

OUT=ROOT/"evidence"
WORK=ROOT.parents[1]/"work/paint-physics/layer-studies"
PALETTE=OUT/"delft-finite-paints.json"


def stack(z):
    def load(name):
        return np.load(io.BytesIO(z.read(name+".npy")),allow_pickle=False)
    a,d=load("layer_amount"),load("layer_donor")
    offset=load("layer_offsets").astype(int)
    _,_,w,h=json.loads(z.read("metadata.json"))["crop_xywh"]
    return h,w,offset,a,d


def colors(material):
    ks=[np.array([material["paints"][name][k] for name in (RED,BLUE)]) for k in ("absorption","scattering")]
    return *ks,np.array(material["backings"]["white"]),cie.daylight(material["wavelengths_nm"])


def project(data,coefficients,scale,order):
    h,w,offset,amount,donor=data
    k,s,g,observer=coefficients
    xyz=np.tile(g@observer.T,(h*w,1))
    depth=np.diff(offset)
    active=np.flatnonzero(depth)
    for chunk in range(0,len(active),8192):
        pixels=active[chunk:chunk+8192]
        count=depth[pixels];start=offset[pixels]
        layers=np.arange(count.max())
        v=np.tile(g,(len(pixels),1))
        if order=="premixed":
            idx=np.minimum(start[:,None]+layers, len(amount)-1)
            d=np.sum(np.where(layers<count[:,None],amount[idx],0),axis=1)
            q=np.sum(np.where(layers<count[:,None],donor[idx],0),axis=1)/d
            q=np.clip(q[:,None],0,1)
            v=optics.over(*optics.layer(k[0]+q*(k[1]-k[0]),s[0]+q*(s[1]-s[0]),scale*d[:,None]),v)
        else:
            for n in layers:
                keep=count>n
                idx=start[keep]+(n if order=="deposited" else count[keep]-1-n)
                q=np.clip(donor[idx]/amount[idx],0,1)[:,None]
                v[keep]=optics.over(*optics.layer(k[0]+q*(k[1]-k[0]),s[0]+q*(s[1]-s[0]),scale*amount[idx,None]),v[keep])
        xyz[pixels]=v@observer.T
    return xyz.reshape(h,w,3)


def rgb(xyz):
    return np.rint(255*np.clip(cie.srgb(xyz),0,1)).astype("u1")


def box(a,n):
    h,w=a.shape[:2]
    return a.reshape(h//n,n,w//n,n,*a.shape[2:]).mean((1,3))


def public_check(bundle,expected,order,folder):
    target=folder/(order+".png")
    subprocess.run([sys.executable,str(ROOT/"agent/paint.py"),"film",str(bundle),str(PALETTE),str(target),
        "--pair",BLUE,RED,"--passes-per-depth","1","--order",order],capture_output=True,check=True)
    actual=np.asarray(Image.open(target).convert("RGB")).astype(int)
    error=int(abs(actual-expected).max())
    assert error<=1
    return error


def main():
    material=json.loads(PALETTE.read_text())
    coeff=colors(material)
    k,s,g,observer=coeff
    with archive() as z:
        pair=Pair(z,14,fitted()["source_widths"])
    reference=arrays(SCANS/"photographs/14.npz")
    simulations={f"{release}{n}":arrays(SCANS/release/f"{n}x/14.npz")
                 for n in (1,2,4) for release in ("before","after")}
    windows={key:clean_window(reference,simulations,*PROTOCOL[key+"_window_brush_widths"],.04)[0]
             for key in ("near","mid")}
    paper=rgb(g@observer.T).astype(float)
    red,blue=rgb(optics.over(*optics.layer(k,s,1.),g)@observer.T).astype(float)
    coords=pair.wake_xy
    result=dict(pigments=[BLUE,RED],backing="median of the white portions of pure-paint Delft cards",
                nominal_passes_per_native_depth_tested=[.25,1.,4.],
                photo_blue_signal={key:float(np.mean(np.clip(reference["wake"][mask],0.,1.))) for key,mask in windows.items()},
                crossing=[],pure_lifts={},public_projection_vs_numpy_max_rgb_code_error={})
    with tempfile.TemporaryDirectory() as td:
        folder=Path(td)
        for n in (1,2,4):
            bundle=(OUT if n==2 else WORK)/f"14-{n}x.layers.zip"
            with zipfile.ZipFile(bundle) as z:
                data=stack(z)
                if n==2:
                    Image.open(io.BytesIO(z.read("appearance.png"))).save(WORK/"artist.png")
            h,w,off,a,d=data
            count=np.diff(off); frac=d/a
            ids=np.flatnonzero(count>1)
            distinct=ids[[np.ptp(frac[off[i]:off[i+1]])>.05 for i in ids]]
            distinct_mask=np.zeros(h*w,bool)
            distinct_mask[distinct]=True
            distinct_wake=smudges.sample(box(distinct_mask.reshape(h,w),n),coords)
            for scale in (.25,1.,4.):
                deposited=project(data,coeff,scale,"deposited")
                targets=deposited.reshape(-1,3)[distinct]
                surface=rgb(deposited)
                sample=lambda field:smudges.sample(box(field,n),coords)
                normalized=sample(np.clip(optical_blue(surface.astype(float),paper,red,blue),0.,1.))
                red_only=rgb(project((h,w,off,a,np.zeros_like(d)),coeff,scale,"premixed"))
                red_signal=sample(np.clip(optical_blue(red_only.astype(float),paper,red,blue),0.,1.))
                row=dict(grid=n,passes_per_depth=scale,distinct_cells=len(distinct),
                    fraction_of_wake_with_distinct_layers={key:float(distinct_wake[m].mean()) for key,m in windows.items()},
                    same_depth_red_only_wake_signal={key:float(red_signal[m].mean()) for key,m in windows.items()},
                    deposited_wake_signal={key:float(normalized[m].mean()) for key,m in windows.items()})
                if n==2 and scale==1.:
                    result["public_projection_vs_numpy_max_rgb_code_error"]["deposited"]=public_check(bundle,surface,"deposited",folder)
                    Image.fromarray(surface).save(WORK/"deposited.png")
                    Image.fromarray(pair.photo).save(WORK/"photo.png")
                for variant in ("premixed","reversed"):
                    alternate=project(data,coeff,scale,variant)
                    alt_rgb=rgb(alternate)
                    diff=cie.delta_e00(cie.lab(targets),cie.lab(alternate.reshape(-1,3)[distinct]))
                    wake=sample(np.clip(optical_blue(alt_rgb.astype(float),paper,red,blue),0.,1.))
                    rgbdiff=(alt_rgb!=surface).any(axis=2)
                    row[variant]=dict(mean_delta_e00_distinct=float(diff.mean()),p95_delta_e00_distinct=float(np.percentile(diff,95)),
                        max_delta_e00_distinct=float(diff.max()),pixels_that_change_rgb_code=int(rgbdiff.sum()),
                        wake_signal={key:float(wake[m].mean()) for key,m in windows.items()},
                        fraction_of_wake_pixels_that_change_rgb={key:float(sample(rgbdiff)[m].mean()) for key,m in windows.items()})
                    if n==2 and scale==1.:
                        result["public_projection_vs_numpy_max_rgb_code_error"][variant]=public_check(bundle,alt_rgb,variant,folder)
                        Image.fromarray(alt_rgb).save(WORK/f"{variant}.png")
                result["crossing"].append(row)
                print(n,scale,"distinct mean ΔE00",round(row["premixed"]["mean_delta_e00_distinct"],2),flush=True)
        for name in ("original-lift","softer-lift"):
            with zipfile.ZipFile(WORK/f"{name}.layers.zip") as z:
                data=stack(z)
            assert np.array_equal(data[3],data[4])
            ordered=project(data,coeff,1.,"deposited")
            mixed=project(data,coeff,1.,"premixed")
            error=abs(ordered-mixed).max()
            assert error<1e-12 and np.array_equal(rgb(ordered),rgb(mixed))
            Image.fromarray(rgb(ordered)).save(WORK/f"{name}-film.png")
            result["pure_lifts"][name]=dict(max_xyz_difference=float(error),rgb_identical=True)
    (OUT/"crossing-appearance.json").write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")


if __name__=="__main__":
    main()
