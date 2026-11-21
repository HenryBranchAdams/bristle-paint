"""Inventory one original Bidgoli motion capture and one unregistered scan."""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
from statistics import median

from PIL import Image


REVISION = "699b891446fd837d7711ee0fa8389d05fd26d68d"
BASE = f"https://github.com/manuelladron/ArtisticStyleRoboticPainting/blob/{REVISION}/"


def identify(path, relative, expected):
    data = path.read_bytes()
    blob = hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()
    if blob != expected:
        raise ValueError(f"{path} differs from the file in the author repository")
    return dict(source=BASE + relative, git_blob=blob, bytes=len(data),
                sha256=hashlib.sha256(data).hexdigest())


def measure_motion(path):
    with path.open(newline="", encoding="utf-8-sig") as stream:
        reader = csv.reader(stream)
        header = next(reader)
        meta = dict(zip(header[::2], header[1::2]))
        next(reader)
        kinds, bodies, _, effects, axes = (next(reader) for _ in range(5))
        channels = {body: [i for i, (kind, label) in enumerate(zip(kinds, bodies))
                           if kind == "Rigid Body" and label == body]
                    for body in ("brush_medium", "paper_holder")}
        for indices in channels.values():
            if [(effects[i], axes[i]) for i in indices] != [
                (effect, axis) for effect in ("Rotation", "Position") for axis in "XYZ"
            ]:
                raise ValueError("unexpected rigid-body channels")
        valid = {body: 0 for body in channels}
        both = 0
        frame_numbers, times = [], []
        for row in reader:
            if not row:
                continue
            frame_numbers.append(int(row[0]))
            times.append(float(row[1]))
            complete = []
            for body, indices in channels.items():
                good = all(row[i] and math.isfinite(float(row[i])) for i in indices)
                valid[body] += int(good)
                complete.append(good)
            both += int(all(complete))
    if len(times) != int(meta["Total Exported Frames"]):
        raise ValueError("frame count differs from the take header")
    intervals = [b - a for a, b in zip(times, times[1:])]
    if min(intervals) <= 0 or any(b <= a for a, b in zip(frame_numbers, frame_numbers[1:])):
        raise ValueError("frame numbers and times must increase")
    return dict(take=meta["Take Name"], capture_hz=float(meta["Capture Frame Rate"]),
                exported_hz=float(meta["Export Frame Rate"]), frames=len(times),
                missing_frame_numbers=frame_numbers[-1] - frame_numbers[0] + 1 - len(times),
                timespan_seconds=[times[0], times[-1]], median_interval_seconds=median(intervals),
                position_units=meta["Length Units"], coordinate_space=meta["Coordinate Space"],
                rotation_order=meta["Rotation Type"], complete_pose_frames=valid, both_poses_complete=both)


def audit(motion, scan):
    capture = identify(motion, "raw_data/Mocap_session_sample_01.csv",
                       "fff274b7781052c3c95584351143aebc84e4c0fd")
    capture.update(measure_motion(motion))
    sheet = identify(scan, "processed_data/brushstroke_scans/01.jpg",
                     "037341f310c7068c52e6d07696a58bee98f4892a")
    with Image.open(scan) as image:
        sheet.update(pixels=list(image.size), dpi_metadata=list(image.info.get("dpi", ())))
        image.verify()
    return dict(paper="https://arxiv.org/pdf/2007.03647", repository_revision=REVISION,
                motion=capture, sheet=sheet, stroke_to_mark_registration="unverified",
                physical_use="Candidate handle kinematics. The two files supply no measured force, paint load or timed relief.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("motion", type=Path)
    parser.add_argument("scan", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.write_text(json.dumps(audit(args.motion, args.scan), indent=2) + "\n")
