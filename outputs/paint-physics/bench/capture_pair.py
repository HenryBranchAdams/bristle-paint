"""Measure wet relief on the same ground before and after a registered physical stroke."""
import argparse
import csv
import io
import json
import os
from pathlib import Path
import tempfile
import zipfile

import numpy as np

import ground_alignment


def points(value):
    xy=np.asarray(value,dtype=float)
    if xy.ndim!=2 or xy.shape[1]!=2 or not np.isfinite(xy).all():
        raise ValueError("fiducials must be finite x,y pixel centers")
    return xy


def basis(xy):
    return np.column_stack((xy,np.ones(len(xy))))


def affine(painted,ground):
    p,g=points(painted),points(ground)
    if p.shape!=g.shape or len(p)<3:
        raise ValueError("use at least three corresponding non-collinear fiducials")
    matrix,_,rank,_=np.linalg.lstsq(basis(p),g,rcond=None)
    if rank!=3 or np.linalg.matrix_rank(matrix[:2])!=2:
        raise ValueError("fiducials do not determine an invertible affine registration")
    return matrix


def error_pixels(painted,ground,matrix):
    p,g=points(painted),points(ground)
    if p.shape!=g.shape or len(p)==0:
        raise ValueError("check fiducials must be paired")
    return float(np.sqrt(np.mean(np.sum((basis(p)@matrix-g)**2,axis=1))))


def sample_ground(z,x,y):
    h,w=z.shape
    # An identity fitted by least squares can land an edge center a few ulps
    # outside the map, or assign a minute weight to an adjacent missing cell.
    tol=32*np.finfo(float).eps*max(w,h)
    x=np.where(abs(x-np.rint(x))<=tol,np.rint(x),x)
    y=np.where(abs(y-np.rint(y))<=tol,np.rint(y),y)
    valid=(x>=0)&(y>=0)&(x<=w-1)&(y<=h-1)
    xp,yp=np.clip(x,0,w-1),np.clip(y,0,h-1)
    i,j=np.floor(xp).astype(int),np.floor(yp).astype(int)
    dx,dy=xp-i,yp-j
    out=np.zeros(x.shape)
    for ix,iy,weight in ((i,j,(1-dx)*(1-dy)),(np.minimum(i+1,w-1),j,dx*(1-dy)),
                         (i,np.minimum(j+1,h-1),(1-dx)*dy),(np.minimum(i+1,w-1),np.minimum(j+1,h-1),dx*dy)):
        value=z[iy,ix]
        valid &= (weight==0)|np.isfinite(value)
        out += np.where(np.isfinite(value),value,0)*weight
    out[~valid]=np.nan
    return out


def positive(x,label):
    if not np.isfinite(x) or x<=0:
        raise ValueError(f"{label} must be finite and positive")
    return float(x)


