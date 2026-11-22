"""Measure intermittent tracks through six oil scans and matched engine replays."""
import argparse
from contextlib import nullcontext
from hashlib import file_digest
import json
from pathlib import Path
from zipfile import ZipFile

import numpy as np
from PIL import Image, ImageDraw

from rework_trials import Engine, ROOT, save
from engine import NATIVE_ID, TRANSFER_KINDS
from live_squeeze import EVENT


LOADS = (.20, .86)
STRONG = (.40, .65)
PALE = .20


def window(mask, lo, hi):
    """Return the count of true samples in each half-open longitudinal interval."""
    sums = np.vstack((np.zeros((1, mask.shape[1]), dtype=np.int32), np.cumsum(mask, axis=0)))
    return sums[hi] - sums[lo]


def neighborhood(field, offsets):
    left = np.zeros_like(field)
    right = np.zeros_like(field)
    for distance in offsets:
        if distance < field.shape[1]:
            left[:, distance:] |= field[:, :-distance]
            right[:, :-distance] |= field[:, distance:]
    return left, right


def event_centers(hits, radius):
    """Merge duplicate detections within one bristle-track width."""
    left = {tuple(pos) for pos in np.argwhere(hits)}
    events = []
    while left:
        top = min(left)
        stack = [top]
        component = []
        left.remove(top)
        while stack:
            a, b = stack.pop()
            component.append((a, b))
            for dy in range(-radius, radius + 1):
                for dx in range(-radius, radius + 1):
                    p = (a + dy, b + dx)
                    if p in left:
                        left.remove(p)
                        stack.append(p)
        events.append(np.asarray(component).T)
    return events


def interruption(con, valid, width, strong):
    # Width fractions stay fixed at finer output sampling. Motion is inferred,
    # so compare event counts and local relationships without aligning events.
    lead = max(2, round(.15 * width))
    gap = max(2, round(.10 * width))
    transition = max(1, round(.035 * width))
    neighbors = range(max(1, round(.075 * width)), max(2, round(.25 * width)) + 1)
    dark = (con >= strong) & valid
    pale = (con <= PALE) & valid
    lanes = max(1, round(.035 * width))
    # A broad segment can contain both colors without a longitudinal break.
    # Report this separately from the terminating-track metric below.
    persistent = np.zeros_like(dark)
    span = lead + gap
    if len(con) >= span:
        half = span // 2
        centers = np.arange(half, len(con) - (span - half) + 1)
        persistent[centers] = window(dark, centers - half, centers + (span - half)) >= np.ceil(.80 * span)
    left, right = neighborhood(persistent, neighbors)
    mixed = pale & (left | right)
    indices = np.arange(lead, len(con) - gap - transition + 1)
    if not indices.size:
        return dict(windows=0, breaks=0, breaks_with_neighbor=0, break_then_resume=0,
                    breaks_with_neighbors_both_sides=0, pale_sites_beside_strong=int(mixed.sum()),
                    pale_sites_between_strong=int((pale & left & right).sum()))
    lo = indices - lead
    hi = indices + transition + gap
    supported = window(valid, lo, hi) == lead + gap + transition
    before = window(dark, lo, indices) >= np.ceil(.80 * lead)
    after = window(pale, indices + transition, hi) >= np.ceil(.80 * gap)
    enduring = window(dark, lo, hi) >= np.ceil(.80 * (lead + gap + transition))
    broken = before & after & supported
    left_again, right_again = neighborhood(enduring, neighbors)
    adjacent = left_again | right_again
    interior = left_again & right_again
    # Once the pale gap has passed, look for a sustained return in this same lane.
    # Test a bounded recovery distance and count the original event only once.
    resume = np.zeros_like(broken)
    span_after = max(2, round(.12 * width))
    for lag in range(max(1, round(.35 * width)) + 1):
        after_end = hi + lag + span_after
        enough = after_end <= len(con)
        if not enough.any():
            break
        resume[enough] |= window(dark, hi[enough] + lag, after_end[enough]) >= np.ceil(.80 * span_after)
    events = event_centers(broken, lanes)
    def count(field):
        return sum(bool(field[tuple(component)].any()) for component in events)
    return dict(windows=int(supported.sum()), breaks=len(events),
                breaks_with_neighbor=count(adjacent), breaks_with_neighbors_both_sides=count(interior),
                break_then_resume=count(adjacent & resume), pale_sites_beside_strong=int(mixed.sum()),
                pale_sites_between_strong=int((pale & left & right).sum()))


