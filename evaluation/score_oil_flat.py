"""Score registered horizontal, 40 px #425D62 oil strokes on white."""

import argparse
from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image


SIZE = (320, 260)
SPACINGS = (1, 2, 4)
WHITE_TO_PIGMENT = np.array([189, 162, 157], dtype=np.int32)
LUMA = np.array([2126, 7152, 722], dtype=np.int32)
WEIGHTS = {"footprint": 40, "appearance": 40, "texture": 20}


def read_rgb(path, digests, *, unlit=False):
    data = path.read_bytes()
    digests[path.name] = sha256(data).hexdigest()
    with BytesIO(data) as source:
        # Pillow exposes even 16-bit RGB PNG as 8-bit RGB after decoding.
        header = source.read(29)
        source.seek(0)
        with Image.open(source) as image:
            if (image.format != "PNG" or image.size != SIZE or
                    image.mode not in ("RGB", "RGBA") or header[24] != 8 or image.is_animated):
                raise ValueError(f"{path}: expected a single 320 × 260 RGB or RGBA 8-bit PNG")
            if image.mode == "RGBA":
                if unlit:
                    image = Image.alpha_composite(Image.new("RGBA", SIZE, "white"), image)
                elif image.getchannel("A").getextrema() != (255, 255):
                    raise ValueError(f"{path}: native blank and finished exports must be opaque")
            elif "transparency" in image.info:
                raise ValueError(f"{path}: export color-key transparency as an explicit alpha channel")
            return np.asarray(image.convert("RGB"))


@dataclass
class Stroke:
    mask: np.ndarray
    pigment: np.ndarray
    white_blank: bool
    change: np.ndarray
    sha256: dict


def read_stroke(directory, *, reference):
    unlit_name = "layer-color.png" if reference else "unlit.png"
    digests = {}
    unlit = read_rgb(directory / unlit_name, digests, unlit=True)
    projection = (255 - unlit) @ WHITE_TO_PIGMENT
    mask = 100 * projection >= 12 * int(WHITE_TO_PIGMENT @ WHITE_TO_PIGMENT)
    finished = read_rgb(directory / "finished.png", digests)
    blank = read_rgb(directory / "blank.png", digests)
    pigment = projection / int(WHITE_TO_PIGMENT @ WHITE_TO_PIGMENT)
    return Stroke(mask, pigment, bool(np.all(blank == 255)), finished.astype(np.int16) - blank, digests)


def similarity(difference, first_magnitude, second_magnitude):
    denominator = first_magnitude + second_magnitude
    return 1.0 if denominator == 0 else 1.0 - difference / denominator


def texture(stroke, reference_mask):
    luma = stroke.change @ LUMA
    counts = []
    signature = []
    for gap in SPACINGS:
        valid = reference_mask[:-gap] & reference_mask[gap:]
        count = int(valid.sum())
        distances = np.abs(luma[:-gap][valid] - luma[gap:][valid])
        counts.append(count)
        signature.append(float(distances.sum(dtype=np.int64)) / (10000 * count) if count else 0.0)
    return counts, np.asarray(signature)


def component(name, match, **measurements):
    return {"similarity": match, "points": WEIGHTS[name] * match, "max_points": WEIGHTS[name],
            **measurements}


def score(reference, candidate):
    intersection = int(np.count_nonzero(reference.mask & candidate.mask))
    union = int(np.count_nonzero(reference.mask | candidate.mask))
    footprint = component("footprint", intersection / union if union else 1.0,
                          reference_px=int(reference.mask.sum()), candidate_px=int(candidate.mask.sum()),
                          intersection_px=intersection, union_px=union)
    a = int(np.abs(reference.change).sum(dtype=np.int64))
    b = int(np.abs(candidate.change).sum(dtype=np.int64))
    difference = int(np.abs(candidate.change - reference.change).sum(dtype=np.int64))
    appearance = component("appearance", similarity(difference, a, b), absolute_difference=difference,
                           reference_magnitude=a, candidate_magnitude=b)
    counts, ref = texture(reference, reference.mask)
    _, other = texture(candidate, reference.mask)
    grooves = component("texture", similarity(float(np.abs(ref - other).sum()),
                                              float(ref.sum()), float(other.sum())),
                        spacing_px=list(SPACINGS), valid_pair_counts=counts,
                        reference_signature=ref.tolist(), candidate_signature=other.tolist())
    components = {"footprint": footprint, "appearance": appearance, "texture": grooves}
    return {"score": sum(c["points"] for c in components.values()), "components": components}


