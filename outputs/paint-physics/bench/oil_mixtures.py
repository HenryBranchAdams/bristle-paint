"""Recover 33 measured Winton oil spectra and predict 24 weighed mixtures from nine swatches."""
import argparse
import csv
import ctypes as ct
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

import numpy as np
import pdfplumber
from PIL import Image

import colorimetry as cie

ROOT = Path(__file__).resolve().parents[1]
RELEASE = ROOT.parent / "flat-oil-color-texture"
OUT = ROOT / "evidence/weighed-oil-mixtures"
PROTOCOL = json.loads(Path(__file__).with_name("oil-mixture-protocol.json").read_text())
NAMES = ["BU","CR","CY","CB","TW"]
TUBES = ["Burnt Umber","Cadmium Red Deep Hue","Cadmium Yellow Pale Hue","Cobalt Blue Hue","Titanium White"]
DENSITIES = np.array([1.18,1.44,1.43,1.60,1.88])  # Tube mass divided by nominal volume, Table 1.
WAVE = np.arange(400,701,10)
# Figure 3, left-to-right reading order including the white swatch on its own row.
RECIPES = [
    "100 BU","77.1 BU 22.9 CR","74 BU 26 CY","76.8 BU 23.2 CB",
    "100 CR","25 BU 75 CR","77 CR 23 CY","74 CR 26 CB",
    "49 BU 51 TW","35.1 BU 10.4 CR 54.5 TW","38.8 BU 13.6 CY 47.6 TW","40.3 BU 12.2 CB 47.5 TW",
    "50 CR 50 TW","12.4 BU 37.1 CR 50.5 TW","40.4 CR 11.1 CY 48.5 TW","36.3 CR 12.7 CB 51.0 TW",
    "100 CY","25 BU 75 CY","28 CR 72 CY","74.7 CY 25.3 CB",
    "100 CB","25 BU 75 CB","26.3 CR 73.7 CB","23.8 CY 76.2 CB",
    "51 CY 49 TW","11.5 BU 34.5 CY 54 TW","14.6 CR 37.5 CY 48 TW","38.8 CY 14.2 CB 47 TW",
    "48.5 CB 51.5 TW","12.1 BU 37.4 CB 50.5 TW","12.9 CR 36.1 CB 51 TW","12.5 CY 40 CB 47.5 TW",
    "100 TW",
]


def json_file(path, value):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(value,indent=2,allow_nan=False)+"\n")


def measurements(pdf):
    if hashlib.sha256(pdf.read_bytes()).hexdigest() != PROTOCOL["publisher_pdf_sha256"]:
        raise ValueError("unexpected publisher PDF")
    with pdfplumber.open(pdf) as source:
        plot = source.pages[3]
        grid = sorted((l for l in plot.lines if l["height"]==0 and 395 < l["width"] < 410),
                      key=lambda line: line["top"])
        curves = [c for c in plot.curves if len(c["pts"])==63 and isinstance(c["stroking_color"],tuple)]
        assert len(grid)==11 and len(curves)==33
        ticks = np.array([line["top"] for line in grid])
        assert np.ptp(np.diff(ticks)) < 1e-6
        ys = []
        line_colors = []
        for curve in curves:
            centers = np.array(curve["pts"])[1:-1]
            np.testing.assert_allclose(centers[:,0],np.linspace(grid[0]["x0"],grid[0]["x1"],61),
                                       rtol=0,atol=.00001)
            # The figure has 5 nm vertices. The spectrophotometer is described at 10 nm.
            ys.append((ticks[-1]-centers[::2,1])/(ticks[-1]-ticks[0]))
            line_colors.append(curve["stroking_color"])
    with tempfile.TemporaryDirectory() as directory:
        prefix = Path(directory)/"figure"
        subprocess.run(["pdfimages","-f","5","-l","5","-png",str(pdf),str(prefix)],check=True)
        with Image.open(prefix.with_name("figure-000.png")) as image:
            colors = np.array(image.convert("RGB"))
        assert colors.shape[:2] == (600,954)
        cells = [(r,c) for r in range(4) for c in range(8)]+[(4,3)]
        chips = []
        for row,col in cells:
            y,x = 64+118*row,25+118*col
            patch = colors[y:y+12,x:x+12]
            assert not np.any(patch!=patch[0,0])
            chips.append(patch[0,0])
    chips = np.array(chips)
    distances = abs(chips[:,None,:]-255*np.array(line_colors)).max(axis=2)
    match = np.argmin(distances,axis=1)
    assert len(set(match))==33 and distances.min(axis=1).max() < .5
    assert np.sort(distances,axis=1)[:,1].min() > 3
    spectra = np.array(ys)[match]
    assert np.all((spectra>0)&(spectra<1))
    mass = np.zeros((len(RECIPES),len(NAMES)))
    for row, recipe in enumerate(RECIPES):
        fields = recipe.split()
        for amount,name in zip(fields[::2],fields[1::2]):
            mass[row,NAMES.index(name)] = float(amount)
    assert np.max(abs(mass.sum(axis=1)-100)) < .101
    mass /= mass.sum(axis=1)[:,None]
    return spectra,chips,mass,dict(measured_plot_line_count=len(curves),
                                   chart_color_max_difference_in_8bit_codes=float(distances.min(axis=1).max()),
                                   nearest_alternate_min_8bit_difference=float(np.sort(distances,axis=1)[:,1].min()),
                                   plotted_reflectance_zero_y=ticks[-1],plotted_reflectance_one_y=ticks[0])


