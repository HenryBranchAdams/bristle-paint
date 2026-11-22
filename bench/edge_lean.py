"""Check paint available to the other edge of a flat after two pulls."""

from argparse import ArgumentParser
from base64 import b64decode, b64encode
from copy import deepcopy
import ctypes as ct
from hashlib import sha256
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from coated_refill import compare
from contact_delivery import extend_body
from engine import Engine, HAIR_FIELDS, NATIVE_ID
from flick_loading import stocks
from material_grid import regrid
from normal_relaxation import measure
from second_pull import image_at, study
from selective_wipe import wipe_across
from shoreline_contact import FIXTURES, read_study
from sideways_feed import instrument
from support_handoff import check_ledger, surface
from tip_to_coat import setup
from track_takeover import travel
from wet_tile import save


EDGE_LEAN = .62
EDGE_PRESSURE = .20
CONTACT = HAIR_FIELDS.index("contact")
SAMPLES = (("50 um", 1., 1), ("fine movement", .5, 1), ("25 um", 1., 2))


def lanes(support):
    doc, _ = study(.86, support)
    setup(doc)
    first, second, short = deepcopy(doc["actions"][1:4])
    width = extend_body(doc)
    bed = doc["canvas"]["ground_map"]
    heights = np.frombuffer(b64decode(bed["height_um_f32le"]), "<f4").reshape(bed["height"], width)
    heights = heights[np.arange(500) % len(heights)]
    bed.update(height=500, height_um_f32le=b64encode(heights.tobytes()).decode())
    doc["canvas"]["height"] = 500
    receivers = [dict(short, points=[[t, x, y + shift, p, a] for t, x, y, p, a in short["points"]])
                 for shift in (100, 200)]
    doc["actions"] = [doc["actions"][0], first, second, doc["actions"][3], *receivers]
    return doc


def lean_pull(action, pressure, lean):
    command = travel(action, pressure, "straight", 1)
    for point in command["points"]:
        point[5] = lean if point[3] > 0 else 0.
    return command


def contact(brush, action, interval_ms=5.):
    start, end = (action["points"][i][0] for i in (1, -2))
    tool = action["brush"]
    times, overlap, firm = [], [], []

    def observe(ms):
        if start <= ms <= end:
            times.append(ms)
            overlap.append(brush.firm_overlap_mm(tool))
            hairs = np.asarray(brush.hair_states(tool)).reshape(-1, len(HAIR_FIELDS))
            firm.append(hairs[:, CONTACT] == 1)

    brush.apply(action, observer=observe, interval_ms=interval_ms)
    weights = np.gradient(times)
    return float(np.average(overlap, weights=weights)), np.average(firm, weights=weights, axis=0)


def match(value, predict, lower, upper):
    if not predict(lower) < value < predict(upper):
        raise ValueError("the dry contact target is outside the tested approach")
    for _ in range(15):
        middle = (lower + upper) / 2
        if predict(middle) < value:
            lower = middle
        else:
            upper = middle
    return (lower + upper) / 2


def dry_overlap(doc, action, interval_ms=5.):
    with Engine(doc) as brush:
        return contact(brush, action, interval_ms)[0]


