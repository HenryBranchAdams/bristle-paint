"""Measure gaps in two published real straight marks and in a fixed, no-reload native gesture."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

import numpy as np
from PIL import Image

from coupons import MM_PER_UNIT, ROOT, atlas, audit, document, load, plane, pull
from engine import Engine, NATIVE_ID


def profiles(signal, allowed):
    y, x = np.indices(signal.shape)
    inside = allowed & (signal > .15)
    valid_x = np.flatnonzero(inside.sum(0) >= 3)
    left, right = valid_x[0], valid_x[-1]
    u = (np.arange(signal.shape[1]) - left + .5)/(right-left+1)
    early = (u>=.10)&(u<.35)
    center, widths, columns = [], [], []
    for col in np.flatnonzero(early):
        ys = np.flatnonzero(inside[:,col])
        if len(ys)>=3:
            low,high = np.percentile(ys,(2,98))
            widths.append(high-low+1)
            center.append((high+low)/2)
            columns.append(col)
    slope, intercept = np.polyfit(columns,center,1)
    width = float(np.median(widths))
    core = allowed & (abs(y-(slope*x+intercept)) < .30*width)
    strength = float(np.percentile(signal[core & early[None,:]],90))
    norm = signal/max(strength,1e-9)
    results = {}
    for cutoff in (.15,.35,.65):
        gap = norm<cutoff
        rows = []
        for n in range(10):
            interval = (u>=n/10)&(u<(n+1)/10)
            mask = core & interval[None,:]
            rows.append(float(gap[mask].mean()))
        results[str(cutoff)] = rows
    return dict(left_px=int(left),right_px=int(right),initial_width_px=width,
                fitted_center_slope=float(slope),early_core_contrast=strength,
                gap_fraction_in_central_60pct=results)


def real_results(pdf):
    if hashlib.sha256(pdf.read_bytes()).hexdigest()!="36e9090d1f8d9769728b9ec0b2b207e614eeefcb4da165e08c14c9aa83d89aae":
        raise ValueError("Unexpected published paper")
    with tempfile.TemporaryDirectory() as folder:
        prefix=Path(folder)/"image"
        subprocess.run(["pdfimages","-j","-f","6","-l","6",str(pdf),str(prefix)],check=True)
        photo=prefix.with_name("image-003.jpg")
        assert hashlib.sha256(photo.read_bytes()).hexdigest()=="1efd4e277b5f4ae407510dcdbcb9f78fb3f9ef9cfe5245752c5f54b8d46a4a4c"
        rgb=np.asarray(Image.open(photo).convert("RGB"),dtype=float)
    # Orange paint on an approximately neutral ground. Fit the paths independently.
    signal=(rgb[:,:,0]-rgb[:,:,2])/255
    y,x=np.indices(signal.shape)
    split=81-.020*x
    return {name:profiles(signal,mask) for name,mask in (
        ("upper_linen",(y>=9)&(y<split)),("lower_linen",(y>=split)&(y<143)))}


def fixed_distance_profile(signal, amount):
    # Register to the commanded path and bare-subtracted color. A faint or short
    # mark cannot move the window or redefine what qualifies as a visible gap.
    y, x = np.indices(signal.shape, dtype=float)
    position = ((x + .5) - 3) / (747 - 3)
    band = abs((y + .5) - 37.5) * MM_PER_UNIT < 4.5
    samples = []
    for i in range(10):
        use = band & (position >= i / 10) & (position < (i + 1) / 10)
        samples.append(dict(
            gap_fraction={str(t):float((signal[use] < t).mean()) for t in (.05, .10, .15)},
            fraction_with_paint=float((amount[use] > 0).mean()),
            mean_depth_units=float(amount[use].mean())))
    visible = np.flatnonzero(((signal > .15) & band).sum(axis=0) >= 3)
    return dict(travel_mm=(747-3)*MM_PER_UNIT, band_width_mm=9.,
                central_visible_span_mm=float((visible[-1]-visible[0]+1)*MM_PER_UNIT) if len(visible) else 0.,
                deciles=samples)


def native_results(z, scale, name, charge=.25, speed=20., fixed_distance=False):
    action=pull(3,747,pressure=.32)
    action["points"][-1][0]*=20./speed
    doc=document(None if z is None else atlas(z,10),name,scale,
                 [load(charge,1,"#f3a516"),action],width=750)
    with Engine(doc) as engine:
        def chroma():
            w,h,data=engine.pixels()
            a=np.frombuffer(data,dtype="u1").reshape(h,w,3).astype("float32")
            return (a[:,:,0]-a[:,:,2])/255
        before=chroma()
        for a in doc["actions"]:
            engine.apply(a)
        signal=chroma()-before
        down=signal.reshape(75,scale,750,scale).mean(axis=(1,3)) if scale>1 else signal
        if fixed_distance:
            amount=plane(engine,"amount").reshape(75,scale,750,scale).mean(axis=(1,3))
            return dict(profile=fixed_distance_profile(down,amount),ledger=audit(engine))
        # Match the physical photograph's sampling across the brush when possible.
        # The photo has about 50 px across the initial mark. Report the native result as well.
        result=dict(native=profiles(signal,np.ones(signal.shape,dtype=bool)),ledger=audit(engine))
        if scale>1:
            result["common_image_grid"]=profiles(down,np.ones(down.shape,dtype=bool))
        else:
            result["common_image_grid"]=result["native"]
        return result


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source_pdf",type=Path)
    parser.add_argument("output",type=Path)
    parser.add_argument("--scale",type=int,choices=(1,2,4),required=True)
    groups=parser.add_mutually_exclusive_group()
    groups.add_argument("--sensitivity",action="store_true")
    groups.add_argument("--fixed-distance",action="store_true")
    a=parser.parse_args()
    with np.load(ROOT/"evidence/cotton-grounds.npz") as bundle:
        z=bundle["plain_relief_um"]
    actual=real_results(a.source_pdf)
    if a.fixed_distance:
        native={str(charge):native_results(z,a.scale,"plain",charge,20.,fixed_distance=True)
                for charge in (.125,.25,.5,1.)}
        group="linen-distance"
    elif a.sensitivity:
        native={f"load_{charge}_speed_{speed}":native_results(z,a.scale,"plain",charge,speed)
                for charge in (.125,.25,.5,1.) for speed in (10.,20.,40.)}
        group="linen-sensitivity"
    else:
        native={name:native_results(ground,a.scale,name) for name,ground in
                (("procedural",None),("plain",z),("plain_90",np.rot90(z)))}
        group="linen-paths"
    report=dict(kernel=NATIVE_ID, scale=a.scale,
                reference="Werner et al. Fig. 12a. Left to right in the photograph. Brush travel direction unrecorded.",
                actual=actual, simulated=native)
    (a.output/f"{group}-{a.scale}x.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
