"""Compare fixed-row and drift-following oil track lengths at the same coverage."""
import argparse
from contextlib import nullcontext
from hashlib import file_digest
from pathlib import Path
from tempfile import TemporaryFile

import numpy as np
from PIL import Image, ImageDraw

from coat_pulses import FINE
from contact_delivery import extend_body, gesture, start
from edge_load_release import HALF_WIDTH, gesture as lean_gesture
from flick_loading import stocks
from live_squeeze import EVENT
from material_grid import regrid
from oil_sheet_reference import (COMMON_SAMPLES_PER_WIDTH as DENSITY, PHOTO_STROKES,
                                 SHEET_SHA256, color_chroma, file_sha256, open_rgb,
                                 photo_width, sample_phase, strip)
from relief_displacement import kernel
from restart import native_stream
from rework_trials import Engine, NATIVE_ID, save
from second_pull import image_at, study
from shoreline_contact import crop_fields, digest, path_length, plane
from support_handoff import check_ledger
from thaw_shoreline import FIXTURES, read_study
from thick_track_sources import alignment
from tip_to_coat import setup
from track_runs import common, summarize_runs


WINDOW = 2 * DENSITY
LEAN = .70
SAMPLES = ((4, 1.), (4, .5), (8, 1.))
PASSAGE = FIXTURES/"thaw-ii-shoreline.json.gz"
PASSAGE_LOAD = 109
PASSAGE_START = 113
PASSAGE_CROP = (470, 440, 209, 163)


def progress(mask, drift):
    """Count the longest path arriving at each site, moving along the stroke."""
    length = np.zeros(mask.shape, dtype=np.int32)
    length[:, 0] = mask[:, 0]
    for x in range(1, mask.shape[1]):
        previous = length[:, x-1].copy()
        if drift:
            previous[1:] = np.maximum(previous[1:], length[:-1, x-1])
            previous[:-1] = np.maximum(previous[:-1], length[1:, x-1])
        length[:, x] = np.where(mask[:, x], 1+previous, 0)
    return length


def measures(mask):
    # Fill the same one-sample holes in both versions. A path is allowed to
    # change lanes at a junction, so this is a generous continuity estimate.
    mask = mask.copy()
    mask[:, 1:-1] |= mask[:, :-2] & mask[:, 2:]
    out = dict(coverage=float(mask.mean()), sampled_sites=int(mask.size), length_widths=mask.shape[1]/DENSITY)
    if not mask.any():
        return out | {"fixed": None, "following": None}
    x = np.arange(mask.shape[1])
    for label, drift in (("fixed", False), ("following", True)):
        before = progress(mask, drift)
        after = progress(mask[:, ::-1], drift)[:, ::-1]
        length = (before+after-1)[mask]/DENSITY
        touches_edge = ((before==x+1) | (after==len(x)-x))[mask]
        out[label] = dict(median_widths=float(np.median(length)),
                          share_at_least_half=float((length>=.5).mean()),
                          share_at_least_one=float((length>=1.).mean()),
                          share_reaching_window_end=float(touches_edge.mean()))
    expected = summarize_runs(mask, 1)
    assert round(out["fixed"]["median_widths"], 3)==expected["median"]
    assert out["following"]["median_widths"]>=out["fixed"]["median_widths"]
    return out


def controls():
    columns = np.arange(WINDOW)
    cases = {}
    for name, curve, broken in (("straight", False, False), ("drifting", True, False),
                                ("drifting with a gap", True, True)):
        rows = 2 + np.floor(columns*.17*curve).astype(int)
        mask = np.zeros((24, WINDOW), bool)
        mask[rows, columns] = True
        if broken:
            mask[rows[35:45], columns[35:45]] = False
            mask[rows+4, columns] = True
        cases[name] = measures(mask)
    assert cases["straight"]["fixed"]["median_widths"]==2.
    assert cases["drifting"]["fixed"]["median_widths"]<=.15
    assert cases["drifting"]["following"]["median_widths"]==2.
    # The gap next to a continuing lane stays open even at 45 degrees.
    assert cases["drifting with a gap"]["following"]["share_at_least_one"]==80/150
    return cases


