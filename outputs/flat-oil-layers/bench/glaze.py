"""Reserve the 50 µm cochineal-on-vermilion drawdown in Gabrieli et al., Fig. 9 and S1."""
import csv
import hashlib
from io import BytesIO
import json
from pathlib import Path
import subprocess
from zipfile import ZipFile

import numpy as np
from PIL import Image

ROOT=Path(__file__).resolve().parents[1]
WORK=ROOT.parents[1]/"work/paint-physics"
OUT=ROOT/"evidence"
WAVE=np.arange(490.,751.)
DEPTHS=(10,50,100)


def trace_figure(source):
    rgb=np.asarray(source.convert("RGB"),dtype=np.int16)
    height,width=rgb.shape[:2]
    # Major ticks at 500, 600, 700, 800 and 900 nm. Coordinates in a 720-wide preview.
    xref=np.array([104.4,165.3,226.4,287.45,348.5])
    px=np.rint(np.polyval(np.polyfit(np.arange(500,901,100),xref,1),WAVE)*width/720).astype(int)
    red,green,blue=np.moveaxis(rgb,2,0)
    scores=(red-np.maximum(green,blue),green-np.maximum(red,blue),np.minimum(green,blue)-red)
    curves={}
    for depth,channel,start_y in zip(DEPTHS,scores,[210,190,144]):
        last=start_y*height/339
        measured=[]
        for x in px:
            y=np.arange(max(0,int(last-7*height/339)),min(height,int(last+7*height/339)+1))
            strength=channel[y,x]
            selected=strength>max(15,.6*strength.max())
            if not selected.any():
                raise ValueError(f"missing curve for {depth} µm at column {x}")
            last=np.average(y[selected],weights=strength[selected])
            measured.append(last)
        amplitude=np.mean(measured[:21])-np.asarray(measured)
        curves[depth]=amplitude/amplitude.max()
    return curves


def features(curve):
    maximum=int(np.argmax(curve))
    first=np.flatnonzero(curve[:maximum]<.5)[-1]
    last=maximum+np.flatnonzero(curve[maximum:]<.5)[0]
    lo=np.interp(.5,curve[first:first+2],WAVE[first:first+2])
    hi=np.interp(.5,curve[last-1:last+1][::-1],WAVE[last-1:last+1][::-1])
    return dict(peak_nm=float(WAVE[maximum]),width_at_half_peak_nm=float(hi-lo))


def srgb_decode(v):
    v=np.array(v)/255.
    return np.where(v<=.04045,v/12.92,((v+.055)/1.055)**2.4)


def srgb_encode(v):
    v=np.clip(v,0,1)
    return 255*np.where(v<=.0031308,12.92*v,1.055*v**(1/2.4)-.055)


