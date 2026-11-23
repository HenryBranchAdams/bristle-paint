"""Rebuild portable studies for the edge-turn and ordered-coat authoring trials."""
import argparse
import json
from pathlib import Path

from fold_contact_replay import EVIDENCE, ROOT, read, read_actions, reproduce_window
from studio_trial import mirrored_heightmap


EVIDENCE = EVIDENCE / "edge-turn"
ORDERED_COAT_TRIALS = ("quilt", "stage")
EARLY_FORM_TRIALS = ("morning-water", "eaves")
TRIAL_FAMILY = {**dict.fromkeys(ORDERED_COAT_TRIALS, "ordered-coats"),
                **dict.fromkeys(EARLY_FORM_TRIALS, "early-form")}


def reproduce(name, variant="selected"):
    family = TRIAL_FAMILY.get(name, EVIDENCE.name)
    folder = EVIDENCE.parent / family / name
    recipe = read(folder / "setup.json")
    variants = recipe["variants"]
    if variant != "selected" and variant not in variants:
        raise ValueError(f"choose selected or one of {', '.join(variants)}")
    if name == "window":
        document = reproduce_window(recipe["window_variant"])
        if variant != "selected":
            document["actions"][219] = read(folder / variants[variant]["action"])
        return document
    document = recipe["configuration"]
    canvas = document["canvas"]
    source = read(ROOT / recipe["ground_source"])["canvas"]["ground_map"]
    ground = canvas["ground_map"]
    ground["height_um_f32le"] = mirrored_heightmap(source, ground["width"], ground["height"])
    actions = read_actions(folder, "actions.jsonl")
    if variant != "selected":
        edit = variants[variant]
        replacement = read_actions(folder, edit["action_suffix"]) if edit.get("action_suffix") else []
        actions = actions[:edit["parent_revision"]] + replacement + actions[edit.get("replace_until", len(actions)):]
    document["actions"] = actions
    return document


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("study", choices=("window", "water", "rail", *TRIAL_FAMILY))
    parser.add_argument("output", type=Path)
    parser.add_argument("--variant", default="selected")
    optics = parser.add_mutually_exclusive_group()
    optics.add_argument("--ordered-buried", action="store_true", help="replay with experimental ordered wet-coat optics")
    optics.add_argument("--aggregate-buried", action="store_true", help="replay with aggregate wet-coat optics")
    args = parser.parse_args()
    document = reproduce(args.study, args.variant)
    if args.ordered_buried:
        document["wet_rework"]["buried_optics"] = "ordered"
    if args.aggregate_buried:
        document["wet_rework"].pop("buried_optics", None)
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(document, stream)
        stream.write("\n")
