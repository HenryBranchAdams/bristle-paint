"""Compare the height of a prepared ground with what a fixed volume of oil can cover."""

import argparse
from base64 import b64encode
from copy import deepcopy
import gzip
import json
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter, grey_opening

from prepared_ground_audit import GROUND, ROOT, TACK, crop_field, prepare, raster, read, save
from engine import ENGINE_ID, NATIVE_ID, Engine
from material_grid import regrid
from depletion_pressure_order import oil_fast
from filmed_paths import setup as film_setup
from flick_orientation import registered_profile
from flick_sections import band
from pressed_flank import path as filmed_path


PAINTING = ROOT / TACK / "study.json.gz"
SECTION = ROOT / "outputs/paint-physics/evidence/coat-relief/oct.json"
REGIONS = {"sky": (48, 18, 198, 58), "water": (48, 225, 198, 55), "sail": (340, 153, 26, 27)}
SWATCH = (38, 64, 280, 180)
BODY = (83, 51, 45, 17)
TURN = [[0, 30, 54, 0, 86, 0], [65, 47, 56, .62, 86, 0],
        [250, 105, 60, .68, 90, 0], [380, 145, 69, .68, 105, .10],
        [495, 168, 87, .59, 125, .22], [610, 188, 111, .44, 139, .31],
        [705, 209, 124, .20, 122, .33], [805, 238, 129, 0, 102, .12]]
LIGHT = dict(azimuth_deg=218, elevation_deg=32, ambient=.55)
FILM = ROOT / "outputs/paint-physics/evidence/flick-sections"


def least_relief(ground, mean_film):
    """Lowest possible surface variance with this volume, a fixed bed and no travel limit."""
    bed = np.asarray(ground, dtype=np.float64)
    if mean_film < 0 or not np.isfinite(mean_film) or not np.isfinite(bed).all():
        raise ValueError("expected finite heights and a nonnegative amount of paint")
    low, high = bed.min(), bed.max() + mean_film
    for _ in range(55):
        level = (low + high) * .5
        if np.maximum(level - bed, 0).mean() < mean_film:
            low = level
        else:
            high = level
    return np.maximum(high, bed), float(high)


def characterize(bed, surface):
    bed, surface = bed.astype(float), surface.astype(float)
    thickness = surface - bed
    assert thickness.min() >= -1.e-4
    dose = max(0., thickness.mean())
    ideal, level = least_relief(bed, dose)
    np.testing.assert_allclose((ideal - bed).mean(), dose, rtol=0, atol=1.e-8)
    assert ideal.std() <= surface.std() + 1.e-5
    upper = np.percentile(bed, 99)
    return dict(mean_film_um=float(dose), actual_rms_um=float(surface.std()),
                minimum_rms_um=float(ideal.std()), level_um=level,
                crowns_above_level=float((bed > level).mean()),
                mean_film_to_reach_p99_um=float(np.maximum(upper - bed, 0).mean()))


def prepared_surfaces(doc):
    stock = raster(doc)
    g = doc["canvas"]["ground_map"]
    assert g["datum_um"] == 0 and g["pitch_mm"] == [.05, .05] and stock.shape == (300, 600)
    with np.load(GROUND) as src:
        cotton = src["plain_relief_um"].astype(float)
    def finish(field):
        primed = prepare(field).astype("<f4")
        return np.concatenate((primed, primed[:, ::-1]), axis=1)
    np.testing.assert_array_equal(finish(cotton), stock)
    # Reject positive projections too narrow to contain a disk 0.20 mm across.
    # Apply this to the raw cloth before running exactly the same primer recipe.
    y, x = np.ogrid[-2:3, -2:3]
    lower_crowns = grey_opening(cotton, footprint=x*x + y*y <= 4, mode="reflect")
    assert np.all(lower_crowns <= cotton)
    return {"stock": stock, "lower-crowns": finish(lower_crowns)}


def on_surface(doc, bed, name, transfer, rect):
    arm = deepcopy(doc)
    canvas = arm["canvas"]
    if rect is not None:
        bed = crop_field(bed, rect)
    h, w = bed.shape
    canvas.update(width=w, height=h)
    canvas["ground_map"].update(width=w, height=h, tip_transfer=transfer,
        sample_id=f"{name} / oil surface swatch / crop {rect}",
        height_um_f32le=b64encode(np.ascontiguousarray(bed, dtype="<f4").tobytes()).decode())
    return arm


def swatch(doc, state):
    doc["canvas"]["paper"] = "#ded7c8"
    doc["brushes"] = {"flat": 60}
    doc["actions"] = []
    if state != "bare":
        doc["actions"] = [
            dict(op="load", brush="flat", color="#365d80", amount={"thin": .16, "loaded": .90}[state],
                 tip_fraction=1., coat_fraction=.20),
            dict(op="stroke", brush="flat", points=TURN),
        ]
    return doc


