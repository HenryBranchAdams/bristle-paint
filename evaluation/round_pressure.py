"""Registered round-relief-02 sections and pressure response on the frozen 52% scales."""
from hashlib import sha256
from io import BytesIO

import numpy as np
from PIL import Image

from rebelle_bump import decode_bump
from round_reference import validate_reference


# Mean summed height per column at x90–220 on the discovery 52% ground and finite-belly Round.
REBELLE_52 = 22198.93702290076
BRISTLE_52 = 1320.326717674271
RELIEF_TOLERANCE = 0.05


def sections(stroke, height, basis, unit):
    stations = {}
    for x in (95, 135, 175, 215):
        band = slice(x - 5, x + 6)
        mask = stroke.mask[:, band]
        spans = np.array([np.ptp(np.flatnonzero(col)) + 1 if col.any() else 0 for col in mask.T])
        fills = np.divide(mask.sum(axis=0), spans, out=np.zeros(11), where=spans > 0)
        pigment = stroke.pigment[:, band][mask]
        profile = height[:, band].mean(axis=1, dtype=float)
        integral = float(profile.sum())
        stations[str(x)] = {
            "width_px": float(np.median(spans)), "mean_fraction_filled": float(fills.mean()),
            "mean_pigment_projection_in_mask": float(pigment.mean()) if pigment.size else None,
            "height_native_by_row": profile.tolist(), "height_integral_native": integral,
            "height_integral_fixed_scale": integral / basis,
        }
    bulk = float(height[:, 90:221].sum(axis=0, dtype=float).mean())
    return {"unit": unit, "basis_52": basis, "stations": stations,
            "height_integral_native": bulk, "height_integral_fixed_scale": bulk / basis}


def measured_reference(directory, stroke, pressure, run, poses):
    data = {name: (directory / name).read_bytes()
            for name in ("blank-layer.png", "blank-height.exr", "paint-height.exr")}
    hashes = {**stroke.sha256, **{k: sha256(v).hexdigest() for k, v in data.items()}}
    receipt = validate_reference(directory, pressure, run, hashes, poses)
    with Image.open(BytesIO(data["blank-layer.png"])) as image:
        if (not stroke.white_blank or image.format != "PNG" or image.size != (320, 260) or
                image.mode != "RGBA" or image.is_animated or image.getchannel("A").getextrema() != (0, 0)):
            raise ValueError("expected an untouched white Round blank with an empty RGBA paint layer")
    if np.any(decode_bump(data["blank-height.exr"])):
        raise ValueError("expected zero native bump on the Round blank")
    height = decode_bump(data["paint-height.exr"])
    return sections(stroke, height, REBELLE_52, "encoded Rebelle bump"), receipt


def measure_pressure(pressure, poses, references, candidate, height_path):
    rows = {}
    receipts = {}
    for run, (label, (directory, stroke)) in enumerate(zip(("discovery", "reserve"), references), 1):
        rows[label], receipts[label] = measured_reference(directory, stroke, pressure, run, poses)
    height = np.load(height_path, allow_pickle=False)
    rows["bristle"] = sections(candidate, height, BRISTLE_52, "micrometres")
    target = rows["reserve"]["height_integral_fixed_scale"]
    loss = abs(rows["bristle"]["height_integral_fixed_scale"] - target)
    variation = abs(rows["discovery"]["height_integral_fixed_scale"] - target)
    return {"pressure_percent": pressure, **rows, "bulk_gate": {
        "difference": loss, "repeat_variation": variation, "tolerance": RELIEF_TOLERANCE,
        "allowance": variation + RELIEF_TOLERANCE, "passed": loss <= variation + RELIEF_TOLERANCE}}, receipts
