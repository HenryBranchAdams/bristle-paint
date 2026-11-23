"""Rebuild portable replay studies for the edge-turn authoring trials."""
import argparse
import json
from pathlib import Path

from fold_contact_replay import EVIDENCE, ROOT, read, read_actions, reproduce_window
from studio_trial import mirrored_heightmap


EVIDENCE = EVIDENCE / "edge-turn"


def reproduce(name, variant="selected"):
    folder = EVIDENCE / name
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
        actions = actions[:edit["parent_revision"]]
        if edit.get("action_suffix"):
            actions.extend(read_actions(folder, edit["action_suffix"]))
    document["actions"] = actions
    return document


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("study", choices=("window", "water", "rail"))
    parser.add_argument("output", type=Path)
    parser.add_argument("--variant", default="selected")
    args = parser.parse_args()
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(reproduce(args.study, args.variant), stream)
        stream.write("\n")
