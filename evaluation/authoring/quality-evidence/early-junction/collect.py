"""Archive native attempt histories, make matched views, and check early guards."""
import argparse
import json
from pathlib import Path
import sys
from zipfile import ZipFile

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from run import initial_study, pilot
from engine import Engine, png, NATIVE_ID, ENGINE_ID
from measurement import paint_summary

RAKE = dict(azimuth_deg=245, elevation_deg=22, ambient=0.58)
DETAIL_SIZE = (160, 120)


def saved_study(folder):
    return pilot.read(folder / "after.json")


def recipe(archive):
    study = initial_study()
    study["actions"] = [
        json.loads(line) for line in (archive / "actions.jsonl").read_text().splitlines()
    ]
    return study


def quantity(engine, crop):
    w, h, rgb = engine.pixels(crop)
    return {
        "rgb": np.frombuffer(rgb, np.uint8).reshape(h, w, 3),
        "amount": np.asarray(engine.surface("amount", crop)).reshape(h, w),
        "height": np.asarray(engine.surface("free_surface_um", crop)).reshape(h, w),
    }


def checked_junction(study, finish, archive, observations):
    junction = finish.get("junction")
    if not junction:
        return None
    crop, guard = junction["crop"], junction["guard"]
    if isinstance(guard, dict):
        guard = guard["crop"]
    before, after = junction["before_revision"], junction["after_revision"]
    if not 0 < before <= after <= len(study["actions"]):
        raise ValueError("invalid checkpoint revisions")
    def view_settings(revision, rectangle):
        return {
            (o["divisor"], json.dumps(o["light"], sort_keys=True))
            for o in observations if o["revision"] == revision and o["crop"] == rectangle
        }

    check = {
        "stroke_count": sum(a["op"] == "stroke" for a in study["actions"][before:after]),
        "before_revision": before, "after_revision": after, "crop": crop, "guard": guard,
        "matched_views_recorded": {
            "whole": bool(view_settings(before, None) & view_settings(after, None)),
            "crop": bool(view_settings(before, crop) & view_settings(after, crop)),
        },
    }
    with Engine(study) as engine:
        for action in study["actions"][:before]:
            engine.apply(action)
        original = quantity(engine, guard)
        (archive / "early-before.png").write_bytes(png(engine.pixels()))
        (archive / "early-before-detail.png").write_bytes(png(engine.pixels(crop)))
        for action in study["actions"][before:after]:
            engine.apply(action)
        current = quantity(engine, guard)
        (archive / "early-after.png").write_bytes(png(engine.pixels()))
        (archive / "early-after-detail.png").write_bytes(png(engine.pixels(crop)))
        for action in study["actions"][after:]:
            engine.apply(action)
        final = quantity(engine, guard)
        check["junction_final_paint_summary"] = paint_summary(engine, crop)
    check["changed_guard_sites_after_pass"] = differences(original, current)
    check["changed_guard_sites_after_later_painting"] = differences(current, final)
    return check


def differences(before, after):
    counts = {}
    for key, values in before.items():
        changed = values != after[key]
        counts[key] = int(np.count_nonzero(changed.any(axis=2) if changed.ndim == 3 else changed))
    return counts


def read_requests(folder):
    observations = []
    for call in sorted((folder / "calls").iterdir()):
        inputs = (call / "stdin").read_bytes().splitlines()
        outputs = (call / "stdout").read_bytes().splitlines()[1:]
        for req, result in zip(inputs, outputs):
            request, answer = json.loads(req), json.loads(result)
            if request["op"] == "observe" and answer.get("ok"):
                observations.append({
                    "revision": answer["revision"], "crop": request.get("crop"),
                    "light": request.get("light"), "divisor": request.get("view_divisor", 1),
                })
    return observations


def collect(source, output):
    output.mkdir(parents=True, exist_ok=True)
    receipt = pilot.read(source / "receipt.json")
    finish_path = source / "artist" / "finish.json"
    finish = pilot.read(finish_path) if finish_path.exists() else {}
    observations = read_requests(source)
    receipt.update(
        finish=finish, observations=observations,
        staged_inputs={
            key: pilot.digest(source / "artist" / key)
            for key in ("prompt.txt", "tools.txt", "brief.txt")
        },
    )
    if (source / "after.zip").exists():
        study = saved_study(source)
        start = initial_study()
        assert {k: v for k, v in study.items() if k != "actions"} == {
            k: v for k, v in start.items() if k != "actions"
        }, "export differs from configured starting support"
        actions = study["actions"]
        (output / "actions.jsonl").write_text("".join(
            json.dumps(a, separators=(",", ":")) + "\n" for a in actions
        ))
        with ZipFile(source / "after.zip") as zipped:
            image = zipped.read("appearance.png")
            (output / "finish.png").write_bytes(image)
        block_revision = finish.get("block_in_revision")
        receipt["block_in_observed"] = isinstance(block_revision, int) and any(
            o["revision"] == block_revision and o["crop"] is None for o in observations
        )
        receipt.update(
            engine=ENGINE_ID, kernel=NATIVE_ID,
            final_png_sha256=pilot.digest(output / "finish.png"),
            actions_sha256=pilot.digest(output / "actions.jsonl"),
        )
        if receipt["condition"] == "candidate":
            try:
                receipt["junction_check"] = checked_junction(study, finish, output, observations)
            except (KeyError, TypeError, ValueError) as error:
                receipt["junction_check_error"] = str(error)
    pilot.save(output / "receipt.json", receipt)


def views(archive, crop, stem):
    study = recipe(archive)
    with Engine(study) as engine:
        for action in study["actions"]:
            engine.apply(action)
        whole = png(engine.pixels())
        assert whole == (archive / "finish.png").read_bytes(), "portable recipe render differs"
        stem.with_suffix(".overview.png").write_bytes(whole)
        stem.with_suffix(".detail.png").write_bytes(png(engine.pixels(crop)))
        stem.with_suffix(".rake.png").write_bytes(png(engine.pixels(crop, light=RAKE)))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)
    collect_args = sub.add_parser("collect")
    collect_args.add_argument("source", type=Path)
    collect_args.add_argument("output", type=Path)
    export = sub.add_parser("recipe")
    export.add_argument("archive", type=Path)
    export.add_argument("output", type=Path)
    args = p.parse_args()
    if args.command == "collect":
        collect(args.source, args.output)
    else:
        pilot.save(args.output, recipe(args.archive))