def regions(contrast, valid, stations, length, width):
    # Fractions of the inferred path and the last width are spatial reporting
    # windows. They do not assert that normal pressure began or ended there.
    windows = {
        "body": (stations >= .20 * length) & (stations <= .70 * length),
        "last_width": stations >= length - width,
        "last_quarter_width": stations >= length - .25 * width,
    }
    result = {}
    for name, rows in windows.items():
        c, v = contrast[rows], valid[rows]
        d = c[v]
        result[name] = dict(
            sites=int(d.size), mean=float(d.mean()) if d.size else None,
            pale_fraction=float((d <= PALE).mean()) if d.size else None,
            strong_fraction={str(s): float((d >= s).mean()) for s in STRONG} if d.size else None,
            strong_sites={str(s): int((d >= s).sum()) for s in STRONG},
            structure={str(s): interruption(c, v, width, s) for s in STRONG},
        )
    return result


def registered_grid(archive, group, mark, sheet, scan, center, fitted_width):
    from ferrule_turn import ribs
    from lift_path import basis
    from track_ground import rgb_samples

    points = ribs(archive, group, mark)
    source = points[:, :3].reshape(-1, 2) * [sheet.shape[1], sheet.shape[0]]
    destination = points[:, 3:].reshape(-1, 2) * scan.size
    matrix = np.linalg.lstsq(np.c_[source, np.ones(len(source))], destination, rcond=None)[0]
    inverse = np.linalg.inv(np.vstack([matrix.T, [0, 0, 1]]))
    mapped_axis = center @ matrix[:2] + matrix[-1]
    arc = np.r_[0., np.cumsum(np.linalg.norm(np.diff(mapped_axis, axis=0), axis=1))]
    _, source_normals = basis(center)
    width = float(fitted_width * np.median(np.linalg.norm(source_normals @ matrix[:2], axis=1)))
    stations = np.arange(0., arc[-1] + 1e-8)
    along = np.column_stack([np.interp(stations, arc, coord) for coord in mapped_axis.T])
    _, normals = basis(along)
    offsets = np.arange(-int(.60 * width), int(.60 * width) + 1)
    native = along[:, None, :] + normals[:, None, :] * offsets[None, :, None]
    within = (native[..., 0] >= 0) & (native[..., 0] < scan.width - 1) & (native[..., 1] >= 0) & (native[..., 1] < scan.height - 1)
    physical_rgb = rgb_samples(np.asarray(scan, dtype=float), native)
    within &= np.isfinite(physical_rgb).all(axis=2)
    sheet_samples = native @ inverse[:2, :2].T + inverse[:2, 2]
    registration_error = np.linalg.norm(np.c_[source, np.ones(len(source))] @ matrix - destination, axis=1)
    info = dict(scan_size=list(scan.size), width_scan_pixels=width, length_scan_pixels=float(arc[-1]),
                affine_fit_error_pixels=np.quantile(registration_error, [.5, .9, 1.]).tolist(),
                valid_fraction=float(within.mean()))
    return sheet_samples, stations, float(arc[-1]), width, physical_rgb, within, info


def native_details(grids, width, length):
    """Keep both render and scan on the same one-pixel rectified grid."""
    slices = (slice(max(0, round(.45 * length - .75 * width)), round(.45 * length + .75 * width)),
              slice(max(0, round(length - 1.5 * width)), None))
    return [[Image.fromarray(np.uint8(np.clip(np.where(valid[span, :, None], rgb[span], 255)
                                             .transpose(1, 0, 2), 0, 255))) for rgb, valid in grids]
            for span in slices]


