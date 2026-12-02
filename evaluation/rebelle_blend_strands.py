"""Compare an isolated longitudinal Blend prototype with the registered vendor captures."""

import argparse
from datetime import datetime
import gzip
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
from zipfile import BadZipFile, ZipFile

import numpy as np
from PIL import Image, ImageDraw

from rebelle_blend import FIELDS, FIXTURES, journal_fields, sample, unpack_reference
from rebelle_bump import decode_bump
from score_oil_flat import read_rgb, score, verify


STRANDS = FIXTURES / "strands"
FOCAL = "south-65-p55"
VERSIONS = (3, 4)
LAG_PX = 8


def load(path):
    return json.loads(path.read_bytes())


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def streaks(stroke, mask):
    # High-pass across travel. Look for the same fine structure eight pixels
    # along the stroke, where the smooth width of a wedge contributes little.
    detail = stroke.pigment[1:-1] - .5 * (stroke.pigment[:-2] + stroke.pigment[2:])
    valid = mask[1:-1] & mask[:-2] & mask[2:]
    paired = valid[:, :-LAG_PX] & valid[:, LAG_PX:]
    covariance = np.mean(detail[:, :-LAG_PX][paired] * detail[:, LAG_PX:][paired]) if paired.any() else 0.
    return dict(pair_count=int(paired.sum()), coherent_rms=float(np.sqrt(max(0., covariance))))


def native_material(folder, region, cell_area):
    x, y, w, h = region
    result = {}
    for field in ("amount", "tracer"):
        cross, post = (np.load(folder / f"{phase}-{field}.npy", allow_pickle=False).astype(np.float64)
                       for phase in ("cross", "post"))
        delta = cross - post
        result[field] = dict(net_native_volume=float(delta.sum() * cell_area),
                             from_canvas_sites_native_volume=float(np.maximum(-delta, 0.).sum() * cell_area),
                             receiver_change_native_volume=float(delta[y:y+h, x:x+w].sum() * cell_area))
    return result


def snapshots(output, recipe, case):
    models = {}
    area = 1. / recipe["canvas"]["pixels_per_unit"]**2
    for version in VERSIONS:
        folder = output / f"v{version}"
        fields = journal_fields(recipe, version, case["poses"], folder)
        stroke, loss, band = sample(folder, case["receiver"])
        models[f"v{version}"] = (stroke, dict(fields=fields, receiving_px=int(stroke.mask.sum()),
                                              donor_projected_loss=loss, band=band,
                                              material=native_material(folder, case["receiver"], area)))
    return models


def compare(output, recipe, fixtures):
    results = {}
    cases = load(fixtures / "cases.json")["cases"]
    with ZipFile(fixtures / "native.zip") as archive:
        for name, case in cases.items():
            folder = output / name
            references = []
            for repeat, receipts in case["repeats"].items():
                path = folder / f"rebelle-{repeat}"
                unpack_reference(archive, name, repeat, receipts, path)
                references.append(sample(path, case["receiver"]))
            row = {"receiving_region": case["receiver"], "references": [], "models": {}}
            for reference, loss, band in references:
                row["references"].append(dict(receiving_px=int(reference.mask.sum()), donor_projected_loss=loss,
                                              band=band, streaks=streaks(reference, reference.mask)))
            for label, (stroke, measurements) in snapshots(folder, recipe, case).items():
                measurements["against_repeats"] = []
                for reference, loss, band in references:
                    comparison = score(reference, stroke)
                    measurements["against_repeats"].append(dict(
                        score=comparison["score"],
                        footprint_iou=comparison["components"]["footprint"]["similarity"],
                        texture=comparison["components"]["texture"]["candidate_signature"],
                        reference_texture=comparison["components"]["texture"]["reference_signature"],
                        donor_loss_error=abs(loss - measurements["donor_projected_loss"]),
                        band_error=abs(band - measurements["band"]),
                        streaks=streaks(stroke, reference.mask)))
                row["models"][label] = measurements
            results[name] = row
    return results


def guard_results(results, single_reach):
    guards = []
    for repeat in range(2):
        changes, band_reduction = {}, {}
        old_loss = new_loss = 0.
        for name, row in results.items():
            old, new = (row["models"][f"v{v}"]["against_repeats"][repeat] for v in VERSIONS)
            changes[name] = new["score"] - old["score"]
            single_band = single_reach[name]["models"]["barrel"]["curvature"]
            single_error = abs(single_band - row["references"][repeat]["band"])
            band_reduction[name] = 1. - new["band_error"] / single_error
            old_loss += old["donor_loss_error"]
            new_loss += new["donor_loss_error"]
        focal = results[FOCAL]
        reference = focal["references"][repeat]["receiving_px"]
        old, new = (focal["models"][f"v{v}"] for v in VERSIONS)
        old_score, new_score = (arm["against_repeats"][repeat] for arm in (old, new))
        contrast_gap = [1. - abs(candidate - target) / abs(baseline - target) for baseline, candidate, target in
                        zip(old_score["texture"][:2], new_score["texture"][:2], new_score["reference_texture"][:2])]
        donor_change = new_loss / old_loss - 1.
        mean_change = sum(changes.values()) / len(changes)
        guards.append(dict(score_changes=changes, all_scores_pass=min(changes.values()) >= -.30,
                           mean_score_change=mean_change, mean_score_pass=mean_change >= 0.,
                           aggregate_donor_error=dict(v3=old_loss, v4=new_loss, relative_change=donor_change,
                                                      passed=donor_change <= .03),
                           band_error_reduction=band_reduction,
                           band_pass=sum(change >= .40 for change in band_reduction.values()) >= 3,
                           focal_contrast_gap_closed=contrast_gap, contrast_pass=min(contrast_gap) >= .50,
                           focal_footprint_pass=(abs(new["receiving_px"] - reference) <
                                                 abs(old["receiving_px"] - reference) and
                                                 new_score["footprint_iou"] > old_score["footprint_iou"])))
    return guards