def verify(repeat, heldout):
    gates = {}
    for name, weight in WEIGHTS.items():
        repeated = repeat["components"][name]["points"]
        candidate = heldout["components"][name]["points"]
        tolerance = weight * 0.05
        loss = weight - repeated
        minimum = weight - loss - tolerance
        gates[name] = {"repeat_points": repeated, "repeat_loss_points": loss,
                       "tolerance_points": tolerance, "minimum_points": minimum,
                       "candidate_points": candidate, "passed": candidate >= minimum}
    return {"passed": all(gate["passed"] for gate in gates.values()), "components": gates}


def run(args):
    discovery = read_stroke(args.reference, reference=True)
    if args.command == "score":
        return score(discovery, read_stroke(args.candidate, reference=False))
    if args.reference.samefile(args.reserve):
        raise ValueError("repeat scoring requires two distinct native capture directories")
    if args.command == "repeat":
        return score(discovery, read_stroke(args.reserve, reference=True))
    if args.command in ("verify-journal", "verify-round-journal"):
        from oil_flat_journal import export_fields, round_poses

        output = args.candidate
        if output.exists():
            raise ValueError(f"choose a fresh output directory: {output}")
        output.parent.mkdir(exist_ok=True, parents=True)
        with TemporaryDirectory(dir=output.parent) as temp:
            staged = Path(temp) / "fields"
            staged.mkdir()
            pressure = getattr(args, "pressure", None)
            receipt = export_fields(args.journal, staged, round_pressure=pressure)
            candidate = read_stroke(staged, reference=False)
            reserve = read_stroke(args.reserve, reference=True)
            receipt["reference_sha256"] = {"discovery": discovery.sha256, "reserve": reserve.sha256}
            if pressure is not None:
                from round_pressure import measure_pressure

                response, receipt["native_captures"] = measure_pressure(
                    pressure, round_poses(pressure), [(args.reference, discovery), (args.reserve, reserve)],
                    candidate, staged / "paint-height-um.npy")
            result = verification_result(discovery, reserve, candidate)
            if pressure is not None:
                result["round_pressure"] = response
                result["matched"] = result["verification"]["passed"] and response["bulk_gate"]["passed"]
            (staged / "replay.json").write_text(json.dumps(receipt, indent=2) + "\n")
            (staged / "scores.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
            staged.rename(output)
        return result
    candidate = read_stroke(args.candidate, reference=False)
    return verification_result(discovery, read_stroke(args.reserve, reference=True), candidate)


def verification_result(discovery, reserve, candidate):
    repeated = score(discovery, reserve)
    heldout = score(reserve, candidate)
    return {"repeat": repeated, "heldout": heldout, "verification": verify(repeated, heldout)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    compare = commands.add_parser("score", help="score a candidate against a development reference")
    compare.add_argument("reference", type=Path)
    compare.add_argument("candidate", type=Path)
    repeat = commands.add_parser("repeat", help="measure native repeatability")
    repeat.add_argument("reference", type=Path)
    repeat.add_argument("reserve", type=Path)
    check = commands.add_parser("verify", help="score a frozen candidate against the reserved capture")
    check.add_argument("reference", type=Path)
    check.add_argument("reserve", type=Path)
    check.add_argument("candidate", type=Path)
    replay = commands.add_parser("verify-journal", help="replay the registered SQLite journal and retain native fields and scores")
    round_replay = commands.add_parser("verify-round-journal", help="verify a steady-pressure round-relief-02 journal and its two native captures")
    round_replay.add_argument("--pressure", type=int, required=True, metavar="PERCENT",
                              help="registered steady pressure as a whole percent from 1 to 100")
    for command in (replay, round_replay):
        command.add_argument("reference", type=Path)
        command.add_argument("reserve", type=Path)
        command.add_argument("journal", type=Path)
        command.add_argument("candidate", type=Path, metavar="output")
    args = parser.parse_args(argv)
    if args.command == "verify-round-journal" and not 1 <= args.pressure <= 100:
        parser.error("Round pressure must be a whole percent from 1 to 100")
    try:
        result = run(args)
    except (OSError, ValueError, sqlite3.Error) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2, allow_nan=False))
    visual_miss = "verification" in result and not result["verification"]["passed"]
    return int(visual_miss or result.get("matched") is False)


if __name__ == "__main__":
    raise SystemExit(main())
