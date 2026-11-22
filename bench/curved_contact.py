"""Trace physical tip motion and direct paint sources through the same curved gesture."""
import argparse
import base64
from contextlib import nullcontext
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from blue_lanes import chroma
from coat_pulses import FINE
from contact_delivery import extend_body, gesture, start
from flick_loading import stocks
from live_squeeze import EVENT
from material_grid import regrid
from relief_displacement import kernel
from second_pull import image_at, study
from support_handoff import check_ledger
from track_reference import regions
from track_takeover import center_contacts, source_field, track_stats
from wet_tile import Engine, NATIVE_ID
from wipe_delivery import frame

ARMS = ("Fixed ferrule angle", "Follow the curve", "Turn onto the edge")
LEAN_AMPLITUDES = (0., -.82, .82)
LEAN_LABELS = ("Angle only", "Lean toward first ferrule edge", "Lean toward the other edge")
CASES = (("Loaded", .58), ("Wipe left", .44))
SAMPLINGS = ("standard", "half-movement", "25um")


def prepared_fixture(support, finer):
    document, paint = study(.86, support)
    document.pop("leveling")
    document["wet_rework"]["pressure_solver"] = "fast"
    document["canvas"]["ground_map"]["tip_transfer"] = "local_relief"
    receivers = document["actions"][2:4]
    document["actions"] = document["actions"][:2]
    extend_body(document)
    canvas = document["canvas"]
    ground = canvas["ground_map"]
    original = np.frombuffer(base64.b64decode(ground["height_um_f32le"]), "<f4").reshape(ground["height"], ground["width"])
    tiled = original[np.arange(536) % original.shape[0], :]
    canvas["height"] = len(tiled)
    ground.update(height=len(tiled), height_um_f32le=base64.b64encode(tiled.tobytes()).decode())
    for index, command in enumerate(receivers):
        command["points"] = [[t, x, 322 + 125 * index, pressure, yaw] for t, x, _, pressure, yaw in command["points"]]
    document["actions"].extend(receivers)
    if finer:
        document = regrid(document, 8)
    return document, paint


def curved_path(command, width, peak, arm, lean=0.):
    knots = np.asarray(gesture(command, peak)["points"])
    knots[:, 1] -= knots[0, 1]
    distances = knots[:, 1]
    span = float(distances[-1])
    stations = np.unique(np.r_[np.linspace(0, span, 169), distances])
    # Integrate one smooth S bend at fixed distance and time. Only ferrule
    # orientation changes between arms.
    def heading(distance):
        u = np.clip((distance / width - 2.0) / 6.0, 0, 1)
        return np.deg2rad(58 * np.sin(2 * np.pi * u) * np.sin(np.pi * u))

    angles = heading(stations)
    direction = heading((stations[1:] + stations[:-1]) * .5)
    step = np.diff(stations)
    x0 = command["points"][0][1]
    x = x0 + np.r_[0., np.cumsum(step * np.cos(direction))]
    y = width * 1.5 + np.r_[0., np.cumsum(step * np.sin(direction))]
    yaw = np.full_like(stations, 90.)
    if arm != ARMS[0]:
        yaw += np.rad2deg(angles)
    u = np.clip((stations / width - 2.25) / 3., 0, 1)
    edge = np.sin(np.pi * u) ** 2
    if arm == ARMS[2]:
        yaw -= 69 * edge
    ms = np.interp(stations, distances, knots[:, 0])
    pressure = np.interp(stations, distances, knots[:, 3])
    pose = [ms, x, y, pressure, yaw]
    if lean:
        pose.append(edge * lean)
    points = np.column_stack(pose)
    return dict(command, points=points.tolist()), stations, angles