def middle(values, width):
    sampled = common(values, width)
    if sampled.shape[1] < WINDOW:
        raise ValueError("expected at least two brush widths in the late band")
    first = (sampled.shape[1]-WINDOW)//2
    return sampled[:, first:first+WINDOW]


def compare_color(values, width, scale):
    values = middle(values, width)/scale
    return dict(strong=measures(values>=.75), rank_25=measures(values>=np.quantile(values,.75)))


def photos(path):
    if file_sha256(path)!=SHEET_SHA256:
        raise ValueError("expected the original Emily Harman oil photograph")
    chroma = color_chroma(open_rgb(path), 0)
    results = []
    for n,(span,center) in enumerate(PHOTO_STROKES, 1):
        width = photo_width(chroma, span, center)
        band, _ = strip(chroma, span, center, width)
        reference, _ = sample_phase(band, span, "body")
        late, _ = sample_phase(band, span, "late")
        results.append(dict(label=f"Harman {n}", width_px=width,
                            **compare_color(late,width,np.quantile(reference,.95))))
    return results


def coupon_set(support, grid):
    doc, _ = study(.86, support)
    setup(doc)
    doc["actions"][0]["tracer"] = 1.
    followers = [gesture(p,.58) for p in doc["actions"][2:4]]
    doc["actions"] = doc["actions"][:2]
    extend_body(doc)
    load, mark = doc["actions"]
    with Engine(doc) as brush:
        brush.apply(dict(load,amount=.36))
        target = stocks(brush).sum()
    width = doc["brushes"]["flat"]
    for name, lean in (("ordinary turn", 0.), ("three lean pulses", LEAN)):
        yield name, target, regrid(dict(doc,actions=[load,lean_gesture(mark,width,0.,lean),*followers]), grid)


def coupon(doc, target, loaded=False):
    ratio = doc["canvas"]["pixels_per_unit"]//4
    width = doc["brushes"]["flat"]
    load, stroke, *prints = doc["actions"]
    x0, x1 = [round(stroke["points"][i][1]) for i in (0,-1)]
    crop = (0,0,doc["canvas"]["width"],100*ratio)
    unit = doc["canvas"]["ground_map"]["paint_unit_um"]
    blocks = []
    with Engine(doc) as brush:
        start(brush,load,"Loaded" if loaded else "Wipe left",target)
        brush.apply(stroke,transfer_sink=lambda data: blocks.append(bytes(data)),transfer_crop=crop)
        tape = np.frombuffer(b"".join(blocks), dtype=EVENT)
        first = brush.stats()["last_stroke"]
        assert first["picked_up"]==0
        np.testing.assert_allclose(tape["volume"].sum(),first["deposited"],atol=.002,rtol=0.)
        paint = np.asarray(brush.surface("amount",crop)).reshape(crop[3],crop[2])*unit
        direct = plane(tape,tape["volume"],crop)*unit*brush.pixels_per_unit**2
        rgb = image_at(brush,crop).copy()
        deposits = [first["deposited"]]
        errors = [check_ledger(brush)[1]]
        for action in prints:
            brush.apply(action)
            deposits.append(brush.stats()["last_stroke"]["deposited"])
            errors.append(check_ledger(brush)[1])
    ys,xs = alignment(paint[:,x0:x1],width)
    def band(field):
        return field[:,x0:x1][ys,xs]
    def late(field):
        return sample_phase(band(field),(x0,x1),"late")[0]
    color = color_chroma(rgb,2)
    # Estimate the backing on each side of the mark before comparing hue.
    background = np.median(np.r_[color[:10*ratio],color[90*ratio:]],axis=0)
    result = dict(deposits=deposits, pressure_displaced=first["displaced_volume"], ledger_error=max(errors),
                  as_laid_5um=measures(middle(late(direct),width)>=5.),
                  final_5um=measures(middle(late(paint),width)>=5.))
    reference, _ = sample_phase(band(color-background),(x0,x1),"body")
    return result,rgb,late(color-background),width,float(np.quantile(reference,.95))


