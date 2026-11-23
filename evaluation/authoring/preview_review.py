"""Verify which previews each artist received and make a blinded matched review."""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import secrets
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from craft_trials import write_json
from preview_trial import ARMS, EDITS, ROOT, SHEET, SWATCHES, read, sha

sys.path.insert(0, str(ROOT / "engine"))
from engine import ENGINE_ID, NATIVE_ID, Engine, encode, png, reduce_view
from paint import revision_id


def require(test, message):
    if not test:
        raise ValueError(message)


def image(engine, crop=None, light=None):
    w, h, rgb = engine.pixels(crop, light=light)
    return Image.frombytes("RGB", (w, h), rgb)


def bounded_center(rect, canvas, size):
    x, y, w, h = rect
    target_w, target_h = size
    left = min(canvas[0] - target_w, max(0, x + (w - target_w) // 2))
    top = min(canvas[1] - target_h, max(0, y + (h - target_h) // 2))
    return left, top, target_w, target_h


def image_pair(engine, crop, light):
    return {"standard": image(engine, crop), "relief": image(engine, crop, light)}


def mark_counts(actions):
    touches, charges = Counter(), Counter()
    loaded = set()
    first_pulls = 0
    for a in actions:
        name = a.get("tool", a.get("brush", "flat"))
        if a["op"] == "load":
            loaded.add(name)
            charges[a.get("mode", "replace")] += 1
        if a["op"] == "stroke":
            touches[name] += 1
            first_pulls += name in loaded
            loaded.discard(name)
    return dict(operations=dict(Counter(a["op"] for a in actions)), strokes_by_contact=dict(touches),
                loads_by_mode=dict(charges), first_pull_after_load=first_pulls)


def paint_fields(engine, crop):
    height = np.asarray(engine.surface("free_surface_um", crop))
    ground = np.asarray(engine.surface("ground_um", crop))
    return np.maximum(height - ground, 0)


def summary(thickness):
    return dict(mean_um=float(np.mean(thickness)), p95_um=float(np.percentile(thickness, 95)),
                peak_um=float(np.max(thickness)),
                above_one_um_fraction=float(np.mean(thickness > 1)))


def replay(arm, brief):
    mode = read(arm / "assigned-view.json")["view"]
    require(mode == ARMS[arm.name], f"{arm.name}: wrong assignment")
    lamp = brief["relief_light"]
    light = lamp if mode == "relief" else None
    log = [json.loads(line) for line in (arm / "requests.jsonl").read_text().splitlines()]
    finish = read(arm / "finish.json")
    study = arm / "painting.json"
    actions = read(study)["actions"] if study.is_file() else read(arm / "actions.json")
    final = len(actions)
    require(final == finish["final_revision"] and final <= brief["max_edit_actions"],
            f"{arm.name}: finish and budget do not agree")
    edits = [e for e in log if e["event"] in EDITS and "action" in e]
    require([edit["action"] for edit in edits] == actions, f"{arm.name}: untracked edits")
    require([edit["revision"] for edit in edits] == list(range(1, final + 1)),
            f"{arm.name}: journal revisions do not match")
    views = [e for e in log if e["event"] == "observe" and "png_sha256" in e]
    require(any(e["revision"] == final and e["crop"] is None and e["view_divisor"] == 1 for e in views),
            f"{arm.name}: missing full final observation")
    decision = finish["decision"]
    before, after = decision["before_revision"], decision["after_revision"]
    require(0 < before < after <= final, f"{arm.name}: invalid decision interval")
    for revision in (before, after):
        require(any(e["revision"] == revision and e["crop"] == decision["crop"] and e["view_divisor"] == 1
                    for e in views), f"{arm.name}: missing matched native decision crop at {revision}")
    views_by_revision = {}
    for view in views:
        require(view["light"] == light, f"{arm.name}: preview used a different light")
        views_by_revision.setdefault(view["revision"], []).append(view)
    with Engine(read(arm.parent / "blank.json")) as engine:
        root = revision_id(ENGINE_ID, encode(engine.config))
        for opening in (event for event in log if event["event"] == "open"):
            require(opening["view"] == mode and opening["engine"] == ENGINE_ID and opening["kernel"] == NATIVE_ID,
                    f"{arm.name}: engine or assignment changed")
        require(log[0]["revision"] == 0 and log[0]["revision_id"] == root, f"{arm.name}: starting canvas changed")
        canvas = (engine.width, engine.height)
        focal = bounded_center(engine.rectangle(finish["focal_crop"]), canvas, (204, 132))
        quiet = bounded_center(engine.rectangle(finish["quiet_crop"]), canvas, (204, 96))
        decision_crop = engine.rectangle(decision["crop"])
        digest = root
        decisions = []
        decision_depths = []
        for revision in range(final + 1):
            if revision:
                action = actions[revision - 1]
                engine.apply(action)
                digest = revision_id(digest, encode(action))
                require(edits[revision - 1]["revision_id"] == digest, f"{arm.name}: drift at edit {revision}")
            for view in views_by_revision.get(revision, []):
                data = png(reduce_view(engine.pixels(view["crop"], light=light), view["view_divisor"]))
                require(view["revision_id"] == digest and sha256(data).hexdigest() == view["png_sha256"],
                        f"{arm.name}: cannot reproduce the preview at revision {revision}")
            if revision in (before, after):
                decisions.append(image_pair(engine, decision_crop, lamp))
                decision_depths.append(paint_fields(engine, decision_crop))
        frames = {
            "whole": image_pair(engine, None, lamp),
            "focal": image_pair(engine, focal, lamp),
            "quiet": image_pair(engine, quiet, lamp),
        }
        fields = {"focal": summary(paint_fields(engine, focal)), "quiet": summary(paint_fields(engine, quiet))}
    delta = decision_depths[1] - decision_depths[0]
    affected = np.abs(delta) > .001
    changed = np.any(np.asarray(decisions[0]["standard"]) != np.asarray(decisions[1]["standard"]), axis=-1)
    return dict(
        arm=arm.name, mode=mode, actions=actions, finish=finish, frames=frames, decisions=decisions,
        record=dict(
            final_revision=final, final_revision_id=digest, engine=ENGINE_ID, kernel=NATIVE_ID,
            observations=len(views), native_decision_crop=decision_crop,
            first_full_view_revision=min(e["revision"] for e in views if e["crop"] is None and e["revision"] > 0),
            focal_crop=focal, quiet_crop=quiet, fields=fields, counts=mark_counts(actions),
            decision_mean_paint_change_um=float(np.mean(delta)),
            decision_height_changed_pixels=int(affected.sum()),
            decision_rgb_changed_pixels=int(changed.sum()),
        ),
    )


BACKGROUND = "#efede5"
INK = "#252921"
SMALL = ImageFont.load_default(15)
TITLE = ImageFont.load_default(21)


def overview(ordered, output):
    plate = Image.new("RGB", (1000, 692), BACKGROUND)
    draw = ImageDraw.Draw(plate)
    for i, arm in enumerate(ordered):
        x = 12 + i * 496
        draw.text((x, 9), f"Painting {'AB'[i]} · Standard presentation", font=TITLE, fill=INK)
        plate.paste(arm["frames"]["whole"]["standard"], (x, 40))
        draw.text((x, 352), "Same painting · Native raking light", font=TITLE, fill=INK)
        plate.paste(arm["frames"]["whole"]["relief"], (x, 382))
    plate.save(output / "matched-paintings.png")


def detail(ordered, output):
    plate = Image.new("RGB", (1000, 346), BACKGROUND)
    draw = ImageDraw.Draw(plate)
    for i, arm in enumerate(ordered):
        x = 17 + i * 496
        draw.text((x, 10), f"Painting {'AB'[i]} at native size", font=TITLE, fill=INK)
        for label, top in (("focal", 66), ("quiet", 233)):
            for col, mode in enumerate(("standard", "relief")):
                left = x + col * 225
                desc = f"{label.title()} area · {'Standard' if col == 0 else 'Raking light'}"
                draw.text((left, top - 24), desc, font=SMALL, fill=INK)
                plate.paste(arm["frames"][label][mode], (left, top))
    plate.save(output / "native-details.png")


def decisions(results, output):
    crops = [arm["decisions"][0]["standard"] for arm in results]
    # Magnify a small recorded crop by an integer factor for legibility.
    scales = [2 if crop.width < 120 else 1 for crop in crops]
    cell_w = max(crop.width * scale for crop, scale in zip(crops, scales, strict=True)) + 16
    cell_w = max(cell_w, 152)
    rows = [crop.height * scale + 64 for crop, scale in zip(crops, scales, strict=True)]
    plate = Image.new("RGB", (4 * cell_w + 26, sum(rows) + 16), BACKGROUND)
    draw = ImageDraw.Draw(plate)
    top = 8
    for arm, height, scale in zip(results, rows, scales, strict=True):
        view = "Standard-preview" if arm["mode"] == "standard" else "Relief-preview"
        draw.text((13, top), f"{view} artist · Matched decision crop shown at {scale}x", font=TITLE, fill=INK)
        for col, (mode, step, label) in enumerate((
            ("standard", 0, "Standard before"), ("standard", 1, "Standard after"),
            ("relief", 0, "Raking before"), ("relief", 1, "Raking after"),
        )):
            x = 13 + col * cell_w
            draw.text((x, top + 29), label, font=SMALL, fill=INK)
            panel = arm["decisions"][step][mode]
            plate.paste(panel.resize((panel.width * scale, panel.height * scale), Image.Resampling.NEAREST),
                        (x, top + 49))
        top += height
    plate.save(output / "working-decisions.png")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trial", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    trial, output = args.trial, args.output
    brief = read(trial / "brief.json")
    require(sha(trial / "blank.json") == brief["blank_sha256"] and sha(SHEET) == brief["swatch_sheet_sha256"]
            and sha(SWATCHES) == brief["swatch_actions_sha256"], "shared inputs changed")
    output.mkdir(parents=True)
    blind = output / "blind"
    blind.mkdir()
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda arm: replay(trial / arm, brief), ARMS))
    ordered = secrets.SystemRandom().sample(results, k=len(results))
    overview(ordered, blind)
    detail(ordered, blind)
    decisions(results, output)
    receipt = dict(
        inputs=brief, blind_order={label: arm["mode"] for label, arm in zip("AB", ordered, strict=True)},
        blinded_plates={path.name: sha(path) for path in blind.iterdir()},
        working_decisions_sha256=sha(output / "working-decisions.png"),
        arms={arm["mode"]: {**arm["record"], "finish": arm["finish"]} for arm in results},
    )
    write_json(output / "receipt.json", receipt)


if __name__ == "__main__":
    main()