def transverse_grid(command, travel, headings, width, rect, pixel_step=1.):
    points = np.array(command["points"])
    stations = np.arange(.5 * pixel_step, travel[-1], pixel_step)
    theta = np.interp(stations, travel, headings)
    vx, vy = -np.sin(theta), np.cos(theta)
    transverse = np.arange(-.82 * width, .82 * width, pixel_step)
    assert np.all(np.abs(np.gradient(theta, stations)) * max(abs(transverse)) < 1), "cross sections reach an inner cusp"
    x = np.interp(stations, travel, points[:, 1])[:, None] + transverse * vx[:, None] - rect[0] - .5
    y = np.interp(stations, travel, points[:, 2])[:, None] + transverse * vy[:, None] - rect[1] - .5
    # Keep the same geometry for pigment, material and the source map.
    valid = (x >= 0) & (x <= rect[2] - 1) & (y >= 0) & (y <= rect[3] - 1)
    x, y = np.clip(x, 0., rect[2] - 1.), np.clip(y, 0., rect[3] - 1.)
    x0, y0 = x.astype(np.intp), y.astype(np.intp)
    x1, y1 = np.minimum(x0 + 1, rect[2] - 1), np.minimum(y0 + 1, rect[3] - 1)
    u, v = x - x0, y - y0

    def sample(field):
        row0 = field[..., y0, x0] * (1 - u) + field[..., y0, x1] * u
        row1 = field[..., y1, x0] * (1 - u) + field[..., y1, x1] * u
        return np.where(valid, row0 * (1 - v) + row1 * v, 0.)

    return stations, valid, sample


def geometry_shift(times, states, distance, width):
    fields = np.asarray(states)
    phase = np.asarray(times)
    support = np.isin(fields[:, :, 4], (1, 3))
    samples = np.arange(2.1 * width, 7.65 * width, .12 * width)
    first = np.interp(samples, distance, phase)
    later = np.interp(samples + width / 3, distance, phase)
    old = np.searchsorted(phase, first).clip(0, len(phase)-1)
    new = np.searchsorted(phase, later).clip(0, len(phase)-1)
    drift, rotation, new_neighbors, supported_delta = [], [], [], []
    for a, b in zip(old, new):
        common = support[a] & support[b]
        supported_delta.append(int(np.count_nonzero(support[a] != support[b])))
        if common.sum() < 3:
            continue
        left, right = (fields[row, common, 2:4].astype(float) for row in (a, b))
        left -= left.mean(axis=0)
        right -= right.mean(axis=0)
        u, _, vt = np.linalg.svd(left.T @ right)
        proper = np.diag([1., np.linalg.det(u @ vt)])
        fit = u @ proper @ vt
        radius = float(np.median(fields[a, common, 5]))
        drift.append(float(np.sqrt(np.mean(np.sum((left @ fit - right) ** 2, axis=1))) / radius))
        rotation.append(float(np.degrees(np.arctan2(fit[0, 1], fit[0, 0]))))
        rad = fields[a, common, 5]
        near = [(np.linalg.norm(z[:, None] - z[None, :], axis=-1) <= (rad[:, None] + rad[None, :])) for z in (left, right)]
        new_neighbors.append(int(np.count_nonzero(np.triu(near[0] != near[1], k=1))))
    return dict(pairs=len(drift), rms_shape_change_radius=np.percentile(drift,[50,90,99]).tolist(),
                abs_rigid_turn_deg=np.percentile(np.abs(rotation),[50,90,99]).tolist(),
                fraction_changing_overlap=float(np.mean(np.array(new_neighbors) > 0)),
                median_overlap_pair_changes=float(np.median(new_neighbors)),
                fraction_changing_support=float(np.mean(np.array(supported_delta)>0)))