def native_plate(path, rows, mode):
    names = ("Oil scan", "Current brush", "Trial brush") if mode else ("Oil scan", "Current brush")
    pitch = max(img.width for _, _, panels in rows for img in panels) + 12
    band = max(img.height for _, _, panels in rows for img in panels) + 12
    image = Image.new("RGB", (163 + pitch * len(names), 22 + band * len(rows)), "#f8f5ef")
    draw = ImageDraw.Draw(image)
    for i, label in enumerate(names):
        draw.text((163 + pitch * i, 5), label, fill="black")
    for j, (label, charge, panels) in enumerate(rows):
        y = 22 + band * j
        draw.text((10, y + 8), label, fill="black")
        draw.text((10, y + 25), f"{charge:.0%} engine load", fill="#444444")
        for i, panel in enumerate(panels):
            image.paste(panel, (163 + pitch * i, y + 1))
    image.save(path)


def render(doc, points, charge, switch, trace):
    from track_ground import rgb_samples

    totals = np.zeros(len(TRANSFER_KINDS))

    def events(chunk):
        tape = np.frombuffer(chunk, dtype=EVENT)
        totals[:] += np.bincount(tape["kind"], weights=tape["volume"], minlength=len(totals))

    with Engine(doc) as brush:
        brush.apply(dict(doc["actions"][0], amount=charge))
        initial = brush.brush_inventory("flat")["stores"]
        if switch:
            switch(brush)
        brush.apply(doc["actions"][1], transfer_sink=events if trace else None)
        w, h, raw = brush.pixels()
        frame = np.frombuffer(raw, dtype=np.uint8).reshape(h, w, 3)
        session = brush.stats()
        deposit = session["last_stroke"]["deposited"]
        if trace:
            np.testing.assert_allclose(totals[1:].sum(), deposit, atol=.002, rtol=0.)
        assert abs(session["balance_error"]) < 4e-6 * max(1, session["supplied"])
        receipt = dict(deposit=deposit, balance=session["balance_error"],
                       before={k: v["native_volume"] for k, v in initial.items()},
                       after={k: v["native_volume"] for k, v in brush.brush_inventory("flat")["stores"].items()})
        if trace:
            receipt["routes"] = dict(zip(TRANSFER_KINDS, totals.tolist()))
        return rgb_samples(frame, points), receipt


def summed_breaks(rows):
    return {phase: {str(level): {name: sum(phase_row[phase]["structure"][str(level)][name] for phase_row in rows)
                                 for name in ("breaks_with_neighbor", "break_then_resume")}
                    for level in STRONG}
            for phase in ("body", "last_width")}


def scan_fixtures(archive, selected, charges):
    """Build matching studies on the shared native reference grid."""
    # The existing RealBrush helpers import the optional Matplotlib dependency.
    from ferrule_turn import source_image
    from group_release_replay import profile
    from lift_path import image_contrast
    from lift_supply_oils import CONNECTED_MARKS
    from prepared_ground import PROFILE, prepare
    from track_ground import GROUND, OLD, fit, gesture, on_ground, prepare_mark, smudges

    available = {f"{series}-{mark:02d}" for series, mark in CONNECTED_MARKS}
    missing = set(selected or ()) - available
    if missing:
        raise ValueError(f"Unknown oil scan identifiers {sorted(missing)}")
    starter = json.loads((ROOT / "studies/artist-oil.json").read_text())
    protocol = json.loads(OLD.read_text())
    scale = protocol["scale"] * protocol["native_units_per_source_pixel"]
    with ZipFile(archive) as source, np.load(GROUND) as cotton:
        relief = prepare(cotton["plain_relief_um"])
        for series, mark in CONNECTED_MARKS:
            key = f"{series}-{mark:02d}"
            if selected and key not in selected:
                continue
            group = protocol["group"] = f"Dataset/shape/{series}/{series}"
            sheet = np.asarray(smudges.read_image(source, group + ".png", "RGB"), dtype=float)
            params = fit(source, protocol, sheet)
            scan = source_image(source, group, mark)
            base, center, _, _, _, low = prepare_mark(source, protocol, params, mark, sheet)
            samples, stations, length, width, observed, valid, registration = registered_grid(
                source, group, mark, sheet, scan, center, params["width_px"],
            )
            target = image_contrast(observed, params)
            row = dict(mark=key, registration=registration, fitted_colors=params,
                       scan=regions(target, valid, stations, length, width), loads=[])
            points = (samples - low) * scale
            studies = []
            for charge in charges:
                doc = on_ground(gesture(base, charge, 2), relief, "cotton")
                doc["canvas"]["ground_map"]["sample_id"] = PROFILE
                for field in ("optical_depth_scale", "wet_rework", "footprint", "wet_exchange", "brush_feed", "format"):
                    doc[field] = starter[field]
                profile(doc)
                doc["actions"][0].update(tip_fraction=1, coat_fraction=.15)
                studies.append((charge, doc))
            yield row, studies, points, stations, length, width, observed, target, valid


