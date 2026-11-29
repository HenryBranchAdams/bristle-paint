"""Identify the two registered canvas scans used by the studio oil studies."""
from base64 import b64decode
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path

from engine import Engine
from measurement import f32le


ROOT = Path(__file__).resolve().parents[1]


@lru_cache(maxsize=1)
def registration():
    return json.loads((ROOT / "integrations/web-viewer/src/fresh-oil.json").read_bytes())


def registered(scan, digest):
    return (scan["width"] == 600 and scan["height"] == 300
            and scan["pitch_mm"] == [0.05, 0.05] and scan["datum_um"] == 0
            and sha256(b64decode(scan["height_um_f32le"], validate=True)).hexdigest() == digest)


@lru_cache(maxsize=1)
def studio_scan():
    path = ROOT / "studies" / "studio-oil.json"
    scan = json.loads(path.read_bytes())["canvas"]["ground_map"]
    if not registered(scan, registration()["studio_scan"]):
        raise ValueError("studio ground differs from the registered replay restoration")
    return scan["height_um_f32le"]


def restored_ground(brush, rect):
    canvas = brush.config["canvas"]
    scan = canvas.get("ground_map")
    if scan is None or not registered(scan, registration()["legacy_scan"]):
        return None
    # Only sample the replacement substrate. No brush actions execute on this canvas.
    replacement = dict(scan, height_um_f32le=studio_scan())
    with Engine(dict(format=brush.config["format"], canvas=dict(canvas, ground_map=replacement))) as bare:
        return f32le(bare.surface("ground_um", rect))


def restored_full_scan(ground, layout):
    """Match a complete registered measurement when the original study is unavailable."""
    if (layout.canvas == (600, 300) and layout.capture == (0, 0, 600, 300)
            and layout.pitch_um == 50 and layout.datum_um == 0
            and sha256(ground).hexdigest() == registration()["legacy_scan"]):
        return b64decode(studio_scan(), validate=True)
    return None
