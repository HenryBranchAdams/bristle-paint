"""Test a finite diffuse paint layer against measured spectra and a frozen native deposit."""
import argparse
import csv
import hashlib
import io
import json
from pathlib import Path
import zipfile

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
SOURCES = ROOT / "sources"
SOURCE_HASHES = {
    "paintouts_reflectance.csv":"bf784d0a36a626024ae4ea1e4b971cea58c396cd8c8f05a564b4238de8f48fb6",
    "oilpaint.rs":"ba87acc659a603326bb52f1581f66ebeef59fed5ce9c47f158c19b39d2abda3f",
    "wavelengths.txt":"be14e4461c111c8d95232676ff090dbc0f629ee030414d30a5fbfdd4c2671462",
}
WHITE = "Titanium white"


def data():
    for name, digest in SOURCE_HASHES.items():
        if hashlib.sha256((SOURCES/name).read_bytes()).hexdigest() != digest:
            raise ValueError(f"unexpected source file {name}")
    with (SOURCES/"paintouts_reflectance.csv").open(newline="") as stream:
        table = csv.reader(stream)
        wave = np.asarray(next(table)[3:], dtype=float)
        keep = (wave>=400) & (wave<=700)
        readings = {}
        for name, fraction, backing, *samples in table:
            readings.setdefault((name,float(fraction)),{})[backing] = np.asarray(samples,dtype=float)[keep]
    if not np.allclose(wave,np.loadtxt(SOURCES/"wavelengths.txt"),atol=.006):
        raise ValueError("measurement and coefficient bands differ")
    with (SOURCES/"oilpaint.rs").open(newline="") as stream:
        coeffs = {name:np.asarray(vals,dtype=float).reshape(2,-1)[:,keep]
                  for name,*vals in csv.reader(stream, delimiter="\t")}
    return wave[keep], readings, coeffs


def layer(k, s, depth):
    """Intrinsic diffuse reflection and transmission for one homogeneous layer."""
    k,s,depth = np.broadcast_arrays(k,s,depth)
    if not (np.isfinite(k).all() and np.isfinite(s).all() and np.isfinite(depth).all()):
        raise ValueError("optical inputs must be finite")
    if (k<0).any() or (s<0).any() or (depth<0).any():
        raise ValueError("absorption, scattering and thickness must be nonnegative")
    b = np.sqrt(k*(k+2*s))
    z = b*depth
    # Exponentially scaled sinh(b*d)/b and cosh(b*d) stay finite at the opaque limit.
    u = np.divide(-np.expm1(-2*z), 2*b, out=np.array(depth,dtype=float), where=b>0)
    v = .5*(1+np.exp(-2*z))
    denominator = v+(k+s)*u
    return s*u/denominator, np.exp(-z)/denominator


def over(r, t, backing):
    r,t,backing = np.broadcast_arrays(r,t,backing)
    if not np.isfinite(backing).all() or np.any(backing<0) or np.any(backing>1):
        raise ValueError("backing reflectance must be between zero and one")
    den = 1-r*backing
    return r+np.divide(t*t*backing,den,out=np.zeros_like(r,dtype=float),where=den>0)


