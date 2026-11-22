"""Compare measured oil-film optics on frozen clean pulls and a wet crossing."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from connected_sheet_pulls import CENTERS, POSES, study
from backings import neutral
from engine import Engine, NATIVE_ID
from finite_film import Material
from film_view import FilmView
from group_release_replay import profile
from track_reference import regions
from wet_tile import ROOT

PALETTE = ROOT / "outputs/paint-physics/evidence/flick-optics/lapis-and-lake.json"
STUDY = ROOT / "studies/artist-flat.json"
CROSS_STUDY = ROOT / "studies/delft-lapis-lake.json"
LABELS = ("Current diffuse", "Finite film, nominal depth", "Finite film, matched body")
PAINTS = ("Lapis", "Pink tint")
CROSS_CROP = (0, 0, 580, 206)
CROSS_REGIONS = {
    "clean tint body": (48, 85, 42, 37),
    "crossed lapis": (98, 85, 28, 37),
    "tint lift": (235, 63, 41, 35),
    "receiver 1": (340, 141, 72, 40),
    "receiver 2": (488, 141, 72, 40),
}
CROSS_MODES = ("stock", "nominal", "body-matched")
LUMINANCE = np.array([.2126, .7152, .0722])


def linear(rgb):
    return np.where(rgb <= .04045, rgb / 12.92, ((rgb + .055) / 1.055) ** 2.4)


def display(rgb):
    return np.where(rgb <= .0031308, 12.92 * rgb, 1.055 * np.clip(rgb, 0, 1) ** (1 / 2.4) - .055)


def vector_film(ground, thickness, paint, factor=1.):
    """Vectorized Material.coat for a pure film at one spatially varying depth."""
    absorption, scattering = (np.array(paint[key], dtype=float)
                              for key in ("absorption", "scattering"))
    attenuation = np.sqrt(absorption * (absorption + 2 * scattering))
    depth = thickness[:, :, None] * factor
    optical_depth = attenuation * depth
    decay = np.exp(-optical_depth)
    interval = np.divide(-.5 * np.expm1(-2 * optical_depth), attenuation,
                         out=np.broadcast_to(depth, optical_depth.shape).copy(), where=attenuation > 0)
    denom = .5 * (1 + decay * decay) + (absorption + scattering) * interval
    reflection, transmission = scattering * interval / denom, decay / denom
    return display(reflection + transmission * transmission * ground / (1 - reflection * ground))


def diffuse_pixels(brush, crop=None):
    width, height, pixels = brush.pixels(crop, albedo=True)
    return np.frombuffer(pixels, np.uint8).reshape(height, width, 3)


def display_codes(rgb):
    return np.uint8(np.rint(255 * np.clip(rgb, 0, 1)))


def stamp(brush):
    state = hashlib.sha256()
    for field in ("amount", "mobile", "bound", "tracer", "ground_um", "free_surface_um", "firm_surface_um"):
        state.update(brush.surface(field))
    state.update(brush.hair_states("flat"))
    return state.hexdigest()


def contrast(render, bare, axis, norm):
    return np.sum((render - bare) * axis, axis=-1) / norm


def match_body(paint, target, backing, thickness, bare, axis, norm):
    def mean_at(factor):
        return contrast(vector_film(backing, thickness, paint, factor), bare, axis, norm).mean()

    low, high = 1e-4, 512.
    assert mean_at(low) < target < mean_at(high)
    for _ in range(30):
        mid = (low + high) * .5
        if mean_at(mid) < target:
            low = mid
        else:
            high = mid
    factor = .5 * (low + high)
    return factor, float(mean_at(factor) - target)


def stroke_band(action, width, height):
    x0, x1 = (POSES[index][1] for index in (0, -1))
    x = np.arange(x0, x1 + 1)
    _, control_x, control_y, *_ = zip(*action["points"])
    y = np.rint(np.interp(x, control_x, control_y)).astype(int)
    y = y[:, None] + np.arange(-int(width * .60), int(width * .60) + 1)
    if y.min() < 0 or y.max() >= height:
        raise ValueError("the measured band crosses a boundary")
    return x, y


def read_regions(values, x, width):
    report = regions(values, np.ones_like(values, dtype=bool), x - x[0], x[-1] - x[0], width)
    reach = {}
    for threshold in (.20, .40, .65):
        sites = np.flatnonzero((values >= threshold).sum(axis=1) >= 2)
        reach[str(threshold)] = int(x[sites[-1]]) if sites.size else None
    report["last_x_with_two_sites"] = reach
    return report


def pure_comparison(doc, tagged, palette):
    paint = palette["paints"][palette["native_pair"][0 if tagged else 1]]
    doc["actions"][0].update(color=paint["load_color"], tracer=int(tagged))
    endpoint = np.frombuffer(bytes.fromhex(paint["load_color"][1:]), np.uint8) / 255.
    width = doc["brushes"]["flat"]
    receipts, panels = [], []
    matched_factor = None
    with Engine(doc) as brush:
        bare = diffuse_pixels(brush) / 255.
        backing = linear(bare)
        axis = endpoint - bare
        norm = (axis ** 2).sum(axis=2)
        for action in doc["actions"][:-3]:
            brush.apply(action)
        for pull, (action, center) in enumerate(zip(doc["actions"][-3:], CENTERS, strict=True), 1):
            brush.apply(action)
            fingerprint = stamp(brush)
            stats = brush.stats()
            thickness = np.asarray(brush.surface("amount")).reshape(brush.height, brush.width)
            native = diffuse_pixels(brush)
            current = contrast(native / 255., bare, axis, norm)
            x, y = stroke_band(action, width, brush.height)
            x0, x1 = int(x[0]), int(x[-1])
            body = (x >= x0 + .20 * (x1 - x0)) & (x <= x0 + .70 * (x1 - x0))
            body_coords = y[body], x[body, None]
            target = current[body_coords].mean()
            fit_error = None
            if matched_factor is None:
                matched_factor, fit_error = match_body(
                    paint, target, backing[body_coords], thickness[body_coords],
                    bare[body_coords], axis[body_coords], norm[body_coords],
                )
            variants = {
                "nominal": 1.,
                "matched": matched_factor,
                "nominal-quarter": .25,
                "nominal-fivefold": 5.,
            }
            metrics = {"current": read_regions(current[y, x[:, None]], x, width)}
            crop = np.s_[max(0, center - 30):center + 56, x1 - 140:x1 + 40]
            panels = [Image.fromarray(native[crop])]
            for mode, factor in variants.items():
                render = display_codes(vector_film(backing, thickness, paint, factor))
                signal = contrast(render / 255., bare, axis, norm)
                metrics[mode] = read_regions(signal[y, x[:, None]], x, width)
                if mode in ("nominal", "matched"):
                    panels.append(Image.fromarray(render[crop]))
            assert stamp(brush) == fingerprint and stats == brush.stats()
            receipts.append(dict(
                pull=pull, body_current_contrast=target, material_sha256=fingerprint,
                measured_scale_matches_first_body=matched_factor, initial_fit_mean_error=fit_error,
                deposit=stats["last_stroke"]["deposited"], pressure_displaced=stats["last_stroke"]["displaced_volume"],
                balance=stats["balance_error"], remaining=stats["brushes"]["flat"]["load"], metrics=metrics,
            ))
    return receipts, panels


def prove_renderer(doc, palette):
    paint = palette["paints"][palette["native_pair"][0]]
    doc["actions"][0].update(color=paint["load_color"], tracer=1)
    first_pull = doc["actions"][:-2]
    crop = (0, 0, 523, 99)
    width, height = crop[2:]
    with Engine(doc) as brush:
        view = FilmView(brush, PALETTE, first_pull, diffuse_crop=crop)
        for action in first_pull:
            brush.apply(action)
        depth = np.asarray(brush.surface("amount", crop)).reshape(height, width)
        backing = linear(np.frombuffer(view.bare, np.uint8).reshape(height, width, 3) / 255.)
        expected = display_codes(vector_film(backing, depth, paint))
        actual = np.frombuffer(view.pixels()[2], np.uint8).reshape(height, width, 3)
        delta = np.abs(actual.astype(np.int16) - expected.astype(np.int16))
        assert int(delta.max()) <= 1, (delta.max(), (delta > 1).sum())
    return dict(crop=crop, max_display_code_delta=int(delta.max()), unequal_codes=int(np.count_nonzero(delta)))


def save_receipt(path, receipt):
    path.write_text(json.dumps(receipt, indent=2, allow_nan=False) + "\n")


def pure_pulls(out):
    out.mkdir(parents=True, exist_ok=True)
    palette = json.loads(PALETTE.read_text())
    starter = json.loads(STUDY.read_text())
    verification = prove_renderer(study(starter, "prepared", .18), palette)
    report, panels = [], []
    for support in ("prepared", "smooth"):
        for tagged, label in zip((True, False), PAINTS, strict=True):
            for charge in (.18, .82):
                pulls, views = pure_comparison(study(starter, support, charge), tagged, palette)
                report.append(dict(support=support, paint=label, charge=charge, pulls=pulls))
                panels.append((f"{support} / {label} / {charge:.0%} start / third pull", views))
    board = Image.new("RGB", (3 * 190, len(panels) * 111 + 22), "#f7f4ed")
    draw = ImageDraw.Draw(board)
    for col, label in enumerate(LABELS):
        draw.text((col * 190 + 4, 4), label, fill="#282723")
    for index, (label, views) in enumerate(panels):
        draw.text((4, 22 + 111 * index), label, fill="#282723")
        for col, image in enumerate(views):
            board.paste(image, (col * 190 + 4, 39 + 111 * index))
    board.save(out / "film-optics.png")
    receipt = dict(
        palette_sha256=hashlib.sha256(PALETTE.read_bytes()).hexdigest(),
        native=NATIVE_ID, scale_assumption=palette["depth_assumption"], renderer_equivalence=verification,
        comparable_model="8-bit diffuse images, pure pigment, projected onto the local bare-ground to opaque RGB axis",
        report=report,
    )
    save_receipt(out / "receipt.json", receipt)
    return receipt


def crossing_backing(doc, code, palette_bytes, matched):
    width, height = CROSS_CROP[2:]
    canvas = dict(doc["canvas"], paper="#" + f"{code:02x}" * 3)
    with Engine(dict(doc, canvas=canvas)) as brush:
        view = FilmView(brush, palette_bytes, doc["actions"], diffuse_crop=CROSS_CROP)
        for action in doc["actions"]:
            brush.apply(action)
        signature = stamp(brush)
        stats = brush.stats()
        material = [np.asarray(brush.surface(field, CROSS_CROP)).reshape(height, width)
                    for field in ("amount", "tracer")]
        bare = np.frombuffer(view.bare, np.uint8).reshape(height, width, 3)
        native = diffuse_pixels(brush, CROSS_CROP)
        signals = {"bare": linear(bare / 255) @ LUMINANCE, "stock": linear(native / 255) @ LUMINANCE}
        images = {"stock": Image.fromarray(native)}
        for mode in ("nominal", "body-matched"):
            if mode == "body-matched":
                view.paint = matched
            (_, _, pixels), signal = view.diffuse_reading()
            signals[mode] = np.asarray(signal).reshape(height, width)
            images[mode] = Image.frombytes("RGB", (width, height), bytes(pixels))
        assert stamp(brush) == signature and brush.stats() == stats
    return signature, stats, material, signals, images


def wet_crossing(out, pure):
    doc = json.loads(CROSS_STUDY.read_text())
    doc["actions"] = doc["actions"][:7]
    doc.pop("leveling")
    profile(doc)
    palette_bytes = PALETTE.read_bytes()
    palette = json.loads(palette_bytes)
    names = dict(zip(PAINTS, palette["native_pair"], strict=True))
    factors = {names[row["paint"]]: row["pulls"][0]["measured_scale_matches_first_body"]
               for row in pure["report"] if row["support"] == "prepared" and row["charge"] == .82}
    assert set(factors) == set(palette["native_pair"])
    for name, factor in factors.items():
        paint = palette["paints"][name]
        for key in ("absorption", "scattering"):
            paint[key] = [value * factor for value in paint[key]]
    matched = Material(palette, *palette["native_pair"])
    dark = crossing_backing(doc, neutral(.053), palette_bytes, matched)
    light = crossing_backing(doc, neutral(.75), palette_bytes, matched)
    assert dark[:2] == light[:2]

    panels = {}
    for name, (x, y, width, height) in CROSS_REGIONS.items():
        window = np.s_[y:y + height, x:x + width]
        depth, tagged = (plane[window] for plane in dark[2])
        painted = depth > 0
        result = dict(
            pixels=int(painted.sum()), depth_um=float(depth.mean() * doc["canvas"]["ground_map"]["paint_unit_um"]),
            tagged_volume=float(tagged.sum(dtype=float) / doc["canvas"]["pixels_per_unit"] ** 2),
        )
        bare_dark, bare_light = (arm[3]["bare"][window][painted] for arm in (dark, light))
        for mode in CROSS_MODES:
            coated_dark, coated_light = (arm[3][mode][window][painted] for arm in (dark, light))
            remaining = (coated_light - coated_dark) / (bare_light - bare_dark)
            ratio = coated_dark / coated_light
            result[mode] = dict(mean_backing_difference=float(remaining.mean()),
                                fraction_below_hiding_contrast_098=float((ratio < .98).mean()))
        panels[name] = result
    receipt = dict(
        kernel=NATIVE_ID, crop=CROSS_CROP, material_sha256=dark[0], regions=panels, stats=dark[1],
        scales={"nominal": 1, "body-matched": factors}, nominal_depth_assumption=palette["depth_assumption"],
        formula="Painted-site dark-to-light contrast ratios and locally bare-normalized backing differences in diffuse luminance.",
    )
    save_receipt(out / "crossing.json", receipt)
    pitch = 590
    board = Image.new("RGB", (pitch * 3, 2 * 224), "#faf6ef")
    draw = ImageDraw.Draw(board)
    for row, (label, arm) in enumerate((("Dark", dark), ("Light", light))):
        for col, mode in enumerate(CROSS_MODES):
            x, y = col * pitch + 5, row * 224 + 4
            draw.text((x, y), f"{label} backing · {mode}", fill="#252625")
            board.paste(arm[4][mode], (x, y + 15))
    board.save(out / "crossing.png")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--crossing", action="store_true", help="also compare dark and light backings on the wet crossing")
    args = parser.parse_args()
    pure = pure_pulls(args.output)
    if args.crossing:
        wet_crossing(args.output, pure)


if __name__ == "__main__":
    main()
