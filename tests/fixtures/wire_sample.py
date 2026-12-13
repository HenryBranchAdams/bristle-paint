"""Regenerate the brush/knife/pad wire fixture and print a measurement receipt."""
import argparse
from base64 import b64encode
from hashlib import sha256
import json
from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory
from time import perf_counter

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from bristle_paint.native_surface import apply, decode, encode, extract, make_update
from bristle_paint.painting import Session, new_session

VIEW = (12, 40, 110, 40)
PAINTING = "brush-knife-pad"
EPOCH = "brush-knife-pad-v1"


def study():
    samples = [24 + (3 * x + 5 * y) % 11 for y in range(15) for x in range(16)]
    ground = dict(sample_id="Fixture ground with shallow relief", width=16, height=15,
                  pitch_mm=[1, 1], mm_per_unit=.2, datum_um=20, full_indent_um=500,
                  paint_unit_um=40,
                  height_um_f32le=b64encode(struct.pack("<240f", *samples)).decode())
    return dict(format="bristle-paint/2", seed=2026, open_seconds=12,
                canvas=dict(width=160, height=150, pixels_per_unit=2, support="primed_canvas",
                            paper="#e8dbca", ground_map=ground),
                brushes=dict(flat=24),
                tools=dict(knife=dict(kind="knife", width=24, depth=14, capacity=150),
                           pad=dict(kind="pad", width=16, depth=12, capacity=95)),
                wet_rework=dict(full_contact_depth=.75, pickup_layers="workable",
                                drying_clock="deposition", contact_boundary="lift_off"),
                actions=[dict(op="load", color="#913b29", amount=.9),
                         dict(op="stroke", points=[[0, 25, 57, .85, 90], [360, 105, 57, .85, 90]]),
                         dict(op="stroke", tool="knife",
                              points=[[0, 29, 57, .98, 90, .95], [390, 82, 57, .98, 90, .95]]),
                         dict(op="stroke", tool="pad",
                              points=[[0, 72, 58, .96, 90], [220, 103, 58, .96, 90]])])


def check_plane(directory, frame, field, expected, observed):
    if expected == observed:
        return
    (directory / f"{frame}-{field}.expected").write_bytes(expected)
    (directory / f"{frame}-{field}.observed").write_bytes(observed)
    offset = next((i for i, (a, b) in enumerate(zip(expected, observed)) if a != b),
                  min(len(expected), len(observed)))
    raise AssertionError(f"{frame} {field} at byte {offset}: expected {expected[offset:offset+4].hex()}, "
                         f"observed {observed[offset:offset+4].hex()} (lengths {len(expected)}, {len(observed)})")


def generate(directory):
    directory.mkdir(parents=True, exist_ok=True)
    document = study()
    (directory / "study.json").write_text(json.dumps(document, indent=2) + "\n")
    measurements = []
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "fixture.sqlite"
        new_session(path, {**document, "actions": []})
        session = Session(path)
        try:
            previous = reconstructed = None
            for sequence, name in enumerate(("ground", "load", "brush", "knife", "pad")):
                start = perf_counter()
                if sequence:
                    action = document["actions"][sequence - 1]
                    if action["op"] == "stroke":
                        action = {**action, "preview": False}
                    result = session.handle(dict(id=name, **action))
                action_ms = 1000 * (perf_counter() - start)
                engine = session.engine
                before = (session.revision, session.digest, list(session.db.iterdump()),
                          engine.stats(), engine.canvas_amount())
                start = perf_counter()
                target = extract(engine, painting=PAINTING, epoch=EPOCH, sequence=sequence,
                                 revision=session.revision, digest=session.digest, crop=VIEW)
                extraction_ms = 1000 * (perf_counter() - start)
                assert before == (session.revision, session.digest, list(session.db.iterdump()),
                                  engine.stats(), engine.canvas_amount()), f"{name}: observation changed engine or journal"
                start = perf_counter()
                frame = make_update(previous, target)
                comparison_ms = 1000 * (perf_counter() - start)
                start = perf_counter()
                data = encode(frame)
                encoding_ms = 1000 * (perf_counter() - start)
                (directory / f"{name}.brsl").write_bytes(data)
                if sequence == 0:
                    prepared = extract(engine, painting=PAINTING, epoch=EPOCH, sequence=sequence,
                                       revision=session.revision, digest=session.digest, crop=VIEW, include_ground=True)
                    (directory / "ground-prepared.brsl").write_bytes(encode(prepared))
                reconstructed = apply(reconstructed, decode(data))
                assert reconstructed.stamp == target.stamp and reconstructed.layout == target.layout, name
                check_plane(directory, name, "snapshot-rgb", target.rgb, reconstructed.rgb)
                check_plane(directory, name, "snapshot-height", target.height, reconstructed.height)
                direct = engine.surface("free_surface_um", target.layout.capture)
                check_plane(directory, name, "height", struct.pack(f"<{len(direct)}f", *direct), reconstructed.height)
                check_plane(directory, name, "rgb", engine.pixels(target.layout.capture, albedo=True)[2], reconstructed.rgb)
                measurements.append(dict(frame=name, revision=target.stamp.revision,
                                         rgb_sha256=sha256(reconstructed.rgb).hexdigest(),
                                         height_sha256=sha256(reconstructed.height).hexdigest(),
                                         bytes=len(data), sha256=sha256(data).hexdigest(),
                                         action_ms=round(action_ms, 3), extract_ms=round(extraction_ms, 3),
                                         compare_ms=round(comparison_ms, 3), encode_ms=round(encoding_ms, 3),
                                         canvas_amount=engine.canvas_amount(),
                                         stroke=result.get("last_stroke") if sequence else None))
                previous = target
        finally:
            session.close()
    return measurements


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    print(json.dumps(generate(args.directory), indent=2))
