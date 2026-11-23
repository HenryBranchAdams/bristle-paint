"""Prepare a frozen blank and brief for a fresh, matched artist attempt."""

import argparse
import base64
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
MANIFEST = HERE / "craft-trials.json"


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


def resize_ground(ground, width, height):
    """Crop the stored ground without rescaling, rotating for the portrait support."""
    source_w, source_h = ground["width"], ground["height"]
    samples = base64.b64decode(ground["height_um_f32le"], validate=True)
    rotate = height > width
    crop_w, crop_h = (height, width) if rotate else (width, height)
    if crop_w > source_w or crop_h > source_h:
        raise ValueError("trial support exceeds the source ground")
    left, top = (source_w - crop_w) // 2, (source_h - crop_h) // 2
    selected = bytearray()
    for y in range(height):
        for x in range(width):
            gx, gy = (left + y, top + width - 1 - x) if rotate else (left + x, top + y)
            offset = 4 * (gy * source_w + gx)
            selected.extend(samples[offset:offset + 4])
    label = "cropped and rotated 90 degrees" if rotate else "cropped"
    ground.update(width=width, height=height,
                  height_um_f32le=base64.b64encode(selected).decode("ascii"),
                  sample_id=f"{ground['sample_id']} / {label} for authoring trial")


def prepare(which, output):
    spec = json.loads(MANIFEST.read_bytes())
    brief = spec["briefs"][which]
    document = json.loads((ROOT / spec["base_study"]).read_bytes())
    document["seed"] = brief["seed"]
    width, height = brief["size"]
    canvas = document["canvas"]
    canvas.update(width=width, height=height)
    resize_ground(canvas["ground_map"], width, height)
    canvas["ground_map"].update(tip_transfer="local_relief", surface_response="local_relief")
    document["brush_feed"]["light_contact"] = "local"
    document.pop("leveling")
    document["wet_rework"]["pressure_solver"] = "fast"
    document["actions"] = []
    document["brushes"] = {"flat": 28, "wide": 56, "fine": 8, "firm": 22, "soft": 32}
    document["brush_profiles"] = {"firm": "firm-sparse-v1", "soft": "compliant-dense-v1"}
    document["tools"] = {
        "knife": {"kind": "knife", "width": 32, "depth": 18, "capacity": 115},
        "card": {"kind": "knife", "profile": "card", "width": 45, "depth": 23, "capacity": 150},
        "edge": {"kind": "knife", "profile": "compliant_edge", "width": 36, "depth": 20, "capacity": 120},
        "pad": {"kind": "pad", "width": 34, "depth": 22, "capacity": 95, "pickup_allocation": "proportional"},
        "sponge": {"kind": "sponge", "width": 30, "depth": 19, "capacity": 110, "pattern_seed": 1438},
    }
    output.mkdir(parents=True)
    blank = output / "blank.json"
    write_json(blank, document)
    write_json(output / "task.json", {
        "version": spec["version"], "brief_id": which,
        "title_hint": brief["title_hint"], "brief": brief["brief"], "prompt": spec["shared_prompt"],
        "size": brief["size"], "authoring_minutes_target": spec["authoring_minutes_target"],
        "max_edit_actions": spec["max_edit_actions"],
        "blank_sha256": hashlib.sha256(blank.read_bytes()).hexdigest(),
    })


if __name__ == "__main__":
    manifest = json.loads(MANIFEST.read_bytes())
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("brief", choices=list(manifest["briefs"]))
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    prepare(args.brief, args.output)