def controls():
    k = np.array([.02,.7,1.1])
    s = np.array([1.7,.4,.3])
    g = np.array([.9,.5,.08])
    d = 1.8
    r,t = layer(k,s,d)
    np.testing.assert_array_equal(over(*layer(k,s,0),g),g)
    np.testing.assert_allclose(over(*layer(k,0,d),g),g*np.exp(-2*k*d),atol=1e-14)
    np.testing.assert_allclose(over(*layer(0,s,d),0),s*d/(1+s*d),atol=1e-14)
    np.testing.assert_allclose(over(*layer(0,s,d),1),1,atol=1e-14)
    halves = layer(k,s,d/2)
    split_error = float(abs(over(r,t,g)-over(*halves,over(*halves,g))).max())
    infinite = s/(k+s+np.sqrt(k*(k+2*s)))
    np.testing.assert_allclose(over(*layer(k,s,1e6),g),infinite,atol=1e-14)
    assert np.all(r+t<=1+1e-14) and split_error<1e-13
    # Independently add optically thin sheets with first-order single-scattering
    # probabilities, starting from the backing. These do not call layer().
    errors = []
    for count in (64,512,4096):
        dr = s*d/count
        dt = 1-(k+s)*d/count
        value = g.copy()
        for _ in range(count):
            value = dr+dt**2*value/(1-dr*value)
        errors.append(float(abs(value-over(r,t,g)).max()))
    assert errors[2]<errors[1]<errors[0] and errors[-1]<.00007
    # Equal paint volume per unit area with different surface coverage.
    continuous = float(over(*layer(.45,.6,1),.9))
    broken = .5*.9 + .5*float(over(*layer(.45,.6,2),.9))
    assert broken > continuous
    upper = layer(.1,.8,.7)
    lower = layer(.9,.2,1.1)
    forward,reverse = (float(over(*a,over(*b,.8))) for a,b in ((upper,lower),(lower,upper)))
    assert abs(forward-reverse)>.05
    return dict(split_error=split_error, thin_sheet_counts=[64,512,4096], thin_sheet_errors=errors,
                empty_absorption_scattering_and_opaque_limits_passed=True,
                equal_mean_depth=1, continuous_reflectance=continuous, half_covered_reflectance=broken,
                layer_order_reflectances=[forward,reverse])


def rms(delta):
    return float(np.sqrt(np.mean(np.square(delta))))


def fit_depth(ks, targets):
    # Search a broad positive relative-depth interval. Include zero explicitly.
    # The cutoff on the effectively opaque branch only identifies saturation.
    def losses(depths):
        r,t = layer(*ks,depths[:,None])
        return sum(np.mean((over(r,t,backing)-target)**2,axis=1) for backing,target in targets)
    log_depth = np.linspace(-6,6,193)
    depth = np.r_[0.,10**log_depth]
    scores = losses(depth)
    idx = int(np.argmin(scores))
    if idx == 0:
        return 0.
    lo, hi = log_depth[max(0,idx-2)], log_depth[min(len(log_depth)-1,idx)]
    refined = 10**np.linspace(lo,hi,121)
    return float(refined[np.argmin(losses(refined))])


