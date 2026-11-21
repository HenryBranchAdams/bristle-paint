"""Measure how the assumed indentation changes depleted, loaded and wet strokes."""

import argparse
from contextlib import contextmanager
from copy import deepcopy
import ctypes as ct
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np
from PIL import Image, ImageDraw

from contact_delivery import extend_body, gesture, start
from flick_loading import stocks
from lift_gesture_replay import receiver_actions
from live_squeeze import EVENT
from medium_wipe_turn import phases, pull, thickness
from oil_sheet_reference import color_chroma, sample_phase, strip
from second_pull import image_at, study
from support_handoff import check_ledger
from track_runs import common, summarize_runs
from track_takeover import source_field, travel
from wet_tile import Engine, NATIVE_ID, ROOT, save
from wipe_delivery import frame
import engine
from engine import TRANSFER_KINDS, color, ground_values

OUT = ROOT / "outputs/paint-physics/evidence/indent-sensitivity"
REFERENCE = ROOT / "outputs/paint-physics/evidence/coat-pulses/medium-turn.json"
CROSSING = ROOT / "studies/artist-flat.json"
WET_CROPS = ((0, 22, 300, 235), (285, 120, 160, 80), (435, 210, 165, 80))
STOCK = 500
MODERATE = 180
STRESS = 80
RECIPES = {
    "medium turn": ("Wipe left", .36, .58, "alternating angle"),
    "light pull": ("Even", .20, .20, "straight"),
    "loaded pull": ("Loaded", .86, .58, "straight"),
}
# The stock setter restricts ground setup to before the first stroke. The
# bench-only ABI below reuses setup and preserves the accumulated optical backing.
SWITCH = r"""
extern "C" int trial_indent(Engine *e,const float *z,int nx,int ny,double datum,
                            double indentation,double thickness,uint32_t paper,int contact_sampling) {
    try {
        std::vector<Color> backing;
        backing.reserve(e->canvas.size());
        for (const auto &cell : e->canvas) backing.push_back(cell.base);
        e->set_ground(z,nx,ny,datum,indentation,thickness,paper,contact_sampling);
        for (size_t i=0; i<backing.size(); ++i) e->canvas[i].base=backing[i];
        return 1;
    } catch (...) {
        return 0;
    }
}
"""


def digest(data):
    return hashlib.sha256(data).hexdigest()


@contextmanager
def indent_kernel():
    with TemporaryDirectory() as folder:
        root = Path(folder)
        source = root / "bristle.cpp"
        source.write_text(engine.SOURCE.read_text() + SWITCH)
        for header in engine.SOURCE.parent.glob("*.hpp"):
            (root / header.name).symlink_to(header)
        with patch.object(engine, "SOURCE", source), patch.object(engine, "ROOT", root), patch.object(engine, "_BINDING", None):
            engine.compile_native(root / "bin" / engine.native_name())
            yield


def change_indent(brush, indent):
    ground = brush.config["canvas"]["ground_map"]
    heights = ground_values(ground["height_um_f32le"])
    view = (ct.c_float * len(heights)).from_buffer(heights)
    sampler = ("cell", "source_tip", "source_area").index(ground.get("contact_sampling", "cell"))
    function = brush.lib.trial_indent
    function.argtypes = brush.lib.bp_set_ground.argtypes
    function.restype = ct.c_int
    assert function(brush.handle, view, ground["width"], ground["height"], ground["datum_um"], indent,
                    ground["paint_unit_um"], color(brush.config["canvas"]["paper"]), sampler)
    ground["full_indent_um"] = indent


def material_state(brush):
    fields = ("amount", "mobile", "tracer", "ground_um", "firm_surface_um", "free_surface_um")
    return dict(hairs=digest(brush.hair_states("flat")),
                **{name: digest(brush.surface(name)) for name in fields})


def stroke(brush, command, collect, observer=None):
    params = dict(observer=observer, interval_ms=1) if observer is not None else {}
    brush.apply(command, transfer_sink=collect, **params)
    stats = brush.stats()
    trace = stats["tracer"]
    _, error = check_ledger(brush)
    return dict(
        gross=stats["last_stroke"]["deposited"],
        pickup=stats["last_stroke"]["picked_up"],
        donor_deposited=trace["last_deposited"],
        donor_picked_up=trace["last_picked_up"],
        donor_held=trace["on_brushes"]["flat"],
        inventory=stocks(brush).sum(axis=0).tolist(),
        balance=error,
        pressure_moved=stats["last_stroke"]["displaced_volume"],
        pressure_moved_donor=stats["last_stroke"]["displaced_donor"],
        release=stats["last_stroke"]["release_timing"],
    )


