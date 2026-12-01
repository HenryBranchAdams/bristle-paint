"""Export native fields for registered horizontal Flat and Round journal replays."""
from hashlib import sha256
from contextlib import closing
import json
import math
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))
from engine import ENGINE_ID, NATIVE_ID, Engine, png
from paint import connect, encode, replay_input, revision_id, validate_saved_setup, verified_events


RAMP = [
    [0, 22, 31, .25, 90], [155, 84, 31, .25, 90], [175, 93, 31, .52, 90],
    [320, 161, 31, .52, 90], [340, 170, 31, .79, 90], [520, 257, 31, .79, 90],
    [555, 271, 31, 0, 90],
]

LOAD_DEFAULTS = {"range": [0, 1], "mode": "replace", "feather": 0, "tracer": 0,
                 "donor_color": "#425d62"}
REGISTERED_LOAD = {**LOAD_DEFAULTS, "color": "#425d62", "amount": .86,
                   "tip_fraction": 1, "coat_fraction": .15}


def round_poses(pressure_percent):
    times = (0, 62, 125, 188, 250, 312, 375, 438, 500)
    return [[time, 50 + 25 * i, 130, pressure_percent / 100, 90]
            for i, time in enumerate(times)] + [[538, 265, 130, 0, 90]]


def round_input(journal):
    # The instrumented finite-belly baseline records the same deposits as the released head.
    # Replay its verified actions only. Checkpoints and images belong to their original kernel.
    baseline = "6d0cbba02b1d67037918c54c911f233233ab2a629fba467644a72151235106c9"
    with closing(connect(journal.resolve(), read_only=True)) as db:
        db.execute("BEGIN")
        metadata = db.execute("SELECT config, engine FROM meta").fetchall()
        if len(metadata) != 1:
            raise ValueError("expected a single Round journal configuration")
        config_text, history_engine = metadata[0]
        config = json.loads(config_text)
        if history_engine != baseline:
            validate_saved_setup(config, history_engine)
        root = revision_id(history_engine, encode(config))
        rows = db.execute("SELECT rev, action, digest FROM events ORDER BY rev LIMIT 3")
        actions = list(verified_events(rows, 0, root))
        if len(actions) != 2:
            raise ValueError("the Round journal requires two recorded actions")
        document = dict(config, actions=[json.loads(row["action"]) for row in actions])
        return document, dict(start_revision=0, end_revision=2, start_revision_id=root,
                              end_revision_id=actions[-1]["digest"], history_engine=history_engine)


def export_fields(journal, output, *, round_pressure=None):
    if round_pressure is None:
        document, history = replay_input(journal, True, 0, None)
    else:
        document, history = round_input(journal)
    actions = document["actions"]
    if [a.get("op") for a in actions] != ["load", "stroke"]:
        raise ValueError("the registered journal requires one load followed by one stroke")
    load, stroke = actions
    with Engine(document) as engine:
        brush = stroke.get("brush", engine.default_brush)
        head = engine.config.get("brush_heads", {}).get(brush)
        dose = {**LOAD_DEFAULTS, **{k: v for k, v in load.items() if k not in ("brush", "op")}}
        for key in ("color", "donor_color"):
            dose[key] = str(dose.get(key)).lower()
        if round_pressure is None:
            allowed_head = head is None or head.startswith("oil-flat-")
            poses = RAMP
        else:
            allowed_head = head == "round-v1"
            poses = round_poses(round_pressure)
        if (brush != "flat" or load.get("brush", engine.default_brush) != brush or
                engine.config["brushes"] != {"flat": 40} or "tool" in stroke or
                not allowed_head or stroke.get("points") != poses or
                stroke.get("pressure_displacement", True) is not True or
                dose != REGISTERED_LOAD or engine.config["seed"] != 2026):
            raise ValueError("journal differs from the registered brush, oil dose, pigment, gesture or seed")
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
        return {
            "engine": ENGINE_ID, "kernel": NATIVE_ID, "history": history,
            "pitch_mm": pitch, "canvas_px": [320, 260], "ground": ground["sample_id"],
            "seed": engine.config["seed"],
            "brush": brush, "head": head,
            "load": load, "stroke": stroke,
            "sha256": {p.name: sha256(p.read_bytes()).hexdigest() for p in sorted(output.iterdir())},
        }
