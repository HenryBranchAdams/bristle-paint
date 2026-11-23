"""Build a portable study from a recorded ribbon or window painting."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from craft_trials import ROOT
from studio_trial import make_study, mirrored_heightmap


EVIDENCE = Path(__file__).resolve().parent / "quality-evidence"


def read(path):
    return json.loads(path.read_bytes())


def read_actions(folder, *names):
    return [
        json.loads(line)
        for name in names
        for line in (folder / name).read_text().splitlines()
    ]


def merge(document, settings):
    for key, value in settings.items():
        if key in ("canvas", "brushes", "brush_profiles", "tools"):
            document[key].update(value)
        else:
            document[key] = value


def reproduce(variant):
    source = EVIDENCE / "music-box"
    contact = source / "contact"
    assignment = read(source / "assignment.json")
    with TemporaryDirectory() as temporary:
        prepared = Path(temporary) / "prepared"
        make_study(prepared)
        document = read(prepared / "studio-blank.json")
    merge(document, assignment["settings"])
    actions = read_actions(contact, "actions.jsonl", "rear-catch-actions.jsonl")
    merge(document, variant.get("configuration_overrides", {}))
    for revision, edit in variant.get("load_colors", {}).items():
        load = actions[int(revision) - 1]
        if load["op"] != "load" or load["color"] != edit["old"]:
            raise ValueError(f"load at source revision {revision} differs from the study")
        load["color"] = edit["new"]
    document["actions"] = actions + variant.get("append_actions", [])
    return document


def reproduce_window(variant=None):
    evidence = EVIDENCE / "fold-contact/window"
    recipe = read(evidence / "setup.json")
    document = read(ROOT / recipe["source"])
    width, height = recipe["size"]
    canvas = document["canvas"]
    ground = canvas["ground_map"]
    cells = mirrored_heightmap(ground, width, height)
    ground.update(recipe["ground_settings"], height_um_f32le=cells)
    canvas.update(recipe["canvas_settings"])
    for key in recipe["removed"]:
        del document[key]
    actions = read_actions(evidence, "actions.jsonl")
    if variant is not None:
        actions = actions[:variant["parent_revision"]]
        actions.extend(read_actions(evidence, variant["action_suffix"]))
    document.update(recipe["settings"], actions=actions)
    return document


if __name__ == "__main__":
    variants = {"original": {}, **read(EVIDENCE / "fold-contact/replay-cases.json")}
    windows = {"window": None, **read(EVIDENCE / "fold-contact/window/setup.json")["variants"]}
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("variant", choices=[*variants, *windows])
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.variant in windows:
        document = reproduce_window(windows[args.variant])
    else:
        document = reproduce(variants[args.variant])
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(document, stream)
        stream.write("\n")
