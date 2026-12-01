"""Export the native fields of the registered 555 ms horizontal oil-flat replay."""
from hashlib import sha256
import json
import math
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))
from engine import ENGINE_ID, NATIVE_ID, Engine, png
from paint import replay_input


RAMP = [
    [0, 22, 31, .25, 90], [155, 84, 31, .25, 90], [175, 93, 31, .52, 90],
    [320, 161, 31, .52, 90], [340, 170, 31, .79, 90], [520, 257, 31, .79, 90],
    [555, 271, 31, 0, 90],
]


def export_fields(journal, output):
    document, history = replay_input(journal, True, 0, None)
    actions = document["actions"]
    if [a.get("op") for a in actions] != ["load", "stroke"]:
        raise ValueError("the registered journal requires one load followed by one stroke")
    load, stroke = actions
    with Engine(document) as engine:
        brush = stroke.get("brush", engine.default_brush)
        if (load.get("brush", engine.default_brush) != brush or
                engine.config["brushes"].get(brush) != 40 or "tool" in stroke or
                stroke.get("points") != RAMP or load.get("color", "").lower() != "#425d62" or
                (load.get("amount"), load.get("tip_fraction"), load.get("coat_fraction")) != (.86, 1, .15)):
            raise ValueError("journal differs from the registered 40 px brush, oil load, pigment or pressure ramp")
        ground = engine.config["canvas"].get("ground_map")
        if ground is None or (engine.width, engine.height) != (320, 260):
            raise ValueError("expected a physically mapped 320 × 260 canvas")
        pitch = ground["mm_per_unit"] / engine.pixels_per_unit
        if not math.isclose(pitch, .1, rel_tol=1e-9):
            raise ValueError("expected 254 dpi (0.1 mm per pixel)")
        blank = engine.pixels()
        if (blank[2] != b"\xff" * (320 * 260 * 3) or engine.pixels(albedo=True)[2] != blank[2]
                or any(engine.surface("ground_um"))
                or any(engine.surface("free_surface_um"))):
            raise ValueError("expected an untouched white blank with zero ground and paint height")
        (output / "blank.png").write_bytes(png(blank))
        for action in actions:
            engine.apply(action)
        (output / "finished.png").write_bytes(png(engine.pixels()))
        (output / "unlit.png").write_bytes(png(engine.pixels(albedo=True)))
        height = np.asarray(engine.surface("free_surface_um")) - np.asarray(engine.surface("ground_um"))
        np.save(output / "paint-height-um.npy", height.reshape(260, 320).astype("<f4", copy=False))
        receipt = {
            "engine": ENGINE_ID, "kernel": NATIVE_ID, "history": history,
            "pitch_mm": pitch, "canvas_px": [320, 260], "ground": ground["sample_id"],
            "seed": engine.config["seed"],
            "brush": brush, "head": document.get("brush_heads", {}).get(brush),
            "load": load, "stroke": stroke,
            "sha256": {p.name: sha256(p.read_bytes()).hexdigest() for p in sorted(output.iterdir())},
        }
    (output / "replay.json").write_text(json.dumps(receipt, indent=2) + "\n")
