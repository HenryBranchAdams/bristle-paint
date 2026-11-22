"""Compare equal-range, zero-mean pressure excursions during depleted draws."""

import argparse
from contextlib import contextmanager
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory, TemporaryFile
from unittest.mock import patch

import numpy as np
from PIL import Image

import contact_audit as audit
from contact_delivery import gesture
import engine
from engine import Engine, NATIVE_ID
from lift_gesture_replay import receiver_actions
from material_grid import regrid
from pose_clock import read_path, sample
from restart import native_stream
from second_pull import study
from shoreline_contact import FIXTURES, crop_fields, image, plane, read_study
from terminal_lift import donor_balance
from track_runs import summarize_runs
from wet_tile import ROOT

ARMS = {"stock": 0, "dip-first": -1, "press-first": 1}
SAMPLINGS = {"50um": (4, 1.), "50um-half-step": (4, .5), "25um": (8, 1.)}
# Triangular excursions, each with the same signed area and peak magnitude.
KNOTS = (0., 1., 0., -1., 0.)
PAINTED_INDEX = 157
PAINTED_CROP = (250, 475, 227, 127)


@contextmanager
def instrument():
    with TemporaryDirectory() as folder:
        root = Path(folder)
        source = root / engine.SOURCE.name
        code = engine.SOURCE.read_text()
        for anchor, replacement in audit.HOOKS:
            assert code.count(anchor) == 1, anchor
            code = code.replace(anchor, replacement)
        source.write_text(code + audit.ABI)
        for header in engine.SOURCE.parent.iterdir():
            if header.suffix in (".hpp", ".inc"):
                (root / header.name).symlink_to(header)
        with patch.object(engine, "SOURCE", source), patch.object(engine, "ROOT", root), patch.object(engine, "_BINDING", None):
            engine.compile_native(root / "bin" / engine.native_name())
            library = engine.binding()
            audit.bind(library)
            yield library


def oil_fast(doc):
    doc.pop("leveling", None)
    doc["canvas"]["ground_map"].update(tip_transfer="local_relief", surface_response="local_relief")
    doc.setdefault("brush_feed", {})["light_contact"] = "local"
    doc["wet_rework"]["pressure_solver"] = "fast"
    return doc


def edit(action, canvas, width, order):
    path, _, extended = read_path(action["points"], canvas)
    times = np.array([p[0] for p in path])
    distance = np.r_[0., np.linalg.norm(np.diff(np.array(path)[:, 1:3], axis=0), axis=1).cumsum()]
    center = .5 * distance[-1]
    start, stop = np.interp([center - .6 * width, center + .6 * width], distance, times)
    knots = np.linspace(start, stop, len(KNOTS))
    pressure_delta = np.array(KNOTS) * .09 * order
    if not order:
        return action, knots
    out = []
    for t in sorted(set(times) | set(knots)):
        pose = list(sample(path, times, t))
        pose[3] += float(np.interp(t, knots, pressure_delta, left=0, right=0))
        assert 0 < pose[3] < 1 or t < start or t > stop
        out.append(pose if extended else pose[:5])
    return dict(action, points=out), knots


