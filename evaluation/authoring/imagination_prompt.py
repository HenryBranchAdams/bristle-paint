"""Prepare one shared native blank and the two candle prompts."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from craft_trials import prepare, write_json


BRIEF = (
    "Paint an original oil from imagination of a just-extinguished candle in a shallow brass "
    "saucer on a dark wooden table. Include thin smoke and a spent match. Choose the arrangement "
    "and handling."
)
DIRECTION = (
    "Make the smoke the first thing the viewer sees, with the candle nearly lost in the dark."
)


def make_study(output):
    with TemporaryDirectory() as scratch:
        template = Path(scratch) / "portrait"
        prepare("orange", template)
        doc = json.loads((template / "blank.json").read_bytes())
    doc["seed"] = 93817
    doc["canvas"]["paper"] = "#29212a"
    doc["brushes"].update(broad=88, point=8)
    doc["tools"].update(
        detail_knife=dict(kind="knife", width=12, depth=5, capacity=27),
        detail_pad=dict(kind="pad", width=15, depth=8, capacity=24, pickup_allocation="proportional"),
    )
    output.mkdir(parents=True)
    blank = output / "blank.json"
    write_json(blank, doc)
    write_json(output / "prompts.json", dict(
        brief=BRIEF, addition=DIRECTION, canvas_px=[300, 480], native_pitch_um=50, seed=doc["seed"],
        blank_sha256=sha256(blank.read_bytes()).hexdigest(),
    ))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    make_study(parser.parse_args().output)
