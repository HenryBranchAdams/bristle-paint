"""Same formulation and film setting, changing only the applicator spacing in figure 7.5."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

import numpy as np
from PIL import Image
from coatings import EVIDENCE, native

# Open diamond, triangle and cross centers transcribed at the first five plotted times.
# Sloped lines and error bars overlap at x=104. The first profile was already leveling.
CENTERS = {
    3.7: [(104.5,70.5),(167.5,163),(208,175),(232.5,180.5),(250.5,183.5)],
    2.:  [(104.5,151.5),(171.5,316.5),(208.5,326.5),(233.5,330),(250.5,330.5)],
    1.:  [(104.5,353.5),(167.5,359),(208,359.5),(232.5,360),(250.5,359.5)]}


def read(pdf):
    with tempfile.TemporaryDirectory() as tmp:
        prefix=Path(tmp)/"panel"
        subprocess.run(["pdfimages","-f","142","-l","142","-png",str(pdf),str(prefix)],check=True)
        im=Image.open(f"{prefix}-000.png").convert("RGB")
        assert hashlib.sha256(im.tobytes()).hexdigest()=="d190fe27d43202e69ca200e6107d7d0a34af3b0efadb072e8f1f5293c04889fe"
        gray=np.asarray(im.convert("L"))
        records, series=[],{}
        for wavelength, centers in CENTERS.items():
            times, values=[],[]
            for x,y in centers:
                assert (gray[round(y)-2:round(y)+3,round(x)-2:round(x)+3]<50).any()
                # Time in minutes is logarithmic, height linear. End ticks span four decades.
                seconds=6*10**(4*(x-85)/(714.5-85))
                waviness=(375-y)*45/(375-24)
                records.append((wavelength,x,y,round(seconds,5),round(waviness,5)))
                times.append(seconds)
                values.append(waviness)
            series[wavelength]=np.asarray(times),np.asarray(values)
    with (EVIDENCE/"wang-wavelengths.csv").open("w",newline="") as stream:
        writer=csv.writer(stream)
        writer.writerow(["wavelength_mm","figure_x_px","figure_y_px","seconds_since_application","waviness_um"])
        writer.writerows(records)
    return series


def predict(series, n, h):
    # Invert the entire long-wave history. This lets the reference supply any
    # time dependence common to the samples, including increasing viscosity.
    t_long,w_long=series[3.7]
    intervals=np.linspace(0,.001,90)
    long_curve,_=native(dict(h0=h,wave=w_long),n,intervals)
    assert np.diff(long_curve).max()<0 and long_curve[-1]<w_long.min()
    dose=np.interp(w_long,long_curve[::-1],intervals[::-1])
    cases={}
    for wavelength,(t,w) in series.items():
        if wavelength==3.7: continue
        query=np.interp(t,t_long,dose)*(3.7/wavelength)**4
        predicted,drift=native(dict(h0=h,wave=w),n,query,wavelength_um=wavelength*1000)
        cases[str(wavelength)]=dict(time_s=t.tolist(),measured_um=w.tolist(),predicted_um=predicted.tolist(),
            holdout_mae_um=float(abs(w[1:]-predicted[1:]).mean()),mean_height_drift_um=drift)
    return dict(mean_height_um=h,cells=n,reference_times_s=t_long.tolist(),
                reference_waviness_um=w_long.tolist(),inferred_reference_dose=dose.tolist(),holdouts=cases)


def finite_depth(series, mean_height_um):
    # Gilormini & Teyssèdre, equations 7 and 12, zero slip. The common
    # surface-tension/viscosity prefactor cancels when two wavelengths are compared.
    def factor(kh):
        return (np.sinh(2*kh)-2*kh)/(np.cosh(2*kh)+1+2*kh**2)
    assert abs(factor(.01) / (2*.01**3/3)-1) < .0002 and abs(factor(20)-1) < 1e-12
    def rate(wavelength):
        k=2*np.pi/wavelength
        return k*factor(k*mean_height_um/1000)
    t_long,w_long=series[3.7]
    log_decay=-np.log(w_long/w_long[0])
    cases={}
    for wavelength,(t,w) in series.items():
        if wavelength==3.7: continue
        ratio=rate(wavelength)/rate(3.7)
        arrival=np.interp(t,t_long,log_decay)
        wave=w[0]*np.exp(-arrival*ratio)
        cases[str(wavelength)]=dict(kH=2*np.pi*mean_height_um/(1000*wavelength),
             relative_rate=float(ratio),predicted_um=wave.tolist(),
             holdout_mae_um=float(abs(w[1:]-wave[1:]).mean()))
    return dict(mean_height_um=mean_height_um,reference_kH=2*np.pi*mean_height_um/3700,holdouts=cases)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf",type=Path)
    series=read(parser.parse_args().pdf)
    result={"figure":"Wang thesis 7.5","model":"Newtonian graph curvature, time change inferred only from 3.7 mm",
            "nominal":predict(series,32,300.),"refined":predict(series,64,300.),
            "sensitivity_250um":predict(series,32,250.),
            "finite_depth_no_slip":finite_depth(series,300.),"finite_depth_250um":finite_depth(series,250.)}
    (EVIDENCE/"wavelength-predictions.json").write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