def forecast(output, recipe, fresh):
    first = snapshots(output / "first", recipe, fresh)
    second = snapshots(output / "second", recipe, fresh)
    result = {}
    for label, (stroke, measurements) in first.items():
        measurements["streaks"] = streaks(stroke, np.ones_like(stroke.mask))
        measurements["identical_cold_repeat"] = measurements["fields"] == second[label][1]["fields"]
        result[label] = measurements
    return result


def fresh_references(fixtures, output, registration):
    name = registration["case"]
    case = load(fixtures / "cases.json")["cases"][name]
    if any(case[field] != registration[field] for field in ("receiver", "poses")):
        raise ValueError("fresh references differ from the frozen gesture or receiver")
    repeats = ("1", "2")
    if set(case["repeats"]) != set(repeats) or set(case["timing"]) != set(repeats):
        raise ValueError("fresh comparison requires both numbered vendor acquisitions")
    timings = [case["timing"][repeat] for repeat in repeats]
    stamps = [datetime.fromisoformat(str(info["acquired_utc"]).replace("Z", "+00:00")) for info in timings]
    receipts = [str(info["receipt_sha256"]) for info in timings]
    if (any(stamp.utcoffset() is None for stamp in stamps) or len(set(stamps)) != 2 or
            any(not re.fullmatch(r"[0-9a-f]{64}", receipt) for receipt in receipts) or len(set(receipts)) != 2):
        raise ValueError("supply distinct timezone-aware acquisition times and receipt hashes for both vendor runs")
    references = []
    with ZipFile(fixtures / "native.zip") as archive:
        for repeat, timing in zip(repeats, timings):
            fields = case["repeats"][repeat]
            bump = {"post-height.exr", "cross-height.exr"}
            if not isinstance(fields, dict) or set(fields) not in (set(FIELDS), set(FIELDS) | bump):
                raise ValueError("each vendor repeat needs the four color exports and either both relief exports or neither")
            folder = output / f"rebelle-{repeat}"
            unpack_reference(archive, name, repeat, fields, folder)
            for field in bump & fields.keys():
                decode_bump((folder / field).read_bytes())
            stroke, _, _ = sample(folder, registration["receiver"])
            references.append((stroke, dict(timing=timing, fields=fields)))
    return references


def compare_fresh(fixtures, output, prediction):
    frozen_path = STRANDS / "forecast.json"
    frozen = load(frozen_path)
    pins = ("engine", "native", "registration", "recipe_sha256", "prototype_sha256")
    if any(prediction[key] != frozen[key] for key in pins):
        raise ValueError("fresh comparison requires the build and inputs used for the frozen forecast")
    registration = frozen["registration"]
    native = output / registration["case"]
    models = {}
    for label, expected in frozen["models"].items():
        arm = prediction["models"][label]
        if not arm["identical_cold_repeat"] or arm["fields"] != expected["fields"]:
            raise ValueError(f"fresh comparison requires the frozen native fields for {label}")
        models[label] = sample(native / "first" / label, registration["receiver"])[0]
    references = fresh_references(fixtures, native, registration)
    rows = []
    for index, (reference, capture) in enumerate(references):
        vendor_repeat = score(reference, references[1-index][0])
        measures = {}
        for label, stroke in models.items():
            current = score(reference, stroke)
            measures[label] = dict(score=current, streaks=streaks(stroke, reference.mask),
                                   absolute_repeat_gates=verify(vendor_repeat, current))
        old, new = (measures[f"v{v}"]["score"]["components"]["texture"] for v in VERSIONS)
        contrast = []
        for i, spacing in enumerate(old["spacing_px"][:2]):
            count = old["valid_pair_counts"][i]
            target = old["reference_signature"][i]
            old_error = abs(old["candidate_signature"][i] - target) if count else None
            new_error = abs(new["candidate_signature"][i] - target) if count else None
            contrast.append(dict(spacing_px=spacing, valid_pair_count=count,
                                 absolute_error=dict(v3=old_error, v4=new_error),
                                 improved=new_error < old_error if count else None))
        rows.append(dict(repeat=str(index+1), capture=capture, repeat_score=vendor_repeat,
                         reference_streaks=streaks(reference, reference.mask), models=measures,
                         transverse_contrast=contrast))
    return dict(forecast_sha256=digest(frozen_path),
                captures_sha256={name: digest(fixtures / name) for name in ("cases.json", "native.zip")},
                registration=registration, repeats=rows, transverse_contrast_pass=all(
                    gap["improved"] is True for row in rows for gap in row["transverse_contrast"]))