def opaque(ratio):
    return 1/(1+ratio+np.sqrt(ratio*(ratio+2)))


def calibrate(mass, measured, smooth=.01):
    pure = np.array([measured[mass[:,i]==1][0] for i in range(len(NAMES))])
    f = (1-pure)**2/(2*pure)
    s = np.ones(f.shape)
    diff = np.diff(np.eye(len(WAVE)),axis=0)
    for i in range(len(NAMES)-1):
        tint = (mass[:,i]>0)&(mass[:,-1]>0)
        assert tint.sum()==1
        target = measured[tint][0]
        p = mass[tint,i][0]

        def residual(log_s):
            weighted_paint = p*np.exp(log_s)
            share = weighted_paint/(1-p+weighted_paint)
            ratio = share*f[i]+(1-share)*f[-1]
            r = opaque(ratio)
            deriv = -r/np.sqrt(ratio*(2+ratio))*share*(1-share)*(f[i]-f[-1])
            return (np.r_[r-target,smooth*(diff@log_s),1e-5*log_s],
                    np.vstack([np.diag(deriv),smooth*diff,1e-5*np.eye(len(WAVE))]))

        log_s = np.zeros(len(WAVE))
        for _ in range(80):
            errors,jacobian = residual(log_s)
            step = np.linalg.lstsq(jacobian,-errors,rcond=None)[0]
            old_loss = errors@errors
            for fraction in 2.**-np.arange(18):
                candidate = np.clip(log_s+fraction*step,-12,12)
                candidate_errors,_ = residual(candidate)
                if candidate_errors@candidate_errors < old_loss:
                    break
            else:
                break
            if np.max(abs(candidate-log_s)) < 1e-9:
                break
            log_s = candidate
        s[i] = np.exp(log_s)
    return f*s,s


def predict(mass,k,s):
    return opaque((mass@k)/(mass@s))


