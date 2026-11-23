"""Compare two native replays with selected load commands omitted in one."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

from PIL import Image, ImageDraw

from craft_trials import ROOT, write_json

sys.path.insert(0, str(ROOT / "engine"))
from engine import Engine, ENGINE_ID, NATIVE_ID, light_config


def tool_key(action, default_brush):
    if "tool" in action:
        return "tool", action["tool"]
    return "brush", action.get("brush", default_brush)


def capture(document, watched_loads, skipped, crop, raking, output, name):
    actions = document["actions"]
    with Engine(document) as engine:
        engine.rectangle(crop)
        if raking is not None:
            light_config(raking, engine.config["canvas"])
        first = min(watched_loads)
        watched = {
            tool_key(actions[revision - 1], engine.default_brush)
            for revision in watched_loads
        }
        pulls = {}
        for revision, action in enumerate(actions, 1):
            if revision in skipped:
                continue
            engine.apply(action)
            if revision < first or action["op"] != "stroke":
                continue
            field, tool = tool_key(action, engine.default_brush)
            if (field, tool) not in watched:
                continue
            stats = engine.stats()
            transfer = stats["last_stroke"]
            tracer = stats.get("tracer", {})
            pulls[revision] = {
                field: tool,
                "deposited": transfer["deposited"],
                "picked_up": transfer["picked_up"],
                "tagged_deposited": tracer.get("last_deposited", 0),
                "tagged_picked_up": tracer.get("last_picked_up", 0),
                "retained": stats["tools" if field == "tool" else "brushes"][tool]["load"],
            }
        ledger = engine.stats()
        views = [engine.pixels(crop)]
        if raking is not None:
            views.append(engine.pixels(crop, light=raking))
        images = [Image.frombytes("RGB", (w, h), raw) for w, h, raw in views]
        for view, image in zip(("standard", "raking"), images):
            image.save(output / f"{name}-{view}.png")
        fields = {"amount": engine.surface("amount", crop)}
        if "ground_map" in engine.config["canvas"]:
            fields["free_surface_um"] = engine.surface("free_surface_um", crop)
        return images, {
            "pulls_by_source_revision": pulls,
            "ledger": {key: ledger[key] for key in ("supplied", "wiped", "on_paper", "balance_error", "time_seconds")},
            "native_rgb_sha256": sha256(views[0][2]).hexdigest(),
        }, fields


def compare(study, output, crop, omissions, through, raking):
    source = study.read_bytes()
    document = json.loads(source)
    actions = document["actions"]
    end = len(actions) if through is None else through
    omitted = set(omissions)
    if not 1 <= end <= len(actions):
        raise ValueError("through is outside the source action history")
    if not omitted or any(not 1 <= r <= end or actions[r - 1]["op"] != "load" for r in omitted):
        raise ValueError("each omitted revision must be a load in the selected history")
    document["actions"] = actions[:end]
    output.mkdir(parents=True, exist_ok=False)
    standard, baseline, before = capture(document, omitted, (), crop, raking, output, "original")
    carried, edited, after = capture(document, omitted, omitted, crop, raking, output, "carried")
    write_json(output / "carried.json", {
        **document, "actions": [action for revision, action in enumerate(actions[:end], 1) if revision not in omitted],
    })
    width, height = standard[0].size
    row_height = height + 14
    sheet = Image.new("RGB", (width * 2 + 36, 38 + row_height * len(standard)), "#232222")
    draw = ImageDraw.Draw(sheet)
    for x, label, images in ((12, "Original loads", standard), (width + 24, "Carried paint", carried)):
        draw.text((x, 12), label, fill="#e8e3dc")
        for i, image in enumerate(images):
            sheet.paste(image, (x, 36 + i * row_height))
    sheet.save(output / "comparison.png")
    differences = {}
    for name, values in before.items():
        delta = [new - old for old, new in zip(values, after[name])]
        differences[name] = {
            "changed_sites": sum(change != 0 for change in delta),
            "maximum_absolute_difference": max(map(abs, delta)),
        }
    write_json(output / "receipt.json", {
        "source_sha256": sha256(source).hexdigest(),
        "history_engine": ENGINE_ID,
        "kernel": NATIVE_ID,
        "through_source_revision": end,
        "omitted_source_revisions": sorted(omitted),
        "crop_xywh": crop,
        "raking_light": raking,
        "native_crop_differences": differences,
        "original": baseline,
        "carried": edited,
    })


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("study", type=Path, help="portable export in native gesture format")
    cli.add_argument("output", type=Path, help="new directory for the forked study, crops and receipt")
    cli.add_argument("--crop", required=True, nargs=4, type=int, metavar=("X", "Y", "W", "H"))
    cli.add_argument("--omit", required=True, nargs="+", type=int, metavar="REVISION")
    cli.add_argument("--through", type=int, help="last source revision to replay")
    cli.add_argument("--raking", type=float, nargs=3, metavar=("AZIMUTH", "ELEVATION", "AMBIENT"),
                     help="optional additional render using native surface height")
    args = cli.parse_args()
    light = dict(zip(("azimuth_deg", "elevation_deg", "ambient"), args.raking)) if args.raking else None
    try:
        compare(args.study, args.output, args.crop, args.omit, args.through, light)
    except (OSError, ValueError, KeyError) as error:
        cli.exit(1, f"{error}\n")
