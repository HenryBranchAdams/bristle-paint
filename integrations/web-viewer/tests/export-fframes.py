"""Repack the checked-in viewer fixture into a FFrames archive without running the engine."""
from hashlib import sha256
from pathlib import Path
import sys

viewer = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(viewer.parents[1] / "engine"))

from native_surface import apply, decode
from relief_replay import write_archive


def export(destination):
    states = []
    current = None
    for name in ("ground", "load", "brush", "knife", "pad"):
        current = apply(current, decode((viewer / "fixtures" / f"{name}.brsl").read_bytes()))
        states.append(current)

    layout = current.layout
    x, y, w, h = layout.view
    cx, cy, cw, ch = layout.capture

    def record(writer):
        for state, phase in zip(states, ("blank", "action", "stroke-end", "stroke-end", "stroke-end")):
            stamp = state.stamp
            writer.frame(state.rgb, state.height, dict(
                revision=stamp.revision, native_ms=stamp.native_ms,
                local_ms=stamp.native_ms, phase=phase, digest=stamp.digest,
            ))
        return dict(
            source=dict(engine=layout.engine, kernel=layout.kernel, history=dict(
                identity=layout.painting, end_revision=current.stamp.revision,
            )),
            source_canvas_wh=layout.canvas, capture_xywh=layout.capture,
            view_xywh=[x - cx, y - cy, w, h], pitch_um=layout.pitch_um, datum_um=layout.datum_um,
            revision=current.stamp.revision, start_time_ms=0, interval_ms=0,
        )

    write_archive(destination, (cw, ch), record)
    print("Pad RGB + height SHA-256:", sha256(current.rgb + current.height).hexdigest())


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(f"usage: {sys.argv[0]} NEW_CAPTURE_DIRECTORY")
    export(Path(sys.argv[1]))
