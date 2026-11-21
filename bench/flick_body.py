"""Trace paint from a flat brush into the photographed body and its margins."""
import argparse
from contextlib import contextmanager
import ctypes as ct
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from filmed_lift import DIGEST, SOURCE, color_text, contrast, score
from flick_loading import widths
from lift_gesture_replay import receiver_actions
from live_squeeze import EVENT
from press_impression import Engine, ROOT, TRANSFER_KINDS, action, geometry, save
from press_reveal import filmed
from relief_displacement import kernel
from engine import HAIR_FIELDS, NATIVE_ID

OUT = ROOT / "outputs/paint-physics/evidence/flick-body"
RECT = (0, 0, 200, 160)
REGIONS = ("dense photographed body", "photographed transition", "photographed margin")
GROUPS = ("inner half", "outer half", "straddling pair")


def regions(observed, peak):
    area = np.zeros(observed.shape, dtype=bool)
    area[32:91, 45:181] = True
    return [area & (observed >= .6 * peak),
            area & (observed >= .1 * peak) & (observed < .6 * peak),
            area & (observed < .1 * peak)]


def image(b):
    return np.frombuffer(b.pixels(RECT)[2], np.uint8).reshape(160, 200, 3)


def run(doc, charge, paper, paint, observed, peak, mode=0, switch=None, turn=0, fine=False):
    masks = regions(observed, peak)
    with Engine(doc) as b:
        base = dict(doc["actions"][3], amount=charge, color=color_text(paint))
        profile = np.asarray(b.tip_profile("flat"))[:, 0]
        outer = np.abs(2 * profile - 1) > .5
        assert not np.isin(profile, [.25, .75]).any()
        # Identical pigment on all hairs. Only the paint starting on the
        # outer half of the tuft gets the passive inventory tag.
        for lo, hi, tag in [(0, .25, 1), (.25, .75, 0), (.75, 1, 1)]:
            b.apply(dict(base, range=[lo, hi], tracer=tag))
        initial = b.stats()["brushes"]["flat"]["load"]
        blank = image(b)
        events = []
        fork = []
        previous_ms = 430.
        contact = np.zeros(2)
        def observe(ms):
            nonlocal previous_ms
            if ms > 430:
                hairs = np.asarray(b.hair_states("flat")).reshape(-1, len(HAIR_FIELDS))
                pair = (hairs[:-1,4] != 0) & (hairs[1:,4] != 0)
                gap = np.linalg.norm(np.diff(hairs[:,2:4],axis=0),axis=1) - hairs[:-1,5] - hairs[1:,5]
                # Projected disks at adjacent active tips. These are geometry
                # probes, independent of the sheet or the paint in a cell.
                dt = ms - previous_ms
                contact[:] += dt * np.array([pair.sum(), (pair & (gap < 0)).sum()])
                previous_ms = ms
            if ms == 430:
                dig = hashlib.sha256(b.surface("amount"))
                dig.update(b.hair_states("flat"))
                fork.append(dig.hexdigest())
                if switch:
                    switch(mode, fine)
        stroke = action("filmed", "moving")
        for point in stroke["points"]:
            point[4] += turn * np.clip((point[0] - 430)/66, 0, 1)
        b.apply(stroke, observer=observe, interval_ms=.1,
                transfer_sink=lambda block: events.append(bytes(block)))
        if switch:
            switch(0, False)
        assert len(fork) == 1
        e = np.frombuffer(b"".join(events), dtype=EVENT)
        groups = outer[e["first_hair"]].astype(int)
        groups[outer[e["first_hair"]] != outer[e["second_hair"]]] = 2
        at_lift = b.stats()
        depth = np.asarray(b.surface("amount", RECT)).reshape(observed.shape)
        ground = np.asarray(b.surface("ground_um", RECT)).reshape(observed.shape)
        top = np.asarray(b.surface("free_surface_um", RECT)).reshape(observed.shape)
        end = image(b)
        signal = contrast(blank, end, paint-paper)
        y, x = e["y"], e["x"]
        assert x.min() >= 0 and y.min() >= 0 and x.max() < RECT[2] and y.max() < RECT[3]
        rows = []
        for name, mask in zip(REGIONS, masks):
            inside = mask[y, x]
            flux = np.zeros((2, len(TRANSFER_KINDS), len(GROUPS), 2))
            for j, field in enumerate(("volume", "donor")):
                np.add.at(flux[...,j], ((e["ms"][inside] > 430).astype(int),
                          e["kind"][inside], groups[inside]), e[field][inside])
            net = flux[:,1:,:,0].sum() - flux[:,0,:,0].sum()
            final = float(depth[mask].sum(dtype=float) / doc["canvas"]["pixels_per_unit"]**2)
            rows.append(dict(region=name, sites=int(mask.sum()), final=final,
                             material_gaps=int((depth[mask] == 0).sum()),
                             mean_film_um=float(depth[mask].mean()*doc["canvas"]["ground_map"]["paint_unit_um"]),
                             final_height_span_um=float(np.ptp(np.percentile(top[mask], [5, 95]))),
                             ground_height_span_um=float(np.ptp(np.percentile(ground[mask], [5, 95]))),
                             mean_rgb=end[mask].mean(axis=0).tolist(),
                             mean_contrast=float(signal[mask].mean()),
                             reference_mean=float(observed[mask].mean()),
                             visible_sites=int((signal[mask] >= .1*peak).sum()),
                             strong_sites=int((signal[mask] >= .6*peak).sum()),
                             transport_residual=final-net, flux=flux.tolist()))
        prints = []
        last = at_lift
        for stroke in receiver_actions(doc):
            bed = np.asarray(b.surface("amount")).reshape(b.height,b.width)
            def clean(block):
                q = np.frombuffer(block, dtype=EVENT)
                assert not bed[q["y"], q["x"]].any()
            b.apply(stroke, transfer_sink=clean)
            s = b.stats()
            net = s["last_stroke"]["deposited"] - s["last_stroke"]["picked_up"]
            tag = s["tracer"]["last_deposited"] - s["tracer"]["last_picked_up"]
            assert abs(last["tracer"]["on_brushes"]["flat"] - s["tracer"]["on_brushes"]["flat"] - tag) < .001
            prints.append(dict(net=net, outer_paint=tag))
            last = s
        tr = s["tracer"]
        err = tr["supplied"] - tr["wiped"] - tr["on_brushes"]["flat"] - b.lib.bp_canvas_donor(b.handle)
        assert max(abs(s["balance_error"]), abs(err)) < .002
        return dict(charge=charge, initial=initial, held_digest=fork[0], body=rows,
                    visible_width_errors=widths(signal,observed,peak),
                    printed=at_lift["last_stroke"]["deposited"]-at_lift["last_stroke"]["picked_up"],
                    lift_rgb_sha256=hashlib.sha256(end.tobytes()).hexdigest(),
                    active_neighbor_pair_ms=contact[0], overlapping_neighbor_pair_ms=contact[1],
                    on_brush_at_lift=at_lift["brushes"]["flat"]["load"], prints=prints,
                    mass_error=s["balance_error"], tag_error=err), end


