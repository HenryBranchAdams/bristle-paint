"""Fit the green and blue response at a given red return on four thick-oil marks."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from matplotlib import font_manager
from track_ground import (OUT, MARKS, GROUND, OLD, Engine, NATIVE_ID, experiment, fit, gesture, on_ground,
                          prepare_mark, rgb_samples, save, smudges, tracks, transects)
from film_view import FilmView
from backings import linear
from finite_film import Material

BLUE = "thick oil blue"
PAIR = [BLUE, BLUE+" (untagged)"]
BINS = np.arange(32,225,32)


def paper_code(optical_depth, opaque):
    # Finite two-flux coat on unit white. The depth variable includes the
    # band-specific rate. The two coefficients give this exact opaque limit.
    k,s = (1-opaque)**2,2*opaque
    b = np.sqrt(k*(k+2*s))
    e = np.exp(-optical_depth*b)
    u = -.5*np.expm1(-2*optical_depth*b)/b
    den = .5*(1+e*e)+(k+s)*u
    r,t = s*u/den,e/den
    light = r+t*t/(1-r)
    return 255*np.where(light<=.0031308,12.92*light,1.055*light**(1/2.4)-.055)


def palette_for(scans, params):
    pigment = np.asarray(params["pigment"])
    opaque = np.array([linear(v) for v in pigment])
    density = -np.log((pigment/255+.02)/1.02)
    relative = (.02+density[0])/(.02+density.mean())
    # Retain the previous body-coat depth for red code 128 on white.
    native_mid = -np.log((128-pigment[0])/(255-pigment[0]))/(3.9*(.2+.8*relative**2))
    depths = np.geomspace(1e-6,100,8192)
    red = paper_code(depths,opaque[0])
    red_rate = np.interp(128,red[::-1],depths[::-1])/native_mid
    groups = []
    for rgb in scans:
        cells = []
        for low,high in zip(BINS[:-1],BINS[1:]):
            mask = (rgb[...,0]>=low)&(rgb[...,0]<high)
            if mask.sum()>=8:
                samples = rgb[mask]
                d = np.interp(samples[:,0],red[::-1],depths[::-1])
                cells.append((d,samples))
        if not cells:
            raise ValueError("no exposed midtone bins for this development stroke")
        groups.append(cells)
    rates = [red_rate]
    for band in (1,2):
        def loss(log_ratio):
            ratio = np.exp(log_ratio)
            return np.mean([np.mean([np.mean(abs(paper_code(d*ratio,opaque[band])-rgb[:,band]))
                                     for d,rgb in mark]) for mark in groups])
        lo,hi = -6.,6.
        for _ in range(4):
            grid = np.linspace(lo,hi,25)
            best = int(np.argmin([loss(q) for q in grid]))
            lo,hi = grid[max(0,best-1)],grid[min(len(grid)-1,best+1)]
        rates.append(red_rate*np.exp(grid[best]))
    entry = dict(load_color="#"+bytes(params["pigment"]).hex(),
                 absorption=(rates*(1-opaque)**2).tolist(), scattering=(2*np.asarray(rates)*opaque).tolist())
    palette = dict(format="bristle-finite-paint/1",basis="linear-sRGB",coefficient_unit="per native paint depth unit",
                   native_pair=PAIR, spectrum_to_linear_srgb=np.eye(3).tolist(),backings=dict(white=[1]*3,black=[0]*3),
                   paints={name:entry for name in PAIR})
    material = Material(palette,*PAIR)
    for depth in (0,.01,.1,1,10):
        native = material.rgb(material.coat([1]*3,1,depth))
        assert max(abs(np.array(list(native))-np.round(paper_code(np.array(rates)*depth,opaque))))<=1
    return palette,dict(band_rates=rates, anchor_red_code=128,native_depth_at_anchor=native_mid,
                        bins_per_development_mark=[len(g) for g in groups])


def midtones(rgb):
    values = []
    for lo,hi in zip(BINS[:-1],BINS[1:]):
        mask = (rgb[...,0]>=lo)&(rgb[...,0]<hi)
        values.append(dict(n=int(mask.sum()),median=np.median(rgb[mask],axis=0).tolist() if mask.sum()>=8 else None))
    return values


def compare(ref, observed):
    gaps = [np.abs(np.asarray(a["median"])-b["median"]) for a,b in zip(ref,observed)
            if a["median"] is not None and b["median"] is not None]
    return dict(matched_bins=len(gaps),mae=np.mean(gaps,axis=0).tolist() if gaps else None)


def main(archive):
    smudges.ARCHIVE = archive
    p = json.loads(OLD.read_text())
    with np.load(GROUND) as f:
        relief = f["plain_relief_um"]
    with experiment.archive() as z:
        source = np.asarray(smudges.read_image(z,p["group"]+".png","RGB"),dtype=float)
        params = fit(z,p,source)
        def mark_data(mark):
            doc,center,lengths,_,_,low = prepare_mark(z,p,params,mark,source)
            return doc,center,transects(center,lengths,params["width_px"]),low
        scans = [rgb_samples(source,mark_data(i)[2]) for i in p["development"]]
        palette,calibration = palette_for(scans,params)
        palette_path = OUT/"blue-film.json"
        save(palette_path,palette)
        plate = Image.new("RGB",(702,810),"#faf9f5")
        draw = ImageDraw.Draw(plate)
        font = lambda n: ImageFont.truetype(font_manager.findfont("DejaVu Sans"),n)
        draw.text((16,10),"Two views of the same deposited blue",font=font(24),fill="#192f34")
        for j,label in enumerate(("Oil scan","Level plane","Fitted color","Cotton","Fitted color")):
            draw.text((50+130*j,52),label,font=font(15),fill="#243b40")
        rows = []
        for i,mark in enumerate(MARKS):
            doc,center,sample,low = mark_data(mark)
            xy = (sample-low)*p["native_units_per_source_pixel"]*p["scale"]
            orig = rgb_samples(source,sample)
            ref = midtones(orig)
            row = dict(mark=mark,scan=ref,modes={})
            cx,cy = np.rint(center[-1]).astype(int)
            box = (cx-52,cy-52,cx+52,cy+52)
            y = 83+i*120
            draw.text((12,y+42),f"{mark:02}",font=font(15),fill="#243b40")
            plate.paste(Image.fromarray(source.astype("uint8")).crop(box),(50,y))
            for j,mode in enumerate(("level","cotton")):
                study = on_ground(gesture(doc,1,2),relief,mode)
                with Engine(study) as b:
                    optical = FilmView(b,palette_path,study["actions"])
                    for action in study["actions"]:
                        b.apply(action)
                    for k,(view,read) in enumerate((("native",b.pixels),("fitted",optical.pixels))):
                        w,h,rgb = read()
                        frame = Image.frombytes("RGB",(w,h),bytes(rgb))
                        samples = rgb_samples(np.array(frame,dtype=float),xy)
                        bins = midtones(samples)
                        row["modes"][mode+"_"+view] = dict(bins=bins,match=compare(ref,bins),
                            appearance=tracks(samples,params),mean_rgb=samples.mean(axis=(0,1)).tolist())
                        px = p["native_units_per_source_pixel"]*p["scale"]
                        patch = frame.transform((104,104),Image.Transform.AFFINE,
                            (px,0,(box[0]-low[0])*px,0,px,(box[1]-low[1])*px),Image.Resampling.BILINEAR)
                        plate.paste(patch,(50+130*(1+2*j+k),y))
            rows.append(row)
    save(OUT/"color.json",dict(kernel=NATIVE_ID,development=p["development"],calibration=calibration,
                               bin_edges=BINS.tolist(),rows=rows))
    plate.save(OUT/"Color-and-tracks.png")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive",type=Path)
    main(parser.parse_args().archive)