def measure(arrays,meta):
    for key in ("sample_id","brush_id","paint_lot","support_id","phase"):
        if not isinstance(meta.get(key),str) or not meta[key].strip():
            raise ValueError(f"identify the capture's {key}")
    time=meta["elapsed_since_release_s"]
    if not np.isfinite(time) or time<0:
        raise ValueError("record the physical acquisition time in seconds from release")
    px,py=(positive(v,"pixel pitch in mm") for v in meta["painted_pitch_xy_mm"])
    ground=np.asarray(arrays["ground_um"],dtype=float)
    painted=np.asarray(arrays["painted_um"],dtype=float)
    reference=np.asarray(arrays["stationary_reference"])
    coupon=np.asarray(arrays["coupon"])
    if ground.ndim!=2 or painted.ndim!=2 or min(ground.shape)<2 or min(painted.shape)<2:
        raise ValueError("ground and painted heights must be two-dimensional fields")
    if (reference.shape!=painted.shape or coupon.shape!=painted.shape or reference.dtype!=bool or
            coupon.dtype!=bool or not reference.any() or not coupon.any()):
        raise ValueError("reference and coupon must be nonempty boolean masks in painted coordinates")
    p,g=arrays["painted_fiducials_xy"],arrays["ground_fiducials_xy"]
    fit=affine(p,g)
    y,x=np.indices(painted.shape,dtype=float)
    xb=x*fit[0,0]+y*fit[1,0]+fit[2,0]
    yb=x*fit[0,1]+y*fit[1,1]+fit[2,1]
    registered=sample_ground(ground,xb,yb)
    raw=painted-registered
    ref=reference&np.isfinite(raw)
    if ref.sum()<3:
        raise ValueError("too few registered stationary reference samples to estimate vertical drift")
    design=np.column_stack((x[ref]*px,y[ref]*py,np.ones(ref.sum())))
    drift,_,rank,_=np.linalg.lstsq(design,raw[ref],rcond=None)
    if rank!=3:
        raise ValueError("stationary reference points must span the scan plane")
    above=raw-(drift[0]*x*px+drift[1]*y*py+drift[2])
    valid=coupon&np.isfinite(above)
    if not valid.any():
        raise ValueError("the coupon has no physical overlap between the two scans")
    z=above[valid]
    # Heights in µm, pixel area in mm². Keeping signed residuals avoids
    # creating apparent paint out of symmetric measurement noise.
    per_pixel=px*py/1000
    volume=float(np.sum(z)*per_pixel)
    summary=dict(identity={k:meta[k] for k in ("sample_id","brush_id","paint_lot","support_id","phase")},
        elapsed_since_release_s=time, painted_pitch_xy_mm=[px,py], painted_to_ground_affine=fit.tolist(),
        registration_rms_px=error_pixels(p,g,fit), vertical_drift_um_per_mm_and_offset=drift.tolist(),
        reference_rms_um=float(np.sqrt(np.mean(above[ref]**2))),
        valid_reference_samples=int(ref.sum()),coupon_samples=int(coupon.sum()),valid_coupon_samples=int(valid.sum()),
        observed_area_fraction=float(valid.sum()/coupon.sum()),full_coupon=bool(np.array_equal(valid,coupon)),
        signed_relief_volume_mm3=volume,positive_relief_volume_mm3=float(np.maximum(z,0).sum()*per_pixel),
        negative_relief_volume_mm3=float(np.minimum(z,0).sum()*per_pixel),
        p05_50_95_height_um=np.quantile(z,[.05,.50,.95]).tolist())
    if "profile_registration" in meta:
        registration = meta["profile_registration"]
        origin = np.asarray(registration["origin_xy_mm"], dtype=float)
        scan = registration["ground_scan_id"]
        if origin.shape != (2,) or not np.isfinite(origin).all():
            raise ValueError("profile origin must be a finite x,y pair in millimetres")
        if not isinstance(scan, str) or not scan.strip():
            raise ValueError("identify the bare ground scan used for the profile")
        summary["profile_registration"] = dict(origin_xy_mm=origin.tolist(), ground_scan_id=scan)
    if "ground_texture" in meta:
        summary["ground_texture"]=ground_alignment.measure(registered,registered+above,valid,(px,py),meta["ground_texture"])
    check=("check_painted_xy","check_ground_xy")
    if any(k in arrays for k in check):
        if not all(k in arrays for k in check):
            raise ValueError("both independent fiducial arrays are required for a check")
        summary["independent_registration_rms_px"]=error_pixels(arrays[check[0]],arrays[check[1]],fit)
    if "mass_before_mg" in meta or "mass_after_mg" in meta:
        before=float(meta["mass_before_mg"])
        after=float(meta["mass_after_mg"])
        if not np.isfinite([before,after]).all():
            raise ValueError("the two coupon weighings must be finite")
        gain=after-before
        summary["coupon_mass_change_mg"]=gain
        if "wet_density_mg_per_mm3" in meta and summary["full_coupon"]:
            rho=positive(meta["wet_density_mg_per_mm3"],"wet density")
            summary["mass_implied_volume_mm3"]=gain/rho
            summary["mass_implied_minus_above_ground_mm3"]=gain/rho-volume
    return summary,above,valid


