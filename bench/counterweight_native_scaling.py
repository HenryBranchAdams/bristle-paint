"""Profile the same Counterweight opening on the original canvas and a full-width top window."""
import argparse
import ctypes as ct
from contextlib import ExitStack
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch

import numpy as np

from counterweight import EVIDENCE, GESTURE_SHA, document, peak_mib, write_report
from counterweight_pressure import FIELDS, local_rim, local_source
import engine

ABI=r"""
template<class T> static double scratch_bytes(const std::vector<T> &v) {
    return double(v.capacity())*sizeof(T);
}
extern "C" void bp_probe_storage(Engine *e, double *out) {
    auto &r=e->rim_field;
    double values[]={
        double(sizeof(Cell)), scratch_bytes(e->canvas),
        double(sizeof(CuringMap::value_type)), double(e->curing.size()), double(e->curing.bucket_count()),
        scratch_bytes(e->contact_ground.samples), scratch_bytes(e->contact_ground.limits),
        scratch_bytes(e->film_pixels),
        scratch_bytes(e->displacement_parcels), scratch_bytes(e->pressure_receiving_fraction),
        scratch_bytes(r.release)+scratch_bytes(r.source)+scratch_bytes(r.pressure)+scratch_bytes(r.dry_edge)
        +scratch_bytes(r.residual)+scratch_bytes(r.direction)+scratch_bytes(r.product)
        +scratch_bytes(r.inverse_diagonal)+scratch_bytes(r.order)+scratch_bytes(r.cell_index)
        +scratch_bytes(r.solve_cells)+scratch_bytes(r.stencil)+scratch_bytes(r.solution),
        scratch_bytes(e->ridge.nodes), scratch_bytes(e->layers.surface)+scratch_bytes(e->layers.deposits)
    };
    std::copy(std::begin(values),std::end(values),out);
}
"""
STORAGE = ("cell_bytes", "canvas_bytes", "curing_value_bytes", "curing_cells", "curing_buckets",
           "ground_sample_bytes", "ground_limit_bytes", "film_pixel_bytes", "displaced_parcel_bytes",
           "receiving_fraction_bytes", "pressure_solver_bytes", "rest_grid_bytes", "layer_history_bytes")
FIELDS_TO_COMPARE = ("amount", "tracer", "mobile", "bound", "buried", "free_surface_um")
ROI = (0, 0, 2400, 720)


def configure_lib(root):
    root.mkdir(exist_ok=True)
    source = root / "bristle.cpp"
    source_file = engine.SOURCE
    if not source.exists():
        source.write_text(local_source() + ABI)
        (root / "pressure_rim.hpp").write_text(local_rim())
        for header in source_file.parent.glob("*.hpp"):
            if header.name != "pressure_rim.hpp":
                shutil.copyfile(header, root / header.name)
    with patch.multiple(engine, ROOT=root, SOURCE=source, _BINDING=None):
        library = root / "bin" / engine.native_name()
        if not library.exists():
            engine.compile_native(library)
        lib = engine.binding()
    for key in ("bp_probe_stroke", "bp_probe_storage"):
        method = getattr(lib, key)
        method.argtypes = [ct.c_void_p, np.ctypeslib.ndpointer(np.float64, flags="C_CONTIGUOUS")]
        method.restype = None
    return lib


def values(paint,lib,name,keys):
    raw = np.zeros(len(keys))
    getattr(lib, name)(paint.handle, raw)
    return raw


def digest(paint,crop):
    return dict(decoded_rgb_sha256=hashlib.sha256(paint.pixels(crop)[2]).hexdigest(),
                field_sha256={name: hashlib.sha256(paint.surface(name, crop)).hexdigest()
                              for name in FIELDS_TO_COMPARE})


def measure(archive, work, output, mode, through):
    path = output / (mode + ".json")
    dimensions = ROI if mode == "top" else None
    lib = configure_lib(work / "profile")
    compiler = os.environ.get("CXX") or shutil.which("c++")
    record = dict(
        mode=mode, profile=True, native_id=engine.NATIVE_ID, engine_id=engine.ENGINE_ID,
        scope="Counterweight opening with measured prepared ground tiled at the recorded pitch. Resting leveling off.",
        archive_gesture_sha256=GESTURE_SHA, platform=platform.platform(),
        compiler=subprocess.check_output([compiler, "--version"], text=True).splitlines()[0],
        canvas=dimensions[2:] if dimensions else (2400, 2400), comparison_crop=ROI,
        through_action=through, before_document_peak_rss_mib=peak_mib(), status="building_spec", actions=[],
    )
    write_report(path, record)
    begin = time.perf_counter()
    doc, actions, _, _ = document(archive, dimensions)
    ground = doc["canvas"]["ground_map"]
    pitch_um = 1000 * ground["mm_per_unit"] / doc["canvas"]["pixels_per_unit"]
    record.update(document_s=time.perf_counter() - begin, document_peak_rss_mib=peak_mib(),
                  material_pitch_um=pitch_um, status="initializing_engine")
    write_report(path, record)
    begin = time.perf_counter()
    with ExitStack() as scope:
        with patch.object(engine, "_BINDING", lib):
            paint = scope.enter_context(engine.Engine(doc))
        record.update(engine_init_s=time.perf_counter() - begin, engine_init_peak_rss_mib=peak_mib())
        counters = values(paint, lib, "bp_probe_stroke", FIELDS)
        sizes = values(paint, lib, "bp_probe_storage", STORAGE)
        record["initial_requested_native_storage"] = dict(zip(STORAGE, map(int, sizes)))
        for index, action in enumerate(actions[:through], 1):
            record.update(status="applying", in_progress=index)
            write_report(path, record)
            started = time.perf_counter()
            paint.apply(action)
            row = dict(action=index, op=action["op"], wall_s=time.perf_counter() - started, peak_rss_mib=peak_mib())
            previous = counters
            counters = values(paint, lib, "bp_probe_stroke", FIELDS)
            row["pressure_phases"] = dict(zip(FIELDS, (counters - previous).tolist()))
            if action["op"] == "stroke":
                row.update(gesture_ms=action["points"][-1][0], poses=len(action["points"]),
                           brush=action["brush"], brush_px=doc["brushes"][action["brush"]])
                sizes = values(paint, lib, "bp_probe_storage", STORAGE)
                row["requested_native_storage"] = dict(zip(STORAGE, map(int, sizes)))
            record["actions"].append(row)
            print(f"{mode} action {index} {row['op']} {row['wall_s']:.3f} s {row['peak_rss_mib']:.0f} MiB", flush=True)
        record["painting_peak_rss_mib"] = peak_mib()
        record["status"] = "inspecting"
        record.pop("in_progress")
        write_report(path, record)
        started = time.perf_counter()
        record["same_area_output"] = digest(paint, ROI)
        record["stats"] = paint.stats()
        record["inspection_s"] = time.perf_counter() - started
        record["peak_rss_mib"] = peak_mib()
        record["status"] = "complete"
        write_report(path, record)


