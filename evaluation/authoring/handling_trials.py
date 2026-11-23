"""Prepare two different interpretations of the same motif on one native setup."""

import argparse
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from craft_trials import prepare, write_json


MOTIF = "Paint a deserted floodgate footbridge at a tidal inlet on the supplied oil ground."
BRIEFS = {
    "fog": (
        "Early light and coastal fog make the crossing feel quiet and the water spacious. "
        "Give the air and water most of the picture. Let some structure emerge gradually "
        "and keep one small cue that holds the scene together."
    ),
    "sun": (
        "Low clear sun makes this a close encounter with the weight and geometry of the floodgate. "
        "Make a sunlit plane and its cast shadow the first read. Give one nearby edge palpable "
        "paint body and use the quieter parts of the picture to support it."
    ),
}


def make_assignment(brief, output):
    with TemporaryDirectory() as scratch:
        template = Path(scratch) / "template"
        prepare("laundromat", template)
        document = json.loads((template / "blank.json").read_bytes())

    document["tools"].update(
        detail_knife=dict(kind="knife", width=12, depth=5, capacity=27),
        detail_pad=dict(kind="pad", width=15, depth=8, capacity=24, pickup_allocation="proportional"),
    )
    output.mkdir(parents=True)
    blank = output / "blank.json"
    write_json(blank, document)
    write_json(output / "task.json", {
        "brief_id": brief,
        "brief": f"{MOTIF} {BRIEFS[brief]} Choose your own viewpoint, arrangement, palette and marks.",
        "max_edit_actions": 420,
        "blank_sha256": hashlib.sha256(blank.read_bytes()).hexdigest(),
    })


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("brief", choices=BRIEFS)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    make_assignment(args.brief, args.output)
