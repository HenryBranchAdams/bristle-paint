"""Withhold real 120 Hz brush-holder positions and test their reconstruction on a common clock."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "agent"))
from pose_clock import prepare_points


def load_motion(source, expected_sha256):
    if hashlib.sha256(source.read_bytes()).hexdigest() != expected_sha256:
        raise ValueError("Unexpected motion-capture file")
    with source.open(newline="") as stream:
        reader = csv.reader(stream)
        header = [next(reader) for _ in range(7)]
        columns = list(zip(header[2], header[3], header[5], header[6]))
        def indices(kind, name, field):
            return [columns.index((kind, name, field, axis)) for axis in "XYZ"]
        positions = indices("Rigid Body", "brush_medium", "Position")
        markers = [i for n in (1, 2, 3) for i in indices("Rigid Body Marker", f"paper_holder:Marker{n}", "Position")]
        completeness = (indices("Rigid Body", "brush_medium", "Rotation") +
                        indices("Rigid Body", "paper_holder", "Rotation") +
                        indices("Rigid Body", "paper_holder", "Position"))
        data = np.array([[float(row[i]) if row[i] else np.nan for i in [0, 1, *positions, *markers, *completeness]]
                         for row in reader])
    return data


def holder_coordinates(brush, markers):
    def unit(v):
        return v / np.linalg.norm(v, axis=1, keepdims=True)
    along = unit(markers[:, 1] - markers[:, 0])
    normal = unit(np.cross(along, markers[:, 2] - markers[:, 0]))
    across = np.cross(normal, along)
    delta = brush - markers[:, 0]
    return np.column_stack([np.sum(delta * v, axis=1) for v in (along, across, normal)])


def errors_mm(t, xy, poses, mask):
    output = np.asarray(poses)
    predicted = np.column_stack([np.interp(t[mask], output[:, 0], output[:, i]) for i in (1, 2)])
    return np.linalg.norm(predicted - xy[mask], axis=1)


def summarize(values):
    value = np.concatenate(values)
    return dict(count=len(value), median_mm=float(np.median(value)),
                p95_mm=float(np.percentile(value, 95)), maximum_mm=float(max(value)))


def run(source, output):
    inventory = json.loads((ROOT.parent / "flat-oil-engine/evidence/motion-reference.json").read_text())["motion"]
    data = load_motion(source, inventory["sha256"])
    data = data[np.isfinite(data).all(axis=1)]
    markers = data[:, 5:14].reshape(-1, 3, 3)
    brush = data[:, 2:5]
    projected = holder_coordinates(brush, markers)
    rotation = np.array([[0., 0., -1.], [0., 1., 0.], [1., 0., 0.]])
    shift = np.array([140., -23., 44.])
    rotated = holder_coordinates(brush @ rotation + shift, markers @ rotation + shift)
    invariant = float(np.abs(rotated - projected).max())
    assert invariant < 1e-9

    frame = data[:, 0].astype(int)
    chunks = np.split(np.arange(len(frame)), np.flatnonzero(np.diff(frame) != 1) + 1)
    segments = [chunk for chunk in chunks if len(chunk) >= 25]
    results = {}
    for stride in (1, 2, 3, 4):
        original_errors, prepared_errors, preparation_changes = [], [], []
        total_input = total_output = 0
        for seg in segments:
            t = 1000 * (data[seg, 1] - data[seg[0], 1])
            xy = projected[seg, :2]
            kept = np.unique(np.r_[np.arange(0, len(seg), stride), len(seg) - 1])
            mask = np.ones(len(t), dtype=bool)
            if stride > 1:
                mask[kept] = False
            # Positions are in mm. A fixed pressure and angle isolate the handle track.
            poses = [[t[i], *xy[i], 0., 0.] for i in kept]
            prepared, _ = prepare_points(poses, {"width": 1024, "height": 1024}, 120)
            total_input += len(poses)
            total_output += len(prepared)
            original_errors.append(errors_mm(t, xy, poses, mask))
            prepared_errors.append(errors_mm(t, xy, prepared, mask))
            knots = np.asarray(poses)
            interpolated = np.column_stack([np.interp(t, knots[:, 0], knots[:, v]) for v in (1, 2)])
            preparation_changes.append(errors_mm(t, interpolated, prepared, np.arange(len(t))))
        results[str(120 // stride)] = dict(
            evaluated="all captured frames" if stride == 1 else "withheld interior frames only",
            input_poses=total_input, output_poses=total_output, original=summarize(original_errors),
            prepared=summarize(prepared_errors), change_from_input_path=summarize(preparation_changes))
    assert max(record["change_from_input_path"]["maximum_mm"] for record in results.values()) <= .0200001
    report = dict(source=inventory["source"], source_sha256=inventory["sha256"],
                  captured_frames=inventory["frames"], simultaneous_valid_frames=len(frame),
                  frame_ranges_inclusive=[[int(frame[seg[0]]), int(frame[seg[-1]])] for seg in segments],
                  evaluated_frames=sum(len(seg) for seg in segments), capture_hz=120, prepared_hz=120,
                  coordinates="Tracked brush rigid-body origin projected into the plane of three paper-holder markers, millimeters.",
                  assumptions="One material unit per mm. Constant zero pressure and angle. Segments require 25 contiguous valid frames. No extrapolation over gaps.",
                  coordinate_invariance_error_mm=invariant, rates=results)
    output.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    run(args.source, args.output)