def compare_sources(native, offset):
    """Isolate the transverse profiles from the quantities behind each profile."""
    left, right = native[:, :, :-offset], native[:, :, offset:]
    m0, m1 = left.sum(axis=1), right.sum(axis=1)
    present = (m0 > .01) & (m1 > .01)
    mass_factor = np.divide(m1, m0, where=present, out=np.zeros_like(m0))
    profile_factor = np.divide(m0, m1, where=present, out=np.zeros_like(m1))
    old, new = left * present[:, None], right * present[:, None]
    supply = old * mass_factor[:, None]
    footprint = new * profile_factor[:, None]
    weights = np.minimum(left.sum(axis=0), right.sum(axis=0))
    valid = (weights >= .1) & np.all(np.stack([t.sum(axis=0) > .01 for t in (old, new, supply, footprint)]), axis=0)

    def turnover(alt):
        a, b = (np.divide(t, t.sum(axis=0), where=t.sum(axis=0)>0, out=np.zeros_like(t)) for t in (old,alt))
        return float(np.average(1-np.minimum(a,b).sum(axis=0)[valid],weights=weights[valid]))

    omitted = (left * ~present[:,None]).sum() + (right * ~present[:,None]).sum()
    return dict(actual=turnover(new), with_quantity_only=turnover(supply), with_print_position_and_shape_only=turnover(footprint),
                fraction_pair_volume_from_appearing_or_disappearing_sources=float(omitted / (left.sum()+right.sum())),
                same_sites=int(valid.sum()))


def first_pull(brush, action, arc, angles, paint, scale):
    ppu = brush.pixels_per_unit
    width = brush.config["brushes"]["flat"]
    rect = (0, 0, brush.width, round(4.25*width))
    blank = image_at(brush, rect)
    initial = stocks(brush).sum(axis=0,dtype=float)
    blocks, times, hairs = [], [], []

    def observe(ms):
        hairs.append(frame(brush).copy())
        times.append(ms)

    brush.apply(action, observer=observe, interval_ms=3, transfer_sink=lambda tape: blocks.append(bytes(tape)))
    events = np.frombuffer(b"".join(blocks), EVENT)
    stroke = brush.stats()["last_stroke"]
    residual = check_ledger(brush)[1]
    np.testing.assert_allclose(events["volume"][events["kind"]>0].sum(), stroke["deposited"], rtol=0, atol=.003)
    material = brush.config["canvas"]["ground_map"]["paint_unit_um"]
    stations, valid, sample = transverse_grid(action, arc, angles, width, rect)
    rendered = image_at(brush,rect)
    contrast = sample((chroma(rendered) - chroma(blank)) / (chroma(paint)-chroma(blank)))
    body = (stations >= 2.1 * width) & (stations <= 8 * width)
    strength = contrast[body & valid.any(axis=1)]
    if scale is None:
        scale = float(np.quantile(strength, .95))
    raw, _ = source_field(events, rect, len(hairs[0]), material * ppu**2)
    unrolled = sample(raw)[:,body].transpose(0,2,1)
    del raw
    center_contacts(unrolled, max(3, round(width/3) | 1))
    offset = round(width/3)
    details = compare_sources(unrolled, offset)
    track = track_stats(unrolled, offset)
    time_array = np.asarray(times)
    distance = np.interp(time_array,np.asarray(action["points"])[:,0],arc)
    contacts = geometry_shift(time_array, hairs, distance, width)
    peak = max(point[3] for point in action["points"])
    start_lift = max(point[0] for point in action["points"] if point[3] == peak)
    during_lift = (events["kind"] > 0) & (events["ms"] > start_lift + 1e-6)
    deposit_lift = float(events["volume"][during_lift].sum(dtype=float))
    return dict(total=stroke["deposited"], pickup=stroke["picked_up"], pushed=stroke["displaced_volume"], balance=residual,
                lift_deposit=deposit_lift, initial_stores=initial.tolist(), final_stores=stocks(brush).sum(axis=0,dtype=float).tolist(),
                shape=contacts, tracks=track, matched_sources=details,
                visible=regions(contrast/scale,valid,stations,float(arc[-1]),width)), Image.fromarray(rendered), scale


