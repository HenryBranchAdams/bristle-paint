"""Fit one material volume scale to a weighed wet coupon and apply the frozen scale to a replay."""
import argparse
import io
import json
import math
from pathlib import Path
import zipfile

import numpy as np


def read_amount(bundle):
    with zipfile.ZipFile(bundle) as archive:
        meta = json.loads(archive.read("metadata.json"))
        if meta["format"] != "bristle-measurement/1":
            raise ValueError("expected a bristle material measurement")
        if meta["crop_xywh"] != [0, 0, *meta["canvas_size"]]:
            raise ValueError("a whole-coupon mass requires an uncropped material measurement")
        depth = np.load(io.BytesIO(archive.read("amount.npy")), allow_pickle=False)
    if tuple(reversed(meta["canvas_size"])) != depth.shape or not np.all(np.isfinite(depth)) or np.any(depth < 0):
        raise ValueError("invalid paint amount array")
    volume = float(depth.sum(dtype=np.float64) * meta["cell_area_material_units2"])
    return meta, depth, volume


def positive(value):
    n = float(value)
    if not math.isfinite(n) or n <= 0:
        raise ValueError("supply a finite positive measurement")
    return n


def fit(bundle, mass, density, pitch, formulation):
    meta, _, volume = read_amount(bundle)
    if volume <= 0:
        raise ValueError("the reference coupon contains no paint")
    mass, density, pitch = map(positive, (mass, density, pitch))
    if not formulation.strip():
        raise ValueError("identify the paint and preparation")
    return dict(format="bristle-wet-volume-scale/1", engine=meta["engine"], formulation=formulation,
                calibration_revision=meta["revision_id"], calibration_volume_units=volume,
                calibration_mass_mg=mass, density_mg_per_mm3=density, mm_per_material_unit=pitch,
                mm3_per_volume_unit=mass / density / volume)


def apply(bundle, scale):
    meta, amount, volume = read_amount(bundle)
    if scale["format"] != "bristle-wet-volume-scale/1" or scale["engine"] != meta["engine"]:
        raise ValueError("calibration and measurement must use the same engine")
    mm3 = positive(scale["mm3_per_volume_unit"])
    density = positive(scale["density_mg_per_mm3"])
    spacing = positive(scale["mm_per_material_unit"])
    height_um = amount.astype(np.float64) * (1000 * mm3 / spacing**2)
    result = dict(formulation=scale["formulation"], revision=meta["revision_id"],
                  same_revision_as_fit=meta["revision_id"] == scale["calibration_revision"],
                  predicted_volume_mm3=volume * mm3, predicted_wet_mass_mg=volume * mm3 * density)
    return result, height_um


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="op", required=True)
    f = subs.add_parser("fit", help="fit one weighed reference and print its calibration JSON")
    f.add_argument("bundle", type=Path)
    f.add_argument("--net-wet-mass-mg", type=positive, required=True)
    f.add_argument("--density-mg-per-mm3", type=positive, required=True)
    f.add_argument("--mm-per-unit", type=positive, required=True)
    f.add_argument("--formulation", required=True)
    a = subs.add_parser("apply", help="apply a saved fit to another whole-coupon measurement")
    a.add_argument("bundle", type=Path)
    a.add_argument("scale", type=Path)
    a.add_argument("--height-npy", type=Path)
    a.add_argument("--observed-wet-mass-mg", type=positive)
    args = parser.parse_args()
    if args.op == "fit":
        result = fit(args.bundle, args.net_wet_mass_mg, args.density_mg_per_mm3,
                     args.mm_per_unit, args.formulation)
    else:
        result, height = apply(args.bundle, json.loads(args.scale.read_text()))
        if args.observed_wet_mass_mg is not None:
            result["mass_residual_mg"] = result["predicted_wet_mass_mg"] - args.observed_wet_mass_mg
        if args.height_npy:
            if args.height_npy.resolve() in (args.bundle.resolve(), args.scale.resolve()):
                parser.error("use a separate path for the thickness array")
            with args.height_npy.open("wb") as file:
                np.save(file, height.astype("<f4"), allow_pickle=False)
    print(json.dumps(result, indent=2, allow_nan=False))
