"""Isolate pressure transport and scumble transfer in frozen later oil pulls."""
import argparse
import ctypes as ct
from hashlib import sha256
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from contact_delivery import gesture
from depletion_delivery import cases as delivery_cases
from depletion_pressure_order import oil_fast, SAMPLINGS, write_study
from engine import Engine, NATIVE_ID, ENGINE_ID
from material_grid import regrid
from pressure_cadence import instrument, observe
from second_pull import study
from shoreline_contact import digest, crop_fields, image

ARMS = (("stock", 0., False), ("scumble", 0., True), ("floor", 1., False), ("combined", 1., True))
PLANES = ("amount", "tracer", "free_surface_um")
NAMES = ("prepared-tail", "smooth-turn", "prepared-loaded", "wet", "set", "last-tack")
RAKE = dict(azimuth_deg=315, elevation_deg=18, ambient=.55)


def cases():
    for name, support, roi in (
        ("prepared-tail", "prepared", (208, 230, 60, 41)),
        ("smooth-turn", "smooth", (219, 231, 65, 52)),
    ):
        doc, _ = study(.20, support)
        oil_fast(doc)
        doc["actions"] = [doc["actions"][0], *(gesture(a, .20) for a in doc["actions"][1:4])]
        if name == "smooth-turn":
            doc["actions"][3]["points"][-2:] = [
                [1040, 234, 249, .20, 84, 0],
                [1110, 251, 249, .19, 78, 0],
                [1170, 264, 255, .16, 56, .16],
                [1270, 273, 269, 0.0, 37, .28],
            ]
        yield name, doc, 3, 4, (184, 200, 116, 100), roi
    for name, doc, first, crops in delivery_cases():
        if name == "prepared-loaded":
            yield name, doc, first, first + 3, crops[0], (76, 30, 132, 41)
        elif name in ("wet", "set"):
            # Compare one crossing and the next two prints with the floor
            # enabled throughout all three; the donor has the stock behavior.
            yield name, doc, first, first + 3, crops[0], (82, 63, 75, 82)
        elif name == "last-tack":
            # Apply to the three saved reflections only. Finish original rest
            # of the painting with the normal brush and same actions.
            assert doc["actions"][first-1]["op"] == "load"
            doc["actions"][first-1]["tracer"] = 1
            yield name, doc, first, first + 3, (285, 194, 140, 61), (285, 194, 140, 61)


def field_image(brush, crop, *, light=None):
    width, height, rgb = brush.pixels(crop, albedo=light is None, light=light)
    return Image.frombytes("RGB", (width, height), rgb)


def compare_panel(path, frames):
    width, height = next(iter(frames.values()))[0].size
    plate = Image.new("RGB", (width * len(frames), 2 * height + 25), "#fff5e6")
    draw = ImageDraw.Draw(plate)
    for column, (label, (albedo, rake)) in enumerate(frames.items()):
        x = width * column
        draw.text((x+5, 5), label, "#27201a")
        plate.paste(albedo, (x, 25))
        plate.paste(rake, (x, 25+height))
    plate.save(path)