def inspect(brush, action, knots, crop, step, no_push=False, straight_scale=None, ridge_scale=None):
    old = crop_fields(brush, crop)
    unit = brush.config["canvas"]["ground_map"]["paint_unit_um"]
    rework = brush.config["wet_rework"]
    depth = rework["squeeze_depth"]
    if no_push:
        rework["squeeze_depth"] = 0.
    try:
        contact, events, direct = audit.collect(brush, action, crop, step)
    finally:
        rework["squeeze_depth"] = depth
    stats = brush.stats()
    tagged_error = abs(donor_balance(brush)) if "tracer" in stats else 0.
    assert max(tagged_error, abs(stats["balance_error"])) < .05
    tip = events[events["kind"] == 1]
    np.testing.assert_allclose(tip["volume"].sum(), direct["volume"].sum(), rtol=0, atol=.001)
    new = crop_fields(brush, crop)
    signed = events["volume"] * np.where(events["kind"] == 0, -1, 1)
    deposited = plane(events, np.maximum(signed, 0), crop)
    net = (new["amount"] - old["amount"]).astype(float)
    residual = net / brush.pixels_per_unit**2 - plane(events, signed, crop)
    phases = []
    for left, right in zip(knots[:-1], knots[1:], strict=True):
        poses = contact[(contact["ms"] >= left) & (contact["ms"] < right)]
        selected = direct[(direct["ms"] >= left) & (direct["ms"] < right)]
        firm = (poses["supported"] != 0) & (poses["bearing"] > 0)
        held = poses["core"] + poses["exterior"]
        pose_count = max(1, len(np.unique(poses["ms"])))
        phases.append({
            "firm_fraction": float(firm.mean()),
            "supported_fraction": float(poses["supported"].mean()),
            "core_and_coat_on_firm_hairs": float(held[firm].sum() / pose_count),
            "core_and_coat_on_unsupported_hairs": float(held[poses["supported"] == 0].sum() / pose_count),
            "direct_core": float(selected["volume"][selected["kind"] == audit.CORE_ID].sum()),
            "direct_coat": float(selected["volume"][selected["kind"] == audit.EXTERIOR_ID].sum()),
        })
    positive = net > 0
    no_direct = deposited < 1e-7
    tracks = {}
    if straight_scale is not None:
        k = straight_scale
        body = net[30*k:71*k, 76*k:208*k] * unit
        width = brush.config["brushes"][action["brush"]]
        for level in (1., 5.):
            mask = body >= level
            tracks[str(level)] = dict(occupied=float(mask.mean()),
                                      runs=summarize_runs(mask, axis=1, samples_per_width=width))
        count = body.size // 4
        rank_mask = np.zeros(body.size, dtype=bool)
        rank_mask[np.argsort(body, axis=None, kind="stable")[-count:]] = True
        tracks["top_quarter"] = summarize_runs(rank_mask.reshape(body.shape), axis=1,
                                              samples_per_width=width)
    ridges = {}
    if ridge_scale:
        delta = new["free_surface_um"] - old["free_surface_um"]
        # Fixed regions on prepared ground beyond the donor front and the
        # sides of the main horizontal pass, compared after it releases.
        for label, (x0, y0, x1, y1) in {
            "front": (142, 75, 157, 125),
            "upper_side": (82, 63, 140, 75),
            "lower_side": (82, 131, 140, 145),
        }.items():
            band = np.s_[y0*ridge_scale:y1*ridge_scale, x0*ridge_scale:x1*ridge_scale]
            ridges[label] = dict(peak_gain_um=float(delta[band].max()),
                                 positive_pressure_residual=float(np.maximum(residual[band], 0).sum()))
    return {
        "tracks": tracks, "ridge_bands": ridges,
        "stroke": stats["last_stroke"],
        "paint_error": stats["balance_error"], "tagged_error": tagged_error,
        "tracer": {key: value for key, value in stats.get("tracer", {}).items() if key.startswith("last_")},
        "phases": phases,
        "prior_paint_fraction_on_receiving_sites": float((old["amount"][positive] > 0).mean()),
        "prior_set_fraction_on_receiving_sites": float(((old["amount"][positive] > 0) & (old["mobile"][positive] == 0)).mean()),
        "height_gain_p95_um": float(np.quantile(net, .95) * unit),
        "free_surface_gain_peak_um": float((new["free_surface_um"] - old["free_surface_um"]).max()),
        "gain_over_5um_area_mm2": float((net * unit > 5).sum() * (.2 / brush.pixels_per_unit)**2),
        "pressure_gain_without_local_deposit": float(np.maximum(residual[no_direct], 0).sum()),
    }, (net * unit, residual, deposited)


def write_study(path, doc):
    path.write_text(json.dumps(doc, separators=(",", ":")) + "\n")


def compare(doc, output, name, prefix, indices, crops, *, pressure_diagnostic=False):
    output.mkdir(parents=True, exist_ok=True)
    if name == "painting":
        # Keep the held-out painting at its archived material pitch. Compare
        # movement sampling only on the new mark and reuse the exact prefix.
        with TemporaryFile() as checkpoint, Engine(doc) as brush:
            for action in doc["actions"][:prefix]:
                brush.apply(action)
            native_stream(brush, checkpoint, True)
            return compare_at_pitches(doc, output, name, prefix, indices, crops,
                                      pressure_diagnostic, checkpoint, brush.tracer_in_use)
    return compare_at_pitches(doc, output, name, prefix, indices, crops, pressure_diagnostic)