@contextmanager
def body_kernel():
    # Withhold at the offer, before any of the hair's reservoirs are debited.
    hook = "        // An external coat is already outside the hairs."
    trial = """
        if ((body_trial==1 && std::abs(a.u)>.5f) ||
            (body_trial==2 && std::abs(a.u)<=.5f)) sheet_flux=0;
"""
    geometry_hook = "            // A previously touching wet hair"
    fan = """
            if (body_trial==3 || body_trial==4) {
                float delta=(body_trial==3 ? -.25f : .25f) * ease(unit(float((p.ms-430.)/66.)));
                float across=(target_x-p.x)*cs+(target_y-p.y)*sn;
                target_x+=cs*across*delta;
                target_y+=sn*across*delta;
            }
"""
    with kernel('extern "C" void body_switch(int mode,int fine){body_trial=mode; body_fine=fine;}', [
        ("struct Tables {","static int body_trial=0,body_fine=0;\nstruct Tables {"),
        ("ceil(sweep / .72)", "ceil(sweep / (body_fine ? .36 : .72))"),
        ("ceil(travel / .78f)", "ceil(travel / (body_fine ? .39f : .78f))"),
        (geometry_hook,fan+geometry_hook), (hook, trial+hook)]) as lib:
        lib.body_switch.argtypes = [ct.c_int, ct.c_int]
        lib.body_switch.restype = None
        yield lib