def run_case(lib, out, name, doc, prefix, stop, crop, roi, grid, step):
    factor = grid // 4
    sampled = regrid(doc, grid)
    crop, roi = (tuple(value * factor for value in rect) for rect in (crop, roi))
    tool = sampled["actions"][prefix]["brush"]
    unit = sampled["canvas"]["ground_map"]["paint_unit_um"]
    area = (sampled["canvas"]["ground_map"]["mm_per_unit"] / grid)**2
    frames = {}
    report = {}
    stem = f"{name}-{grid}x-{step:g}"
    pristine = None
    for label, floor, scumble in ARMS:
        rows = []
        fields = {}
        with Engine(sampled) as brush:
            for action in sampled["actions"][:prefix]:
                brush.apply(action)
            start = digest(brush, tool)
            start["free_surface"] = sha256(brush.surface("free_surface_um")).hexdigest()
            start["inventory"] = brush.brush_inventory(tool)
            if pristine is None:
                pristine = start
            assert start == pristine, (name, grid, step, floor)
            before_rgb = image(brush, roi).astype(np.int16)
            before = crop_fields(brush, roi, PLANES)
            x, y, width, height = roi
            lib.bp_scumble_relief(brush.handle, scumble)
            lib.cadence_settings(brush.handle, step, False, False, floor)
            for i, action in enumerate(sampled["actions"][prefix:stop], prefix+1):
                row, pressure, _ = observe(brush, action)
                native = crop_fields(brush, roi, PLANES)
                thickness = native["amount"] * unit
                gain = (native["amount"] - before["amount"]) * unit
                rgb = image(brush, roi)
                contrast = np.abs(rgb.astype(np.int16) - before_rgb).max(axis=2)
                row.update(
                    revision=i, bare=float((thickness == 0).mean()),
                    submicron=float(((thickness > 0) & (thickness < 1.)).mean()),
                    at_least_1um=float((thickness >= 1).mean()),
                    at_least_5um=float((thickness >= 5).mean()),
                    coverage_rgb16=float((contrast >= 16).mean()),
                    strong_rgb40=float((contrast >= 40).mean()),
                    net_gain_mm3=float(gain.sum(dtype=float) * area / 1000.),
                    net_tagged_mm3=float((native["tracer"] - before["tracer"]).sum(dtype=float) * unit * area / 1000.),
                    pressure_mm3=float(np.maximum(pressure[y:y+height, x:x+width], 0).sum(dtype=float) * unit * area / 1000.),
                    peak_surface_gain_um=float((native["free_surface_um"]-before["free_surface_um"]).max()),
                    end=brush.brush_inventory(action["brush"]),
                )
                fields[f"rgb_r{i}"] = rgb
                fields[f"depth_um_r{i}"] = thickness
                fields[f"height_um_r{i}"] = native["free_surface_um"]
                rows.append(row)
            if stop < len(sampled["actions"]):
                lib.bp_scumble_relief(brush.handle, False)
                lib.cadence_settings(brush.handle, 1., False, False, 0.)
                for action in sampled["actions"][stop:]:
                    brush.apply(action)
            if grid == 4:
                frames[label] = field_image(brush, crop), field_image(brush, crop, light=RAKE)
                if name == "last-tack":
                    field_image(brush, None).save(out / f"{stem}-{label}-whole.png")
            end = digest(brush, tool)
            end["free_surface"] = sha256(brush.surface("free_surface_um")).hexdigest()
            if step == 1:
                np.savez_compressed(out / f"{stem}-{label}-fields.npz", **fields)
        report[label] = dict(rows=rows, end=end)
    if frames:
        compare_panel(out / f"{stem}-comparison.png", frames)
    if name == "set":
        assert all(
            row["recovered_donor"] == row["printed_donor"] == row["gross_displaced_donor"] == 0
            for arm in report.values() for row in arm["rows"]
        )
    return dict(prefix=pristine, roi=roi, selected=report)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path)
    p.add_argument("--only", nargs="+", choices=NAMES)
    args = p.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    frozen = []
    report = {"native": NATIVE_ID, "engine": ENGINE_ID, "cases": {}}
    for name, doc, prefix, stop, crop, roi in cases():
        if args.only and name not in args.only:
            continue
        tool = doc["actions"][prefix]["brush"]
        with Engine(doc) as brush:
            for action in doc["actions"]:
                brush.apply(action)
            stock = digest(brush, tool)
            stock["free_surface"] = sha256(brush.surface("free_surface_um")).hexdigest()
        path = args.out / (name + ".json")
        write_study(path, doc)
        report["cases"][name] = dict(prefix=prefix, stop=stop,
                                      input_sha256=sha256(path.read_bytes()).hexdigest(), samples={})
        frozen.append((name, doc, prefix, stop, crop, roi, stock))
    with instrument() as lib:
        lib.bp_scumble_relief.argtypes = [ct.c_void_p, ct.c_int]
        lib.bp_scumble_relief.restype = None
        for name, doc, prefix, stop, crop, roi, stock in frozen:
            receipt = report["cases"][name]
            for sample, (grid, step) in SAMPLINGS.items():
                if (sample != "50um" and name == "set") or (sample == "25um" and name == "last-tack"):
                    continue
                result = run_case(lib, args.out, name, doc, prefix, stop, crop, roi, grid, step)
                if sample == "50um":
                    assert result["selected"]["stock"]["end"] == stock, name
                    receipt["instrumented_stock_matches_public_engine"] = True
                receipt["samples"][sample] = result
                (args.out / "report.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
                print(name, sample, [
                    (arm, [round(mark["net_gain_mm3"], 5) for mark in values["rows"]])
                    for arm, values in result["selected"].items()
                ], flush=True)


if __name__ == "__main__":
    main()