def run(args):
    args.output.mkdir(parents=True, exist_ok=True)
    if args.lean:
        comparisons = [(name, ARMS[2], lean) for name, lean in zip(LEAN_LABELS, LEAN_AMPLITUDES, strict=True)]
    else:
        comparisons = [(arm, arm, 0.) for arm in ARMS]
    evidence = {}
    for sampling in args.sampling:
        evidence[sampling] = {}
        with kernel(substitutions=FINE) if sampling == "half-movement" else nullcontext():
            for support in args.support:
                doc, paint = prepared_fixture(support, sampling == "25um")
                load, first, *continuation = doc["actions"]
                width = doc["brushes"]["flat"]
                with Engine(doc) as brush:
                    brush.apply(dict(load, amount=.36))
                    target = stocks(brush).sum()
                rows = {}
                images = []
                for case, pressure in CASES:
                    scale = None
                    rows[case] = {}
                    same_stock = None
                    for label, arm, lean in comparisons:
                        with Engine(doc) as brush:
                            start(brush, load, case, target)
                            stock = stocks(brush)
                            if same_stock is None:
                                same_stock = stock
                            np.testing.assert_array_equal(stock, same_stock)
                            action, arc, angles = curved_path(first, width, pressure, arm, lean)
                            result, image, scale = first_pull(brush, action, arc, angles, paint, scale)
                            follow = []
                            views = []
                            for command in continuation:
                                center = round(command["points"][0][2])
                                grip = round(.82 * width)
                                mark_width = min(brush.width, round(command["points"][-1][1] + width * .5))
                                rect = (0, center - grip, mark_width, 2 * grip)
                                assert not any(brush.surface("amount",rect)), (sampling,support,case,arm)
                                brush.apply(gesture(command,pressure))
                                residual=check_ledger(brush)[1]
                                stats=brush.stats()["last_stroke"]
                                follow.append(dict(deposit=stats["deposited"], pickup=stats["picked_up"],pushed=stats["displaced_volume"], balance=residual))
                                views.append(Image.fromarray(image_at(brush, rect)))
                            result["next_pulls"] = follow
                        rows[case][label] = result
                        images.append((case, label, image, *views))
                        print(sampling, support, case, label, round(result["total"], 2), result["matched_sources"], flush=True)
                evidence[sampling][support] = rows
                if sampling == "standard":
                    draw_plate(images, args.output / f"{support}.png")
    condition = "lean" if args.lean else "ferrule angle"
    report = dict(kernel=NATIVE_ID, description=f"Same S path, pressure and time with different {condition}", rows=evidence)
    (args.output / "measurements.json").write_text(json.dumps(report, indent=2) + "\n")


def draw_plate(rows, output):
    _,_,main,one,two=rows[0]
    height=main.height+one.height+19
    width=main.width
    plate=Image.new("RGB",(width, height*len(rows)), "#f8f3e7")
    draw=ImageDraw.Draw(plate)
    for i,(case,arm,mark,pull1,pull2) in enumerate(rows):
        y=i*height
        draw.text((4,y+3),f"{case} · {arm}",fill="black")
        plate.paste(mark,(0,y+17))
        plate.paste(pull1,(0,y+17+mark.height))
        plate.paste(pull2,(pull1.width+5,y+17+mark.height))
    plate.save(output)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    destination = p.add_mutually_exclusive_group(required=True)
    destination.add_argument("--output", type=Path)
    destination.add_argument("--example", type=Path, help="save the loaded edge turn and two further pulls as a study")
    p.add_argument("--lean",action="store_true",help="hold the edge turn fixed and vary the sideways pressure")
    p.add_argument("--support", choices=("prepared","smooth"), nargs="+", default=("prepared","smooth"))
    p.add_argument("--sampling",choices=SAMPLINGS,nargs="+",default=SAMPLINGS)
    options = p.parse_args()
    if options.example:
        doc, _ = prepared_fixture("prepared", False)
        load, path, *continuation = doc["actions"]
        width = doc["brushes"]["flat"]
        turn, _, _ = curved_path(path, width, .58, ARMS[2])
        doc["actions"] = [load, turn, *(gesture(command, .58) for command in continuation)]
        options.example.parent.mkdir(parents=True, exist_ok=True)
        options.example.write_text(json.dumps(doc) + "\n")
    else:
        run(options)
