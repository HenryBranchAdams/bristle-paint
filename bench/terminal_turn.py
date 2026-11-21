"""Compare a flat finishing broadside or rotating either way during the last brush width."""
import argparse
import ctypes as ct
import json
from pathlib import Path

import numpy as np
from matplotlib import font_manager
from PIL import Image, ImageDraw, ImageFont

from brush_exchange import trial_library
from ferrule_turn import ribs, source_image
from lift_inputs import HAIR_FIELDS
from orientation import turn_lift_stroke
from track_ground import (Engine, GROUND, OLD, ROOT, experiment, fit, gesture, on_ground,
                          prepare_mark, rgb_samples, save, smudges, transects)
from engine import NATIVE_ID

OUT = ROOT / "outputs/paint-physics/evidence/terminal-turn"


def appearance(rgb, valid, paper, contrast_range):
    contrast = np.max(np.abs(rgb-paper), axis=2) / contrast_range
    visible = valid & (contrast >= .25)
    # Include empty rows as zero; exclude stations with no source coverage.
    columns = np.arange(valid.shape[1])
    breadth = np.where(visible.any(axis=1),
                       np.max(np.where(visible, columns, -1), axis=1)
                       - np.min(np.where(visible, columns, len(columns)), axis=1) + 1, 0)
    dark = valid & (contrast >= .65)
    starts = dark & ~np.pad(dark[:,:-1], ((0,0),(1,0)))
    quarters = []
    for stations in np.array_split(np.arange(len(breadth)),4):
        count = valid[stations].any(axis=1).sum()
        if count == 0:
            quarters.append(None)
            continue
        runs = starts[stations].sum()
        quarters.append(dict(span_px=float(breadth[stations].sum()/count),
                             dark_runs_per_transect=float(runs/count),
                             dark_run_width_px=float(dark[stations].sum()/runs) if runs else None))
    return dict(quarters=quarters,span_px=float(breadth[valid.any(axis=1)].mean()),
                dark=float((contrast[valid] >= .65).mean()),
                pale=float((contrast[valid] < .12).mean()))


def run(doc, degrees):
    load, stroke = doc["actions"]
    stroke, _ = turn_lift_stroke(stroke, doc, 1, degrees)
    brush_width = doc["brushes"]["flat"]
    points = np.asarray(stroke["points"])
    length = np.r_[0., np.cumsum(np.linalg.norm(np.diff(points[:,1:3], axis=0), axis=1))]
    traces = []
    def observe(ms):
        remaining = (length[-1]-np.interp(ms, points[:,0], length)) / brush_width
        if remaining > 1:
            return
        j = max(1, min(len(points)-1, np.searchsorted(points[:,0], ms)))
        tangent = points[j,1:3]-points[j-1,1:3]
        if not np.any(tangent):
            return
        normal = np.array([-tangent[1], tangent[0]]) / np.linalg.norm(tangent)
        hairs = np.asarray(brush.hair_states("flat")).reshape(-1, len(HAIR_FIELDS))
        pressed = hairs[hairs[:,4] == 1]
        feet = pressed[:,2:4] @ normal
        width = 0.
        if len(feet):
            width = np.max(feet+pressed[:,5])-np.min(feet-pressed[:,5])
        traces.append(dict(remaining_widths=float(remaining), pressed=len(feet),
                           pressed_widths=float(width/brush_width)))
    with Engine(doc) as brush:
        brush.apply(load)
        brush.apply(stroke, observer=observe, interval_ms=2)
        w,h,raw = brush.pixels()
        stats = brush.stats()
        # Identical fixed pose on fresh ground inside the untouched corner.
        # A stationary print measures the imprint before further sliding.
        x,y = brush_width*.61, brush_width*.61
        landing = dict(op="stroke",brush="flat",points=[[0,x,y,.48,0],[60,x,y,.48,0]])
        pad = int(np.ceil(brush_width*.6))
        crop = (int(x)-pad+1,int(y)-pad+1,2*pad-1,2*pad-1)
        before = np.array(brush.surface("amount", crop))
        assert not before.any()
        brush.apply(landing)
        after = np.array(brush.surface("amount",crop)).reshape(crop[3],crop[2])
        touch = brush.stats()
        np.testing.assert_allclose(after.sum()/doc["canvas"]["pixels_per_unit"]**2,
                                   touch["tracer"]["last_deposited"]-touch["tracer"]["last_picked_up"],rtol=2e-5)
        assert abs(touch["balance_error"]) < 4e-6*touch["supplied"]
        q = after.sum()
        across = np.arange(crop[2])+crop[0]+.5-x
        receipt = dict(trace=traces, whole_stroke_deposit=stats["last_stroke"]["deposited"],
                       landing=landing, landing_volume=float(after.sum(dtype=float)/doc["canvas"]["pixels_per_unit"]**2),
                       landing_centroid_widths=float(after.sum(axis=0)@across / (q*brush_width)) if q else None,
                       balance_error=touch["balance_error"])
    return Image.frombytes("RGB",(w,h),raw), receipt, stroke