def coupon_read(brush, rect, action, labeled, observe):
    assert not any(brush.surface("amount", rect))
    overlap, tagged_contact = None, None
    if observe:
        overlap, firm = contact(brush, action)
        tagged_contact = float(firm[labeled].sum())
    else:
        brush.apply(action)
    stats = brush.stats()["last_stroke"]
    assert stats["picked_up"] == 0.
    rgb = image_at(brush, rect)
    ground = brush.config["canvas"]["ground_map"]
    depth = surface(brush, "amount", rect) * ground["paint_unit_um"]
    amount = stats["deposited"]
    complete_volume = depth.sum(dtype=float) / (ground["paint_unit_um"] * brush.pixels_per_unit**2)
    np.testing.assert_allclose(complete_volume, amount, rtol=1e-6)
    tracer = surface(brush, "tracer", rect)
    held, error = check_ledger(brush)
    start, end = (round(action["points"][i][1]) - rect[0] for i in (1, -2))
    late = depth[:, round(start + .75 * (end - start)):end]
    cell_area = (ground["mm_per_unit"] / brush.pixels_per_unit)**2
    areas = {str(t): float(((late > 0) if t == 0 else (late >= t)).sum() * cell_area)
             for t in (0, 1, 2, 5)}
    return (dict(mean_overlap_mm=overlap, mean_tagged_tips_touching=tagged_contact,
                 volume=amount, traced=float(tracer.sum(dtype=float) / brush.pixels_per_unit**2),
                 tag_held=held, stores=stocks(brush).sum(axis=0).tolist(), late_area_by_um_mm2=areas,
                 late_peak_um=float(late.max()), rgb_sha256=sha256(rgb).hexdigest(),
                 depth_sha256=sha256(depth).hexdigest(), ledger_error=error), rgb)


def coupon(base, pressures, previous, third, step, sampling, *, tag=True):
    load, first, second, changed, *receivers = base["actions"]
    doc = dict(base, actions=[load, lean_pull(first, pressures[previous], previous),
               lean_pull(second, pressures[previous], previous), lean_pull(changed, pressures[third], third),
               *(lean_pull(a, pressures[previous], previous) for a in receivers)])
    doc = regrid(doc, doc["canvas"]["pixels_per_unit"] * sampling)
    load, first, second, changed, *receivers = doc["actions"]
    with Engine(doc) as brush:
        brush.apply(dict(load, amount=.20))
        target = stocks(brush).sum()
    with Engine(doc) as brush:
        brush.lib.bp_audit_contact_step(brush.handle, step)
        brush.apply(load)
        wipes = wipe_across(brush, "Even", target)
        brush.apply(first)
        overlap, firm = contact(brush, second)
        selected = firm < .1
        held = stocks(brush)
        signature = sha256(brush.hair_states("flat")).hexdigest()
        if tag:
            mask = (ct.c_uint8 * len(selected))(*selected.astype(np.uint8))
            assert brush.lib.bp_tag_lifted_hairs(brush.handle, brush.brushes["flat"], mask, len(mask))
        brush.tracer_in_use = True
        rows, images = [], []
        for i, action in enumerate((changed, *receivers), 2):
            rect = (0, i * 100 * sampling, brush.width, 100 * sampling)
            row, rgb = coupon_read(brush, rect, action, selected, i == 2)
            rows.append(row)
            images.append(rgb)
    tagged = float(held[selected, :2].sum())
    if tag:
        np.testing.assert_allclose(tagged, sum(row["traced"] for row in rows) + rows[-1]["tag_held"], rtol=1e-5)
    record = dict(prefix=signature, prior_overlap_mm=overlap, held=float(held.sum()),
                  tagged_interior=tagged, tagged_hairs=np.flatnonzero(selected).tolist(), pulls=rows)
    return record, images, dict(doc, actions=[load, *wipes, first, second, changed, *receivers])


def coupon_plate(path, panels, end):
    page = Image.new("RGB", (end + 255, 117 * len(panels)), "#f7f3ec")
    draw = ImageDraw.Draw(page)
    for i, (label, rgb) in enumerate(panels):
        top = 117 * i
        draw.text((8, top + 1), label, fill="#26221f")
        draw.text((end + 19, top + 1), "Late body at native size", fill="#26221f")
        page.paste(Image.fromarray(rgb[:, :end]), (0, top + 17))
        page.paste(Image.fromarray(rgb[19:81, end-263:end-37]), (end + 19, top + 35))
    page.save(path)


def matched_pressures(smooth):
    action = smooth["actions"][3]
    target = dry_overlap(smooth, lean_pull(action, EDGE_PRESSURE, EDGE_LEAN))
    pressures = {EDGE_LEAN: EDGE_PRESSURE}
    for lean in (-EDGE_LEAN, 0.):
        pressures[lean] = match(target, lambda p: dry_overlap(smooth, lean_pull(action, p, lean)), .08, .4)
    return target, pressures