def main(video):
    _, _, _, _, physical, paper, paint, observed = filmed(video)
    peak = score(observed)["peak95"]
    starter = json.loads((ROOT/"studies/contact-clock-flat.json").read_text())
    rows = []
    plate = Image.new("RGB", (6*208, 2*253+23), "#f6f3ec")
    pen = ImageDraw.Draw(plate)
    def panel(arr, col, row, title):
        img = Image.fromarray(arr)
        x, y = 5 + 208 * col, 3 + 253 * row
        pen.text((x, y), title, fill="black")
        plate.paste(img, (x, y+17))
        cut = img.crop((82, 47, 172, 78)).resize((180, 62), Image.Resampling.NEAREST)
        plate.paste(cut, (x, y+181))
    for j in range(2):
        panel(physical, 0, j, "Filmed oil / native frame")
    switches = [("stock",0,0), ("withhold outer sheet",1,0),
                ("withhold inner sheet",2,0), ("turn +30",0,30), ("turn -30",0,-30),
                ("narrow fan",3,0), ("wide fan",4,0)]
    with body_kernel() as lib:
        for support in ("smooth", "prepared"):
            doc = geometry(starter, support, True)
            doc["canvas"]["paper"] = color_text(paper)
            doc["brushes"]["flat"] = 50
            for j, charge in enumerate((.2, .86)):
                digests = set()
                cases = [(name, mode, turn, False) for name, mode, turn in switches]
                if charge == .86:
                    cases.extend((name+" / fine", mode, turn, True) for name, mode, turn in switches
                                 if name in ("stock", "narrow fan", "wide fan"))
                for name, mode, turn, fine in cases:
                    row, rgb = run(doc, charge, paper, paint, observed, peak, mode, lib.body_switch, turn, fine)
                    rows.append(dict(support=support, mode=name, **row))
                    digests.add(row["held_digest"])
                    if support=="prepared" and name in ("stock","withhold outer sheet","narrow fan","wide fan","turn -30"):
                        col = ["stock","withhold outer sheet","narrow fan","wide fan","turn -30"].index(name)+1
                        panel(rgb,col,j,f"{name} / {charge:.0%} load")
                assert len(digests)==1
    # Confirm instrumentation and split tags reproduce the production geometry.
    public, _ = run(doc,.86,paper,paint,observed,peak)
    same = next(r for r in rows if r["mode"]=="stock" and r["charge"]==.86 and r["support"]=="prepared")
    assert public["lift_rgb_sha256"] == same["lift_rgb_sha256"] and public["prints"] == same["prints"]
    pen.text((5, 508), "Prepared proxy. Each lower detail is the same 90 x 31 source pixels, enlarged 2x.", fill="black")
    ref_rgb = {name: physical[mask].mean(axis=0).tolist()
               for name, mask in zip(REGIONS, regions(observed, peak))}
    save(OUT/"regions.json", dict(region_mean_film_rgb=ref_rgb, paper=paper.tolist(), paint=paint.tolist(), kernel=NATIVE_ID, source=SOURCE, sha256=DIGEST, peak=peak,
         phases=["press and hold","moving release"], routes=TRANSFER_KINDS,
         contact_groups=GROUPS, quantities=["volume","tagged outer-origin volume"], rows=rows))
    plate.save(OUT/"Flick-body.png")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video",type=Path)
    main(parser.parse_args().video)