def self_check():
    y,x=np.indices((68,84),dtype=float)
    gy,gx=np.indices((88,108),dtype=float)
    texture=lambda a,b: 14+.33*a-.68*b+.0045*a*b
    mat=np.array([[1.01,.011],[-.016,1.02],[4.25,3.6]])
    p=np.array([[4.,3.],[76.,4.],[73.,64.],[4.,63.]])
    check=np.array([[15.,37.],[51.,51.]])
    ground=texture(gx,gy)
    painted=texture(x*mat[0,0]+y*mat[1,0]+mat[2,0],x*mat[0,1]+y*mat[1,1]+mat[2,1])
    painted+=3.1+.038*x-.022*y
    region=np.zeros_like(painted,dtype=bool)
    region[9:61,10:75]=True
    arrays=dict(ground_um=ground,painted_um=painted,coupon=region,stationary_reference=~region,
                painted_fiducials_xy=p,ground_fiducials_xy=basis(p)@mat,check_painted_xy=check,check_ground_xy=basis(check)@mat)
    meta=dict(sample_id="numerical-fixture",brush_id="synthetic",paint_lot="synthetic",support_id="analytic-ground",
              phase="release",elapsed_since_release_s=0,painted_pitch_xy_mm=[.05,.05],
              mass_before_mg=500.,mass_after_mg=500.12,wet_density_mg_per_mm3=1.5)
    blank,_,_=measure(arrays,meta)
    assert abs(blank["signed_relief_volume_mm3"])<1e-12
    painted[23:43,29:49]+=80
    test,test_height,test_valid=measure(arrays,meta)
    assert test["full_coupon"] and abs(test["signed_relief_volume_mm3"]-.08)<1e-12
    assert test["independent_registration_rms_px"]<1e-10 and test["reference_rms_um"]<1e-10
    assert abs(test["mass_implied_minus_above_ground_mm3"])<1e-12
    partial_data=painted.copy()
    partial_data[30:32,35:37]=np.nan
    partial,_,_=measure(dict(arrays,painted_um=partial_data),meta)
    assert not partial["full_coupon"] and "mass_implied_minus_above_ground_mm3" not in partial
    assert abs(partial["signed_relief_volume_mm3"]-.0792)<1e-12
    z=np.arange(9,dtype=float).reshape(3,3)
    z[1,1]=np.nan
    ident=sample_ground(z,np.array([[-2e-15,1-2e-15,2+2e-15,-.01]]),np.zeros((1,4)))
    np.testing.assert_array_equal(ident[0,:3],[0.,1.,2.])
    assert np.isnan(ident[0,3])
    noise=np.zeros(painted.shape)
    noise[region]=np.where((x[region]+y[region])%2,1.,-1.)
    perturbed,_,_=measure(dict(arrays,painted_um=painted+noise),meta)
    assert abs(perturbed["signed_relief_volume_mm3"]-.08)<1e-12 and perturbed["positive_relief_volume_mm3"]>.08
    with tempfile.TemporaryDirectory() as scratch:
        target=Path(scratch)/"scan.zip"
        line_meta=dict(meta,sections=[23,24],section_times_s={"23":.8})
        write_pair(target,test,test_height,test_valid,line_meta)
        with zipfile.ZipFile(target) as archive:
            assert np.array_equal(np.load(io.BytesIO(archive.read("valid_coupon.npy"))),test_valid)
            assert np.array_equal(np.load(io.BytesIO(archive.read("height_um.npy"))),test_height,equal_nan=True)
            rows=list(csv.DictReader(io.StringIO(archive.read("profiles.csv").decode())))
            assert {r["line_elapsed_s"] for r in rows if r["row"]=="23"}=={"0.8"}
            assert {r["line_elapsed_s"] for r in rows if r["row"]=="24"}=={""}
        saved=target.read_bytes()
        try:
            write_pair(target,test,test_height,test_valid,dict(line_meta,sections=[9999]))
        except ValueError:
            assert target.read_bytes()==saved
        else:
            raise AssertionError("invalid section accepted")
    return dict(evidence="manufactured scan pair and synthetic weighings",blank=blank,rectangle=test,
                four_missing_samples=partial,symmetric_noise=perturbed,archive_roundtrip_and_line_times_exact=True,
                ground_texture=ground_texture_control())


def ground_texture_control():
    y,x=np.indices((52,68),dtype=float)
    region=np.zeros_like(x,dtype=bool)
    region[6:46,10:58]=True
    along_x=2*np.pi*(x-33.5)/12
    along_y=2*np.pi*(y-25.5)/10
    fabric=18*np.cos(along_x)+11*np.cos(along_y)
    ridges=23*np.sin(along_x)+9*np.sin(along_y)
    p=np.array([[1,1],[66,2],[65,48],[2,50]],dtype=float)
    base=20+.4*x-.8*y
    drift=3-.07*x+.11*y
    spec=dict(sample_id="synthetic-relief",brush_id="synthetic",paint_lot="synthetic",support_id="periodic-ground",
              phase="release",elapsed_since_release_s=0,painted_pitch_xy_mm=[.05,.08],
              ground_texture=dict(crop_xywh_px=[10,6,48,40],bands_mm=[[.45,.72],[.72,1.0],[.01,.02]]))
    arrays=dict(coupon=region,stationary_reference=~region,painted_fiducials_xy=p,ground_fiducials_xy=p)
    results={}
    for name,gain in (("release",.75),("after_rest",.25),("smooth",0.)):
        ground=base if name=="smooth" else base+fabric
        top=np.where(region,base+120+gain*fabric+ridges,ground)+drift
        top[20,30]=np.nan
        meta=dict(spec,phase=name,elapsed_since_release_s=60 if name=="after_rest" else 0)
        summary,_,_=measure(dict(arrays,ground_um=ground,painted_um=top),meta)
        row=summary["ground_texture"]
        assert row["valid_pixels"]==48*40-1
        assert row["x"]["lines"]==39 and row["y"]["lines"]==47
        assert row["x"]["line_ranges"]==[[0,14],[15,40]] and row["y"]["line_ranges"]==[[0,20],[21,48]]
        assert row["x"]["bands"][2]["ground_aligned_gain"] is None
        assert row["x"]["bands"][2]["frequency_bins"]==0
        for axis,band in (("x",0),("y",1)):
            power=row[axis]["bands"][band]
            if name=="smooth":
                assert power["ground_aligned_gain"] is None and power["surface_rms_um"]>4
                assert power["unaligned_surface_rms_um"]==power["surface_rms_um"]
            else:
                assert abs(power["ground_aligned_gain"]-gain)<1e-10
                assert power["unaligned_surface_rms_um"]>4
        results[name]=row
    return results