def coupons(output):
    arms, views = {}, []
    for grid, step in SAMPLES:
        with kernel("", FINE) if step==.5 else nullcontext():
            for support in ("prepared","smooth"):
                key = f"{support}/{grid}/{step:g}"
                options = list(coupon_set(support,grid))
                _,target,doc = options[0]
                loaded,_,_,_,scale = coupon(doc,target,loaded=True)
                rows = {"loaded control": loaded}
                for label,target,doc in options:
                    report,rgb,color,width,_ = coupon(doc,target)
                    report["visible"] = compare_color(color,width,scale)
                    rows[label] = report
                    if grid==4 and step==1.:
                        views.append((f"{support.capitalize()} · {label}",rgb))
                arms[key] = rows
    height = views[0][1].shape[0]
    image = Image.new("RGB",(views[0][1].shape[1]+16,len(views)*(height+24)+8),"#f8f5ee")
    draw = ImageDraw.Draw(image)
    for i,(label,rgb) in enumerate(views):
        y = i*(height+24)
        draw.text((8,y+5),label,fill="#1f2020")
        image.paste(Image.fromarray(rgb),(8,y+22))
    image.save(output/"Lean-pulls.png")
    return arms


def lean_on_path(action, width):
    points = np.asarray(action["points"])
    _, arc = path_length(action)
    center = .63*arc[-1]
    entries = zip(center + width*HALF_WIDTH*np.array([-1., 0., 1.]), (0., -LEAN, 0.), strict=True)
    inserted = []
    for location, change in entries:
        end = np.searchsorted(arc, location)
        a, b = points[end-1:end+1]
        fraction = (location-arc[end-1])/(arc[end]-arc[end-1])
        point = a + fraction*(b-a)
        # Match the engine's shortest-angle interpolation across the angle wrap.
        turn = b[4]-a[4]
        point[4] = a[4]+fraction*(turn-360.*np.rint(turn/360.))
        point[5] += change
        inserted.append(point)
    poses = np.vstack((points, inserted))
    poses = poses[np.argsort(poses[:, 0])]
    assert (np.abs(poses[:, 5])<=1.).all()
    return dict(action, points=poses.tolist()), inserted[1][1]


def passage_stroke(brush, action):
    brush.apply(action)
    state = brush.stats()
    _, balance = check_ledger(brush)
    tag = state["tracer"]
    return dict(**state["last_stroke"], held=state["brushes"]["flat"]["load"],
                tagged_deposit=tag["last_deposited"], tagged_pickup=tag["last_picked_up"],
                tagged_held=tag["on_brushes"]["flat"], ledger_error=balance)


