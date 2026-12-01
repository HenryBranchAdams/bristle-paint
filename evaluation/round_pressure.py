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
            for name in ("preset-blank.png", "blank-layer.png", "layer-color.png", "blank-height.exr", "paint-height.exr")}
    hashes = {**stroke.sha256, **{k: sha256(v).hexdigest() for k, v in data.items()}}
    if hashes["layer-color.png"] != stroke.sha256["layer-color.png"]:
        raise ValueError("Round paint layer changed during measurement")
    receipt = validate_reference(directory, pressure, run, hashes, poses)
    with Image.open(BytesIO(data["preset-blank.png"])) as paper:
        if (paper.format != "PNG" or paper.mode not in ("RGB", "RGBA") or paper.size != (320, 260) or
                paper.is_animated or data["preset-blank.png"][24] != 8 or
                paper.convert("RGBA").getextrema() != ((255, 255),) * 4):
            raise ValueError("expected an opaque white Round paper-only export")
    with Image.open(BytesIO(data["blank-layer.png"])) as image:
        if (not stroke.white_blank or image.format != "PNG" or image.size != (320, 260) or
                image.mode != "RGBA" or image.is_animated or data["blank-layer.png"][24] != 8 or
                image.getchannel("A").getextrema() != (0, 0)):
            raise ValueError("expected an untouched white Round blank with an empty RGBA paint layer")
    with Image.open(BytesIO(data["layer-color.png"])) as image:
        if image.mode != "RGBA":
            raise ValueError("expected a native RGBA Round paint layer")
        alpha_codes = np.asarray(image.getchannel("A"))
        if alpha_codes.max() < 31 or not stroke.change.any():
            raise ValueError("expected visible native paint alpha and a finished Round image different from its blank")
        alpha = alpha_codes > 0
    if np.any(decode_bump(data["blank-height.exr"])):
        raise ValueError("expected zero native bump on the Round blank")
    height = decode_bump(data["paint-height.exr"])
    if np.any(height < 0) or not stroke.mask.any():
        raise ValueError("expected nonnegative native bump and visible pigment on the painted Round canvas")
    return sections(stroke, height, REBELLE_52, "encoded Rebelle bump"), receipt, (alpha, height > 0)


def support_repeat(first, second):
    boxes = []
    for mask in (first, second):
        y, x = np.nonzero(mask)
        if not len(x):
            raise ValueError("empty native alpha or bump on the painted Round canvas")
        bounds = [int(x.min()), int(y.min()), int(x.max()), int(y.max())]
        if bounds[0] == 0 or bounds[1] == 0 or bounds[2] == mask.shape[1] - 1 or bounds[3] == mask.shape[0] - 1:
            raise ValueError("registered Round paint must lie inside the canvas boundary")
        boxes.append(bounds)
    iou = np.count_nonzero(first & second) / np.count_nonzero(first | second)
    max_edge = max(abs(a - b) for a, b in zip(*boxes))
    return {"iou": iou, "bounds_px": boxes, "max_edge_delta_px": max_edge,
            "passed": iou >= 0.95 and max_edge <= 2}


def measure_pressure(pressure, poses, references, candidate, height_path):
    rows = {}
    receipts = {}
    supports = []
    for run, (label, (directory, stroke)) in enumerate(zip(("discovery", "reserve"), references), 1):
        rows[label], receipts[label], support = measured_reference(directory, stroke, pressure, run, poses)
        supports.append(support)
    height = np.load(height_path, allow_pickle=False)
    rows["bristle"] = sections(candidate, height, BRISTLE_52, "micrometres")
    target = rows["reserve"]["height_integral_fixed_scale"]
    loss = abs(rows["bristle"]["height_integral_fixed_scale"] - target)
    variation = abs(rows["discovery"]["height_integral_fixed_scale"] - target)
    acquisition = {name: support_repeat(first, second) for name, (first, second)
                   in zip(("positive_alpha", "positive_height"), zip(*supports))}
    for name, check in acquisition.items():
        if not check["passed"]:
            raise ValueError(f"unqualified Round repeat {name}: IoU {check['iou']:.4f}, "
                             f"maximum bounding-box edge difference {check['max_edge_delta_px']} px")
    return {"pressure_percent": pressure, **rows, "acquisition_repeat": acquisition, "bulk_gate": {
        "difference": loss, "repeat_variation": variation, "tolerance": RELIEF_TOLERANCE,
        "allowance": variation + RELIEF_TOLERANCE, "passed": loss <= variation + RELIEF_TOLERANCE}}, receipts