def native(colors,volume_fractions):
    source = Path(__file__).with_name("opaque_reservoir.cpp")
    with tempfile.TemporaryDirectory() as directory:
        lib = Path(directory)/"compare.so"
        subprocess.run(["c++","-std=c++17","-O2","-ffp-contract=off","-fPIC",
                        "-dynamiclib" if sys.platform=="darwin" else "-shared",str(source),"-o",str(lib)],check=True)
        fn = ct.CDLL(str(lib)).opaque_reservoir
        points = np.ctypeslib.ndpointer(np.float64,ndim=1,flags="C_CONTIGUOUS")
        fn.argtypes = [np.ctypeslib.ndpointer(np.uint32,ndim=1,flags="C_CONTIGUOUS"),points,ct.c_int,points]
        fn.restype = None
        packed = np.asarray(colors,dtype=np.uint32)@np.array([65536,256,1],dtype=np.uint32)
        out = np.zeros((len(volume_fractions),3))
        for row,result in zip(volume_fractions,out):
            fn(packed,row,len(packed),result)
    return out


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("pdf",type=Path)
    cli.add_argument("color_test_data",type=Path)
    args = cli.parse_args()
    delta_check = cie.verify(args.color_test_data)
    target,chart,mass,registration = measurements(args.pdf)
    is_pure = (mass>0).sum(axis=1)==1
    is_tint = ((mass>0).sum(axis=1)==2)&(mass[:,-1]>0)
    train = is_pure|is_tint
    ids = {name:int(np.flatnonzero(mass[:,i]==1)[0]) for i,name in enumerate(NAMES)}
    assert train.sum()==9 and (~train).sum()==24
    k,s = calibrate(mass[train],target[train])
    np.testing.assert_allclose(opaque(k/s),target[list(ids.values())],rtol=0,atol=5e-15)
    xyz_weights = cie.daylight(WAVE)
    observation = cie.lab(target@xyz_weights.T)
    chip_rgb = chart[list(ids.values())]
    volumes = mass/DENSITIES
    volumes /= volumes.sum(axis=1)[:,None]
    release = native(chip_rgb,volumes)
    pure_codes = np.rint(255*release[list(ids.values())]).astype(int)
    np.testing.assert_array_equal(pure_codes,chip_rgb)
    spectra = dict(equal_scattering=predict(mass,k/s,np.ones_like(s)),measured_tints=predict(mass,k,s))
    lab = {name:cie.lab(values@xyz_weights.T) for name,values in spectra.items()}
    lab["native"] = cie.lab(cie.srgb_to_xyz(release))
    diffs = {name:cie.delta_e00(observation,values) for name,values in lab.items()}
    proof_rgb = cie.srgb(target@xyz_weights.T)
    display_delta = cie.delta_e00(observation,cie.lab(cie.srgb_to_xyz(chart/255)))
    groups = dict(calibration=train,reserved=~train,chromatic_pairs=(~train)&(mass[:,-1]==0),
                  three_paint_tints=(~train)&(mass[:,-1]>0))
    scores = {}
    for group,mask in groups.items():
        scores[group] = {method:dict(mean_delta_e00=float(errors[mask].mean()),median_delta_e00=float(np.median(errors[mask])),
                                     max_delta_e00=float(errors[mask].max())) for method,errors in diffs.items()}
        for method,data in spectra.items():
            scores[group][method]["spectral_rmse"] = float(np.sqrt(np.mean((data[mask]-target[mask])**2)))
    np.testing.assert_array_equal(groups["reserved"],groups["chromatic_pairs"]|groups["three_paint_tints"])
    sensitivity = {}
    for width in (.003,.03):
        other = predict(mass,*calibrate(mass[train],target[train],width))
        err = cie.delta_e00(observation,cie.lab(other@xyz_weights.T))
        sensitivity[str(width)] = float(err[~train].mean())

    OUT.mkdir(parents=True,exist_ok=True)
    with (OUT/"spectra.csv").open("w",newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["sample","recipe_mass_percent","role",*WAVE.tolist()])
        for i,values in enumerate(target):
            writer.writerow([i+1,RECIPES[i],"calibration" if train[i] else "reserved",*values])
    per_sample = []
    def codes(values):
        return np.rint(255*np.clip(values,0,1)).astype(int).tolist()
    for i,recipe in enumerate(RECIPES):
        per_sample.append(dict(sample=i+1,recipe=recipe,role="calibration" if train[i] else "reserved",
                               measured_chart_srgb=chart[i].tolist(),measured_spectrum_srgb=codes(proof_rgb[i]),
                               native_srgb=codes(release[i]),
                               measured_tints_srgb=codes(cie.srgb(spectra["measured_tints"][i]@xyz_weights.T)),
                               delta_e00={name:float(values[i]) for name,values in diffs.items()}))
    json_file(OUT/"evaluation.json",dict(source=PROTOCOL["paper"],registration=registration,
              split=dict(training=9,chromatic_pairs=12,three_paint_tints=12),
              digest_of_published_ciede2000_test_data=hashlib.sha256(args.color_test_data.read_bytes()).hexdigest(),
              max_delta_error_on_34_reference_pairs=delta_check,scores=scores,
              regularization_sensitivity_reserved_mean_delta_e00=sensitivity,
              figure_color_vs_recovered_spectrum_mean_and_max_delta_e00=[float(display_delta.mean()),float(display_delta.max())],
              samples=per_sample))
    rgb_weights = cie.XYZ_TO_RGB@xyz_weights
    palette = dict(format="bristle-opaque-oil-mixture/1",source=PROTOCOL["paper"],wavelength_nm=WAVE.tolist(),
                   observer="D65, CIE 1931 2 degrees",relative_scattering_reference="Titanium White fixed to 1 independently at each wavelength",
                   spectrum_to_linear_srgb=rgb_weights.tolist(),paints={})
    for i,name in enumerate(NAMES):
        palette["paints"][name] = dict(name=TUBES[i],density_g_per_ml=DENSITIES[i],
                                       relative_absorption=k[i].tolist(),relative_scattering=s[i].tolist())
    json_file(RELEASE/"agent/materials/winton-opaque.json",palette)
    print(json.dumps(scores["reserved"],indent=2))


if __name__ == "__main__":
    main()