def compare_at_pitches(doc, output, name, prefix, indices, crops, pressure_diagnostic,
                       checkpoint=None, tracer=False):
    reports = {}
    for label, (pitch, step) in SAMPLINGS.items():
        if checkpoint is not None and label == "25um":
            continue
        scale = pitch // 4
        sampled = regrid(doc, pitch)
        width_mm = {}
        views = []
        variants = dict(ARMS)
        if pressure_diagnostic:
            variants["dip-first-no-pressure"] = -1
        diagnostic = {}
        for arm, order in variants.items():
            actions = deepcopy(sampled["actions"])
            edits = []
            for index in indices:
                action = actions[index]
                width = sampled["brushes"][action["brush"]]
                width_mm[action["brush"]] = width * .2 / pitch
                actions[index], boundaries = edit(action, sampled["canvas"], width, order)
                edits.append((index, boundaries))
            rows = []
            with Engine(sampled) as brush:
                if checkpoint is None:
                    for action in actions[:prefix]:
                        brush.apply(action)
                else:
                    checkpoint.seek(0)
                    native_stream(brush, checkpoint, False)
                    brush.tracer_in_use = tracer
                starting = sha256(brush.pixels()[2]).hexdigest()
                for (index, boundaries), bounds in zip(edits, crops, strict=True):
                    crop = tuple(v * scale for v in bounds)
                    row, fields = inspect(
                        brush, actions[index], boundaries, crop, step, arm.endswith("no-pressure"),
                        scale if name in ("light", "loaded") else None,
                        scale if name == "wet" and index == indices[0] else None,
                    )
                    if pressure_diagnostic and arm == "dip-first":
                        diagnostic[index] = fields
                    elif arm == "dip-first-no-pressure":
                        actual, residual, deposit = diagnostic[index]
                        candidate_gap = (fields[0] < 1.) & (deposit < 1e-7)
                        fill = candidate_gap & (actual >= 1.) & (residual > 1e-7)
                        cell_area = (.05 / scale)**2
                        bare = (fields[0] == 0) & fill
                        row["matched_gap_fill"] = {
                            "filled_area_mm2": float(fill.sum() * cell_area),
                            "filled_exactly_bare_area_mm2": float(bare.sum() * cell_area),
                            "filled_height_median_um": float(np.median(actual[fill])) if fill.any() else None,
                        }
                    rows.append(row)
                rgb = brush.pixels()[2]
                result = sha256(rgb).hexdigest()
                if label != "50um-half-step" and not arm.endswith("no-pressure"):
                    views.append((arm, [Image.fromarray(image(brush, tuple(v * scale for v in bounds))) for bounds in crops]))
            reports.setdefault(label, {})[arm] = dict(
                width_mm=width_mm, prefix_rgb=starting, final_rgb=result, marks=rows,
                actions=[actions[i] for i in indices],
            )
            if label == "50um" and not arm.endswith("no-pressure"):
                write_study(output/f"{name}-{arm}.json", dict(sampled, actions=actions))
            print(name, label, arm, [round(row["stroke"]["deposited"], 3) for row in rows], flush=True)
        if views:
            for i in range(len(crops)):
                frames = [images[i] for _, images in views]
                w, h = frames[0].size
                plate = Image.new("RGB", (w, len(frames)*h))
                for j, frame in enumerate(frames):
                    plate.paste(frame, (0, j*h))
                plate.save(output/f"{name}-{label}-mark-{i+1}.png")
        assert len({v["prefix_rgb"] for v in reports[label].values()}) == 1
    return reports


def public_replay(output, report):
    for name, data in report.items():
        for arm in ARMS:
            source = output/f"{name}-{arm}.json"
            dest = source.with_suffix(".png")
            subprocess.run([sys.executable, str(ROOT/"paint.py"), "render", str(source), str(dest)],
                           check=True, stdout=subprocess.DEVNULL)
            with Image.open(dest) as rendered:
                rgb = sha256(rendered.convert("RGB").tobytes()).hexdigest()
            assert rgb == data["50um"][arm]["final_rgb"], (name, arm, rgb)
            data["50um"][arm]["public_replay_rgb"] = rgb


def main(output):
    report = {}
    with instrument():
        for name, charge, pressure in (("light", .2, .20), ("loaded", .86, .58)):
            doc, _ = study(charge)
            oil_fast(doc)
            doc["actions"] = [doc["actions"][0], *(gesture(a, pressure) for a in doc["actions"][1:4])]
            report[name] = compare(doc, output, name, 1, (1, 2, 3),
                                   [(0, 100*i, 300, 100) for i in range(3)],
                                   pressure_diagnostic=name == "light")
        wet = oil_fast(read_study(ROOT/"studies/artist-flat.json"))
        wet["actions"] = wet["actions"][:5] + receiver_actions(wet)
        full = (0, 0, wet["canvas"]["width"], wet["canvas"]["height"])
        report["wet"] = compare(wet, output, "wet", 4, (4, 5, 6), [full]*3)
        painting = read_study(FIXTURES/"thaw-ii-shoreline.json.gz")
        painting["actions"] = painting["actions"][:PAINTED_INDEX + 1]
        oil_fast(painting)
        report["painting"] = compare(painting, output, "painting", PAINTED_INDEX,
                                     (PAINTED_INDEX,), [PAINTED_CROP])
    public_replay(output, report)
    (output/"report.json").write_text(json.dumps(dict(kernel=NATIVE_ID, cases=report), indent=2)+"\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    main(parser.parse_args().output.resolve())