def checked_tape(blocks, observed):
    tape = np.frombuffer(b"".join(blocks), EVENT)
    inflow = tape["kind"] == 0
    np.testing.assert_allclose(
        [tape["volume"][~inflow].sum(), tape["volume"][inflow].sum(),
         tape["donor"][~inflow].sum(), tape["donor"][inflow].sum()],
        [observed["gross"], observed["pickup"], observed["donor_deposited"], observed["donor_picked_up"]],
        atol=.002, rtol=0)
    return tape


def wet_trial(indent, switch_to=None):
    doc = json.loads(CROSSING.read_text())
    doc["canvas"]["ground_map"]["full_indent_um"] = indent
    with Engine(doc) as brush:
        for action in doc["actions"][:4]:
            brush.apply(action)
        prefix = material_state(brush)
        donor = np.asarray(brush.surface("tracer"))
        donor_info = dict(volume=float(donor.sum(dtype=float)/brush.pixels_per_unit**2), sha256=prefix["tracer"],
                          amount_sha256=prefix["amount"])
        if switch_to is not None:
            before = brush.pixels()[2]
            change_indent(brush, switch_to)
            assert prefix == material_state(brush)
            assert before == brush.pixels()[2]
        strokes = [doc["actions"][4], *receiver_actions(doc)]
        rows, images = [], []
        for index, (action, crop) in enumerate(zip(strokes, WET_CROPS)):
            if index:
                assert not any(brush.surface("amount", crop))
            tape_blocks = []
            mark = stroke(brush, action, lambda b: tape_blocks.append(bytes(b)))
            tape = checked_tape(tape_blocks, mark)
            mark["paint_routes"] = dict(zip(TRANSFER_KINDS, np.bincount(
                tape["kind"], weights=tape["volume"], minlength=len(TRANSFER_KINDS)).tolist()))
            mark["donor_routes"] = dict(zip(TRANSFER_KINDS, np.bincount(
                tape["kind"], weights=tape["donor"], minlength=len(TRANSFER_KINDS)).tolist()))
            mark["material_sha256"] = material_state(brush)
            image = image_at(brush, crop)
            mark["rgb_sha256"] = digest(image.tobytes())
            rows.append(mark)
            images.append(image)
    return dict(initial_indent=indent, switch_to=switch_to, initial=prefix, donor=donor_info, strokes=rows), images


def wet_suite():
    stock, stock_images = wet_trial(STOCK)
    whole, whole_images = wet_trial(MODERATE)
    pair = [stock, whole]
    images = [("500 µm / stock", stock_images), ("180 µm / entire sequence", whole_images)]
    with indent_kernel():
        control, _ = wet_trial(STOCK, STOCK)
        assert control["initial"] == stock["initial"] and control["strokes"] == stock["strokes"]
        held, held_images = wet_trial(STOCK, MODERATE)
    assert held["initial"] == stock["initial"]
    pair.append(held)
    images.append(("180 µm / stock donor", held_images))
    return pair, images


def summarize_contacts(frames, positions, window):
    inside = (positions >= window[0]) & (positions < window[1])
    kinds = frames[inside, :, 4]
    present = np.isin(kinds, (1, 3))
    transitions = (present[1:] != present[:-1]).sum(axis=0)
    unique, counts = np.unique(kinds, return_counts=True)
    return dict(
        samples=len(kinds),
        counts=counts.tolist(),
        kind_values=unique.tolist(),
        per_hair_rate=present.mean(axis=0).tolist(),
        hair_frame_supported=float(present.mean()),
        hair_frame_mechanical=float((kinds == 1).mean()),
        minimum_supported=int(present.sum(axis=1).min()),
        mean_supported=float(present.sum(axis=1).mean()),
        interrupted_hairs=int((transitions > 0).sum()),
        never_supported=int((~present.any(axis=0)).sum()),
        transitions=int(transitions.sum()),
    )


