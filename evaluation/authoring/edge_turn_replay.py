"""Rebuild portable studies for the archived authoring trials."""
import argparse
from base64 import b64encode
from gzip import decompress
import json
from pathlib import Path

from fold_contact_replay import EVIDENCE, ROOT, read, read_actions, reproduce_window
from studio_trial import mirrored_heightmap


EVIDENCE = EVIDENCE / "edge-turn"
ORDERED_COAT_TRIALS = ("quilt", "stage")
EARLY_FORM_TRIALS = ("morning-water", "eaves")
TERMINAL_SHAPE_TRIALS = ("stairs", "fox")
QUIET_ACCENT_TRIALS = ("last-length", "whistle")
CAST_LIGHT_TRIALS = ("last-reach", "four-oclock")
HARD_EDGE_TRIALS = ("workshop",)
LINEN_CONTACT_TRIALS = ("left-at-canal",)
EARLY_BEARING_TRIALS = ("greenhouse",)
NATIVE_FINISH_TRIALS = ("colander", "orchard")
TRIAL_FAMILY = {**dict.fromkeys(ORDERED_COAT_TRIALS, "ordered-coats"),
                **dict.fromkeys(EARLY_FORM_TRIALS, "early-form"),
                **dict.fromkeys(TERMINAL_SHAPE_TRIALS, "terminal-shape"),
                **dict.fromkeys(QUIET_ACCENT_TRIALS, "quiet-accents"),
                **dict.fromkeys(CAST_LIGHT_TRIALS, "cast-light"),
                **dict.fromkeys(HARD_EDGE_TRIALS, "hard-edge"),
                **dict.fromkeys(LINEN_CONTACT_TRIALS, "linen-contact"),
                **dict.fromkeys(EARLY_BEARING_TRIALS, "early-bearing"),
                **dict.fromkeys(NATIVE_FINISH_TRIALS, "native-finish")}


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
    ground = canvas["ground_map"]
    if "ground_file" in recipe:
        cells = b64encode(decompress((folder / recipe["ground_file"]).read_bytes())).decode("ascii")
    else:
        source = read(ROOT / recipe["ground_source"])["canvas"]["ground_map"]
        cells = mirrored_heightmap(source, ground["width"], ground["height"], origin=recipe.get("ground_origin", (0, 0)))
    ground["height_um_f32le"] = cells
    actions = read_actions(folder, "actions.jsonl")
    if variant != "selected":
        variant_plan = variants[variant]
        for edit in variant_plan.get("edits", [variant_plan]):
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
