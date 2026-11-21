"""Compare the distal tuft with displaced contact landmarks and follow the film at reveal."""
import argparse
import ctypes
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from filmed_paths import MARKS, PINK, color_text, gesture, movie, observe, setup, starter_replay
from finite_film import Material
from flick_budget import minimum_film
from filmed_lift import frame, SOURCE, DIGEST
from lift_gesture_replay import receiver_actions
from live_squeeze import EVENT
from engine import TRANSFER_KINDS
from pose_clock import move_stroke
from relief_displacement import kernel
from support_handoff import check_ledger, surface
from wet_tile import Engine, NATIVE_ID, ROOT, save

OUT = ROOT / "outputs/paint-physics/evidence/flick-registration"
# The fourth gesture was scored after freezing the quarter-width shift on
# the first three. Capture landmarks and color are measured by the same rule.
FOURTH = ((384,682,182,200),12.1,13.55,(385,390,392,397))


def release_frames(frames, after, shape, body, threshold):
    h, w = shape
    local = frames[:, 32:32+h, 32:32+w].astype(float)
    orange = ((local[..., 0]-local[..., 2] > threshold)
              & (abs(local-after).max(axis=-1) > 23))
    # Right-censor sites with fewer than two clear exposures after the last
    # silhouette. A site outside the visible tuft has no measured release.
    last = np.where(orange, np.arange(len(local))[:, None, None], -1).max(axis=0)
    return np.where(body & (last >= 0) & (last+2 < len(local)), last+1, -1)


def translated(arr, offset):
    dx, dy = offset
    h, w = arr.shape
    result = np.zeros_like(arr)
    result[max(0,dy):h+min(0,dy), max(0,dx):w+min(0,dx)] = arr[
        max(0,-dy):h-max(0,dy), max(0,-dx):w-max(0,dx)]
    return result


def replay(doc, stroke, offset, phys, floor, reveal, times, withdrawal, intervention=None):
    dx, dy = offset
    width = doc["brushes"]["flat"]
    action, _ = move_stroke(stroke, doc, [dx/width,dy/width])
    before, _, _, axis, signal, valid, peak, tracks = phys
    h, w = valid.shape
    rect = (0,0,w,h)
    body = valid & (signal >= .6*peak)
    witnessed = reveal >= 0
    assert witnessed.any()
    with Engine(doc) as b:
        blank = np.frombuffer(b.pixels(rect)[2], np.uint8).reshape(h,w,3).astype(float)
        b.apply(dict(doc["actions"][3], amount=.86, color="#dfc2b3", tracer=1))
        area = 1/b.pixels_per_unit**2
        state_at_exit = np.zeros((h,w))
        needed = {float(times[j]): j for j in np.unique(reveal[witnessed]) if times[j] < action["points"][-1][0]}
        fork = []
        captured = set()
        brackets = []
        previous = None
        def snapshot(ms):
            nonlocal previous
            if intervention is not None and abs(ms-withdrawal)<1e-6 and not fork:
                lib, destination = intervention
                prefix = hashlib.sha256(b.hair_states("flat"))
                prefix.update(surface(b,"amount").tobytes())
                q = lib.trial_move_stock(b.handle,b.brushes["flat"],destination)
                fork.append(dict(state_sha256=prefix.hexdigest(),eligible=q,destination=destination))
            if not needed or len(captured)==len(needed):
                return
            current = surface(b,"amount",rect)
            for instant,j in needed.items():
                if j in captured or ms+1e-7<instant:
                    continue
                mask = reveal==j
                if abs(ms-instant)<1e-7:
                    state_at_exit[mask] = current[mask]
                    brackets.append(0.)
                else:
                    assert previous is not None and previous[0]<instant<ms
                    # Sample the last available material state by exposure.
                    # The public engine can simplify identical pose segments.
                    state_at_exit[mask] = previous[1][mask]
                    brackets.append(ms-previous[0])
                captured.add(j)
            previous = ms,current
        events = []
        b.apply(action, observer=snapshot, interval_ms=.1,
                transfer_sink=lambda e:events.append(bytes(e)), transfer_crop=rect)
        assert captured == set(needed.values()), (captured,needed)
        assert intervention is None or len(fork)==1
        film = surface(b,"amount",rect)
        volume = b.canvas_amount()
        np.testing.assert_allclose(surface(b,"amount").sum(dtype=float)*area,volume,atol=2e-5)
        beyond_crop = volume-float(film.sum(dtype=float)*area)
        late = witnessed & (times[np.maximum(0,reveal)] >= action["points"][-1][0])
        state_at_exit[late] = film[late]
        raw = np.frombuffer(b.pixels(rect)[2],np.uint8).reshape(h,w,3)
        visible = (raw-blank)@axis/(axis@axis)
        e = np.frombuffer(b"".join(events),dtype=EVENT)
        deficit = body & (film < floor)
        surplus = body & (film >= floor)
        # Separate sites receiving brush deposits from sites reached only by a
        # neighboring film. Multiple bristles at one pixel share its target.
        deposits = e[e["kind"]!=0]
        hits = np.zeros((h,w),bool)
        hits[deposits["y"],deposits["x"]] = True
        all_missing = np.maximum(floor-film,0)*area
        missing_direct = float(all_missing[hits].sum())
        missing_elsewhere = float(all_missing[~hits].sum())
        flux = {}
        for name, mask in (("short",deficit),("sufficient",surplus),("outside",~body)):
            group = e[mask[e["y"],e["x"]]]
            entry = {}
            for label, sel in (("through_press",group["ms"]<=withdrawal),
                               ("withdrawal",group["ms"]>withdrawal)):
                counts = np.bincount(group["kind"][sel], weights=group["volume"][sel], minlength=len(TRANSFER_KINDS))
                entry[label] = dict(zip(TRANSFER_KINDS,counts.tolist()))
            direct = group["volume"].sum() - 2*group["volume"][group["kind"]==0].sum()
            entry.update(final=float(film[mask].sum(dtype=float)*area),
                         camera_floor=float(floor[mask].sum()*area),
                         residual_after_brush_exchange=float(film[mask].sum(dtype=float)*area-direct))
            flux[name] = entry
        err = check_ledger(b)[1]
        prints = []
        for next_action in receiver_actions(doc):
            v = b.canvas_amount()
            b.apply(next_action)
            prints.append(b.canvas_amount()-v)
            err = max(err,check_ledger(b)[1])
        return dict(offset_px=[dx,dy], volume=volume, beyond_crop=beyond_crop, in_body=float(film[body].sum(dtype=float)*area),
                    credited=float(np.minimum(film,floor).sum()*area), contrast=float(visible[body].mean()),
                    rms=float(np.mean((signal[valid]-visible[valid])**2)**.5), tracks=tracks(visible),
                    revealed_floor=float(floor[witnessed].sum()*area),
                    max_simulation_bracket_ms=max(brackets, default=0.),
                    credited_at_reveal=float(np.minimum(state_at_exit,floor)[witnessed].sum()*area),
                    final_revealed_credit=float(np.minimum(film,floor)[witnessed].sum()*area),
                    native_crop_sha256=hashlib.sha256(raw.tobytes()).hexdigest(),
                    shortfall_on_directly_printed_sites=missing_direct,
                    shortfall_on_other_sites=missing_elsewhere, routes=flux, prints=prints,
                    ledger_error=err, stock=fork), film, raw


