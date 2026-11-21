"""Compare two optical laws on OCT-measured cobalt acrylic films, at one common wavelength."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

import numpy as np
from PIL import Image

from backing_probe import layer, over


SOURCE = "https://www.mdpi.com/1420-3049/28/12/4683"
PDF_SHA = "87648ca2ef2e4a52b1dbfcb8a345eb8d90857967755db9a873242e8e98a224c0"
BOARDS_SHA = "70854873d6bc82b38953866e97ddbf010880ab4b54e93c37d953cd297784cccc"
CANVAS_SHA = "15582c6d34db0b2301d43ae20fe70c0b84ff0b17d85a87cbd75ccf5135399a2d"
WAVELENGTH = 925   # Away from the blue annotation. All four optical series use the same band.
THICKNESS = np.array([48, 122, 162, 227, 330, 61, 131, 200, 257, 343])
THICKNESS_SD = [2, 4, 3, 3, 5, 3, 3, 2, 4, 5]
FIT = np.array([True, False, True, False, True]*2)


def figure(pdf, page, checksum):
    with tempfile.TemporaryDirectory() as directory:
        prefix = Path(directory)/"figure"
        subprocess.run(["pdfimages", "-f", str(page), "-l", str(page), "-j", str(pdf), str(prefix)], check=True)
        path = prefix.with_name("figure-000.jpg")
        assert hashlib.sha256(path.read_bytes()).hexdigest() == checksum
        return np.asarray(Image.open(path).convert("RGB"), dtype=int)


def center(mask, offset):
    y, _ = np.nonzero(mask)
    if not y.size:
        raise ValueError("No ink at the requested wavelength")
    return float(y.mean()+offset)


def tick_centers(mask, count):
    indices = np.flatnonzero(mask)
    groups = np.split(indices, np.flatnonzero(np.diff(indices) > 1) + 1)
    assert len(groups) == count
    return [g.mean() for g in groups]


def samples(boards, canvas, width, contrast):
    measurements, backings = [], []
    for name, tick_x, tick_y, y_tick_cut, gray_rows, levels in [
            ("white", (130,700), 511, 130, (114,121), [1,.8,.6,.4,.2,0]),
            ("black", (920,1460), 511, 904, (489,497), [.8,.6,.4,.2,0])]:
        left, right = tick_x
        dark = boards.max(axis=2) < 130
        xt = np.asarray(tick_centers(dark[tick_y,left:right],4)) + left
        yt = np.asarray(tick_centers(dark[70:510,y_tick_cut],len(levels))) + 70
        x = round(np.interp(WAVELENGTH, [500,1000,1500,2000], xt))
        y0, y1 = 96, 465
        rgb = boards[y0:y1, x-width:x+width+1]
        r,g,b = rgb.transpose(2,0,1)
        masks = [rgb.max(axis=2) < 80, (r-g>contrast)&(r-b>contrast),
                 (b-r>contrast)&(b-g>contrast), (r-g>contrast)&(b-g>contrast)&(abs(r-b)<65),
                 (g-r>contrast-20)&(g-b>contrast-20)]
        # Thin black paint and the dotted gray white-backing line are both achromatic.
        # At this wavelength the dotted backing is clear above the continuous painted line.
        if name == "white":
            masks[0][:121-y0] = False
        rows = [center(mask,y0) for mask in masks]
        slope, intercept = np.polyfit(yt,levels,1)
        measurements.extend(slope*np.array(rows)+intercept)
        start, end = gray_rows
        dashed = boards[start:end,x-8:x+9]
        dots = (np.ptp(dashed,axis=2)<12)&(dashed.max(axis=2)<230)
        backings.append(float(slope*center(dots,start)+intercept))
    mask = canvas.max(axis=2) < 130
    xt = np.asarray(tick_centers(mask[629,680:1290],4))+680
    yt = np.asarray(tick_centers(mask[52:630,588],6))+52
    x = round(np.interp(WAVELENGTH, [500,1000,1500,2000], xt))
    r,g,b = canvas[90:400,x-width:x+width+1].transpose(2,0,1)
    y = center((r<130)&(b-r>contrast)&(b-g>contrast),90)
    return np.array(measurements), np.array(backings), float(np.interp(y,yt,[1,.8,.6,.4,.2,0]))


def finite(params, thickness, ground):
    return over(*layer(*params, thickness), ground)


def attenuation(params, thickness, ground):
    opaque, rate = params
    return opaque + (ground-opaque)*np.exp(-rate*thickness)


def fit_model(model, thickness, ground, observed):
    # Search log10 inverse-length coefficients. The attenuation model's opaque reflectance is linear.
    bounds = np.array([[-7.,0.],[-7.,0.]]) if model == finite else np.array([[0.,1.],[-7.,0.]])
    for _ in range(5):
        a,b = [np.linspace(lo,hi,65) for lo,hi in bounds]
        first, second = np.meshgrid(a,b,indexing="ij")
        params = [10**first if model == finite else first, 10**second]
        pred = model([p[:,:,None] for p in params], thickness, ground)
        mse = ((pred-observed)**2).mean(axis=2)
        i,j = np.unravel_index(np.argmin(mse),mse.shape)
        result = [float(p[i,j]) for p in params]
        bounds = np.array([[a[max(0,i-2)],a[min(64,i+2)]],[b[max(0,j-2)],b[min(64,j+2)]]])
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf",type=Path)
    parser.add_argument("output",type=Path)
    args = parser.parse_args()
    assert hashlib.sha256(args.pdf.read_bytes()).hexdigest() == PDF_SHA
    boards, canvas = figure(args.pdf,8,BOARDS_SHA), figure(args.pdf,12,CANVAS_SHA)
    observations, backing, canvas_obs = samples(boards,canvas,3,65)
    alternate, alt_back, alt_canvas = samples(boards,canvas,2,80)
    extraction_change = max(abs(alternate-observations).max(),abs(alt_back-backing).max(),abs(alt_canvas-canvas_obs))
    ground = np.repeat(backing,5)
    assert 0 <= backing[1] < .02 and .85 < backing[0] < .99
    results = {}
    for name,model,control in [("finite_KM",finite,[.0004,.005]),("exponential",attenuation,[.55,.008])]:
        synthetic = model(control,THICKNESS,ground)
        recovered = fit_model(model,THICKNESS[FIT],ground[FIT],synthetic[FIT])
        assert np.max(abs(model(recovered,THICKNESS,ground)-synthetic)) < 5e-6
        params = fit_model(model,THICKNESS[FIT],ground[FIT],observations[FIT])
        pred = model(params,THICKNESS,ground)
        heights = np.array([150,157,165])
        support_range = np.clip(backing[0]+np.array([-.05,.05]),0,1)
        sensitivity = model(params,heights[:,None],support_range)
        results[name] = dict(parameters=params,board_predictions=pred.tolist(),
                             fitting_rmse=float(np.sqrt(np.mean((pred[FIT]-observations[FIT])**2))),
                             reserved_board_rmse=float(np.sqrt(np.mean((pred[~FIT]-observations[~FIT])**2))),
                             canvas_given_white_board_backing=model(params,heights,backing[0]).tolist(),
                             canvas_range_if_backing_changes_by_5pp=[float(sensitivity.min()),float(sensitivity.max())])
    result = dict(source=SOURCE,pdf_sha256=PDF_SHA,figures=[2,4,7],wavelength_nm=WAVELENGTH,
                  material="Maimeri Brera PB28 cobalt acrylic",support_order=["white acrylic-primed board","black-coated board"],
                  measured_board_backings=backing.tolist(),board_thickness_um=THICKNESS.tolist(),
                  board_thickness_sd_um=THICKNESS_SD,board_reflectance=observations.tolist(),
                  fit_layer_indices=[1,3,5],reserved_layer_indices=[2,4],canvas_support="gypsum-primed canvas",
                  canvas_thickness_um=[150,157,165],canvas_reflectance=canvas_obs,
                  extraction_max_change=float(extraction_change),models=results)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")


if __name__ == "__main__":
    main()
