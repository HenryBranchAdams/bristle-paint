"""Pack the exact shared wire fixture into a one-state FFrames archive."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "engine"))

from native_surface import apply, decode
from relief_replay import write_archive

def pack(fixture, destination):
    current = None
    for label in ("ground", "load", "brush", "knife", "pad"):
        current = apply(current, decode((fixture / (label + ".brsl")).read_bytes()))

    layout, stamp = current.layout, current.stamp
    cx, cy, cw, ch = layout.capture
    x, y, w, h = layout.view


    def record(writer):
        writer.frame(current.rgb, current.height,
                     dict(revision=stamp.revision, native_ms=0., local_ms=0., phase="start"))
        history = dict(start_revision=stamp.revision, end_revision=stamp.revision,
                       start_revision_id=stamp.digest, end_revision_id=stamp.digest,
                       history_engine=layout.engine)
        return dict(source=dict(engine=layout.engine, kernel=layout.kernel, history=history),
                    source_canvas_wh=list(layout.canvas), capture_xywh=[cx, cy, cw, ch],
                    view_xywh=[x - cx, y - cy, w, h], revision=stamp.revision,
                    datum_um=layout.datum_um, pitch_um=layout.pitch_um,
                    start_time_ms=stamp.native_ms, interval_ms=1.)


    write_archive(destination, (cw, ch), record)
    manifest = json.loads((destination / "manifest.json").read_text())
    assert manifest["frames"][0]["albedo_sha256"] == sha256(current.rgb).hexdigest()
    assert manifest["frames"][0]["surface_sha256"] == sha256(current.height).hexdigest()
    print(json.dumps(dict(frame=manifest["frames"][0], pitch=layout.pitch_um, datum=layout.datum_um)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--fixtures", type=Path, default=Path(__file__).resolve().parent)
    options = parser.parse_args()
    pack(options.fixtures, options.output)