def checks_on_backings(out):
    wave, samples, materials = data()
    summary, details = [], []
    for white,black in ((1.,0.),(.90,.03)):
        for name, ks in materials.items():
            mask = (ks>=0).all(axis=0) & (materials[WHITE]>=0).all(axis=0)
            if not mask.any():
                continue
            pure = samples[name,1.]
            ink = ks[:,mask]
            white_only = fit_depth(ink,[(white,pure["white"][mask])])
            paired = fit_depth(ink,[(white,pure["white"][mask]),(black,pure["black"][mask])])
            pred = over(*layer(*ink,white_only),black)
            observed = pure["black"][mask]
            measured_gap = pure["white"][mask]-observed
            entry = dict(pigment=name, bands=int(mask.sum()), nominal_white=white, nominal_black=black,
                         white_only_depth=white_only, paired_pure_depth=paired,
                         white_only_black_rmse=rms(pred-observed), measured_backing_rms=rms(measured_gap),
                         pure_white_only_predicted_backing_rms=rms(over(*layer(*ink,white_only),white)-pred),
                         paired_pure_white_rmse=rms(over(*layer(*ink,paired),white)-pure["white"][mask]),
                         paired_pure_black_rmse=rms(over(*layer(*ink,paired),black)-observed))
            summary.append(entry)
            for (pigment,ratio), pair in samples.items():
                if pigment!=name or ratio==1:
                    continue
                blend = ratio*ink+(1-ratio)*materials[WHITE][:,mask]
                r,t = layer(*blend,paired)
                predicted_white = over(r,t,white)
                predicted_black = over(r,t,black)
                measured_white = pair["white"][mask]
                measured_black = pair["black"][mask]
                opaque = blend[1]/(blend.sum(axis=0)+np.sqrt(blend[0]*(blend[0]+2*blend[1])))
                details.append(dict(pigment=name, fraction=ratio, bands=int(mask.sum()), nominal_white=white,
                        nominal_black=black, frozen_depth=paired, black_rmse=rms(predicted_black-measured_black),
                        white_rmse=rms(predicted_white-measured_white), opaque_black_rmse=rms(opaque-measured_black),
                        measured_backing_rms=rms(measured_white-measured_black),
                        predicted_backing_rms=rms(predicted_white-predicted_black),
                        backing_difference_rmse=rms(predicted_white-predicted_black-measured_white+measured_black)))
    for name,rows in (("pure-paint",summary),("tints",details)):
        with (out/(name+".csv")).open("w", newline="") as stream:
            table = csv.DictWriter(stream,fieldnames=list(rows[0]))
            table.writeheader()
            table.writerows(rows)
    cases = []
    for white,black in ((1.,0.),(.90,.03)):
        pure = [s for s in summary if s["nominal_white"]==white]
        tints = [s for s in details if s["nominal_white"]==white]
        cases.append(dict(nominal_backings=[black,white], pure=len(pure),tints=len(tints),
                          pure_white_only_mean_black_rmse=float(np.mean([r["white_only_black_rmse"] for r in pure])),
                          mean_tint_black_rmse=float(np.mean([r["black_rmse"] for r in tints])),
                          mean_tint_opaque_black_rmse=float(np.mean([r["opaque_black_rmse"] for r in tints])),
                          tints_improved_on_opaque=sum(r["black_rmse"] < r["opaque_black_rmse"]-1e-8 for r in tints),
                          tints_worsened_from_opaque=sum(r["black_rmse"] > r["opaque_black_rmse"]+1e-8 for r in tints)))
    return dict(source_hashes=SOURCE_HASHES, measured_bands=[float(wave[0]),float(wave[-1])],
                bands_in_range=len(wave), nominal_backing_trials=cases,
                unavailable_pigments=sorted({k[0] for k in samples}-set(materials)),
                thickness_units="relative to published coefficients; physical wet thickness and bare backing spectra unknown")


def tint_figure(out):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    wave,samples,materials = data()
    with (out/"tints.csv").open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    fig,axes=plt.subplots(1,2,figsize=(10.2,4.0),sharey=True)
    for ax, name, ratio in zip(axes,("Chalk white","Jaune de reseda"),(.49,.50)):
        test = next(r for r in rows if r["pigment"]==name and float(r["fraction"])==ratio and float(r["nominal_black"])==0)
        pair = samples[name,ratio]
        blend = ratio*materials[name]+(1-ratio)*materials[WHITE]
        mask = (materials[name]>=0).all(axis=0)
        r,t = layer(*blend[:,mask],float(test["frozen_depth"]))
        ax.fill_between(wave[mask],pair["black"][mask],pair["white"][mask],color="#c7d8df",alpha=.55)
        ax.plot(wave[mask],pair["white"][mask],color="#759599",lw=2,label="Measured on white")
        ax.plot(wave[mask],pair["black"][mask],color="#242a32",lw=2,label="Measured on black")
        ax.plot(wave[mask],over(r,t,0.),color="#ba562c",lw=2,ls="--",label="Predicted on black")
        ax.set_title(f"{name}   ·   {ratio:.0%} in the tint",loc="left",fontsize=13)
        ax.set_xlabel("Wavelength (nm)")
        ax.grid(axis="y",alpha=.16)
        ax.spines[["top","right"]].set_visible(False)
    axes[0].set_ylabel("Diffuse reflectance")
    axes[0].set_ylim(0,1)
    axes[0].legend(frameon=False,fontsize=8,loc="lower right")
    fig.suptitle("Does a thickness fitted on the pure paint predict its tint?",x=.075,ha="left",fontsize=16,weight="bold")
    fig.subplots_adjust(left=.075,right=.98,bottom=.24,top=.79,wspace=.15)
    fig.text(.075,.065,"TU Delft paintouts. The calculation uses nominal black and white backings and published relative pigment coefficients.",fontsize=9)
    fig.savefig(out/"Tint-on-black.png",dpi=160,facecolor="white")
    plt.close(fig)


