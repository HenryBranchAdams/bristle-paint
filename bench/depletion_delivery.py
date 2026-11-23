"""Compare tip supply and same-entry pressure redistribution in three oil pulls."""

import argparse
from copy import deepcopy
import gzip
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryFile

import numpy as np
from PIL import Image

from contact_delivery import gesture
from depletion_pressure_order import SAMPLINGS, inspect, instrument, oil_fast, write_study
from engine import Engine, NATIVE_ID
from lift_gesture_replay import receiver_actions
from material_grid import regrid
from pose_clock import read_path
from restart import native_stream
from second_pull import study
from shoreline_contact import crop_fields, read_study
from successive_pull_pause import exact_public_render, stores
from wet_tile import ROOT

AFFINITY = 2
PAINTING_CROP = (285, 194, 140, 61)
PLANES = ("amount", "mobile", "tracer", "free_surface_um", "firm_surface_um")


def cases():
    for support in ("smooth", "prepared"):
        for name, charge in (("light", .20), ("loaded", .86)):
            doc, _ = study(charge, support)
            oil_fast(doc)
            # Both arms use exactly the same predeclared command pressures.
            doc["actions"][1:] = [
                gesture(action, pressure)
                for action, pressure in zip(doc["actions"][1:4], (.58, .20, .20), strict=True)
            ]
            yield f"{support}-{name}", doc, 1, [(0, 100*i, 300, 100) for i in range(3)]
    wet = oil_fast(read_study(ROOT / "studies/artist-flat.json"))
    wet["brushes"]["donor"] = wet["brushes"]["flat"]
    wet["actions"] = [
        *(dict(action, brush="donor") for action in wet["actions"][:3]),
        *wet["actions"][3:5],
        *receiver_actions(wet),
    ]
    full = (0, 0, wet["canvas"]["width"], wet["canvas"]["height"])
    yield "wet", wet, 4, [full] * 3
    set_control = deepcopy(wet)
    set_control["actions"].insert(3, {"op": "wait", "seconds": 13 * wet["open_seconds"]})
    yield "set", set_control, 5, [full] * 3
    painting = read_study(ROOT / "paintings/last-tack/revision-30/study.json.gz")
    yield "last-tack", painting, 17, [PAINTING_CROP] * 3


def tuned(doc, tool, enabled):
    result = deepcopy(doc)
    if enabled:
        feed = result["brush_feed"]
        result["brush_feed"] = {
            "by_brush": {
                name: dict(feed, tip_affinity=AFFINITY) if name == tool else dict(feed)
                for name in result["brushes"]
            }
        }
    return result


def canvas_state(brush, tool):
    return {
        "rgb": sha256(brush.pixels()[2]).hexdigest(),
        **{field: sha256(brush.surface(field)).hexdigest() for field in PLANES},
        "hairs": sha256(brush.hair_states(tool)).hexdigest(),
    }


def phase_times(action, canvas):
    path, _, _ = read_path(action["points"], canvas)
    # Keep the last authored segment separate as a release/lift interval.
    release = path[-2][0]
    return (*np.linspace(path[0][0], release, 4), np.nextafter(path[-1][0], np.inf))


def mark(brush, action, crop, step, scale, clean, ridge, no_push=False):
    row, (gain, residual, direct) = inspect(
        brush, action, phase_times(action, brush.config["canvas"]), crop, step,
        no_push=no_push, straight_scale=scale if clean else None,
        ridge_scale=scale if ridge else None,
    )
    row["stores_after"] = stores(brush, action["brush"])
    row["net_gain_um_sum"] = float(gain.sum())
    row["net_loss_um_sum"] = float(np.minimum(gain, 0).sum())
    if clean:
        body = gain[30*scale:71*scale, 76*scale:208*scale]
        row["body"] = {
            "bare": float((body == 0).mean()),
            "positive_under_1um": float(((body > 0) & (body < 1)).mean()),
            "at_least_1um": float((body >= 1).mean()),
            "at_least_5um": float((body >= 5).mean()),
        }
    return row, dict(gain_um=gain, residual=residual, brush_deposit=direct)