def bare_pulls(output):
    smooth = lanes("smooth")
    action = smooth["actions"][3]
    target, pressures = matched_pressures(smooth)
    results, panels = {}, []
    for support, doc in (("prepared", lanes("prepared")), ("smooth", smooth)):
        for name, step, sampling in SAMPLES:
            for previous in (EDGE_LEAN, -EDGE_LEAN):
                label = f"{support}/{name}/{previous:+g}"
                group = results[label] = {}
                for arm, third in (("same edge", previous), ("other edge", -previous), ("level", 0.)):
                    row, images, replay = coupon(doc, pressures, previous, third, step, sampling)
                    group[arm] = row
                    if name == "50 um":
                        control, _, _ = coupon(doc, pressures, previous, third, step, sampling, tag=False)
                        for expected, unmarked in zip(row["pulls"], control["pulls"], strict=True):
                            for key in ("rgb_sha256", "depth_sha256"):
                                assert expected[key] == unmarked[key]
                        if previous == EDGE_LEAN:
                            panels.append((f"{support.title()}, {arm}, pull 3", images[0]))
                        if support == "prepared" and previous == EDGE_LEAN and arm != "level":
                            save(output / f"{arm.replace(' ', '-')}.json", replay)
                    print(label, arm, [round(pull["volume"], 3) for pull in row["pulls"]], flush=True)
                assert len({branch["prefix"] for branch in group.values()}) == 1
    end = round(action["points"][-1][1]) + 30
    coupon_plate(output / "Third-pulls.png", panels, end)
    save(output / "coupons.json", dict(kernel=NATIVE_ID, dry_overlap_mm=target,
         pressure_by_lean=pressures, tag_passive_at_50_um=True, results=results))


def cadence(output):
    """Look for travel-period structure on the same third pull."""
    smooth = lanes("smooth")
    _, pressures = matched_pressures(smooth)
    crop = (88, 222, 540, 53)
    results = {}
    for support, starter in (("smooth", smooth), ("prepared", lanes("prepared"))):
        load, *actions = starter["actions"][:4]
        first, second, third = [lean_pull(action, pressures[lean], lean)
                               for action, lean in zip(actions, (EDGE_LEAN, EDGE_LEAN, -EDGE_LEAN))]
        for sampling in (1, 2):
            doc = regrid(dict(starter, actions=[first, second, third]),
                         starter["canvas"]["pixels_per_unit"] * sampling)
            rect = tuple(value * sampling for value in crop)
            with Engine(doc) as brush:
                brush.apply(dict(load, amount=.20))
                target = stocks(brush).sum()
            prefix = None
            for mode, footprint in ((1, "cell_integral"), (2, "swept_cell_integral")):
                for step in (1., .5, .25):
                    with Engine(doc) as brush:
                        brush.apply(load)
                        wipe_across(brush, "Even", target)
                        for action in doc["actions"][:2]:
                            brush.apply(action)
                        signature = (sha256(brush.hair_states("flat")).hexdigest(), brush.canvas_amount())
                        if prefix is None:
                            prefix = signature
                        assert signature == prefix
                        brush.lib.bp_integrate_footprint(brush.handle, mode)
                        brush.lib.bp_audit_contact_step(brush.handle, step)
                        brush.apply(doc["actions"][2])
                        ground = brush.config["canvas"]["ground_map"]
                        pitch = ground["mm_per_unit"] / brush.pixels_per_unit
                        depth = surface(brush, "amount", rect).astype(float) * ground["paint_unit_um"]
                        paint = brush.stats()["last_stroke"]["deposited"]
                    window = np.hanning(depth.shape[1])
                    centered = (depth - depth.mean(axis=1, keepdims=True)) * window
                    power = np.square(np.abs(np.fft.rfft(centered, axis=1))).sum(axis=0)
                    total = np.square(np.abs(np.fft.rfft(depth * window, axis=1))).sum()
                    frequencies = np.fft.rfftfreq(depth.shape[1], d=pitch)
                    cadence_band = (frequencies >= 5.2) & (frequencies <= 9.2)
                    peak = int(np.argmax(np.where(cadence_band, power, 0.)))
                    key = f"{support}/{pitch:g} mm/{footprint}/{step:g}"
                    results[key] = dict(volume=paint, positive_area_mm2=float((depth > 0).sum() * pitch**2),
                        above_one_um_mm2=float((depth >= 1).sum() * pitch**2),
                        rms_ratio_above_four_cycles_per_mm=float(np.sqrt(power[frequencies >= 4].sum() / total)),
                        strongest_cycles_per_mm_in_band=float(frequencies[peak]))
                    print(key, results[key], flush=True)
    save(output / "cadence.json", dict(kernel=NATIVE_ID, crop_at_50_um=crop,
         nominal_pose_spacing_mm=.144, three_motions=[first, second, third], results=results))