def crossing_datums(doc, upper, uniform):
    # Copy the entire wet brush onto pristine receivers at the same clock.
    # The two diagonal exchanges must reproduce the original same-canvas prints.
    results = []
    with trial_library() as lib:
        transfer = lib.trial_import_receiver
        transfer.argtypes = [ct.c_void_p, ct.c_void_p, ct.c_int]
        transfer.restype = ct.c_int
        for pull in (0, upper):
            canvas = doc["canvas"]
            def at_height(datum):
                return dict(doc,canvas=dict(canvas,ground_map=dict(canvas["ground_map"],datum_um=datum)))
            with Engine(at_height(pull)) as loaded:
                for action in doc["actions"]:
                    loaded.apply(action)
                stores = loaded.brush_inventory("flat")
                for print_height in (0,upper):
                    with Engine(at_height(print_height)) as printer:
                        assert transfer(printer.handle,loaded.handle,printer.brushes["flat"])
                        assert stores == printer.brush_inventory("flat")
                        printer.apply(uniform[pull]["landing"])
                        stats = printer.stats()
                        net = printer.canvas_amount()
                        assert abs(stats["balance_error"]) < 4e-6*stats["supplied"]
                        if pull == print_height:
                            np.testing.assert_allclose(net,uniform[pull]["landing_volume"],rtol=2e-5)
                        results.append(dict(pull_datum_um=pull,receiver_datum_um=print_height,
                                            landing_volume=net,balance_error=stats["balance_error"]))
    return results


def registered_end(z,group,mark,sheet,scan,center,lengths,params):
    pts = ribs(z,group,mark)
    src = pts[:,:3].reshape(-1,2)*[sheet.shape[1],sheet.shape[0]]
    dst = pts[:,3:].reshape(-1,2)*scan.size
    transform = np.linalg.lstsq(np.c_[src,np.ones(len(src))],dst,rcond=None)[0]
    xy = transects(center,lengths,params["width_px"])
    mapped = xy@transform[:2]+transform[-1]
    valid = ((mapped[...,0]>=0)&(mapped[...,0]<scan.width-1)
            &(mapped[...,1]>=0)&(mapped[...,1]<scan.height-1))
    ref = rgb_samples(np.asarray(scan,dtype=float),mapped)
    valid &= np.isfinite(ref).all(axis=2)
    return xy,ref,valid,transform


