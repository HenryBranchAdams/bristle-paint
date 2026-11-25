"""Recreate the larger daylight painting blank and its authoring brief."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import sys

from craft_trials import ROOT, prepare, write_json

sys.path.insert(0, str(ROOT / "engine"))
from studio_setup import mirrored_heightmap


SIZE = (640, 800)
BRIEF = (
    "Paint an original oil from imagination of a green enamel watering can and a "
    "terracotta pot with basil by a sunlit window. Choose how the afternoon light enters, "
    "the view, palette, and the distribution of quiet and active passages. Get enamel, "
    "clay and plant to read distinctly."
)


def make_study(output):
    with TemporaryDirectory() as scratch:
        folder = Path(scratch) / "prepared-portrait"
        prepare("orange", folder)
        document = json.loads((folder / "blank.json").read_bytes())
    canvas = document["canvas"]
    ground = canvas["ground_map"]
    width, height = SIZE
    ground.update(width=width, height=height,
                  height_um_f32le=mirrored_heightmap(ground, width, height),
                  sample_id=ground["sample_id"] + " / mirror extended for larger trial")
    canvas.update(width=width, height=height)
    document["brushes"].update({"broad": 92})
    output.mkdir(parents=True)
    blank = output / "studio-blank.json"
    blank.write_text(json.dumps(document), encoding="utf-8")
    write_json(output / "task.json", {
        "brief_id": "enamel-and-clay",
        "brief": BRIEF,
        "size": SIZE,
        "authoring_minutes_target": 24,
        "blank_sha256": sha256(blank.read_bytes()).hexdigest(),
    })


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    make_study(parser.parse_args().output)
