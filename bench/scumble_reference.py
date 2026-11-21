"""Test a dried lead-white thickness series and an ochre tint on measured card backings."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from delft_film import rgb_samples
from flick_optics import MODES, coat, display, fit, records
from scumble_color import diffuse
from support_handoff import surface
from wet_tile import Engine, ROOT, save
from wiped_pass import AREA, WINDOW
from azurite_films import CHART_SHA, PDF_SHA, checked_pixels, segments
from backing_probe import layer, over

OUT = ROOT / "outputs/paint-physics/evidence/scumble-reference"
PREVIOUS = OUT.parent / "feed-retention"
DEPTH = np.array([85., 110., 172., 214., 303.])
WAVE = [500, 550, 600]


def reflectance(pixels, half_width, threshold):
    gray = pixels.mean(axis=2)
    tick = gray < 160
    xt = [185 + g.mean() for g in segments(tick[872, 185:1120])]
    yt = [140 + g.mean() for g in segments(tick[140:893, 195])]
    xfit = np.polyfit([450, 500, 550, 600, 650], xt, 1)
    yfit = np.polyfit(yt, [.8, .6, .4, .2, 0.], 1)
    result = []
    for nm in WAVE:
        x = round(np.polyval(xfit, nm))
        ink = gray[180:525, x-half_width:x+half_width+1] < threshold
        groups = segments(ink.sum(axis=1) >= 2)
        assert len(groups) == 5, (nm, len(groups))
        centers = [180 + np.average(g, weights=ink[g].sum(axis=1)) for g in reversed(groups)]
        result.append(np.polyval(yfit, centers))
    return np.array(result)


def predict_thickness(measured):
    # Treat the measured first coat as the backing. Fit only the third
    # and fifth coats. This avoids assigning a spectrum to the glass.
    extra = DEPTH - DEPTH[0]
    k = np.geomspace(.00003, .03, 320)[:, None, None]
    s = np.geomspace(.0003, .3, 320)[None, :, None]
    model = over(*layer(k, s, extra), measured[0])
    error = np.sum((model[:, :, [2, 4]] - measured[[2, 4]])**2, axis=2)
    i, j = np.unravel_index(error.argmin(), error.shape)
    return dict(k_per_um=float(k[i, 0, 0]), s_per_um=float(s[0, j, 0]),
                predicted=model[i, j].tolist(), measured=measured.tolist(),
                linear_interpolation=np.interp(DEPTH, DEPTH[[0,2,4]], measured[[0,2,4]]).tolist())


def measured_tint():
    wave, samples, _ = records()
    data = rgb_samples(wave, samples)["French Ochre 40030", .33]
    g, seen = ({side:display(fields[k]) for side, fields in data.items()} for k in ("card", "paint"))
    train = [(1., g["white"], seen["white"], np.ones(3, bool)),
             (1., g["black"], seen["black"], np.array([False, True, False]))]
    rows = {}
    for mode in MODES:
        opaque, path, err = fit(train, mode)
        pred = coat(mode, g["black"], opaque, path)
        rows[mode] = dict(opaque=opaque.tolist(), path=float(path), train_norm_code=float(255*err),
                          dark_prediction=(255*pred).tolist(),
                          dark_held_abs_error=(255*abs(pred-seen["black"])[[0,2]]).tolist())
    cards = {}
    for side, fields in data.items():
        spread = fields["paint_scatter"]
        low = display(np.maximum(0., fields["paint"]-spread))
        high = display(fields["paint"]+spread)
        cards[side] = dict(unpainted=(255*g[side]).tolist(), coated=(255*seen[side]).tolist(),
                           approx_spatial_halfwidth_code=(127.5*(high-low)).tolist())
    return rows, cards


def stroke(rows):
    study = json.loads((PREVIOUS/"wiped-on-set.json").read_text())
    with Engine(study) as brush:
        for action in study["actions"][:-1]:
            brush.apply(action)
        brown = diffuse(brush)/255.
        brush.apply(study["actions"][-1])
        dose = surface(brush,"tracer",AREA).astype(float)
    archived = json.loads((PREVIOUS/"scumble-color.json").read_text())
    assert hashlib.sha256(dose.tobytes()).hexdigest() == archived["new_pigment_sha256"]
    assert hashlib.sha256(np.uint8(np.rint(brown*255)).tobytes()).hexdigest() == archived["prepared_sha256"]
    scale = study["canvas"]["ground_map"]["paint_unit_um"]
    plate = Image.new("RGB", (3*273, 185), "#faf8f4")
    draw = ImageDraw.Draw(plate)
    images = {}
    for col, (name, row) in enumerate(rows.items()):
        # The wet stroke's local depth divided by the card's nominal gap
        # is a sensitivity assumption. The actual dried card depth is unknown.
        results = []
        for gap in (100, 200, 400):
            rgb = coat(name, brown, np.array(row["opaque"]), row["path"]*dose[:,:,None]*scale/gap)
            codes = np.uint8(np.rint(np.clip(rgb,0,1)*255))
            buf = codes[WINDOW].astype(int)
            marked = dose[WINDOW] > 0
            blue = (buf[:,:,2]>buf[:,:,0]+5)&(buf[:,:,2]>buf[:,:,1]+5)
            results.append(dict(assumed_reference_um=gap,blue_dominant=int((blue&marked).sum()),
                                median_rgb=np.median(buf[marked],axis=0).tolist()))
            if gap == 200:
                im = Image.fromarray(codes)
                x = col*273+4
                draw.text((x,5),name,fill="black")
                plate.paste(im.crop((0,65,260,145)), (x,26))
                plate.paste(im.crop((82,85,151,114)).resize((138,58),Image.Resampling.NEAREST),(x,115))
        images[name] = results
    plate.save(OUT/"Ochre-over-brown.png")
    return images


def main(pdf):
    OUT.mkdir(parents=True,exist_ok=True)
    pixels = checked_pixels(pdf)
    bands = reflectance(pixels, 16, 216)
    alternate = reflectance(pixels, 14, 224)
    rows = [dict(wavelength_nm=w, **predict_thickness(b)) for w,b in zip(WAVE,bands)]
    tint, cards = measured_tint()
    save(OUT/"comparison.json",dict(lead_white=dict(source="https://doi.org/10.3390/coatings12050601",
        pdf_sha256=PDF_SHA, figure_jpeg_sha256=CHART_SHA, panel="2A", table=2, depth_um=DEPTH.tolist(),
        depth_uncertainty_um=[1,1,2,1,1], fit_depth_um=[172,303], held_depth_um=[110,214],
        seed_depth_um=85, digitization_max_difference=float(np.max(abs(bands-alternate))), bands=rows),
        ochre=dict(source="https://github.com/rubenwiersma/painting_tools", capture=861,
        paint="French Ochre 40030, 0.33 fraction with titanium white", cards=cards, predictions=tint,
        held_channels_on_black=["red","blue"], stroke=stroke(tint))))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf",type=Path)
    main(parser.parse_args().pdf)
