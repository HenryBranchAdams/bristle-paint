"""Change only withdrawal rotation using the visible shaft's change of direction."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from filmed_paths import MARKS, frame, landmarks, movie, observe, setup
from flick_registration import FOURTH, OUT as REGISTERED
from flick_sections import OUT, band, rms
from flick_track_duration import contributions, traced_deposits
from flick_surface import compare
from pressed_flank_surface import CROP, PATCHES
from lift_gesture_replay import receiver_actions
from pressed_flank import path
from support_handoff import check_ledger
from wet_tile import Engine, NATIVE_ID, save


def angle_edit(stroke, begin, end, times, angles, direction):
    anchor = np.interp(begin, times, angles)
    points = []
    for t, x, y, pressure, angle in stroke["points"]:
        delta = np.interp(np.clip(t, begin, end), times, angles) - anchor
        points.append([t, x, y, pressure, float(angle + direction * delta)])
    return dict(stroke, points=points)


def registered_profile(signal, sections, slide):
    a, _, b = sections
    lo = max(a["x0"], int(np.ceil(b["x0"]-slide+2)))
    hi = min(a["x1"], int(np.floor(b["x1"]-1-slide-2))+1)
    x = np.arange(lo, hi)
    u = band(signal[a["y"], a["x0"]:a["x1"]])[x-a["x0"]]
    v = band(signal[b["y"], b["x0"]:b["x1"]])
    return float(np.corrcoef(u, np.interp(x+slide, np.arange(b["x0"], b["x1"]), v))[0, 1])


def replay(starter, stroke, phys, track):
    with Engine(starter) as brush:
        _, _, _, axis, observed, valid, peak, score = phys
        h, w = observed.shape
        crop = (0, 0, w, h)
        bare = np.frombuffer(brush.pixels(crop)[2], np.uint8).reshape(h,w,3).astype(float)
        brush.apply(dict(starter["actions"][3], amount=.86, tracer=1, color="#dfc2b3"))
        measured = {}
        if track:
            events, crossings = traced_deposits(brush, stroke)
            pairs = contributions(events, crossings)["overlap"]
            measured = next(p for p in pairs if (p["y0"],p["y1"]) == (75,105))
        else:
            brush.apply(stroke)
        image = Image.frombytes("RGB", (w,h), brush.pixels(crop)[2])
        signal = (np.asarray(image)-bare) @ axis / (axis @ axis)
        body = valid & (observed >= .6*peak)
        error = check_ledger(brush)[1]
        state = brush.stats()
        prints = []
        for receiver in receiver_actions(starter):
            before = brush.canvas_amount()
            brush.apply(receiver)
            prints.append(brush.canvas_amount()-before)
            error = max(error, check_ledger(brush)[1])
        stats = dict(whole_rms=rms((signal-observed)[valid]), body_mean=float(signal[body].mean()),
                     tail_px=score(signal)["tail"], deposited=state["last_stroke"]["deposited"],
                     held=state["brushes"]["flat"]["load"], prints=prints, ledger_error=error)
        return stats, measured, signal, image


def main(video, export=None):
    marks = json.loads((REGISTERED/"comparison.json").read_text())["marks"]
    record = json.loads((OUT/"sections.json").read_text())
    sections = next(r["sections"] for r in record["rows"] if r["support"]=="prepared"
                    and r["law"]=="starter" and r["refinement"]==1)
    slide = np.median(sections[-1]["tip_crossings_x"]) - np.median(sections[0]["tip_crossings_x"])
    results, panels, coupons = [], [], []
    clock = movie(video)
    for i, (m,spec) in enumerate(zip(marks,[*MARKS,FOURTH]), 1):
        trace, frames, phys = observe(video,clock,i,spec)
        times = [v["ms"] for v in trace]
        angles = np.array([v["angle"] for v in trace])
        starter = dict(setup(m["paper"]),wet_tip_shape="exterior_fraction")
        stroke, start, end = path(starter,m,"late")
        x,y,w,h = spec[0]
        final = frame(video,spec[2],(x-32,y-32,w+64,h+112)).astype(float)
        thresholds = {k:[landmarks(f,final,k)[1] for f in frames] for k in (60,70)}
        views = []
        modes = [("fixed",0,angles),("shaft change",1,angles),("opposite",-1,angles)]
        modes.extend((f"threshold {k}",1,v) for k,v in thresholds.items())
        for mode, direction, estimate in modes:
            edit = angle_edit(stroke,start,end,times,estimate,direction)
            stats, mechanical, signal, image = replay(starter,edit,phys,i==4)
            row = dict(mode=mode, angles_deg=[pt[4] for pt in edit["points"]], **stats)
            if i==4:
                row.update(tips=mechanical, registered_correlation=registered_profile(signal,sections,slide),
                           fine_contrast=rms(band(signal[sections[1]["y"], sections[1]["x0"]:sections[1]["x1"]])))
                if mode == "shaft change" and export is not None:
                    load = dict(starter["actions"][3], amount=.86, tracer=1, color="#dfc2b3")
                    export.write_text(json.dumps(dict(starter, actions=[load, edit, *receiver_actions(starter)]))+"\n")
                if mode in ("fixed","shaft change","opposite"):
                    for support in ("smooth", "prepared"):
                        for bed in ("wet", "set"):
                            coupon, _ = compare(starter,support,bed,stroke=edit,receivers=True,
                                                crop=CROP,patches=PATCHES,paint_color="#dfc2b3")
                            initial = coupon.pop("initial_surface_um")
                            if bed == "wet":
                                fresh = initial
                                assert min(p["donor"] for p in coupon["clean_prints"]) > 0
                            else:
                                np.testing.assert_allclose(initial, fresh, rtol=0, atol=.001)
                                assert max(p["donor"] for p in coupon["clean_prints"]) == coupon["donor_held"] == 0
                            coupons.append(dict(mode=mode, **coupon))
                    panels.append(image)
            views.append(row)
        results.append(dict(mark=i, observed_body=float(phys[4][phys[5]&(phys[4]>=.6*phys[6])].mean()),
                            trace=trace, threshold_angles=thresholds, start_ms=start,end_ms=end, views=views))
        if i==4:
            panels.insert(0,Image.fromarray(phys[1]))
    recorded = json.loads((OUT/"followthrough.json").read_text())["filmed"]
    for mark in results:
        reference = next(r for r in recorded if r["mark"]==mark["mark"] and r["law"]=="exterior share")
        np.testing.assert_allclose(mark["views"][0]["whole_rms"], reference["rms"], rtol=0, atol=1e-12)
    save(OUT/"orientation.json",dict(kernel=NATIVE_ID,results=results,coupons=coupons))
    plate=Image.new("RGB",(4*(w+8),h+30),"#faf8f4")
    draw=ImageDraw.Draw(plate)
    for j,(label,panel) in enumerate(zip(("Filmed oil","Fixed angle","Shaft change","Opposite change"),panels)):
        at=4+j*(w+8)
        draw.text((at,5),label,fill="black")
        plate.paste(panel,(at,25))
    plate.save(OUT/"Orientation.png")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video",type=Path)
    parser.add_argument("--export",type=Path,help="Save the fourth edited gesture with its two receiver prints.")
    args=parser.parse_args()
    main(args.video,args.export)
