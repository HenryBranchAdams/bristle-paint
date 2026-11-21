"""Bound the film needed for three photographed bodies under a fixed diffuse paint law."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from filmed_paths import MARKS, OUT, PINK, color_text, frame, gesture, movie, observe, setup
from finite_film import Material
from flick_surface import PATCHES, compare
from support_handoff import check_ledger, surface
from wet_tile import Engine, NATIVE_ID, baseline, save
from lift_gesture_replay import receiver_actions


def linear(code):
    v = code / 255
    return np.where(v <= .04045, v / 12.92, ((v + .055) / 1.055)**2.4)


def green(backing, depth, paint):
    k, s, _, _ = paint.bands[1]
    b = np.sqrt(k * (k + 2*s))
    e = np.exp(-b*depth)
    u = -.5*np.expm1(-2*b*depth)/b
    den = .5*(1+e*e) + (k+s)*u
    r, t = s*u/den, e/den
    v = r + t*t*backing/(1-r*backing)
    return 255*np.where(v <= .0031308, 12.92*v, 1.055*v**(1/2.4)-.055)


def minimum_film(paint, before, after, selected, cap, allowance):
    # Truncate bright targets below saturation, and allow a positive error in
    # the camera signal. This asks only for the easiest part of each pixel.
    g = linear(before)
    ceiling = green(g, 16., paint)
    target = np.maximum(before, np.minimum(after-allowance, before+cap*(ceiling-before)))
    active = selected & (target > before)
    lo, hi = np.zeros_like(g), np.full_like(g, 16.)
    for _ in range(30):
        mid = (lo+hi)/2
        low = green(g, mid, paint) < target
        lo = np.where(low, mid, lo)
        hi = np.where(low, hi, mid)
    depth = np.where(active, hi, 0)
    np.testing.assert_allclose(green(g[active], depth[active], paint), target[active], atol=3e-5, rtol=0)
    return depth


def budget(video, i, spec, phys, stroke, paint):
    before, after, paper, axis, observed, valid, peak, tracks = phys
    body = valid & (observed >= .60*peak)
    blank = np.s_[:, :35] if i == 1 else np.s_[:16, :]
    g0, g1 = (im[:, :, 1].astype(float) for im in (before, after))
    offset = np.median((g1-g0)[blank])
    quiet = frame(video, (3.467, 8.8, 10.5)[i-1], spec[0])[:, :, 1].astype(float)-g0
    quiet -= np.median(quiet[blank])
    quiet_p99 = float(np.quantile(abs(quiet[valid]), .99))
    noise = max(2., quiet_p99)
    doc = setup(color_text(paper))
    doc["actions"][3].update(amount=.86, color="#dfc2b3", tracer=1)
    area = 1/doc["canvas"]["pixels_per_unit"]**2
    floor = minimum_film(paint, g0, g1-offset, body, .85, noise)
    limits = []
    for cap, allowance in ((.7, 2*noise), (.85, noise), (.95, noise/2)):
        depth = minimum_film(paint, g0, g1-offset, body, cap, allowance)
        limits.append(dict(cap=cap, allowance=allowance, volume=float(depth.sum()*area)))
    h, w = g0.shape
    rows = []
    for length in (1., .25, 4.):
        doc["brush_feed"]["wet_length_widths"] = length
        with Engine(doc) as b:
            b.apply(doc["actions"][3])
            charge = b.stats()["supplied"]
            b.apply(stroke)
            state = b.stats()
            full = surface(b, "amount")
            film = full[:h, :w]
            total = b.canvas_amount()
            np.testing.assert_allclose(full.sum(dtype=float)*area, total, atol=.00001)
            _, error = check_ledger(b)
            view = np.frombuffer(b.pixels((0,0,w,h))[2], np.uint8).reshape(h,w,3)
            # Render against the native empty ground used for this exact setup.
            with Engine(doc) as empty:
                bare = np.frombuffer(empty.pixels((0,0,w,h))[2], np.uint8).reshape(h,w,3)
            sig = (view.astype(float)-bare)@axis/(axis@axis)
            prints = []
            for action in receiver_actions(doc):
                old = b.canvas_amount()
                b.apply(action)
                prints.append(b.canvas_amount()-old)
                error = max(error, check_ledger(b)[1])
            rows.append(dict(mark=i, wet_length_widths=length, charge=charge, total=total,
                in_body=float(film[body].sum(dtype=float)*area), credited=float(np.minimum(film, floor).sum()*area),
                body_gap=float((film[body]<=1e-8).mean()), held=state["brushes"]["flat"]["load"],
                mean_contrast=float(sig[body].mean()), tracks=tracks(sig), next_prints=prints, ledger_error=error))
    assert len({row["charge"] for row in rows}) == 1
    return dict(mark=i, observed_contrast=float(observed[body].mean()), body_pixels=int(body.sum()),
                quiet_green_p99=quiet_p99, allowance_floor=2., background_shift=offset, thresholds=limits, trials=rows)


def coupons(stroke):
    doc = baseline()
    doc["wet_rework"]["contact_boundary"] = "lift_off"
    rows = []
    sheet = Image.new("RGB", (4*205, 2*222), "#faf8f4")
    draw = ImageDraw.Draw(sheet)
    for i, support in enumerate(("smooth", "prepared")):
        cases = {}
        for j, case in enumerate(("loaded", "light", "wet", "set")):
            data, im = compare(doc, support, case, stroke=stroke, receivers=True, height_bands=True)
            cases[case] = data.pop("initial_surface_um")
            rows.append(data)
            x, y = 205*j, 222*i
            draw.text((x+3,y+1), f"{support} / {case}", fill="black")
            sheet.paste(im, (x,y+18))
            sheet.paste(im.crop((71,113,107,133)).resize((72,40),Image.Resampling.NEAREST),(x,y+180))
        np.testing.assert_allclose(cases["wet"],cases["set"],atol=.001,rtol=0)
        assert rows[-2]["donor_held"] > 0 and rows[-1]["donor_held"] == 0
    for a, b in zip(rows[:4],rows[4:]):
        assert a["load"] == b["load"] and a["case"] == b["case"]
    sheet.save(OUT/"Matched-grounds.png")
    return dict(patches_xywh=PATCHES, rows=rows)


def main(video):
    clock = movie(video)
    p = json.loads(PINK.read_text())
    paint = Material(p, *p["native_pair"])
    for g in (.08,.22,.42):
        for d in (0., .05, .5, 3.):
            projected = paint.coat([g]*3,1,d)[1]
            np.testing.assert_allclose(linear(green(g,d,paint)),projected,atol=1e-12)
    rows = []
    for i, spec in enumerate(MARKS, 1):
        trace, _, phys = observe(video,clock,i,spec)
        stroke = gesture(trace,spec[3],.5,"horizontal")
        rows.append(budget(video,i,spec,phys,stroke,paint))
        if i == 1:
            matched = coupons(stroke)
    save(OUT/"budget.json",dict(kernel=NATIVE_ID,palette=PINK.name,marks=rows,matched_surfaces=matched))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video",type=Path)
    main(parser.parse_args().video)