def net_metrics(depth, net, span, width, window):
    x = slice(*span)
    field = depth[:, x]
    axis = np.arange(field.shape[0])
    kernel = np.ones(round(width / 3))
    mass = np.convolve(field.sum(axis=0), kernel, "same")
    numerator = np.convolve(axis @ field, kernel, "same")
    centers = np.rint(numerator / np.maximum(mass, 1e-12)).astype(int)
    half = int(width * .60 / 2)
    rows = (centers + np.arange(-half, half + 1)[:, None]).clip(0, field.shape[0] - 1)
    columns = np.arange(field.shape[1])
    selected = slice(window[0] - span[0], window[1] - span[0])
    as_laid, final = (field[:, x][rows, columns][:, selected] for field in (net, depth))
    resampled = common(as_laid, width)
    return dict(
        transfer_net=dict(mean_um=float(as_laid.mean()), peak_um=float(as_laid.max()),
                          substantial_fraction=float((resampled >= 5).mean()),
                          runs=summarize_runs(resampled >= 5, 1, close=True)),
        transport_residual=float(np.abs(as_laid - final).sum() / max(1e-12, final.sum())),
        material_area=float((final > 0).mean()),
        whole_material_area=float((depth[:, window[0]:window[1]] > 0).mean()),
    )


def compact(region):
    center = region["translated_center"]
    return dict(
        x=region["x"],
        fixed_mean=region["center"]["mean"],
        aligned_mean=center["mean"],
        whole_mean=region["whole"]["mean"],
        aligned_native_at_least_um=center["high_native"],
        aligned_common_at_least_5_um=center["common_thresholds"]["5"],
        aligned_strong_color=region["translated_chroma"]["strong_75"]["coverage"],
        aligned_rank_color_runs=region["translated_chroma"]["rank_25"]["along"],
    )


def trial(doc, action, later, target, scale, indent, retained, *, wipe="Wipe left"):
    """Replay a carry sequence, returning the diagnostic, first image and two receiver images."""
    load = doc["actions"][0]
    width = doc["brushes"]["flat"]
    span = [round(action["points"][0][1]), round(action["points"][-1][1])]
    rect = (0, 0, span[1] + 26, 100)
    points = np.asarray(action["points"])
    ground = doc["canvas"]["ground_map"]
    ground["full_indent_um"] = indent
    with Engine(doc) as brush:
        start(brush, load, wipe, target)
        prefix = digest(brush.hair_states("flat"))
        tape_blocks, frames, positions = [], [], []

        def observe(ms):
            positions.append(np.interp(ms, points[:, 0], points[:, 1]))
            frames.append(frame(brush))

        measurement = stroke(brush, action, lambda b: tape_blocks.append(bytes(b)), observe)
        tape = checked_tape(tape_blocks, measurement)
        assert measurement["pickup"] == 0
        paint_unit = ground["paint_unit_um"]
        final = np.asarray(brush.surface("amount", rect)).reshape(rect[3], rect[2]) * paint_unit
        rgb = image_at(brush, rect).copy()
        regions = phases(rgb, final, span, width, scale)
        _, net = source_field(tape, rect, len(frames[0]), paint_unit * brush.pixels_per_unit**2)
        metadata = {}
        for phase, region in regions.items():
            window = region["x"]
            contacts = summarize_contacts(np.asarray(frames), np.asarray(positions), window)
            metadata[phase] = dict(contacts=contacts, **net_metrics(final, net, span, width, window))

        receivers, prints = [], []
        for number, receiver in enumerate(later, 1):
            crop = (0, number * 100, 300, 100)
            blocks = []
            assert not any(brush.surface("amount", crop))
            landed = stroke(brush, receiver, lambda b: blocks.append(bytes(b)))
            checked_tape(blocks, landed)
            assert landed["pickup"] == 0
            depth = np.asarray(brush.surface("amount", crop)).reshape(100, 300) * paint_unit
            landed["center_body"] = thickness(depth[32:69, 76:208], width)
            shot = image_at(brush, crop)
            landed.update(rgb_sha256=digest(shot.tobytes()), deposit=landed["gross"],
                          donor=landed["donor_deposited"])
            receivers.append(landed)
            prints.append(shot)
    row = dict(indent=indent, initial_sha256=prefix, retained=retained, charge_native=float(target),
               deposit=measurement["gross"], rgb_sha256=digest(rgb.tobytes()), regions=regions,
               regions_meta=metadata, landings=receivers, **measurement)
    return row, rgb, prints


