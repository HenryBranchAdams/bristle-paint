"""Compare the saved local surface response on matched marks and a whole painting."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter

import numpy as np
from PIL import Image, ImageDraw

import contact_audit as audit
from engine import Engine, NATIVE_ID
from group_release_replay import profile
from lift_gesture_replay import receiver_actions
from material_grid import regrid
from prepared_ground import geometry, run as coat
from relief_displacement import kernel
from release_origin_marks import differences, sample, summary
from rework_trials import ROOT, save


MODES = ("Prior oil-fast", "Local surface response")
SUPPORTS = ("prepared", "smooth")
SAMPLES = ((4, 1.), (4, .5), (8, 1.))


def configured(study, mode):
    ground = dict(study["canvas"]["ground_map"])
    ground.pop("surface_response", None)
    if mode == MODES[1]:
        ground["surface_response"] = "local_relief"
    return dict(study, canvas=dict(study["canvas"], ground_map=ground))


def plate(path, groups):
    width = max(images[0].width for _, images in groups)
    height = sum(images[0].height + 26 for _, images in groups)
    page = Image.new("RGB", (2 * width + 30, height + 8), "#f8f5ed")
    labels = ImageDraw.Draw(page)
    y = 8
    for name, images in groups:
        for j, (mode, image) in enumerate(zip(MODES, images, strict=True)):
            x = 10 + j * (width + 10) + (width - image.width) // 2
            labels.text((x, y), f"{name} / {mode}", fill="#292421")
            page.paste(image, (x, y + 16))
        y += images[0].height + 26
    page.save(path)


def coating(starter, output):
    rows, panels = [], []
    for support in SUPPORTS:
        for case in ("loaded", "light", "wet", "set"):
            material, images = {}, []
            for mode in MODES:
                row, frame = coat(configured(starter, mode), support, case)
                material[mode] = row
                images.append(frame)
            rows.append(dict(support=support, case=case, material=material))
            panels.append((f"{support} / {case}", images))
    save(output / "coats.json", dict(kernel=NATIVE_ID, rows=rows))
    plate(output / "Coats.png", panels)


def trace_crossing(study, mode, step, crop):
    with Engine(configured(study, mode)) as brush:
        brush.lib.bp_audit_contact_step(brush.handle, step)
        for action in study["actions"][:4]:
            brush.apply(action)
        initial = sample(brush, crop)
        records, frames = [], []
        for i, action in enumerate(study["actions"][4:]):
            row = summary(brush, action, crop=crop, require_clean=i > 0)
            records.append(row)
            frames.append(sample(brush, crop))
    return records, initial, frames


def crossings(starter, output):
    rows = []
    with kernel(audit.ABI, audit.HOOKS) as lib:
        audit.bind(lib)
        for support in SUPPORTS:
            blueprint = geometry(starter, support, large=True)
            blueprint.pop("leveling")
            blueprint["actions"] = blueprint["actions"][:5] + receiver_actions(blueprint)
            for grid, step in SAMPLES:
                ratio = grid // 4
                crop = (0, 0, 600 * ratio, 300 * ratio)
                study = regrid(blueprint, grid)
                old, old_prefix, old_frames = trace_crossing(study, MODES[0], step, crop)
                new, new_prefix, new_frames = trace_crossing(study, MODES[1], step, crop)
                unit = study["canvas"]["ground_map"]["paint_unit_um"]
                final = differences(old_frames[-1], new_frames[-1], unit)
                prefix = differences(old_prefix, new_prefix, unit)
                for record in (old, new):
                    assert record[0]["stroke"]["displaced_volume"] > 0.
                    assert all(frame["by_route"]["donor"]["tip"] > 0 for frame in record[1:])
                rows.append(dict(support=support, pitch_um=200 / grid, movement_step=step,
                                 prefix=prefix, prior=old, local=new, final=final))
                if (grid, step) == SAMPLES[0]:
                    views = [(name, [Image.fromarray(frames[i][0]) for frames in (old_frames, new_frames)])
                             for i, name in enumerate(("Crossing", "Print 1", "Print 2"))]
                    plate(output / f"{support.capitalize()}-crossing.png", views)
                print(support, grid, step, [x["stroke"]["displaced_volume"] for x in (old[0], new[0])], flush=True)
    save(output / "crossings.json", dict(kernel=NATIVE_ID, rows=rows))


def painting(path, output):
    content = path.read_bytes()
    source = json.loads(content)
    actions = source["actions"]
    assert all(a["op"] == "stroke" for a in actions[-3:])
    crop = (274, 189, 241, 102)
    comparison, images, crops = {}, [], []
    for mode in MODES:
        start = perf_counter()
        with Engine(configured(source, mode)) as brush:
            for action in actions[:-3]:
                brush.apply(action)
            strokes = [summary(brush, action, crop=crop) for action in actions[-3:]]
            width, height, rgb = brush.pixels()
            images.append(Image.frombytes("RGB", (width, height), rgb))
            crops.append(sample(brush, crop))
        comparison[mode] = dict(strokes=strokes, seconds=perf_counter() - start, rgb_sha256=sha256(rgb).hexdigest())
        print(mode, [round(row["stroke"]["deposited"], 3) for row in strokes], flush=True)
    x, y, w, h = crop
    details = [im.crop((x, y, x + w, y + h)) for im in images]
    plate(output / "Last-Light.png", [("Whole painting", images), ("Reflection detail", details)])
    save(output / "last-light.json", dict(kernel=NATIVE_ID, source_sha256=sha256(content).hexdigest(),
         actions=len(actions), crop=crop, modes=comparison,
         reflection=differences(*crops, source["canvas"]["ground_map"]["paint_unit_um"])))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--part", choices=("coats", "crossings", "painting"), required=True)
    parser.add_argument("--painting", type=Path, help="The Last Light on the Sound gesture study")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    if args.part == "painting":
        if args.painting is None:
            parser.error("supply The Last Light on the Sound study with --painting")
        painting(args.painting, args.output)
    else:
        starter = json.loads((ROOT / "studies/artist-flat.json").read_bytes())
        profile(starter)
        if args.part == "coats":
            coating(starter, args.output)
        else:
            crossings(starter, args.output)