def validate(archive, output, mode=None, selected=None, charges=LOADS, trace=False, native=False):
    from lift_path import image_contrast

    context = nullcontext()
    if mode:
        from film_release import CORE_ABI, configure, hooks, select
        from relief_displacement import kernel

        context = kernel(CORE_ABI, hooks())
    rows, native_rows = [], []
    output.mkdir(parents=True, exist_ok=True)
    with context as lib:
        if mode:
            configure(lib)
        for row, studies, points, stations, length, width, observed, _, valid in scan_fixtures(archive, selected, charges):
            key, params = row["mark"], row["fitted_colors"]
            for charge, doc in studies:
                case = dict(charge=charge, arms={})
                panels = [(observed, valid)]
                arms = (("current", "current"), ("trial", mode)) if mode else (("current", None),)
                for label, variant in arms:
                    switch = (lambda brush: select(lib, brush, variant)) if variant else None
                    rgb, receipt = render(doc, points, charge, switch, trace)
                    if not np.isfinite(rgb[valid]).all():
                        raise ValueError(f"Valid sites for {key} lie outside the engine render")
                    contrast = image_contrast(rgb, params)
                    case["arms"][label] = dict(regions=regions(contrast, valid, stations, length, width), **receipt)
                    if native:
                        panels.append((rgb, valid))
                if mode:
                    current, trial = (case["arms"][label] for label in ("current", "trial"))
                    assert current["before"] == trial["before"]
                    base_deposit = current["deposit"]
                    case["deposit_change_percent"] = (100 * (trial["deposit"] / base_deposit - 1)
                                                      if base_deposit else None)
                row["loads"].append(case)
                if native:
                    for phase, images in zip(("Body", "Ending"), native_details(panels, width, length), strict=True):
                        native_rows.append((f"{key} {phase}", charge, images))
            rows.append(row)
    if not rows:
        raise ValueError("Select at least one available oil scan")
    with archive.open("rb") as stream:
        digest = file_digest(stream, "sha256").hexdigest()
    summary = {str(q): {label: summed_breaks([a["arms"][label]["regions"] for row in rows for a in row["loads"] if a["charge"] == q])
                        for label in (("current", "trial") if mode else ("current",))}
               for q in charges}
    report = dict(kernel=NATIVE_ID, archive_sha256=digest, film_release=mode,
                  sampling="Rectified at one original individual-scan pixel per sample, with the same grid for all arms.",
                  motion="Inferred path; actual pressure, charge, preparation and lift timing unknown.",
                  strong_levels=STRONG, pale_level=PALE, scan_summary=summed_breaks([row["scan"] for row in rows]),
                  replay_summary=summary, models=rows)
    save(output / "measurements.json", report)
    if native_rows:
        native_plate(output / "Native-oil-tracks.png", native_rows, mode)
    print(json.dumps(dict(scan=report["scan_summary"], engine=summary), indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--film-release", choices=("film-slide", "film-flow"))
    parser.add_argument("--mark", action="append", help="Restrict to this ID, e.g. oil0-17")
    parser.add_argument("--charge", type=float, action="append", help="Override the default engine load fractions .20 and .86")
    parser.add_argument("--trace", action="store_true", help="Also measure transfer by route")
    parser.add_argument("--native", action="store_true", help="Write paired native detail")
    options = parser.parse_args()
    try:
        validate(options.archive, options.output, options.film_release, options.mark, options.charge or LOADS,
                 options.trace, options.native)
    except ModuleNotFoundError as error:
        if error.name != "matplotlib":
            raise
        parser.error("the optional oil-scan image-analysis dependencies include Matplotlib")
