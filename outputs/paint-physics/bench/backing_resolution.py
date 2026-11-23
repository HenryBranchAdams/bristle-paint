"""Read identical native oil marks with synthetic height and luminance detectors."""

import argparse
from hashlib import sha256
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

import registered_backing as backing
from backings import luminance, observe
from contact_delivery import gesture
from depletion_pressure_order import oil_fast, write_study
from engine import NATIVE_ID
from material_grid import regrid
from second_pull import study
from shoreline_contact import read_study
from wet_tile import ROOT

DARK, LIGHT = .053, .75
LIMIT_UM = 1.
PITCHES_UM = (50, 100, 200, 400)
DIFFUSE = dict(azimuth_deg=0., elevation_deg=90., ambient=1.)


def samples():
    for support, name, charge, pressure in (
        ("smooth", "Smooth light", .20, .20),
        ("prepared", "Prepared light", .20, .20),
        ("prepared", "Prepared loaded", .86, .58),
    ):
        doc, _ = study(charge, support)
        oil_fast(doc)
        doc["actions"] = [doc["actions"][0], *(gesture(a, pressure) for a in doc["actions"][1:4])]
        doc = regrid(doc, 8)
        yield name, doc, (152, 460, 256, 80)
    doc = read_study(ROOT / "paintings/last-tack/revision-30/study.json.gz")
    doc["actions"] = doc["actions"][:32]
    yield "Last Tack paint stack", doc, (300, 160, 104, 48)


def block_mean(plane, px):
    height, width = plane.shape
    assert height % px == width % px == 0
    return plane.reshape(height // px, px, width // px, px).mean(axis=(1, 3), dtype=float)


def score_case(doc, crop):
    working = dict(doc, canvas=dict(doc["canvas"], light=DIFFUSE))
    pair = observe(working, crop=crop, dark=DARK, light=LIGHT)
    pitch_mm = doc["canvas"]["ground_map"]["mm_per_unit"] / doc["canvas"]["pixels_per_unit"]
    pitch_um = round(1000 * pitch_mm)
    bounds = [component * pitch_mm for component in crop]
    shape = crop[3], crop[2]
    depth = np.asarray(pair["amount"], dtype=float).reshape(shape) * doc["canvas"]["ground_map"]["paint_unit_um"]
    luma, color = {}, {}
    for arm, values in pair["arms"].items():
        color[arm] = np.frombuffer(values["coated"], np.uint8).reshape(*shape, 3)
        luma[arm] = {plane: np.asarray(luminance(values[plane]), dtype=float).reshape(shape)
                     for plane in ("bare", "coated")}
    frozen = dict(thickness_um=depth, bare_difference=luma["light"]["bare"] - luma["dark"]["bare"],
                  coated_difference=luma["light"]["coated"] - luma["dark"]["coated"])
    params = dict(crop_xywh_mm=bounds, dark_reflectance=DARK, light_reflectance=LIGHT, maximum_offset_s=.01,
                  thickness_tolerance_um=.1, detection_threshold_um=LIMIT_UM, minimum_bare_difference=.05)
    spec = dict(backing.settings(params), pitch_xy_mm=[pitch_mm]*2, model_elapsed_s=0., time_origin="end_of_stroke")
    inputs = dict(sample_id="box-detector-control", time_origin="end_of_stroke", sampling="cell_area_mean",
                  dark_reflectance=DARK,light_reflectance=LIGHT,dark_field_id="simulated-dark",
                  light_field_id="simulated-light",origin_xy_mm=bounds[:2],height_origin_xy_mm=bounds[:2],
                  height_pitch_xy_mm=[pitch_mm]*2, **{key:[0.,0.] for key in backing.WINDOWS})
    rows = {}
    for detector_um in PITCHES_UM:
        factor, rest = divmod(detector_um, pitch_um)
        assert not rest and factor > 0
        capture = dict(inputs, pitch_xy_mm=[detector_um/1000.]*2)
        for arm, measurements in luma.items():
            for plane, values in measurements.items():
                capture[f"{arm}_{plane}_y"] = block_mean(values, factor)
            capture[f"{arm}_valid"] = np.ones(capture[f"{arm}_bare_y"].shape, bool)
            capture[f"{arm}_height_valid"] = np.ones(shape, bool)
            capture[f"{arm}_thickness_um"] = depth
        row = backing.compare(spec, frozen, capture, {"sample_id":"box-detector-control"})
        assert row["backing_visibility_at_matched_model_height_profile"]["rmse"] < 1e-7
        rows[str(detector_um)] = row
    return dict(native_pitch_um=pitch_um, crop_xywh=crop, material_sha256=pair["state"],
                native_exact_gap_fraction=float((depth==0).mean()),
                native_at_most_cutoff_fraction=float((depth<=LIMIT_UM).mean()), detectors=rows), (color, depth)


def make_plate(out, panels):
    image = Image.new("RGB", (920, 443), "#f2eee7")
    draw = ImageDraw.Draw(image)
    titles = ("Light backing", "Native height at or below 1 um", "400 um detector mean at or below 1 um")
    for column, title in enumerate(titles):
        draw.text((160+250*column, 8),title,fill="#2b2220",font_size=13)
    for row, (name, pitch, color, depth) in enumerate(panels):
        y = 37+101*row
        draw.text((9,y+26),name,fill="#2b2220",font_size=14)
        native = Image.fromarray((255*(depth<=LIMIT_UM)).astype(np.uint8))
        binned = Image.fromarray((255*(block_mean(depth,400//pitch)<=LIMIT_UM)).astype(np.uint8))
        shape = 224, round(224*depth.shape[0]/depth.shape[1])
        for column, view in enumerate((Image.fromarray(color["light"]),native,binned)):
            image.paste(view.resize(shape,Image.Resampling.NEAREST),(160+250*column,y))
    image.save(out / "backing-detectors.png")


def main(out):
    out.mkdir(parents=True,exist_ok=False)
    report = dict(kernel=NATIVE_ID, evidence="synthetic box detectors reading native diffuse color and height", cases={})
    panels = []
    for name, doc, crop in samples():
        row, (color, depth) = score_case(doc, crop)
        report["cases"][name] = row
        panels.append((name,row["native_pitch_um"],color,depth))
        write_study(out/(name.lower().replace(" ","-")+".json"),doc)
        print(name, row["native_at_most_cutoff_fraction"],
              [round(a["observed_below_detection_fraction"],4) for a in row["detectors"].values()], flush=True)
    make_plate(out,panels)
    image = (out / "backing-detectors.png").read_bytes()
    report["plate_sha256"] = sha256(image).hexdigest()
    (out / "report.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    main(parser.parse_args().output.resolve())