def passage(output):
    doc = read_study(PASSAGE)
    setup(doc)
    assert doc["actions"][PASSAGE_LOAD]["op"]=="load"
    doc["actions"][PASSAGE_LOAD]["tracer"] = 1.
    prior = doc["actions"][:PASSAGE_START]
    actions = doc["actions"][PASSAGE_START:PASSAGE_START+3]
    assert all(a["op"]=="stroke" and a["brush"]=="flat"
               for a in doc["actions"][PASSAGE_LOAD+1:PASSAGE_START+3])
    edited, center = lean_on_path(actions[0], doc["brushes"]["flat"])
    pitch = doc["canvas"]["ground_map"]["mm_per_unit"]/doc["canvas"]["pixels_per_unit"]
    unit = doc["canvas"]["ground_map"]["paint_unit_um"]
    x, _, _, _ = PASSAGE_CROP
    width = doc["brushes"]["flat"]
    center = round(center) - x
    columns = slice(center-width, center+width)
    report = {}
    views = {}
    # Start both sampling comparisons from the same accumulated underpaint
    # and inventory. Refine only the three measured gestures.
    with TemporaryFile() as cache:
        with Engine(doc) as brush:
            for action in prior:
                brush.apply(action)
            parent = digest(brush, "flat")
            native_stream(brush, cache, writing=True)
            before = image_at(brush, PASSAGE_CROP)
            old = crop_fields(brush, PASSAGE_CROP, ("amount",))["amount"]
        for step in (1., .5):
            rows = {}
            with kernel("", FINE) if step==.5 else nullcontext():
                for label, first in (("Recorded lean", actions[0]), ("One lean pulse", edited)):
                    with Engine(doc) as brush:
                        cache.seek(0)
                        native_stream(brush, cache, writing=False)
                        brush.tracer_in_use = True
                        assert digest(brush, "flat")==parent
                        first_report = passage_stroke(brush, first)
                        new = crop_fields(brush, PASSAGE_CROP, ("amount",))["amount"]
                        film = (new-old)*unit
                        rgb = image_at(brush, PASSAGE_CROP)
                        rows[label] = dict(strokes=[first_report, *(passage_stroke(brush, a) for a in actions[1:])],
                                           first_added_area_mm2=float((film[:,columns]>=5.).sum()*pitch**2))
                        views[step, label] = rgb, image_at(brush, PASSAGE_CROP)
            for stage, index in (("first", 0), ("after_three", 1)):
                original = views[step, "Recorded lean"][index]
                revised = views[step, "One lean pulse"][index]
                delta = np.abs(original.astype(np.int16)-revised).max(axis=2)
                rows[f"{stage}_pixels_different_by_five"] = int((delta>=5).sum())
            report[f"{step:g}"] = rows
    _, _, w, h = PASSAGE_CROP
    plate = Image.new("RGB", (3*(w+8)+8, 2*(h+28)+8), "#f8f5ee")
    draw = ImageDraw.Draw(plate)
    for i,(label,rgb) in enumerate((("Before the three pulls", before),
                                    *((label, views[1.,label][0]) for label in ("Recorded lean", "One lean pulse")),
                                    *((label+" after three pulls", views[1.,label][1])
                                      for label in ("Recorded lean", "One lean pulse")))):
        col, row = (i, 0) if i < 3 else (i-2, 1)
        left, top = 8+(w+8)*col, (h+28)*row
        draw.text((left, top+5), label, fill="#1f2020")
        plate.paste(Image.fromarray(rgb),(left, top+22))
    plate.save(output/"Thaw-II-passage.png")
    with PASSAGE.open("rb") as data:
        source = file_digest(data, "sha256").hexdigest()
    save(output/"painted-passage.json", dict(kernel=NATIVE_ID, fixture=PASSAGE.name, fixture_sha256=source,
                                             prefix_actions=PASSAGE_START, tagged_load_index=PASSAGE_LOAD,
                                             crop=PASSAGE_CROP, revised_action=edited,
                                             parent_paint_sha256=parent["amount"], parent_hair_sha256=parent["hair"],
                                             samples=report))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--sheet", type=Path, help="compare the original oil photograph and bench pulls")
    mode.add_argument("--passage", action="store_true", help="replay the held-out painting gestures")
    parser.add_argument("output",type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True,exist_ok=True)
    if args.passage:
        passage(args.output)
        return
    report = dict(kernel=NATIVE_ID, samples_per_width=DENSITY, window_widths=2.,
                  controls=controls(), physical_sheet_sha256=file_sha256(args.sheet),
                  photographed=photos(args.sheet), coupons=coupons(args.output))
    save(args.output/"continuity.json",report)


if __name__=="__main__":
    main()