def replay(doc, regions, images=None):
    with Engine(doc) as brush:
        for action in doc["actions"]:
            brush.apply(action)
        shape = (brush.height, brush.width)
        def field(name):
            return np.asarray(brush.surface(name)).reshape(shape)
        bed, top = field("ground_um"), field("free_surface_um")
        np.testing.assert_array_equal(bed, raster(doc))
        np.testing.assert_allclose(top - bed, 40 * field("amount"), atol=.00012, rtol=1.e-5)
        stats = brush.stats()
        assert abs(stats["balance_error"]) < 3.e-5 * max(1., stats["supplied"])
        if images is not None:
            for suffix, azimuth in (("left", 218), ("right", 38)):
                pixels = brush.pixels(light=dict(LIGHT, azimuth_deg=azimuth))[2]
                Image.frombytes("RGB", (brush.width, brush.height), pixels).save(images / f"{suffix}.png")
        return {name: characterize(crop_field(bed, area), crop_field(top, area))
                for name, area in regions.items()}


def portable(path, doc):
    raw = json.dumps(doc, separators=(",", ":"), allow_nan=False).encode()
    path.write_bytes(gzip.compress(raw, mtime=0))


def pressure_control(study, rule, step_um=50):
    if rule == "swept pressure":
        study["wet_rework"]["swept_pressure_um"] = step_um
    elif rule == "swept tip":
        study["footprint"] = "swept_cell_integral"
    elif rule == "pressure off":
        for field in ("squeeze_depth", "squeeze_routing", "pressure_solver"):
            study["wet_rework"].pop(field)
    elif rule != "stock":
        raise ValueError(rule)
    return study


def straight_track(doc, bed, pitch_um, rule, step_um=50):
    study = swatch(on_surface(doc, bed, "track control", "local_relief", SWATCH), "loaded")
    study["actions"][-1]["points"] = [[0, 25, 87, 0, 90, 0], [60, 42, 87, .65, 90, 0],
                                       [570, 228, 87, .65, 90, 0], [650, 248, 87, 0, 90, 0]]
    scale = 50 // pitch_um
    study = regrid(pressure_control(study, rule, step_um), 4 * scale)
    with Engine(study) as brush:
        for action in study["actions"]:
            brush.apply(action)
        rect = tuple(n * scale for n in (70, 55, 136, 64))
        rows = np.asarray(brush.surface("amount", rect), float).reshape(rect[3], rect[2]) * 40
        stats = brush.stats()
        assert abs(stats["balance_error"]) < 3.e-5 * stats["supplied"]
    window = np.hanning(rows.shape[1])
    power = abs(np.fft.rfft((rows - rows.mean(axis=1, keepdims=True)) * window, axis=1)) ** 2
    frequency = np.fft.rfftfreq(rows.shape[1], d=pitch_um / 1000)
    selected = (frequency >= 5) & (frequency <= 9)
    energy = power[:, selected].sum(axis=0)
    # Positive, non-Nyquist frequencies have a negative-frequency counterpart.
    rms = np.sqrt(2 * energy.sum() / (np.dot(window, window) * rows.size))
    return dict(on_paper=stats["on_paper"], ripple_rms_um=float(rms),
                strongest_cycles_per_mm=float(frequency[selected][np.argmax(energy)]))


def film_check(doc, surfaces):
    mark = read(FILM.parent / "flick-registration/comparison.json")["marks"][-1]
    closeup = read(FILM / "closeup.json")
    windows = read(FILM / "sections.json")["windows_y_x0_x1"]
    sections = [dict(y=y, x0=left, x1=right) for y, left, right in windows]
    slide = closeup["persistence"][-1]["translation_px"]
    _, _, w, h = mark["source_crop"]
    # The first panel contains the untouched moving-shot frame at its original sampling.
    with Image.open(FILM / "Orientation.png") as proof:
        photo = np.asarray(proof.convert("RGB").crop((4, 25, 4+w, 25+h)), float)
    axis = np.median(photo[43:60, 127:141], axis=(0, 1)) - list(bytes.fromhex(mark["paper"][1:]))
    signal = np.zeros((h, w))
    for row, (y, left, right) in zip(closeup["sections"], windows, strict=True):
        signal[y, left:right] = row["zoom_area_profile"]

    def scores(signal):
        profiles = [band(signal[y, left:right]) for y, left, right in windows]
        return dict(track_correlation=registered_profile(signal, sections, slide),
                    fine_contrast_rms=float(np.sqrt(np.mean(np.concatenate(profiles)**2))))

    results = {"filmed close-up": scores(signal)}
    setup = film_setup(mark["paper"])
    stroke, _, _ = filmed_path(setup, mark, "late")
    turns = read(FILM / "orientation.json")["results"][-1]["views"]
    shaft_angles = next(view["angles_deg"] for view in turns if view["mode"] == "shaft change")
    observed_turn = dict(stroke, points=[[*point[:4], angle] for point, angle
                                        in zip(stroke["points"], shaft_angles, strict=True)])
    for name, support, rule, motion in (
        ("stock", "stock", "stock", stroke), ("new ground", "lower-crowns", "stock", stroke),
        ("new ground and pressure", "lower-crowns", "swept pressure", stroke),
        ("new ground, pressure and observed shaft turn", "lower-crowns", "swept pressure", observed_turn),
    ):
        arm = on_surface(doc, surfaces[support], support, "local_relief", None)
        arm["canvas"]["paper"] = mark["paper"]
        arm.update(seed=setup["seed"], brushes={"flat": setup["brushes"]["flat"]})
        with Engine(pressure_control(arm, rule)) as brush:
            def rgb():
                light = dict(azimuth_deg=180, elevation_deg=25, ambient=.95)
                data = brush.pixels((0, 0, w, h), light=light)[2]
                return np.frombuffer(data, np.uint8).reshape(h, w, 3).astype(float)
            bare = rgb()
            brush.apply(dict(setup["actions"][3], amount=.86, tracer=1, color="#dfc2b3"))
            brush.apply(motion)
            results[name] = scores(((rgb() - bare) @ axis) / (axis @ axis))
    return results


