"""Compare oil track continuity with matched geometric ground substitutions."""
import argparse
import base64
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from matplotlib import font_manager
from lift_inputs import EVENT, Engine, NATIVE_ID, OLD, ROOT, TRANSFER_KINDS, experiment, fit, gesture, prepare_mark, rgb_samples, save, smudges

OUT = ROOT / "outputs/paint-physics/evidence/track-ground"
GROUND = ROOT / "outputs/flat-oil-ground/evidence/cotton-grounds.npz"
MARKS = (5, 10, 16, 4, 6, 8)
MODES = ("procedural", "level", "cotton", "turned")


def on_ground(doc, relief, mode):
    if mode == "procedural":
        return doc
    # Four 50 µm source samples per material unit. Reflect the measured
    # patch at its boundaries to extend it across the whole simulated pull.
    canvas = doc["canvas"]
    scale = canvas.get("pixels_per_unit", 1)
    rows, cols = (4 * canvas[key] // scale for key in ("height", "width"))
    source = np.rot90(relief) if mode == "turned" else relief
    raster = np.pad(source, ((0, max(0, rows-source.shape[0])), (0, max(0, cols-source.shape[1]))),
                    mode="symmetric")[:rows,:cols]
    if mode == "level":
        raster = np.zeros_like(raster)
    ground = dict(sample_id="plain cotton relief / "+mode, height=rows, width=cols,
                  pitch_mm=[.05,.05], mm_per_unit=.2, datum_um=0, full_indent_um=500,
                  paint_unit_um=40, contact_sampling="source_area",
                  height_um_f32le=base64.b64encode(raster.astype("<f4").tobytes()).decode())
    return dict(doc, canvas=dict(canvas, ground_map=ground))


def transects(center, lengths, width):
    # Uniform spacing in ORIGINAL scan pixels along each axis. The outer
    # columns keep pale margins inside the observation window on narrow lifts.
    s = np.arange(np.ceil(lengths[-1]-width), np.floor(lengths[-1])+1.)
    axis = np.column_stack([np.interp(s,lengths,c) for c in center.T])
    dx,dy = np.gradient(axis, axis=0).T
    normal = np.column_stack((-dy,dx))/np.hypot(dx,dy)[:,None]
    return axis[:,None,:]+normal[:,None,:]*np.arange(-int(width*.6),int(width*.6)+1)[None,:,None]


def runs(mask):
    edges = np.diff(np.pad(mask.astype(int),((0,0),(1,1))),axis=1)
    starts = np.argwhere(edges == 1)
    stops = np.argwhere(edges == -1)
    assert np.array_equal(starts[:,0],stops[:,0])
    return (stops[:,1]-starts[:,1]).tolist()


def tracks(rgb, params):
    paper = np.array(params["paper"])
    contrast = np.max(abs(rgb-paper),axis=-1)/np.max(abs(paper-params["pigment"]))
    out = {}
    for limit in (.4,.65,.85):
        mask = contrast >= limit
        across = runs(mask)
        along = runs(mask.T)
        out[str(limit)] = dict(area=float(mask.mean()), groups_per_transect=len(across)/len(mask),
                              width_px=float(np.mean(across)) if across else None,
                              length_px=float(np.mean(along)) if along else None)
    return out


def trial(doc, xy, params):
    volume = np.zeros(len(TRANSFER_KINDS))
    terminal = np.zeros_like(volume)
    end_ms = doc["actions"][-1]["points"][-1][0]
    ix,iy = np.floor(xy).astype(int).transpose(2,0,1)
    width,height = (doc["canvas"][key] for key in ("width","height"))
    pixels = np.unique((iy*width+ix).ravel())
    lookup = np.full(width*height,-1,dtype=int)
    lookup[pixels] = np.arange(len(pixels))
    local = np.zeros((len(TRANSFER_KINDS),len(pixels)))
    def events(data):
        ev = np.frombuffer(data, dtype=EVENT)
        cell = lookup[ev["y"]*width+ev["x"]]
        inside = cell>=0
        np.add.at(local,(ev["kind"][inside],cell[inside]),ev["volume"][inside])
        for accumulator, subset in ((volume,ev),(terminal,ev[ev["ms"]>=.91*end_ms])):
            accumulator += np.bincount(subset["kind"], weights=subset["volume"], minlength=len(volume))
    with Engine(doc) as brush:
        brush.apply(doc["actions"][0])
        brush.apply(doc["actions"][1], transfer_sink=events)
        w,h,raw = brush.pixels()
        frame = Image.frombytes("RGB",(w,h),raw)
        stats = brush.stats()
        np.testing.assert_allclose(volume[1:].sum(), stats["last_stroke"]["deposited"], rtol=1e-5)
        assert abs(stats["balance_error"]) < stats["supplied"]*4e-6
        photo = np.asarray(frame,dtype=float).reshape(-1,3)[pixels]
        contrast = np.max(abs(photo-params["paper"]),axis=1)/max(abs(np.array(params["paper"])-params["pigment"]))
        attribution = {}
        for name,mask in (("pale",contrast<.12),("intermediate",(contrast>=.12)&(contrast<.65)),
                          ("strong",contrast>=.65)):
            attribution[name] = dict(cells=int(mask.sum()), gross_volumes=dict(zip(TRANSFER_KINDS,
                                     local[:,mask].sum(axis=1).tolist())))
        depth = np.array(brush.surface("amount")).reshape(h,w)[iy,ix]
        receipt = dict(spatial_transfer=attribution,appearance=tracks(rgb_samples(np.asarray(frame,dtype=float),xy),params),
                       bare=float((depth==0).mean()),mean_depth=float(depth.mean()),
                       supplied=stats["supplied"],balance_error=stats["balance_error"],
                       final_time_window_volume=dict(zip(TRANSFER_KINDS,terminal.tolist())))
        if "ground_map" in doc["canvas"] and np.any(depth):
            height = np.array(brush.surface("ground_um")).reshape(h,w)[iy,ix]
            low,high = np.percentile(height,[25,75])
            if low<high:
                receipt.update(low_quartile_bare=float((depth[height<=low]==0).mean()),
                               high_quartile_bare=float((depth[height>=high]==0).mean()))
    return receipt,frame


def main(archive):
    protocol = json.loads(OLD.read_text())
    smudges.ARCHIVE = archive
    with np.load(GROUND) as f:
        relief = f["plain_relief_um"]
    summary = []
    columns = ("Oil scan", "Procedural", "Level plane", "Cotton", "Turned 90°")
    plate = Image.new("RGB",(702,810),"#faf9f5")
    draw = ImageDraw.Draw(plate)
    font = lambda n: ImageFont.truetype(font_manager.findfont("DejaVu Sans"),n)
    draw.text((16,10),"Oil tracks through the last brush width",font=font(23),fill="#192f34")
    for j,label in enumerate(columns):
        draw.text((50+j*130,52),label,font=font(15),fill="#243b40")
    with experiment.archive() as z:
        sheet = np.asarray(smudges.read_image(z,protocol["group"]+".png","RGB"),dtype=float)
        params = fit(z,protocol,sheet)
        scan = Image.fromarray(sheet.astype("uint8"))
        for row,mark in enumerate(MARKS):
            for scale in ((4,2,1) if mark==5 else (4,)):
                base,center,lengths,_,_,low = prepare_mark(z,dict(protocol,scale=scale),params,mark,sheet)
                base = gesture(base,1,2)
                sample = transects(center,lengths,params["width_px"])
                ref = tracks(rgb_samples(sheet,sample),params)
                pixel = protocol["native_units_per_source_pixel"]*scale
                cx,cy = np.rint(center[-1]).astype(int)
                box = (cx-52,cy-52,cx+52,cy+52)
                y = 83+row*120
                draw.text((12,y+42),f"{mark:02}",font=font(15),fill="#243b40")
                plate.paste(scan.crop(box),(50,y))
                modes = {}
                for j,mode in enumerate(MODES,1):
                    doc = on_ground(base,relief,mode)
                    modes[mode],frame = trial(doc,(sample-low)*pixel,params)
                    if scale==4:
                        patch = frame.transform((104,104),Image.Transform.AFFINE,
                            (pixel,0,(box[0]-low[0])*pixel,0,pixel,(box[1]-low[1])*pixel),Image.Resampling.BILINEAR)
                        plate.paste(patch,(50+j*130,y))
                        if mark==6 and mode=="cotton":
                            save(OUT/"cotton-lift.json",doc)
                summary.append(dict(mark=mark,scale=scale,scan=ref,modes=modes))
    save(OUT/"tracks.json",dict(kernel=NATIVE_ID,archive_sha256=experiment.sha(archive),
         relief_sha256=hashlib.sha256(GROUND.read_bytes()).hexdigest(),parameters=params,rows=summary))
    plate.save(OUT/"Track-endings.png")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive",type=Path)
    main(parser.parse_args().archive)
