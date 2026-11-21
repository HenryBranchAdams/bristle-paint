"""Verify lazy layer history and compare native Counterweight memory receipts."""
import argparse
import json
import math
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from counterweight import EVIDENCE, ROOT, write_report
from counterweight_native_scaling import FIELDS
from pressure_receivers import bind, check_case, cli, layered
import engine

BASELINE = "1e73ce2933d86677b879e532e2e748c0fc1fce7d"
OUTPUT = EVIDENCE / "native-scaling"


def compare_public(before, output):
    commit = subprocess.check_output(["git", "rev-parse", before], cwd=ROOT, text=True).strip()
    with tempfile.TemporaryDirectory(prefix="bristle-curing-public-") as folder:
        work = Path(folder)
        roots = {key: work / key for key in ("before", "after")}
        roots["before"].mkdir()
        archive = subprocess.check_output(["git", "archive", commit, "engine", "paint.py"], cwd=ROOT)
        subprocess.run(["tar", "xf", "-", "-C", roots["before"]], input=archive, check=True)
        shutil.copytree(ROOT / "engine", roots["after"] / "engine",
                        ignore=shutil.ignore_patterns("bin", "__pycache__"))
        shutil.copy2(ROOT / "paint.py", roots["after"] / "paint.py")
        builds = {key: json.loads(cli(root, "build"))["id"] for key, root in roots.items()}
        if builds["before"] == builds["after"]:
            raise ValueError("baseline and current native builds have the same identity")
        libraries = {key: bind(root, builds[key]) for key, root in roots.items()}
        fast = layered()
        fast.pop("leveling")
        fast["actions"].append(dict(op="wait", seconds=12))
        region = (116, 86, 16, 16)
        cases = [
            check_case("ordered-fast-through-seal", fast, region, roots, libraries, work),
            check_case("ordered-resting-flow", layered(), region, roots, libraries, work),
        ]
        sealed = cases[0]["same_output"]["checkpoints"][10]
        assert set(sealed["layer_kinds"]) == {0} and sealed["integrated_depth"]["mobile"] == 0
    write_report(output / "curing-public.json", dict(
        baseline_commit=commit, native_builds=builds, active_engine=engine.ENGINE_ID,
        scope="Public render and order-aware export plus per-stroke and post-wait material observations.",
        cases=cases,
    ))


def compare_native(before, after, output):
    first, second = (json.loads(path.read_text()) for path in (before, after))
    for row in (first, second):
        if row["status"] != "complete" or row["through_action"] != 9 or len(row["actions"]) != 9:
            raise ValueError("expected two complete nine-action receipts")
    for key in ("archive_gesture_sha256", "canvas", "comparison_crop", "material_pitch_um", "profile"):
        if first[key] != second[key]:
            raise ValueError(f"native replay settings differ for {key}")
    if first["native_id"] == second["native_id"]:
        raise ValueError("native receipts must come from different builds")
    counts = tuple(key for key in FIELDS if not key.endswith("_s"))
    exact_counts = all(a["pressure_phases"][key] == b["pressure_phases"][key]
                       for a, b in zip(first["actions"], second["actions"]) for key in counts)
    exact_pixels = first["same_area_output"] == second["same_area_output"]
    exact_stats = first["stats"] == second["stats"]
    if not (exact_counts and exact_pixels and exact_stats):
        raise ValueError("native replay differs in measured action counts or final state")

    def summarize(row):
        strokes = [x for x in row["actions"] if x["op"] == "stroke"]
        return dict(
            native_id=row["native_id"], platform=row["platform"], compiler=row["compiler"],
            setup_s=row["engine_init_s"], setup_peak_rss_mib=row["engine_init_peak_rss_mib"],
            painting_s=sum(x["wall_s"] for x in row["actions"]),
            painting_peak_rss_mib=row["painting_peak_rss_mib"],
            final_peak_rss_mib=row["peak_rss_mib"],
            strokes=[{key: x[key] for key in ("action", "wall_s", "peak_rss_mib", "requested_native_storage")}
                     for x in strokes],
        )

    a, b = (row["actions"][-1]["requested_native_storage"] for row in (first, second))
    assert a["curing_cells"] == b["curing_cells"]
    storage_bytes = a["curing_cells"] * (a["curing_value_bytes"] - b["curing_value_bytes"])
    write_report(output / "curing-comparison.json", dict(
        scope="Original Counterweight opening at 50 micrometers per material pixel, resting leveling off.",
        limitations="One session per build. Peak RSS is a process measurement. The calculated memory change counts only curing map value payload.",
        through_action=9, canvas=first["canvas"], comparison_crop=first["comparison_crop"],
        material_pitch_um=first["material_pitch_um"], gesture_sha256=first["archive_gesture_sha256"],
        same_decoded_rgb_and_six_fields=exact_pixels, same_engine_statistics=exact_stats,
        same_pressure_operation_counts_for_each_action=exact_counts,
        before=summarize(first), after=summarize(second), value_payload_saved_bytes=storage_bytes,
        same_area_output=second["same_area_output"],
    ))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", default=BASELINE, help="commit with inline history vectors")
    parser.add_argument("--baseline-receipt", type=Path, default=OUTPUT / "whole.json")
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--deadline", type=float, default=125, help="wall seconds for the optional native replay")
    native = parser.add_mutually_exclusive_group()
    native.add_argument("--counterweight", type=Path, help="replay the original Counterweight gesture archive")
    native.add_argument("--native-receipt", type=Path, help="compare an already completed new-kernel native-scale run")
    args = parser.parse_args()
    if not math.isfinite(args.deadline) or args.deadline <= 0:
        parser.error("the native replay deadline must be positive")
    args.output.mkdir(parents=True, exist_ok=True)
    compare_public(args.baseline, args.output)
    if args.native_receipt is not None:
        compare_native(args.baseline_receipt, args.native_receipt, args.output)
    if args.counterweight is not None:
        with tempfile.TemporaryDirectory(prefix="bristle-curing-native-") as folder:
            work = Path(folder)
            command = [sys.executable, ROOT / "bench/counterweight_native_scaling.py", args.counterweight,
                       "--output", work, "--through", "9", "--worker", "whole", work]
            subprocess.run(command, check=True, timeout=args.deadline)
            receipt = work / "whole.json"
            compare_native(args.baseline_receipt, receipt, args.output)
            shutil.copyfile(receipt, args.output / "curing-whole.json")


if __name__ == "__main__":
    main()
