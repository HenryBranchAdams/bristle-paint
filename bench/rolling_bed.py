"""Check the contact-bed result and measure scratch space before and after row buffering."""
import argparse
import ctypes as ct
import os
from pathlib import Path
import platform
import shutil
from statistics import median
import subprocess
import sys
import tempfile
from time import perf_counter
from unittest.mock import patch

import numpy as np

from counterweight import EVIDENCE, ROOT, write_report
from counterweight_pressure import replace
from pressure_receivers import layered, sha, snapshot
import engine

BASELINE = "107be69feb38e30ed25558cb97c6a98c8c3b4e14"
EDGE_SHAPES = ((1, 1, 1), (1, 38, 4), (38, 1, 4), (12, 15, 8), (17, 18, 2), (25, 36, 4), (38, 35, 4))
LARGE_SHAPE = (2400, 1000, 4)
PROBE = r"""
extern "C" size_t bp_probe_bed(Engine *e) {
    e->average_bed(1.7f);
    return e->bed_probe_bytes;
}
extern "C" void bp_read_bed(Engine *e, float *out) {
    for (size_t i = 0; i < e->canvas.size(); ++i) out[i] = e->canvas[i].bed;
}
"""


def build(work, name, baseline):
    root = work / name
    root.mkdir()
    if name == "before":
        archive = subprocess.check_output(["git", "archive", baseline, "engine"], cwd=ROOT)
        subprocess.run(["tar", "xf", "-", "-C", root], input=archive, check=True)
    else:
        shutil.copytree(ROOT / "engine", root / "engine", ignore=shutil.ignore_patterns("bin", "__pycache__"))
    native = root / "engine"
    kernel = subprocess.check_output([sys.executable, "-c", "from engine import NATIVE_ID; print(NATIVE_ID)"],
                                     cwd=native, text=True).strip()
    source = native / "src" / "bristle.cpp"
    code = source.read_text()
    method = "    void average_bed(float relief_scale, bool from_firm = false) {"
    code = replace(code, method, "    size_t bed_probe_bytes = 0;\n" + method)
    row = "        std::vector<float> firm_row(from_firm ? w : 0);"
    buffers = ("bed", "firm_row") if name == "before" else ("bed_rows", "columns", "firm_row")
    capacity = " + ".join(buffer + ".capacity()" for buffer in buffers)
    code = replace(code, row, row + f"\n        bed_probe_bytes = ({capacity}) * sizeof(float);")
    source.write_text(code + PROBE)
    with patch.multiple(engine, ROOT=native, SOURCE=source, NATIVE_ID=kernel, _BINDING=None):
        engine.compile_native(native / "bin" / engine.native_name())
        library = engine.binding()
    library.bp_probe_bed.argtypes = [ct.c_void_p]
    library.bp_probe_bed.restype = ct.c_size_t
    library.bp_read_bed.argtypes = [ct.c_void_p, np.ctypeslib.ndpointer(np.float32, flags="C_CONTIGUOUS")]
    library.bp_read_bed.restype = None
    return library, kernel


def open_brush(doc, library):
    with patch.object(engine, "_BINDING", library):
        return engine.Engine(doc)


def ground_doc(shape):
    width, height, pixels_per_unit = shape
    return dict(format="bristle-paint/2", seed=332,
                canvas=dict(width=width, height=height, pixels_per_unit=pixels_per_unit,
                            paper="#f1e9d9", support="primed_canvas"))


def bed_digest(brush):
    bed = np.empty(brush.width * brush.height, dtype=np.float32)
    brush.lib.bp_read_bed(brush.handle, bed)
    return sha(bed)


def edge_cases(library):
    result = {}
    for shape in EDGE_SHAPES:
        with open_brush(ground_doc(shape), library) as brush:
            result[str(shape)] = bed_digest(brush)
    return result


def painted(library, firm):
    doc = layered()
    doc.pop("leveling")
    ground = doc["canvas"]["ground_map"]
    if firm:
        ground["tuft_surface"] = "firm_at_touchdown"
    else:
        ground.pop("tuft_surface", None)
    crop = (116, 86, 16, 16)
    with open_brush(doc, library) as brush:
        brush.record_layers(crop)
        states = {0: dict(bed=bed_digest(brush), state=snapshot(brush, crop))}
        for revision, action in enumerate(doc["actions"], 1):
            brush.apply(action)
            if action["op"] in ("stroke", "wait"):
                states[revision] = dict(bed=bed_digest(brush), state=snapshot(brush, crop))
    if firm:
        assert len({states[revision]["bed"] for revision in (0, 5, 8)}) == 3
    else:
        assert len({info["bed"] for info in states.values()}) == 1
    assert states[5]["state"]["displacement"] > 0 and states[8]["state"]["displaced_donor"] > 0
    return states


def large(library, name):
    with open_brush(ground_doc(LARGE_SHAPE), library) as brush:
        samples = []
        for _ in range(3):
            begin = perf_counter()
            buffers = brush.lib.bp_probe_bed(brush.handle)
            samples.append(dict(seconds=perf_counter() - begin, buffers_bytes=buffers))
        return dict(build=name, samples=samples, bed_sha256=bed_digest(brush))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", default=BASELINE)
    parser.add_argument("--output", type=Path, default=EVIDENCE / "native-scaling" / "rolling-bed.json")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="bristle-bed-") as temporary:
        modes = ("before", "after")
        builds = {name: build(Path(temporary), name, args.baseline) for name in modes}
        libraries = {name: pair[0] for name, pair in builds.items()}
        edge = {name: edge_cases(library) for name, library in libraries.items()}
        assert edge["before"] == edge["after"]
        painted_cases = {}
        for surface, firm in (("mapped", False), ("firm_at_touchdown", True)):
            comparison = {name: painted(library, firm) for name, library in libraries.items()}
            assert comparison["before"] == comparison["after"], surface
            painted_cases[surface] = comparison["after"]
            print(f"{surface} exact at {len(comparison['after'])} checkpoints", flush=True)
        timings = [large(libraries[name], name) for name in ("before", "after", "after", "before")]
        assert len({row["bed_sha256"] for row in timings}) == 1
    times = {name: median(sample["seconds"] for row in timings if row["build"] == name
                          for sample in row["samples"]) for name in modes}
    compiler = os.environ.get("CXX") or shutil.which("c++")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    write_report(args.output, dict(
        baseline_commit=args.baseline, kernels={name: pair[1] for name, pair in builds.items()},
        platform=platform.platform(), compiler=subprocess.check_output([compiler, "--version"], text=True).splitlines()[0],
        equal_edge_bed_digests=edge["after"], equal_paint_checkpoints=painted_cases,
        timing_scope="Contact bed calculation alone on an empty primed canvas after engine setup.",
        timing_canvas_wh_pixels_per_unit=LARGE_SHAPE, timings=timings, median_seconds=times,
    ))
    print(f"Bed calculation medians {times['before']*1e3:.2f} and {times['after']*1e3:.2f} ms", flush=True)


if __name__ == "__main__":
    main()