def save(path,value):
    path.write_text(json.dumps(value,indent=2,allow_nan=False)+"\n")


def scan_windows(meta, row_keys, line_times):
    windows=meta.get("section_windows_s",{})
    if not isinstance(windows,dict) or not set(windows)<=row_keys:
        raise ValueError("scan windows must refer to requested physical rows")
    for key,window in windows.items():
        if not isinstance(window,dict) or not {"start","end"}<=window.keys()<= {"start","end","sweep"}:
            raise ValueError("a line window needs start and end times and may specify a sweep")
        start,end=window["start"],window["end"]
        if not all(type(t) in (int,float) and np.isfinite(t) for t in (start,end)) or not 0<=start<=end:
            raise ValueError("scan windows must be finite and ordered in seconds after local release")
        if key in line_times and not start<=line_times[key]<=end:
            raise ValueError("the line timestamp falls outside its acquisition window")
        if window.get("sweep","unresolved") not in ("unresolved","uniform_x_increasing","uniform_x_decreasing"):
            raise ValueError("identify a uniform horizontal sweep or use unresolved")
    return windows


def pixel_timing(window, column, width):
    if window is None:
        return ("","","")
    start,end=window["start"],window["end"]
    direction=window.get("sweep","unresolved")
    if start==end:
        return start,end,start
    if direction=="unresolved":
        return start,end,""
    fraction=column/(width-1)
    if direction=="uniform_x_decreasing":
        fraction=1-fraction
    return start,end,start+fraction*(end-start)


def write_pair(output,summary,height,valid,meta):
    lines=meta.get("sections",[])
    if not isinstance(lines,list) or any(type(j) is not int or not 0<=j<height.shape[0] for j in lines):
        raise ValueError("cross-section rows must be inside the painted scan")
    times=meta.get("section_times_s",{})
    row_keys={str(j) for j in lines}
    if not isinstance(times,dict) or any(key not in row_keys or type(v) not in (int,float) or not np.isfinite(v) or v<0 for key,v in times.items()):
        raise ValueError("line acquisition times must refer to requested rows and be finite nonnegative seconds")
    windows=scan_windows(meta,row_keys,times)
    summary=dict(summary,profile_rows=lines,profile_rows_with_acquisition_times=len(times))
    if "time_origin" in meta:
        if not isinstance(meta["time_origin"],str) or not meta["time_origin"].strip():
            raise ValueError("identify the common timing reference")
        summary["time_origin"]=meta["time_origin"]
    if windows:
        summary["section_windows_s"]=windows
    output.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as scratch:
        tmp=Path(scratch)/"capture.zip"
        with zipfile.ZipFile(tmp,"w",compression=zipfile.ZIP_DEFLATED) as bundle:
            for name,field in (("height_um",height),("valid_coupon",valid)):
                with bundle.open(name+".npy","w",force_zip64=True) as entry:
                    np.save(entry,field,allow_pickle=False)
            with bundle.open("profiles.csv","w") as binary, io.TextIOWrapper(binary,encoding="utf-8",newline="") as stream:
                table=csv.writer(stream)
                columns=("row","x_mm","height_um","scan_elapsed_s","line_elapsed_s")
                table.writerow(columns+(("line_start_s","line_end_s","sample_elapsed_s") if windows else ()))
                for j in lines:
                    for i in np.flatnonzero(valid[j]):
                        row=(j,i*summary["painted_pitch_xy_mm"][0],height[j,i],summary["elapsed_since_release_s"],times.get(str(j),""))
                        table.writerow(row+(pixel_timing(windows.get(str(j)),i,height.shape[1]) if windows else ()))
            bundle.writestr("relief.json",json.dumps(summary,indent=2,allow_nan=False)+"\n")
        os.replace(tmp,output)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    subs=parser.add_subparsers(dest="job",required=True)
    verification=subs.add_parser("verify")
    verification.add_argument("output",type=Path)
    pair=subs.add_parser("measure")
    pair.add_argument("arrays",type=Path)
    pair.add_argument("metadata",type=Path)
    pair.add_argument("output",type=Path)
    a=parser.parse_args()
    if a.job=="verify":
        a.output.parent.mkdir(parents=True,exist_ok=True)
        save(a.output,self_check())
    else:
        meta=json.loads(a.metadata.read_text())
        with np.load(a.arrays,allow_pickle=False) as inputs:
            summary,height,valid=measure(inputs,meta)
        write_pair(a.output,summary,height,valid,meta)