def receiving_sheet(directory, region, output):
    x, y, w, h = region
    cut = np.s_[y:y+h, x:x+w]
    groups = ("rebelle-1", "rebelle-2", "v3", "v4")
    labels = ("Rebelle run 1", "Rebelle run 2", "Blend v3", "Study Blend v4")
    fields = ["cross-layer.png", "cross-finished.png"]
    bumps = []
    for group in groups:
        folder = directory / group
        if group.startswith("rebelle"):
            before, after = (decode_bump((folder / f"{phase}-height.exr").read_bytes()) for phase in ("post", "cross"))
        else:
            before, after = (np.load(folder / f"{phase}-free_surface_um.npy", allow_pickle=False)
                             for phase in ("post", "cross"))
        bumps.append(np.maximum((after - before)[cut], 0.))
    bounds = [float(max(arm.max() for arm in group)) for group in (bumps[:2], bumps[2:])]
    scale = 3
    panel_width, panel_height = w*scale, h*scale
    sheet = Image.new("RGB", (16 + 4*(panel_width+8), 24 + 3*(panel_height+26)), "#f2f0e9")
    draw = ImageDraw.Draw(sheet)
    for index, (group, label) in enumerate(zip(groups, labels)):
        offset = 12 + index*(panel_width+8)
        draw.text((offset, 9), label, fill="#201f1b")
        maximum = bounds[index//2]
        unlit, finished = (Image.fromarray(read_rgb(directory / group / field, {}, unlit=True)[cut]) for field in fields)
        relief = Image.fromarray(np.rint(bumps[index]*(255./maximum)).astype(np.uint8))
        units = "encoded" if index < 2 else "um"
        panels = ((unlit, "Unlit"), (relief, f"Added relief (0 to {maximum:.3g} {units})"), (finished, "Finished"))
        for row, (image, caption) in enumerate(panels):
            top = 30 + row*(panel_height+26)
            sheet.paste(image.resize((panel_width, panel_height), Image.Resampling.NEAREST), (offset, top))
            draw.text((offset, top+panel_height+3), caption, fill="#201f1b")
    sheet.save(output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--engine-root", type=Path, required=True, help="scratch overlay with the prototype applied")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--forecast-only", action="store_true", help="replay the registered fresh angle twice")
    mode.add_argument("--fresh-captures", type=Path, help="score the fresh angle against a cases.json and native.zip pair")
    args = parser.parse_args()
    sys.path.insert(0, str(args.engine_root.resolve() / "engine"))
    from engine import ENGINE_ID, NATIVE_ID

    recipe_path = FIXTURES / "recipe.json.gz"
    recipe = json.loads(gzip.decompress(recipe_path.read_bytes()))
    args.output.mkdir(parents=True)
    fresh = load(STRANDS / "fresh-angle.json")
    prediction = dict(engine=ENGINE_ID, native=NATIVE_ID, registration=fresh,
                      recipe_sha256=digest(recipe_path), prototype_sha256=digest(STRANDS / "prototype.diff"),
                      vendor_repeats=0, models=forecast(args.output / fresh["case"], recipe, fresh))
    prediction_path = args.output / "forecast.json"
    prediction_path.write_text(json.dumps(prediction, indent=2, allow_nan=False) + "\n")
    if args.fresh_captures is not None:
        try:
            comparison = compare_fresh(args.fresh_captures, args.output, prediction)
        except (OSError, ValueError, TypeError, KeyError, BadZipFile) as error:
            parser.error(str(error))
        (args.output / "fresh-comparison.json").write_text(json.dumps(comparison, indent=2, allow_nan=False) + "\n")
        return
    if args.forecast_only:
        return
    dispersion = FIXTURES / "dispersion"
    known = compare(args.output / "dispersion", recipe, dispersion)
    earlier = compare(args.output / "earlier", recipe, FIXTURES)
    registered = load(dispersion / "forecast.json")["predictions"]
    result = dict(engine=ENGINE_ID, native=NATIVE_ID,
                  registration_sha256={str(path.relative_to(FIXTURES)): digest(path) for path in
                                      (recipe_path, FIXTURES / "cases.json", dispersion / "cases.json",
                                       dispersion / "forecast.json", STRANDS / "fresh-angle.json")},
                  dispersion=known, guards=guard_results(known, registered),
                  earlier=earlier,
                  forecast_sha256=digest(prediction_path))
    (args.output / "measurements.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    for batch, rows, case in (("dispersion", known, FOCAL), ("earlier", earlier, "north-242-p52")):
        receiving_sheet(args.output / batch / case, rows[case]["receiving_region"], args.output / f"{case}.png")


if __name__ == "__main__":
    main()
