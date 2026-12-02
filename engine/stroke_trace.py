"""Write one stroke's native transfer events and sampled bristles without altering its replay."""
from array import array
import os
from pathlib import Path
import shutil
import sys
import tempfile
import zipfile

from engine import (ENGINE_ID, NATIVE_ID, HAIR_FIELDS, TRANSFER_FLOATS, TRANSFER_INTS,
                    TRANSFER_BYTES, TRANSFER_KINDS, encode, number, png)
from measurement import entry, npy_header


def select_stroke(actions, at):
    if not isinstance(actions, list):
        raise ValueError("study actions must be an array")
    if at is None:
        at = next((i for i in range(len(actions), 0, -1)
                   if isinstance(actions[i-1], dict) and actions[i-1].get("op") == "stroke"), None)
        if at is None:
            raise ValueError("the study contains no stroke")
    number(at, "stroke revision", 1, len(actions), True)
    if not isinstance(actions[at-1], dict) or actions[at-1].get("op") != "stroke":
        raise ValueError("the specified revision must be a stroke")
    return at


def write_trace(path, engine, action, revision, digest, crop, sample_ms):
    if "tool" in action:
        raise ValueError("the bristle transfer trace requires a brush stroke")
    rect = engine.rectangle(crop)
    number(sample_ms, "bristle sample interval in ms", .1, 3600000)
    brush = action.get("brush", engine.default_brush)
    if not isinstance(brush, str) or brush not in engine.brushes:
        raise ValueError("unknown brush")
    count = len(engine.hair_states(brush)) // len(HAIR_FIELDS)
    order = "<" if sys.byteorder == "little" else ">"
    dtype = [(k, order+"f8") for k in TRANSFER_FLOATS] + [(k, order+"i4") for k in TRANSFER_INTS]
    times = array("d")
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(dir=path.parent, prefix="." + path.name + ".")
    try:
        with os.fdopen(fd, "wb") as output, zipfile.ZipFile(output, "w") as archive:
            with tempfile.SpooledTemporaryFile(max_size=2**20) as hairs:
                nbytes = 0
                with archive.open(entry("transfers.bin"), "w", force_zip64=True) as events:
                    def collect(block):
                        nonlocal nbytes
                        nbytes += events.write(block)
                    def frame(ms):
                        times.append(ms)
                        hairs.write(engine.hair_states(brush))
                    engine.apply(action, observer=frame, interval_ms=sample_ms,
                                 transfer_sink=collect, transfer_crop=rect)
                hairs.seek(0)
                with archive.open(entry("hairs.npy"), "w", force_zip64=True) as stream:
                    stream.write(npy_header(order+"f4", (len(times), count, len(HAIR_FIELDS))))
                    shutil.copyfileobj(hairs, stream)
            archive.writestr(entry("times.npy"), npy_header(order+"f8", (len(times),)) + times.tobytes())
            meta = dict(format="bristle-transfer/1", engine=ENGINE_ID, kernel=NATIVE_ID,
                        revision=revision, revision_id=digest, brush=brush, crop_xywh=rect,
                        canvas_size=[engine.width, engine.height], pixels_per_unit=engine.pixels_per_unit,
                        transfer_dtype=dtype, record_bytes=TRANSFER_BYTES, events=nbytes // TRANSFER_BYTES,
                        transfer_kinds=TRANSFER_KINDS, hair_fields=HAIR_FIELDS, bristles=count,
                        sample_interval_ms=sample_ms, samples=len(times), final_ledger=engine.stats())
            if "ground_map" in engine.config["canvas"]:
                meta["contact_states"] = {"0": "off surface", "1": "firm contact", "2": "liquid bridge only",
                                          "3": "immersed in mobile paint only", "-1": "shared film site"}
            light = engine.current_light()
            if light is not None:
                meta["light"] = light
            archive.writestr(entry("metadata.json"), (encode(meta)+"\n").encode())
            archive.writestr(entry("appearance.png"), png(engine.pixels(rect)))
        os.replace(temp, path)
    finally:
        Path(temp).unlink(missing_ok=True)
    return dict(trace=str(path.resolve()), revision=revision, revision_id=digest,
                events=meta["events"], bristles=count, samples=len(times))