def opposite(action, gain):
    return dict(action, points=[[t, x, y, gain * p, angle, -lean] for t, x, y, p, angle, lean in action["points"]])


def painted(output):
    source = FIXTURES / "thaw-ii-shoreline.json.gz"
    doc = read_study(source)
    setup(doc)
    topup, first, end = 140, 143, 146
    doc["actions"] = doc["actions"][:end]
    doc["actions"][topup]["tracer"] = 1.
    tool = "small"
    original = doc["actions"][first]
    assert doc["actions"][topup]["mode"] == "topup"
    assert all(action["op"] == "stroke" and action["brush"] == tool for action in doc["actions"][topup+1:])

    dry = deepcopy(doc)
    bed = dry["canvas"]["ground_map"]
    zeros = bytes(len(b64decode(bed["height_um_f32le"])))
    bed.update(height_um_f32le=b64encode(zeros).decode(), datum_um=0, sample_id="Smooth contact-only control")
    target = dry_overlap(dry, original, 1.)
    gain = match(target, lambda value: dry_overlap(dry, opposite(original, value), 1.), .6, 1.35)
    edited = opposite(original, gain)
    matched = dry_overlap(dry, edited, 1.)
    assert abs(matched / target - 1.) < .002
    crop = (497, 496, 148, 105)

    def configure(brush, step, edit):
        brush.lib.bp_audit_contact_step(brush.handle, step)
        brush.edit_edge = edit

    def read(brush, action, crop, step, scale, tape):
        command = edited if brush.edit_edge and action is original else action
        before = image_at(brush, crop)
        early = surface(brush, "amount", crop)
        row, rgb = measure(brush, command, crop, step, scale, tape)
        stats = brush.stats()["last_stroke"]
        delta = (surface(brush, "amount", crop) - early) * doc["canvas"]["ground_map"]["paint_unit_um"]
        row.update(cells_gaining_5um=int((delta >= 5).sum()),
                   cells_losing_5um=int((delta <= -5).sum()), gross_pickup=stats["picked_up"],
                   net_volume=stats["deposited"] - stats["picked_up"],
                   visible_sites=int((np.abs(before.astype(np.int16) - rgb).max(axis=2) >= 5).sum()))
        return row, rgb

    results = {}
    for step in (1., .5):
        results[f"{step:g}"] = compare(doc, first, crop, step, output / f"Thaw-{step:g}.png",
            (("Usual edge", False), ("Other edge", True)), configure=configure, read_stroke=read, compare_pixels=True)
    save(output / "painting.json", dict(kernel=NATIVE_ID, source_sha256=sha256(source.read_bytes()).hexdigest(),
         topup_revision=topup + 1, compared_revisions=list(range(first + 1, end + 1)), crop=crop,
         original=original, opposite_edge=edited, dry_mean_overlap_mm=[target, matched], results=results))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    cases = {"coupons": bare_pulls, "cadence": cadence, "painting": painted}
    parser.add_argument("case", choices=cases)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    with instrument():
        cases[args.case](args.output)
