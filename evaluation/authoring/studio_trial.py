"""Recreate the larger daylight painting blank and its authoring brief."""

import argparse
from base64 import b64decode, b64encode
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from craft_trials import prepare, write_json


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
    shape = (ground["height"], ground["width"])
    original = np.frombuffer(b64decode(ground["height_um_f32le"]), dtype="<f4").reshape(shape)
    width, height = SIZE
    extended = np.pad(original, ((0, height - shape[0]), (0, width - shape[1])),
                      mode="symmetric")
    ground.update(width=width, height=height,
                  height_um_f32le=b64encode(extended.astype("<f4").tobytes()).decode("ascii"),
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
