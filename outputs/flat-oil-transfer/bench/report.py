"""Summarize the crossed load/pressure trials and render the two matched specimens."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import zipfile

import numpy as np
from PIL import Image, ImageDraw

from swipes import Engine, NATIVE_ID, ROOT, Swipe, png, save_json, smudges
from plates import BG, INK, MUTED, RULE, font, panel, registered_crop, specimen_geometry, write


def collect(factor_dir, evidence):
    rows = []
    for path in sorted(factor_dir.glob("swipe-*-1x-*-*-render.json")):
        row = json.loads(path.read_text())
        assert row["kernel"] == NATIVE_ID and row["scale"] == 1
        flow = row.pop("flow")
        row.update(flow_steps=flow["steps"], limited_donors=flow["limited_donors"],
                   gross_face_volume=flow["volume_across_faces"],
                   absolute_width_error=abs(row["observed_width"]-row["width"]))
        rows.append(row)
    keys = {(row["mark"], row["load"], row["pressure"]) for row in rows}
    assert len(keys) == len(rows) == 48
    assert keys == {(m,l,p) for m in range(12) for l in (.30,.85) for p in (.50,.85)}
    with (evidence / "pressure-and-load.csv").open("w", newline="") as stream:
        table = csv.DictWriter(stream, fieldnames=list(rows[0]))
        table.writeheader()
        table.writerows(rows)
    groups = []
    for l in (.85,.30):
        for p in (.85,.50):
            g = [r for r in rows if r["load"] == l and r["pressure"] == p]
            result = dict(source_load=l, receiver_pressure=p)
            for name in ("source_error","near_error","absolute_width_error"):
                result["mean_"+name] = float(np.mean([r[name] for r in g]))
            result["marks"] = len(g)
            groups.append(result)
    resolutions = []
    width_checks = []
    for m in (8,4):
        for scale in (1,2,4):
            trial = json.loads((evidence / f"swipe-{m:02d}-{scale}x-0.85-0.85-trace.json").read_text())
            assert trial["kernel"] == NATIVE_ID
            rec = {k:trial[k] for k in ("mark","scale","width","observed_width","extra_samples","missed_samples",
                                         "observed_blue","observed_clear","near_error","source_error")}
            trace = trial["trace"]
            rec.update(hairs=trace["hairs"], events=trace["events"],
                       exit={k:v for k,v in next(s for s in trace["stations"] if s["target_bw"]==0).items()
                             if k in ("actual_bw","ms","pressed","bridge_only","pressed_center_span_bw")})
            for region, data in trace["areas"].items():
                kinds = np.array(data["gross_donor_by_kind_group"])[1:]
                total = kinds.sum()
                bands = kinds.sum(axis=0)/total
                rec[region] = dict(gross_sampled_donor=float(total), bristle_root_shares=bands.tolist(),
                                   center_three_fifths=float(bands[1:4].sum()),
                                   share_by_process=dict(zip(trace["kinds"][1:], (kinds.sum(axis=1)/total).tolist())))
            if scale == 1:
                ordinary = next(r for r in rows if r["mark"]==m and r["load"]==r["pressure"]==.85)
                assert ordinary["rgb_sha256"] == trial["rgb_sha256"] and ordinary["width"] == trial["width"]
            resolutions.append(rec)
        for l,p in ((.85,.85),(.85,.5),(.3,.85),(.3,.5)):
            row = next(r for r in rows if (r["mark"],r["load"],r["pressure"])==(m,l,p))
            width_checks.append({k:row[k] for k in ("mark","load","pressure","width","observed_width","near_error",
                                                      "source_error","extra_samples","missed_samples","flow_steps",
                                                      "limited_donors","end_time_s","paint_balance_error")})
    result = dict(kernel=NATIVE_ID, cutoff=.12, downstream_range_brush_widths=[.125,1],
                  pressure_load=groups, selected_trials=width_checks, traced_replays=resolutions)
    save_json(evidence / "summary.json", result)
    return result


def bands(image, x, y, width, height, fractions):
    draw = ImageDraw.Draw(image)
    for tick in (0,.5,1):
        level = y + int((1-tick)*height)
        draw.line((x,level,x+width,level),fill=RULE,width=1)
    series = ("Left","2","Center","4","Right")
    for i,(label,fraction) in enumerate(zip(series,fractions)):
        mid = x + round((i+.5)*width/5)
        bottom = y+height
        top = bottom-round(height*fraction)
        color = "#33549b" if i in (0,4) else "#678fba"
        if top < bottom:
            draw.rectangle((mid-21,top,mid+21,bottom-1),fill=color)
        value = "<1%" if 0 < fraction < .01 else f"{fraction:.0%}"
        for text, ordinate, size in ((value,top-24,17),(label,bottom+8,16)):
            draw.text((mid,ordinate),text,anchor="mt",font=font(size),fill=INK)


def make_figure(archive, summary, out):
    width = 1524
    im = Image.new("RGB",(width,860),BG)
    cols = (30,528,1044)
    write(im,(30,24),"Where the brush leaves extra blue",49,True)
    write(im,(30,91),"Real oil swipes and native replays aligned at the point where the receiving brush clears the blue stripe.",23,color=MUTED)
    for x,title in zip(cols,("Scanned oil  ·  RealBrush","Headless engine  ·  1×","Which bristles left the paint?")):
        write(im,(x,143),title,25,True)
    for j,(m,name) in enumerate(((8,"Weak swipe"),(4,"Strong swipe"))):
        row = next(r for r in summary["traced_replays"] if r["mark"]==m and r["scale"]==1)
        swipe = Swipe(archive,m)
        real = smudges.read_image(archive,smudges.FOLDER+f"smudge{m}.png","RGB").resize(swipe.size,Image.Resampling.LANCZOS)
        gesture = swipe.gesture(1)
        with Engine(gesture) as engine:
            for action in gesture["actions"]:
                engine.apply(action)
            full = png(engine.pixels())
            exact = json.loads((out / f"evidence/current/swipe-{m:02d}-1x-0.85-0.85-trace.json").read_text())
            assert hashlib.sha256(full).hexdigest() == exact["rgb_sha256"]
            sim = Image.fromarray(smudges.raster(engine,swipe.rect,1).astype(np.uint8))
        geom = specimen_geometry(archive,m,swipe.size)
        y = 194 + 307*j
        write(im,(30,y),f"{name}  ·  mark {m:02d}",21,True)
        top, w, h = y+36, 474, 181
        xr = (-.46,2.06)
        for x,pic in zip(cols[:2],(real,sim)):
            panel(im,registered_crop(pic,*geom,(w,h),xr),(x,top))
            marker = round(x-w*xr[0]/(xr[1]-xr[0]))
            ImageDraw.Draw(im).line((marker,top+h,marker,top+h+8),fill=INK,width=2)
        write(im,(cols[0],top+h+19),f"Visible width   {row['observed_width']:.2f} brush widths",20)
        write(im,(cols[1],top+h+19),f"Visible width   {row['width']:.2f} brush widths",20)
        clear = row["scan_clear"]
        bands(im,cols[2],top+4,436,132,clear["bristle_root_shares"])
        location = "middle three fifths" if m==8 else "two outer fifths"
        share = clear["center_three_fifths"] if m==8 else 1-clear["center_three_fifths"]
        write(im,(cols[2],top+h+19),f"{share:.1%} from the {location}",21,True)
    draw = ImageDraw.Draw(im)
    draw.line((30,784,width-30,784),fill=RULE,width=2)
    write(im,(30,803),"Bars show shares of simulated donor deposited where the scan is below 12% contrast, ⅛ to 1 brush width past the stripe.",19,color=MUTED)
    write(im,(30,830),"The tick marks the stripe exit. The photographs give visible color. Paint quantities and bristle identities come from the engine.",17,color=MUTED)
    im.save(out / "Bristles-after-pickup.png")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("factor_dir", type=Path)
    parser.add_argument("--output", type=Path, default=ROOT)
    args = parser.parse_args()
    evidence = args.output / "evidence/current"
    summary = collect(args.factor_dir,evidence)
    if hashlib.sha256(smudges.ARCHIVE.read_bytes()).hexdigest() != smudges.EXPECTED_ARCHIVE:
        raise ValueError("unexpected RealBrush archive")
    with zipfile.ZipFile(smudges.ARCHIVE) as archive:
        make_figure(archive,summary,args.output)