def compare(output):
    readings = {key: json.loads((output / f"{key}.json").read_text()) for key in ("whole", "top")}
    whole, top = readings["whole"], readings["top"]
    for row in readings.values():
        if row["status"] != "complete" or row["through_action"] != len(row["actions"]):
            raise ValueError("comparison requires both completed replays")
    summary, counts = {}, {}
    count_fields = tuple(name for name in FIELDS if not name.endswith("_s"))
    for key, row in readings.items():
        strokes = [action for action in row["actions"] if action["op"] == "stroke"]
        phases = {name: sum(action["pressure_phases"][name] for action in strokes) for name in FIELDS}
        counts[key] = {name: int(phases[name]) for name in count_fields}
        summary[key] = dict(
            canvas=row["canvas"], init_s=row["engine_init_s"], init_peak_rss_mib=row["engine_init_peak_rss_mib"],
            painting_s=sum(action["wall_s"] for action in row["actions"]),
            painting_peak_rss_mib=row["painting_peak_rss_mib"], final_peak_rss_mib=row["peak_rss_mib"],
            stroke_wall_s={action["action"]: action["wall_s"] for action in strokes},
            solve_s=phases["solve_s"], route_s=phases["route_s"],
            native_storage_last_stroke=strokes[-1]["requested_native_storage"],
        )
    report = dict(
        scope="Three original 576-pixel flat strokes and their setup loads at native material pitch with resting leveling off."
              if whole["through_action"] == 9 else "Bounded Counterweight opening with resting leveling off.",
        limitations="The figures describe this opening replay. Each geometry was profiled once in a separate process.",
        native_id=whole["native_id"], through_action=whole["through_action"], comparison_crop=ROI,
        material_pitch_um=whole["material_pitch_um"],
        same_common_area=whole["same_area_output"] == top["same_area_output"],
        same_aggregate_material=whole["stats"] == top["stats"],
        exact_pressure_operation_counts=(
            whole["through_action"] == top["through_action"]
            and all(a["pressure_phases"][name] == b["pressure_phases"][name]
                    for a, b in zip(whole["actions"], top["actions"]) for name in count_fields)
        ),
        pressure_operation_counts=counts, readouts=summary,
    )
    write_report(output / "comparison.json", report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, help="original Counterweight - Stroke Record.zip")
    parser.add_argument("--output", type=Path, default=EVIDENCE / "native-scaling", help="receipt directory")
    parser.add_argument("--deadline", type=float, default=150, help="wall seconds allowed for each geometry")
    parser.add_argument("--through", type=int, default=9, help="last original action to replay, inclusive")
    parser.add_argument("--worker", nargs=2, metavar=("MODE", "TEMP"), help=argparse.SUPPRESS)
    args = parser.parse_args()
    if not 3 <= args.through <= 9 or not math.isfinite(args.deadline) or args.deadline <= 0:
        parser.error("choose an action from 3 to 9 and a positive deadline")
    args.output.mkdir(parents=True, exist_ok=True)
    if args.worker is not None:
        mode, work = args.worker
        measure(args.archive, Path(work), args.output, mode, args.through)
        return
    (args.output / "comparison.json").unlink(missing_ok=True)
    with tempfile.TemporaryDirectory(prefix="bristle-native-scaling-") as work:
        for mode in ("whole", "top"):
            receipt = args.output / (mode + ".json")
            receipt.unlink(missing_ok=True)
            try:
                subprocess.run([sys.executable, __file__, args.archive, "--output", args.output,
                                "--through", str(args.through), "--worker", mode, work],
                               check=True, timeout=args.deadline)
            except subprocess.TimeoutExpired:
                partial = json.loads(receipt.read_text()) if receipt.exists() else dict(mode=mode)
                partial.update(status="timed_out", deadline_s=args.deadline)
                write_report(receipt, partial)
                raise SystemExit(f"{mode} reached its deadline at action {partial.get('in_progress', 'setup')}")
    summary = compare(args.output)
    if not all(summary[name] for name in ("same_common_area", "same_aggregate_material", "exact_pressure_operation_counts")):
        raise SystemExit("a paint, appearance or pressure difference invalidates the matched-window comparison")


if __name__ == "__main__":
    main()