def run(out, include_painting):
    doc = read(PAINTING)
    surfaces = prepared_surfaces(doc)
    oil_section = read(SECTION)
    actual = oil_section["sections"]["T1"]["pitch_um"]["50"]
    ground, top = (np.array(actual[key]) for key in ("ground_um", "top_um"))
    # Subtract the same slope from both interfaces; local film thickness is preserved.
    x = np.arange(ground.size)
    tilt = np.polyval(np.polyfit(x, ground, 1), x)
    result = dict(native=NATIVE_ID, engine=ENGINE_ID, pitch_um=50, swatch_xywh=SWATCH,
                  swatch_body_xywh=BODY, painting_xywh=REGIONS, raw_opening_radius_um=100,
                  measured_section_source=oil_section["source"],
                  measured_section=characterize(ground-tilt, top-tilt), arms={})
    support_checks = {**surfaces, "quarter-height": .25 * surfaces["stock"]}
    result["ground"] = {name: dict(max_um=float(bed.max()),
                                   broad_rms_um=float(gaussian_filter(bed, sigma=4.).std()))
                        for name, bed in support_checks.items()}
    result["straight"] = {}
    for name, bed in (("smooth", np.zeros_like(surfaces["stock"])), ("lower-crowns", surfaces["lower-crowns"])):
        by_pitch = result["straight"][name] = {}
        for pitch in (50, 25):
            by_pitch[pitch] = {rule: straight_track(doc, bed, pitch, rule)
                               for rule in ("stock", "swept tip", "pressure off", "swept pressure")}
        by_pitch[25]["25 µm swept pressure"] = straight_track(doc, bed, 25, "swept pressure", step_um=25)
    result["filmed_stroke"] = film_check(doc, surfaces)
    out.mkdir(parents=True, exist_ok=True)
    for name, bed in surfaces.items():
        for transfer in ("local_relief", "fill_relief"):
            key = name + "-" + transfer
            arm = result["arms"][key] = {}
            for state in ("bare", "thin", "loaded"):
                dest = out / key / state
                dest.mkdir(parents=True, exist_ok=True)
                study = swatch(on_surface(doc, bed, name, transfer, SWATCH), state)
                arm[state] = replay(study, {"body": BODY}, dest)
                if transfer == "local_relief":
                    portable(dest / "study.json.gz", study)
            if include_painting:
                study = on_surface(doc, bed, name, transfer, None)
                arm["painting"] = replay(study, REGIONS)
                if name == "lower-crowns" and transfer == "local_relief":
                    portable(out / "last-tack.study.json.gz", study)
            print(key, flush=True)
    result["revised"] = {}
    for state in ("bare", "thin", "loaded"):
        dest = out / "lower-crowns-swept" / state
        dest.mkdir(parents=True, exist_ok=True)
        arm = swatch(on_surface(doc, surfaces["lower-crowns"], "lower-crowns", "local_relief", SWATCH), state)
        pressure_control(arm, "swept pressure")
        result["revised"][state] = replay(arm, {"body": BODY}, dest)
        portable(dest / "study.json.gz", arm)
    revised = on_surface(doc, surfaces["lower-crowns"], "lower-crowns", "local_relief", None)
    pressure_control(revised, "swept pressure")
    if include_painting:
        portable(out / "last-tack-refined.study.json.gz", revised)
        result["revised"]["painting"] = replay(revised, REGIONS)
    starter = oil_fast(read(ROOT / "studies/artist-flat.json"))
    starter["actions"] = []
    blank = on_surface(starter, surfaces["lower-crowns"], "lower-crowns", "local_relief", None)
    save(out / "blank.json", pressure_control(blank, "swept pressure"))
    save(out / "measurements.json", result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--painting", action="store_true", help="also replay all four arms on the finished Last Tack")
    args = parser.parse_args()
    run(args.output, args.painting)
