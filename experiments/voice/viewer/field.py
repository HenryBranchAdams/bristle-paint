"""Cache one full, unlit GPU input from a journal, for looking during replay.

The same nine bytes per cell used for every edit. No photograph,
camera, lights, crop, or prepared shadow. Every band has to match the
live material again before the session becomes editable.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import numpy as np

from . import HERE, MAX_CELLS, Studio, load, material


def digest(value):
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(raw.encode()).hexdigest()


def scene_id(scene):
    # The optional Echo gestures become available only after two edits.
    return digest({k: v for k, v in scene.items() if k not in ("field", "journal", "capture", "echo")})


def bands(state):
    w, h = state["width"], state["height"]
    rows = MAX_CELLS//w
    for y in range(0, h, rows):
        yield 0, y, w, min(rows, h-y)


def rearrange(raw, *, decode=False):
    """Predict successive words then group matching bytes for DEFLATE.

    Heights are addressed as raw 32-bit integers. Differences wrap,
    preserving every bit, including the sign of zero.
    """
    n = len(raw)//9

    def change(block, dtype):
        a = np.frombuffer(block, dtype="u1")
        if decode:
            words = a.reshape(4, n).T.copy().view(dtype)
            np.cumsum(words, axis=0, dtype=words.dtype, out=words)
            return words.tobytes()
        words = a.reshape(n, 4).copy().view(dtype)
        words[1:] -= words[:-1]
        return words.view("u1").T.tobytes()

    return change(raw[:4*n], "<u4")+change(raw[4*n:8*n], "u1")+raw[8*n:]


def store(panel, scene, path):
    s = Studio(panel, scene, path.parent)
    state = json.loads(json.dumps(s.state()))
    hashes = []
    with ZipFile(path, "x", ZIP_DEFLATED, compresslevel=5) as f:
        for _, y, w, h in bands(state):
            raw = material(panel, (0, y, w, h), s.tube)
            hashes.append(hashlib.sha256(raw).hexdigest())
            f.writestr(f"row-{y}", rearrange(raw))
        header = dict(format="voice-field-1", scene=scene_id(scene), journal=digest(panel.journal()),
                      state=state, bands=hashes)
        f.writestr("header.json", json.dumps(header))


class Field:
    def __init__(self, path, scene, journal_path):
        self.path = path
        with ZipFile(path) as f:
            if f.getinfo("header.json").file_size > 65536:
                raise ValueError("Invalid field header")
            meta = json.loads(f.read("header.json"))
        data = Path(journal_path).read_bytes()
        if data.startswith(b"\x1f\x8b"):
            data = gzip.decompress(data)
        journal = json.loads(data)
        # A recorded take writes out all resolved lighting defaults.
        # Compare its explicit scene too, including the complete geometry.
        explicit = scene_id(dict(scene, custom=scene.get("custom", False)))
        if meta["format"] != "voice-field-1" or (meta["scene"] != scene_id(scene) and
                                                 explicit != scene_id(meta["state"]["scene"])):
            raise ValueError("Field was made for a different scene")
        if meta["journal"] != digest(journal):
            raise ValueError("Field was made from a different journal")
        self.snapshot = meta["state"]
        setup = journal["setup"]
        if (self.snapshot["max_cells"] != MAX_CELLS or
                self.snapshot["width"] != setup["width"]*setup["scale"] or
                self.snapshot["height"] != setup["height"]*setup["scale"]):
            raise ValueError("Field grid mismatch")
        self.hashes = dict(zip(bands(self.snapshot), meta["bands"], strict=True))

    def read(self, rect):
        if rect not in self.hashes:
            raise ValueError("Expected a complete field band")
        with ZipFile(self.path) as f:
            key = f"row-{rect[1]}"
            if f.getinfo(key).file_size != rect[2]*rect[3]*9:
                raise ValueError("Incorrect band size")
            data = rearrange(f.read(key), decode=True)
        if hashlib.sha256(data).hexdigest() != self.hashes[rect]:
            raise ValueError("Field checksum mismatch")
        return data

    def verify(self, studio, progress=None):
        if studio.scene != self.snapshot["scene"] or studio.tube != self.snapshot["tube"]:
            raise ValueError("Field scene mismatch")
        for i, rect in enumerate(self.hashes, 1):
            if material(studio.live, rect, studio.tube) != self.read(rect):
                raise ValueError(f"Replay differs from the stored surface at row {rect[1]}")
            if progress:
                progress("Checking the surface", i, len(self.hashes))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--scene", type=Path, default=HERE/"scene.json")
    cli.add_argument("--base", type=Path)
    cli.add_argument("--out", type=Path, default=Path("work/voice/portrait.field"))
    args = cli.parse_args()
    spec = json.loads(args.scene.read_text())
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with load(args.scene.parent/spec["journal"], base=args.base) as original:
        store(original, spec, args.out)