def main(archive, series):
    protocol = json.loads(OLD.read_text())
    protocol["group"] = f"Dataset/shape/{series}/{series}"
    destination = OUT/series
    marks = (4,9,14) if series=="oil2" else (4,19,34)
    smudges.ARCHIVE = archive
    with np.load(GROUND) as maps:
        relief = maps["plain_relief_um"]
    destination.mkdir(exist_ok=True,parents=True)
    plate = Image.new("RGB",(738,451),"white")
    draw = ImageDraw.Draw(plate)
    font = lambda size: ImageFont.truetype(font_manager.findfont("DejaVu Sans"),size)
    draw.text((12,6),"Turning the flat as it lifts",fill="#183038",font=font(22))
    labels = ("Real oil","Broadside","−90° turn","+90° turn","Raised datum")
    for i,label in enumerate(labels):
        draw.text((40+138*i,40),label,fill="#183038",font=font(15))
    rows = []
    with experiment.archive() as z:
        group = protocol["group"]
        sheet = np.asarray(smudges.read_image(z,group+".png","RGB"),dtype=float)
        params = fit(z,protocol,sheet)
        paper = np.asarray(params["paper"])
        contrast = max(abs(paper-params["pigment"]))
        for idx,mark in enumerate(marks):
            base,center,lengths,_,_,low = prepare_mark(z,protocol,params,mark,sheet)
            doc = on_ground(gesture(base,1,2),relief,"cotton")
            scale = protocol["scale"]*protocol["native_units_per_source_pixel"]
            scan = source_image(z,group,mark)
            xy,ref,valid,transform = registered_end(z,group,mark,sheet,scan,center,lengths,params)
            left,top = np.floor(center[-1]@transform[:2]+transform[-1]-60).astype(int)
            tile = Image.new("RGB",(120,120),tuple(params["paper"]))
            tile.paste(scan,(-left,-top))
            y = 62+128*idx
            plate.paste(tile,(40,y))
            draw.text((7,y+48),f"{mark:02}",fill="#183038",font=font(15))
            obs = appearance(ref,valid,paper,contrast)
            row = dict(mark=mark,valid_samples=int(valid.sum()),scan=obs,trials=[])
            inv = np.linalg.inv(np.vstack([transform.T,[0,0,1]]))
            translate = inv[:2,:2]@[left,top]+inv[:2,2]-low
            matrix = scale*np.column_stack([inv[:2,:2],translate])
            for i,angle in enumerate((0,-90,90),1):
                frame,receipt,stroke = run(doc,angle)
                rgb = rgb_samples(np.asarray(frame,dtype=float),(xy-low)*scale)
                assert np.isfinite(rgb[valid]).all()
                rendered = appearance(rgb,valid,paper,contrast)
                row["trials"].append(dict(degrees=angle,appearance=rendered,**receipt))
                plate.paste(frame.transform((120,120),Image.Transform.AFFINE,matrix.ravel(),
                                            Image.Resampling.BILINEAR,fillcolor=tuple(params["paper"])),
                            (40+138*i,y))
                if idx==1 or angle==0:
                    level = on_ground(gesture(base,1,2),relief,"level")
                    ground = doc["canvas"]["ground_map"]
                    upper = dict(ground,datum_um=float(np.quantile(relief,.95)))
                    high_zero = dict(doc,canvas=dict(doc["canvas"],ground_map=upper))
                    for label,alternative in (("level_ground",level),("upper_datum",high_zero)):
                        if label=="level_ground" and idx!=1:
                            continue
                        control_frame,control,_ = run(alternative,angle)
                        if label=="upper_datum" and angle==0:
                            plate.paste(control_frame.transform((120,120),Image.Transform.AFFINE,matrix.ravel(),
                                        Image.Resampling.BILINEAR,fillcolor=tuple(params["paper"])),(592,y))
                        pixels = rgb_samples(np.asarray(control_frame,dtype=float),(xy-low)*scale)
                        row["trials"][-1][label] = dict(
                            datum_um=alternative["canvas"]["ground_map"]["datum_um"],
                            appearance=appearance(pixels,valid,paper,contrast), **control)
                if mark==9 and angle==-90:
                    save(destination/"turned-09.json",dict(doc,actions=[doc["actions"][0],stroke,receipt["landing"]]))
            if idx==1:
                broad = row["trials"][0]
                high = broad["upper_datum"]
                row["crossed_datums"] = crossing_datums(doc,high["datum_um"],{0:broad,high["datum_um"]:high})
            rows.append(row)
    plate.save(destination/"Turn-at-lift.png")
    save(destination/"measurements.json",dict(group=group,kernel=NATIVE_ID,archive_sha256=experiment.sha(archive),
                                      parameters=params,material_scale=protocol["scale"],rows=rows))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive",type=Path)
    parser.add_argument("--series",choices=("oil2","oil0"),default="oil2")
    args=parser.parse_args()
    main(args.archive,args.series)