def frozen_deposit(bundle, pigment, factor, wavelength, out):
    if not np.isfinite(factor) or factor<=0 or not np.isfinite(wavelength):
        raise ValueError("supply a positive optical depth scale and a finite wavelength")
    wave,_,materials = data()
    if pigment not in materials:
        raise ValueError("pigment has no measured coefficient entry")
    band = int(np.argmin(abs(wave-wavelength)))
    if wavelength<wave[0] or wavelength>wave[-1]:
        raise ValueError("wavelength outside captured visible bands")
    if (materials[pigment][:,band]<0).any():
        raise ValueError("this sample band has negative fitted coefficients")
    with zipfile.ZipFile(bundle) as arc:
        meta = json.loads(arc.read("metadata.json"))
        if meta["format"]!="bristle-measurement/1":
            raise ValueError("a native material measurement is required")
        depth = np.load(io.BytesIO(arc.read("amount.npy")),allow_pickle=False)
        occupied = np.load(io.BytesIO(arc.read("occupied.npy")),allow_pickle=False)
    if depth.shape!=tuple(reversed(meta["crop_xywh"][2:])) or not np.array_equal(occupied,depth>0):
        raise ValueError("measurement depth and occupancy disagree")
    k,s = materials[pigment][:,band]
    r,t = layer(k,s,depth.astype(float)*factor)
    rb,rw = over(r,t,0.),over(r,t,1.)
    assert np.all(rb[~occupied]==0) and np.all(rw[~occupied]==1) and np.all(rw>=rb)
    out.mkdir(parents=True,exist_ok=True)
    np.savez_compressed(out/"frozen-film.npz", depth=depth,occupied=occupied, diffuse_black=rb,diffuse_white=rw)
    visible = occupied.astype(bool)
    return dict(material_revision=meta["revision_id"], bundle_sha256=hashlib.sha256(bundle.read_bytes()).hexdigest(),
                pigment_ascribed_to_entire_deposit=pigment, wavelength_nm=float(wave[band]),
                chosen_depth_scale=factor, occupied=int(visible.sum()), measured_cells=int(visible.size),
                total_engine_volume=float(depth.sum(dtype=float)*meta["cell_area_material_units2"]),
                max_backing_difference_on_paint=float((rw-rb)[visible].max()) if visible.any() else None,
                mean_backing_difference_on_paint=float((rw-rb)[visible].mean()) if visible.any() else None)


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    parser.add_argument("--bundle",type=Path)
    parser.add_argument("--pigment",default="Lapis Lazuli from chile")
    parser.add_argument("--optical-depth-per-engine-unit",type=float)
    parser.add_argument("--wavelength-nm",type=float,default=550.)
    a=parser.parse_args()
    a.output.mkdir(parents=True,exist_ok=True)
    results=dict(numerical=controls(),physical=checks_on_backings(a.output))
    tint_figure(a.output)
    if a.bundle:
        if a.optical_depth_per_engine_unit is None:
            parser.error("--bundle requires an explicit relative optical depth per engine unit")
        results["frozen_native_deposit"]=frozen_deposit(a.bundle,a.pigment,a.optical_depth_per_engine_unit,a.wavelength_nm,a.output)
    (a.output/"results.json").write_text(json.dumps(results,indent=2,allow_nan=False)+"\n")
