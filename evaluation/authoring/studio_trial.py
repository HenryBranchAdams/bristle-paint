"""Recreate the larger daylight painting blank and its authoring brief."""

import argparse
from base64 import b64decode, b64encode
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from craft_trials import prepare, write_json


SIZE = (640, 800)
BRIEF = (
    "Paint an original oil from imagination of a green enamel watering can and a "
    "terracotta pot with basil by a sunlit window. Choose how the afternoon light enters, "
    "the view, palette, and the distribution of quiet and active passages. Get enamel, "
    "clay and plant to read distinctly."
)


def mirrored_heightmap(ground, width, height, *, origin=(0, 0)):
    """Extend or crop the saved grid while preserving its native cell pitch."""
    source_width, source_height = ground["width"], ground["height"]
    source = b64decode(ground["height_um_f32le"])

    def reflected(index, size):
        offset = index % (2 * size)
        return min(offset, 2 * size - offset - 1)

    left, top = origin
    columns = [4 * reflected(x, source_width) for x in range(left, left + width)]
    row_bytes = 4 * source_width
    rows = []
    for y in range(source_height):
        row = source[y * row_bytes:(y + 1) * row_bytes]
        rows.append(b"".join(row[x:x + 4] for x in columns))
    return b64encode(b"".join(rows[reflected(y, source_height)] for y in range(top, top + height))).decode("ascii")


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
