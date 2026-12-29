"""Identify the registered grounds used by the studio and saved journals."""
from base64 import b64decode, b64encode
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path

from .engine import Engine
from .measurement import f32le


MATERIALS = Path(__file__).resolve().parent / "materials"


@lru_cache(maxsize=1)
def registration():
    return json.loads((MATERIALS / "fresh-oil.json").read_bytes())


def registered(scan, digest):
    return (scan["width"] == 600 and scan["height"] == 300
            and scan["pitch_mm"] == [0.05, 0.05] and scan["datum_um"] == 0
            and sha256(b64decode(scan["height_um_f32le"], validate=True)).hexdigest() == digest)


@lru_cache(maxsize=1)
def studio_scan():
    return _encoded_scan("studio")


@lru_cache(maxsize=1)
def legacy_scan():
    return _encoded_scan("legacy")


def _encoded_scan(name):
    raw = (MATERIALS / f"{name}-ground.f32le").read_bytes()
    if len(raw) != 600 * 300 * 4 or sha256(raw).hexdigest() != registration()[f"{name}_scan"]:
        raise ValueError(f"{name} ground differs from the registered scan")
    return b64encode(raw).decode("ascii")


def restored_ground(brush, rect):
    canvas = brush.config["canvas"]
    scan = canvas.get("ground_map")
    if scan is None or not registered(scan, registration()["legacy_scan"]):
        return None
    # Only sample the replacement substrate. No brush actions execute on this canvas.
    replacement = dict(canvas, ground_map=dict(scan, height_um_f32le=studio_scan()))
    # The ground-only engine has no paint or drying clock. Its lamp is irrelevant.
    replacement.pop("light", None)
    with Engine(dict(format=brush.config["format"], canvas=replacement)) as bare:
        return f32le(bare.surface("ground_um", rect))


def restored_full_scan(ground, layout):
    """Match a complete registered measurement when the original study is unavailable."""
    if (layout.canvas == (600, 300) and layout.capture == (0, 0, 600, 300)
            and layout.pitch_um == 50 and layout.datum_um == 0
            and sha256(ground).hexdigest() == registration()["legacy_scan"]):
        return b64decode(studio_scan(), validate=True)
    return None
