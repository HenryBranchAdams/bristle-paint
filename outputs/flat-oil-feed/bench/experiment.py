"""Shared geometry and registration for the flat-brush feed experiment."""
import json
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "evidence"
PREVIOUS = ROOT.parent / "flat-oil-contact-film"
COLOR = ROOT.parent / "flat-oil-color-texture"
PHYSICS = ROOT.parent / "paint-physics"
DESIGN = json.loads(Path(__file__).with_name("protocol.json").read_text())
sys.path.insert(0, str(ROOT / "agent"))
import engine
sys.path.insert(1, str(COLOR / "bench"))
import loaded_replay
from loaded_reference import (ACROSS, PAD, Pair, archive, fitted, locations, optical_blue,
                              read, rgb_samples, save, sha, smudges)
from loaded_results import arrays, clean_window


def study(pair, fit, scale, feed=None):
    doc = loaded_replay.gesture(pair.size, pair.paths, fit, scale)
    doc["wet_exchange"] = "film_split"
    if feed is not None:
        doc["brush_feed"] = feed
    return doc


def selected():
    result = json.loads((OUT / "development.json").read_text())
    if result["protocol_sha256"] != sha(Path(__file__).with_name("protocol.json")) or result["kernel"] != engine.NATIVE_ID:
        raise ValueError("repeat the development fit for the current design and kernel")
    return result["selected"]


def registered_frame(brush, pair, scale):
    return smudges.raster(brush, [PAD, PAD, *pair.size], scale)


def donor_profile(pair, source, mask_red=True):
    # Evaluate the absolute red-channel code. Three transverse bands preserve
    # an overly weak or narrow loaded stroke in the loss.
    across = np.linspace(-.5, .5, 51)
    t, xy = locations(pair.paths[0], across)
    progress = t * pair.paths[0][2] / pair.paths[0][1][-1]
    valid = np.isfinite(smudges.sample(source[:, :, 0].astype(float), xy))
    if mask_red:
        valid &= smudges.sample(pair.front.astype(float), xy) == 0
    segments = (10 * np.minimum(.999999, progress)).astype(int)[:, None]
    bands = np.where(across < -.2, 0, np.where(across > .2, 2, 1))
    indices = (3 * segments + bands)[valid]
    counts = np.bincount(indices, minlength=30)
    populated = counts > 0
    def profile(image):
        signal = smudges.sample(image[:, :, 0].astype(float) / 255, xy)[valid]
        return np.bincount(indices, weights=signal, minlength=30)[populated] / counts[populated]
    return profile, profile(source)