def dry_suite():
    expected = json.loads(REFERENCE.read_text())["rows"]
    rows, images = [], []
    for support in ("prepared", "smooth"):
        doc, _ = study(.86, support)
        load = doc["actions"][0]
        following = deepcopy(doc["actions"][2:4])
        extend_body(doc)
        mark = doc["actions"][1]
        width = doc["brushes"]["flat"]
        span = [round(mark["points"][0][1]), round(mark["points"][-1][1])]
        rect = (0, 0, span[1] + 26, 100)
        ground = doc["canvas"]["ground_map"]
        with Engine(doc) as brush:
            brush.apply(load)
            _, _, loaded = pull(brush, gesture(mark, .58), rect)
            band, _ = strip(color_chroma(loaded, 2), span, (50, 50), width)
            body, _ = sample_phase(band, span, "body")
            scale = float(np.quantile(body, .95))
        for name, (wipe, retained, pressure, arm) in RECIPES.items():
            first = travel(mark, pressure, arm, 1)
            later = [gesture(a, pressure) for a in following]
            settings = [(STOCK, retained), (MODERATE, retained)]
            if name == "medium turn":
                settings.append((STRESS, retained))
                if support == "prepared":
                    settings.append((MODERATE, .374))
            prefixes = {}
            for indent, fraction in settings:
                ground["full_indent_um"] = STOCK
                with Engine(doc) as target_brush:
                    target_brush.apply(dict(load, amount=fraction))
                    target = stocks(target_brush).sum()
                result, rgb, prints = trial(doc, first, later, target, scale, indent, fraction, wipe=wipe)
                prefix = result["initial_sha256"]
                assert prefix == prefixes.setdefault(fraction, prefix)
                receivers = result.pop("landings")
                for receiver in receivers:
                    section = receiver["center_body"]
                    receiver["center_body"] = dict(mean=section["mean"], at_least_um=section["high_native"])
                regions, metadata = result.pop("regions"), result.pop("regions_meta")
                for phase, region in regions.items():
                    result[phase] = dict(compact(region), **metadata[phase])
                if name == "medium turn" and indent == STOCK:
                    archived = next(r for r in expected if (r["support"], r["retained"], r["arm"]) ==
                                    (support, retained, arm))
                    assert result["gross"] == archived["first"]["deposit"]
                    assert result["rgb_sha256"] == archived["first"]["rgb_sha256"]
                    assert [p["gross"] for p in receivers] == [p["deposit"] for p in archived["receivers"]]
                rows.append(dict(support=support, recipe=name, pressure=pressure, first=result, following=receivers))
                if support == "prepared":
                    images.append((f"{name} / {indent} µm / {fraction:.3f}", rgb, prints))
                print(support, name, indent, fraction, result["gross"], flush=True)
    return rows, images


def make_dry_plate(images, path):
    width = images[0][1].shape[1]
    plate = Image.new("RGB", (width, len(images)*108), "#faf8f4")
    draw = ImageDraw.Draw(plate)
    for i, (label, rgb, receivers) in enumerate(images):
        y = i*108
        draw.text((3, y+2), label, fill="black")
        picture = Image.fromarray(rgb)
        plate.paste(picture.crop((0, 23, width, 79)), (0, y+15))
        plate.paste(picture.crop((532, 32, 705, 65)), (0, y+72))
        for j, image in enumerate(receivers):
            plate.paste(Image.fromarray(image).crop((0, 34, 296, 67)), (180+296*j, y+72))
    plate.save(path, optimize=True)


def make_wet_plate(examples, path):
    plate = Image.new("RGB", (WET_CROPS[0][2] * len(examples), 425), "#faf8f4")
    draw = ImageDraw.Draw(plate)
    for i, (label, images) in enumerate(examples):
        x, y = i * WET_CROPS[0][2], 16
        draw.text((x+4, 2), label, fill="black")
        for image in images:
            plate.paste(Image.fromarray(image), (x, y))
            y += image.shape[0]+2
    plate.save(path, optimize=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUT)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--wet-only", action="store_true")
    modes.add_argument("--dry-only", action="store_true")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    if not args.dry_only:
        wet, wet_images = wet_suite()
        save(args.output / "wet.json", dict(
            kernel=NATIVE_ID,
            stock_reset_exact=True,
            method="The same-donor comparison switches indentation after the donor stroke and the receiver's load. "
                   "The temporary setter preserves accumulated optical backing. It must reproduce all stock "
                   "material and image digests on a no-op reset and leave all pre-switch digests unchanged.",
            rows=wet,
        ))
        make_wet_plate(wet_images, args.output / "Wet.png")
    if args.wet_only:
        return
    dry, dry_images = dry_suite()
    save(args.output/"dry.json", dict(
        kernel=NATIVE_ID, rows=dry,
        notes=[
            "The measured ground input stays identical. Indentation is an assumed mapping from normalized pressure to relief.",
            "The 0.374 medium pull is the sole dose match. It holds whole-late paint amount close to 0.36 at 500 µm.",
            "The common run measure uses a 60% strip centered on the smoothed deposit centroid.",
            "Support states are observed each millisecond. The trace cannot resolve changes between samples.",
        ]))
    make_dry_plate(dry_images, args.output/"Prepared.png")


if __name__ == "__main__":
    main()