def main(video):
    clock = movie(video)
    pal = json.loads(PINK.read_text())
    paint = Material(pal,*pal["native_pair"])
    results = []
    stock_cases = []
    detail = Image.new("RGB",(4*164,4*117),"#faf8f4")
    detail_pen = ImageDraw.Draw(detail)
    sheet = Image.new("RGB",(4*204,4*222),"#faf8f4")
    draw = ImageDraw.Draw(sheet)
    for i,spec in enumerate([*MARKS,FOURTH],1):
        trace,frames,physical = observe(video,clock,i,spec)
        before,after,paper,axis,signal,valid,peak,_ = physical
        body = valid & (signal>=.6*peak)
        times = np.array([p["ms"] for p in trace])
        first,settled,withdrawal,last = spec[3]
        # Use only the direction of the held silhouette. Choose translations in
        # integer pixels so we can move the original material field exactly.
        angle = np.deg2rad(np.median([p["angle"] for p in trace[settled-first:withdrawal-first+1]]))
        direction = np.array([-np.sin(angle), np.cos(angle)])
        doc = setup(color_text(paper))
        stroke = gesture(trace,spec[3],.5,"horizontal")
        g0, g1 = before[:,:,1].astype(float), after[:,:,1].astype(float)
        blank = np.s_[:, :35] if i==1 else np.s_[:16,:]
        drift = np.median((g1-g0)[blank])
        quiet = frame(video,(3.467,8.8,10.5,11.9)[i-1],spec[0])[:,:,1].astype(float)-g0
        allowance = max(2.,float(np.quantile(abs(quiet-np.median(quiet[blank]))[valid],.99)))
        floor = minimum_film(paint,g0,g1-drift,body,.85,allowance)
        frame_delta = frames[:,32:32+valid.shape[0],32:32+valid.shape[1]].astype(float)-before
        background_drift = np.median(frame_delta[:,blank[0],blank[1]],axis=(1,2))
        reveals = []
        for threshold in (60,65,70):
            indices = release_frames(frames, after, valid.shape, body, threshold)
            y,x = np.nonzero(indices>=0)
            j = indices[y,x]
            clear_rgb = frames[j,32+y,32+x].astype(float)
            reveals.append(dict(threshold=threshold,sites=len(j),
                first_clear_contrast=float(np.mean((clear_rgb-before[y,x]-background_drift[j])@axis/(axis@axis))),
                completed_contrast=float(np.mean(signal[y,x]))))
            if threshold==65:
                reveal = indices
        rows = []
        fractions = (0., .25) if i==4 else (0., .25, .5, -.25)
        for fraction in fractions:
            off = tuple(map(int,np.rint(direction*doc["brushes"]["flat"]*fraction)))
            row,film,rgb = replay(doc,stroke,off,physical,floor,reveal,times,times[withdrawal-first])
            if fraction==0:
                base = film.copy()
            rigid = translated(base,off)
            row.update(fraction_width=fraction,
                       credited_rigid=float(np.minimum(rigid,floor).sum()/doc["canvas"]["pixels_per_unit"]**2))
            rows.append(row)
            if fraction in (0,.25):
                x0,y0=(1 if fraction==0 else 2)*204, (i-1)*222
                draw.text((x0+3,y0+2),"Distal landmark" if fraction==0 else "Quarter-width toward shaft",fill="black")
                sheet.paste(Image.fromarray(rgb),(x0+3,y0+18))
            if fraction==0:
                # Saturate the two map colors at 0.25 native depth.
                difference = np.clip((film-floor)/.25,-1,1)
                colors = np.where((difference>0)[:,:,None], [232,139,45], [48,118,203])
                strength = abs(difference)[:,:,None]*body[:,:,None]
                diff_img = (244*(1-strength)+colors*strength).astype(np.uint8)
                x0,y0 = 3*204,(i-1)*222
                sheet.paste(Image.fromarray(diff_img),(x0+3,y0+18))
                draw.text((x0+3,y0+2),"Short (blue) / excess (orange)",fill="black")
        stock_cases.append((doc,stroke,rows[1]["offset_px"],physical,floor,reveal,times,times[withdrawal-first]))
        y0=(i-1)*222
        draw.text((3,y0+2),f"Filmed oil / flick {i}",fill="black")
        sheet.paste(Image.fromarray(after),(3,y0+18))
        results.append(dict(mark=i,source_crop=spec[0],before_after_seconds=spec[1:3],phases=spec[3],
                            paper=color_text(paper),stroke=stroke,
                            prior_use="subsequent comparison" if i==4 else "development",
                            signal_observed=float(signal[body].mean()),film_tracks=physical[-1](signal),
                            body_sites=int(body.sum()),reveals=reveals,trials=rows))
    with kernel(Path(__file__).with_name("withdrawal_stock.cpp").read_text()) as lib:
        lib.trial_move_stock.argtypes = [ctypes.c_void_p,ctypes.c_int,ctypes.c_int]
        lib.trial_move_stock.restype = ctypes.c_double
        for result, case in zip(results, stock_cases):
            doc,stroke,off,physical,floor,reveal,times,withdrawal = case
            before,after,paper,axis,signal,valid,peak,_ = physical
            body = valid & (signal>=.6*peak)
            i = result["mark"]
            expected = result["trials"][1]
            stock_trials = []
            # Select the central region of the photographed body before looking
            # at the simulations. Keep the same native sites in each enlarged crop.
            cy,cx = (int(np.median(v)) for v in np.nonzero(body))
            box = (cx-39,cy-23,cx+39,cy+23)
            def add_detail(col, rgb, caption):
                px,py=col*164+3,(i-1)*117+2
                detail_pen.text((px,py),caption,fill="black")
                tile = Image.fromarray(rgb).crop(box)
                detail.paste(tile.resize((156,92),Image.Resampling.NEAREST),(px,py+17))
            add_detail(0,after,f"Flick {i} / filmed oil")
            for kind,caption in enumerate(("Original charge","Belly to tip","Belly to exterior")):
                row,_,rgb = replay(doc,stroke,off,physical,floor,reveal,times,withdrawal,(lib,kind))
                add_detail(1+kind,rgb,caption)
                stock_trials.append(row)
            assert len({r["stock"][0]["state_sha256"] for r in stock_trials}) == 1
            doses = [r["stock"][0]["eligible"] for r in stock_trials]
            assert min(doses)>0 and len(set(doses))==1
            for key in ("rms","volume","credited","prints","routes"):
                assert stock_trials[0][key]==expected[key]
            result["stock_trials"] = stock_trials
    save(OUT/"comparison.json",dict(kernel=NATIVE_ID,source=SOURCE,sha256=DIGEST,marks=results))
    sheet.save(OUT/"Registered-film.png")
    detail.save(OUT/"Withdrawal-stock.png")


if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("video",nargs="?",type=Path)
    p.add_argument("--export",type=Path,help="write a starter replay from the saved landmarks")
    p.add_argument("--mark",type=int,choices=range(1,5),default=4)
    args=p.parse_args()
    if args.export:
        mark=json.loads((OUT/"comparison.json").read_text())["marks"][args.mark-1]
        save(args.export,starter_replay(mark["paper"],mark["stroke"]))
    elif args.video:
        main(args.video)
    else:
        p.error("supply the reference movie or --export STUDY")