def photograph(image):
    rgb=np.asarray(image.convert("RGB"))
    h,w=rgb.shape[:2]
    # Sample inside each stroke, on either side of the printed thickness labels.
    boxes={10:[(255,413,272,423),(279,413,289,423),(368,414,379,426)],
           50:[(268,274,282,284),(289,273,301,283),(382,273,394,283)],
           100:[(259,133,273,143),(277,133,287,142),(371,134,383,145)]}
    def sample(box,shift=0):
        x0,y0,x1,y1=box
        return np.median(rgb[round((y0+shift)*w/750):round((y1+shift)*w/750),
                             round(x0*w/750):round(x1*w/750)],axis=(0,1))
    measured={};bases={};patches={}
    for d,regions in boxes.items():
        patches[d]=np.asarray([sample(r) for r in regions])
        measured[d]=np.median(patches[d],axis=0)
        bases[d]=np.median([sample(r,shift) for r in regions for shift in (-44,44)],axis=0)
    linear={d:srgb_decode(measured[d])/np.maximum(1e-8,srgb_decode(bases[d])) for d in DEPTHS}
    # The nearby bare card sets the channel value at zero thickness. Fit decay and
    # limiting intensity only to the 10 and 100 µm tiles; camera calibration is unknown.
    grid=np.geomspace(.0001,2.,8000)
    train=np.array([10.,100.])
    basis=1-np.exp(-grid[:,None]*train[None,:])
    predictions={}; estimates=[]
    for i in range(3):
        loss=1-np.array([linear[d][i] for d in (10,100)])
        scale=np.clip((basis@loss)/(basis*basis).sum(1),0,1)
        errors=np.mean((basis*scale[:,None]-loss[None,:])**2,axis=1)
        best=np.argmin(errors)
        estimates.append(1-scale[best]*(1-np.exp(-grid[best]*50)))
    factor=40/90
    for name,pred in (("saturating_channels",estimates),("linear_endpoints",(1-factor)*linear[10]+factor*linear[100]),
                      ("opaque_100um",linear[100])):
        codes=srgb_encode(pred*srgb_decode(bases[50]))
        predictions[name]=dict(srgb=codes.tolist(),rms_code_error=float(np.sqrt(np.mean((codes-measured[50])**2))))
    return dict(measured_srgb={d:v.tolist() for d,v in measured.items()},
        nearby_vermilion_srgb={d:v.tolist() for d,v in bases.items()},tiles={d:v.tolist() for d,v in patches.items()},
        normalized_preview_width=750,tile_bounds=boxes,background_y_offsets=[-44,44],held50=predictions,
        caution="Camera-space sensitivity only. Both white balance and transfer function are undocumented. Blue-channel codes close to zero have little precision.")


def main():
    pdf=WORK/"red-lake-glaze-reference.pdf"
    figure=WORK/"glaze-figure-000.jpg"
    if not figure.exists():
        subprocess.run(["pdfimages","-f","35","-l","35","-j",str(pdf),str(WORK/"glaze-figure")],check=True)
    curves=trace_figure(Image.open(figure));factor=40/90
    predicted=(1-factor)*curves[10]+factor*curves[100]
    predicted/=predicted.max()
    shape={}
    for name,values in (("linear_endpoints",predicted),("ten_only",curves[10]),("hundred_only",curves[100])):
        shape[name]=dict(**features(values),rms_relative_to_measured=float(np.mean((values-curves[50])**2)**.5))
    table={0:(600,33),10:(601,43),50:(607,63),100:(612,110)}
    feature_estimate=(1-factor)*np.array(table[10])+factor*np.array(table[100])
    supplement=WORK/"red-lake-glaze-supplement.docx"
    with ZipFile(supplement) as z:
        photo=photograph(Image.open(BytesIO(z.read("word/media/image1.png"))))
    result=dict(reference="Gabrieli, Delaney, van Loon, Krumm and Keune, doi:10.1038/s40494-026-02569-6",
        target="Boiled-linseed-oil cochineal lake over nominal 150 µm vermilion on Plexiglas",
        training_glazes_um=[10,100],held_out_glaze_um=50,table2_peak_and_fwhm_nm=table,
        table2_linear_endpoint_prediction_nm=feature_estimate.tolist(),
        table2_50_50_vermilion_cochineal_pigment_mixture_peak_fwhm_nm=[600,55],
        digitized={d:features(curve) for d,curve in curves.items()},held50_derivative_prediction=shape,
        figure_measure="Figure 9a plots the first derivative against wavelength with offsets for clarity. Each curve was zeroed at 490–510 nm and normalized to its own peak. These are derivative shapes, not absolute reflectance.",
        photo=photo,source_digests={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in (pdf,supplement)})
    (OUT/"held-glaze.json").write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
    with (OUT/"glaze-derivatives.csv").open("w",newline="") as stream:
        writer=csv.writer(stream);writer.writerow(["wavelength_nm","ten","fifty_held","hundred","fifty_predicted"])
        writer.writerows(zip(WAVE,curves[10],curves[50],curves[100],predicted))
    print("Fig. 9 held 50 µm",features(curves[50]),"prediction",shape["linear_endpoints"])
    print("Fig. S1 held swatch",photo["measured_srgb"][50],photo["held50"])


if __name__=="__main__":
    main()
