"""Pack the exact shared wire fixture into an FFrames archive."""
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
    states = []
    current = None
    for label in ("ground", "load", "brush", "knife", "pad"):
        current = apply(current, decode((fixture / (label + ".brsl")).read_bytes()))
        states.append(current)

    layout, stamp = current.layout, current.stamp
    cx, cy, cw, ch = layout.capture
    x, y, w, h = layout.view


    def record(writer):
        first = states[0].stamp
        phases = ("start", "load", "stroke-end", "stroke-end", "stroke-end")
        for state, phase in zip(states, phases, strict=True):
            time_ms = state.stamp.native_ms - first.native_ms
            writer.frame(state.rgb, state.height, dict(revision=state.stamp.revision,
                         native_ms=time_ms, local_ms=time_ms, phase=phase))
        history = dict(start_revision=first.revision, end_revision=stamp.revision,
                       start_revision_id=first.digest, end_revision_id=stamp.digest,
                       history_engine=layout.engine)
        return dict(source=dict(engine=layout.engine, kernel=layout.kernel, history=history),
                    source_canvas_wh=list(layout.canvas), capture_xywh=[cx, cy, cw, ch],
                    view_xywh=[x - cx, y - cy, w, h], revision=stamp.revision,
                    datum_um=layout.datum_um, pitch_um=layout.pitch_um,
                    start_time_ms=first.native_ms, interval_ms=1.)


    write_archive(destination, (cw, ch), record)
    manifest = json.loads((destination / "manifest.json").read_text())
    for state, frame in zip(states, manifest["frames"], strict=True):
        assert frame["albedo_sha256"] == sha256(state.rgb).hexdigest()
        assert frame["surface_sha256"] == sha256(state.height).hexdigest()
    print(json.dumps(dict(samples=len(states), final=manifest["frames"][-1],
                          pitch=layout.pitch_um, datum=layout.datum_um)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--fixtures", type=Path, default=Path(__file__).resolve().parent)
    options = parser.parse_args()
    pack(options.fixtures, options.output)