def compare(out, name, doc, first, crops, label, pitch, step, enabled):
    arm = "affinity" if enabled else "stock"
    clean = first == 1
    painted = name == "last-tack"
    tool = doc["actions"][first]["brush"]
    sampled = regrid(tuned(doc, tool, enabled), pitch)
    scale = pitch // 4
    actions = sampled["actions"]
    rows = []
    with Engine(sampled) as brush, TemporaryFile(dir=out) as checkpoint:
        for action in actions[:first]:
            brush.apply(action)
        start = canvas_state(brush, tool)
        for index, base_crop in enumerate(crops):
            crop = tuple(value * scale for value in base_crop)
            action = actions[first + index]
            diagnostic = clean and index == 2
            if diagnostic:
                native_stream(brush, checkpoint, True)
                tagged = brush.tracer_in_use
                entry = canvas_state(brush, tool)
                no_push, counterfactual = mark(brush, action, crop, step, scale, clean, False, True)
                checkpoint.seek(0)
                native_stream(brush, checkpoint, False)
                brush.tracer_in_use = tagged
                assert canvas_state(brush, tool) == entry
            before = crop_fields(brush, crop, PLANES)
            row, maps = mark(brush, action, crop, step, scale, clean, name == "wet" and index == 0)
            after = crop_fields(brush, crop, PLANES)
            if diagnostic:
                delivered = maps["brush_deposit"] > 1e-7
                gap = (~delivered) & (counterfactual["gain_um"] < 1)
                fills = gap & (maps["gain_um"] >= 1) & (maps["residual"] > 1e-7)
                row["same_entry_no_squeeze"] = {
                    "mark": no_push,
                    "filled_area_mm2": float(fills.sum() * (.05 / scale)**2),
                    "filled_exactly_bare_mm2": float((fills & (counterfactual["gain_um"] == 0)).sum() * (.05 / scale)**2),
                }
                maps.update({f"no_squeeze_{key}": value for key, value in counterfactual.items()})
            if name == "set":
                assert row["tracer"]["last_picked_up"] == 0
                assert row["tracer"]["last_deposited"] == 0
            if name == "set" and index == 0:
                protected = (before["amount"] > 0) & (before["mobile"] == 0)
                assert protected.any()
                np.testing.assert_allclose(after["tracer"], before["tracer"], rtol=0, atol=1e-5)
                row["set_sites_before"] = int(protected.sum())
            if diagnostic or painted or name in ("wet", "set"):
                w, h, rgb = brush.pixels(crop)
                np.savez_compressed(
                    out / f"{name}-{label}-{arm}-{index+1}.npz", **maps,
                    rgb=np.frombuffer(rgb, np.uint8).reshape(h, w, 3), **after,
                )
                Image.frombytes("RGB", (w, h), rgb).save(out / f"{name}-{label}-{arm}-{index+1}.png")
            rows.append(row)
        if painted:
            for action in actions[first+len(crops):]:
                brush.apply(action)
        final = canvas_state(brush, tool)
        if label == "50um":
            write_study(out / f"{name}-{arm}.json", sampled)
    print(name, label, arm, [round(row["stroke"]["deposited"], 4) for row in rows], flush=True)
    return dict(start=start, final=final, marks=rows)


def verify_public(out, name, arms):
    for arm, row in arms.items():
        path = out / f"{name}-{arm}.json"
        row["public_rgb"] = exact_public_render(out, path, row["final"]["rgb"])
        doc = read_study(path)
        with Engine(doc) as brush:
            for action in doc["actions"]:
                brush.apply(action)
            tool = doc["actions"][-1]["brush"]
            if name == "last-tack":
                tool = doc["actions"][17]["brush"]
            assert canvas_state(brush, tool) == row["final"], path


def main(out, only):
    out.mkdir(parents=True)
    report = {}
    with instrument():
        for name, doc, first, crops in cases():
            if only and name not in only:
                continue
            report[name] = {}
            for label, (pitch, step) in SAMPLINGS.items():
                arms = {
                    arm: compare(out, name, doc, first, crops, label, pitch, step, enabled)
                    for arm, enabled in (("stock", False), ("affinity", True))
                }
                # Affinity is applied during idle feed as well. Check the
                # canvas independently of the entering brush redistribution.
                for field in ("rgb", *PLANES):
                    assert arms["stock"]["start"][field] == arms["affinity"]["start"][field], (name, field)
                report[name][label] = arms
    for name, samplings in report.items():
        verify_public(out, name, samplings["50um"])
    with gzip.open(out / "report.json.gz", "wt") as file:
        json.dump(dict(kernel=NATIVE_ID, tip_affinity=AFFINITY, cases=report), file, indent=2)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--only", nargs="+")
    args = parser.parse_args()
    main(args.output.resolve(), args.only)
