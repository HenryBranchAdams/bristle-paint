"""Compare pressure-receiver implementations on overlapping and broad strokes."""
import argparse
from collections import Counter
from contextlib import ExitStack
import hashlib
import io
import json
import math
import os
from pathlib import Path
import platform
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch
from zipfile import ZipFile

from PIL import Image

from counterweight import EVIDENCE, GESTURE_SHA, ROOT, write_report
from counterweight_pressure import wide_fixture
from leveling_cost import dense
import engine
from material_grid import regrid

BASELINE = "2b976f53ead3aeb1300d70a8d3234a0a630235e5"
MATERIAL_FIELDS = ("amount", "mobile", "bound", "tracer", "mobile_tracer", "free_surface_um",
                   "buried", "buried_tracer", "bound_tracer", "firm_surface_um")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def cli(root, *args):
    return subprocess.check_output([sys.executable, root / "paint.py", *args], text=True)


def snapshot(brush, crop):
    stats = brush.stats()
    layers = brush.layers(crop)
    fields = MATERIAL_FIELDS + (("ridge_pressure",) if "leveling" in brush.config else ())
    planes = {name: brush.surface(name) for name in fields}
    area = 1 / brush.pixels_per_unit**2
    return dict(
        decoded_rgb_sha256=sha(brush.pixels()[2]),
        material_sha256={name: sha(plane) for name, plane in planes.items()},
        integrated_depth={name: math.fsum(planes[name]) * area
                          for name in ("amount", "mobile", "bound", "tracer")},
        ordered_layer_sha256={name: sha(values) for name, values in layers.items()},
        layer_kinds=dict(sorted(Counter(layers["layer_kind"]).items())),
        statistics_sha256=sha(engine.encode(stats).encode()),
        time_seconds=stats["time_seconds"],
        balance_error=stats["balance_error"],
        displacement=stats["last_stroke"]["displaced_volume"],
        displaced_donor=stats["last_stroke"]["displaced_donor"],
    )


def decoded_png(data):
    with Image.open(io.BytesIO(data)) as image:
        return sha(image.convert("RGB").tobytes())


def public_outputs(root, case, doc, crop, work):
    study, png, bundle = (work / (case + extension) for extension in (".json", ".png", ".zip"))
    study.write_text(engine.encode(doc))
    cli(root, "render", study, png)
    cli(root, "measure", study, bundle, "--layers", "--crop", *map(str, crop))
    with ZipFile(bundle) as archive:
        files = {name: archive.read(name) for name in archive.namelist()}
    metadata = json.loads(files.pop("metadata.json"))
    for source_identity in ("kernel", "engine", "revision_id"):
        metadata.pop(source_identity)
    return dict(
        render_decoded_rgb_sha256=decoded_png(png.read_bytes()),
        measure_decoded_rgb_sha256=decoded_png(files.pop("appearance.png")),
        measure_arrays_sha256={name: sha(data) for name, data in sorted(files.items())},
        measure_metadata_sha256=sha(engine.encode(metadata).encode()),
    )


def bind(root, native_id):
    active = root / "engine"
    with patch.multiple(engine, ROOT=active, SOURCE=active / "src" / "bristle.cpp",
                        NATIVE_ID=native_id, _BINDING=None):
        return engine.binding()


def brush_context(stack, library, doc, crop):
    with patch.object(engine, "_BINDING", library):
        brush = stack.enter_context(engine.Engine(doc))
    brush.record_layers(crop)
    return brush


def layered():
    doc = dense()
    doc["open_seconds"] = .65
    blue, left, reverse, turn = doc["actions"]
    reverse["points"] = [[0, 182, 96, .38, -90], [35, 170, 95, .8, -90],
                         [210, 90, 93, .78, -75], [250, 78, 93, 0, -75]]
    turn["points"] = [[0, 79, 98, .34, 15], [28, 94, 95, .76, 30],
                      [180, 133, 91, .82, 85], [215, 161, 92, 0, 115]]
    red = dict(blue, color="#b4412b", tracer=0, amount=.72)
    green = dict(blue, color="#588955", tracer=0, amount=.50)
    doc["actions"] = [blue, left, dict(op="wait", seconds=.14), red, reverse,
                      dict(op="wait", seconds=.19), green, turn, dict(op="wait", seconds=.33)]
    return doc


def check_case(name, doc, crop, roots, libraries, work):
    results = {}
    for key, library in libraries.items():
        with ExitStack() as stack:
            brush = brush_context(stack, library, doc, crop)
            checkpoints = {}
            for revision, action in enumerate(doc["actions"], 1):
                brush.apply(action)
                if action["op"] in ("stroke", "wait"):
                    checkpoints[revision] = snapshot(brush, crop)
        public = public_outputs(roots[key], name + "-" + key, doc, crop, work)
        assert public["render_decoded_rgb_sha256"] == checkpoints[len(doc["actions"])]["decoded_rgb_sha256"]
        results[key] = dict(checkpoints=checkpoints, public=public)
    assert results["before"] == results["after"], name
    checkpoints = results["after"]["checkpoints"]
    assert checkpoints[5]["displacement"] > 0 and checkpoints[8]["displaced_donor"] > 0, name
    kinds = {kind for state in checkpoints.values() for kind in state["layer_kinds"]}
    assert {0, 1, 2, 3} <= kinds, (name, kinds)
    print(f"{name} exact across {len(checkpoints)} revisions and both public commands", flush=True)
    return dict(name=name, canvas=[doc["canvas"]["width"], doc["canvas"]["height"]],
                material_pixels_per_unit=doc["canvas"]["pixels_per_unit"], crop=crop,
                swept_pressure_um=doc["wet_rework"].get("swept_pressure_um"),
                open_seconds=doc["open_seconds"], actions_sha256=sha(engine.encode(doc["actions"]).encode()),
                same_output=results["after"])


def paired(name, doc, crop, libraries, repetitions):
    rows = []
    reference = None
    for repetition in range(repetitions):
        order = ("before", "after") if repetition % 2 == 0 else ("after", "before")
        with ExitStack() as stack:
            brushes = {key: brush_context(stack, libraries[key], doc, crop) for key in order}
            for brush in brushes.values():
                for action in doc["actions"][:-1]:
                    brush.apply(action)
            prefix = {key: snapshot(brush, crop) for key, brush in brushes.items()}
            assert prefix["before"] == prefix["after"], name
            elapsed = {}
            for key in order:
                start = time.perf_counter()
                brushes[key].apply(doc["actions"][-1])
                elapsed[key] = time.perf_counter() - start
            result = {key: snapshot(brush, crop) for key, brush in brushes.items()}
            assert result["before"] == result["after"], name
            if reference is None:
                reference = dict(prefix=prefix["after"], final=result["after"])
            assert reference == dict(prefix=prefix["after"], final=result["after"]), name
            rows.append(dict(order=order, elapsed_s=elapsed))
    medians = {key: statistics.median(row["elapsed_s"][key] for row in rows) for key in libraries}
    print(f"{name} medians {medians['before']:.3f} s and {medians['after']:.3f} s", flush=True)
    return dict(name=name, crop=crop, setup_actions=len(doc["actions"]) - 1,
                timed_stroke_ms=doc["actions"][-1]["points"][-1][0],
                pairs=rows, medians_s=medians, same_output=reference)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--baseline", default=BASELINE, help="commit containing the original receiver")
    parser.add_argument("--output", type=Path, default=EVIDENCE / "pressure")
    parser.add_argument("--pairs", type=int, default=4)
    args = parser.parse_args()
    if args.pairs < 2:
        parser.error("use at least two pairs to time both execution orders")
    compiler = os.environ.get("CXX") or shutil.which("c++")
    report = dict(platform=platform.platform(), compiler=subprocess.check_output(
        [compiler, "--version"], text=True).splitlines()[0], gesture_sha256=GESTURE_SHA,
        baseline_commit=subprocess.check_output(["git", "rev-parse", args.baseline], cwd=ROOT, text=True).strip())
    args.output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="bristle-pressure-receivers-") as folder:
        work = Path(folder)
        roots = {key: work / key for key in ("before", "after")}
        roots["before"].mkdir()
        archive = subprocess.check_output(["git", "archive", report["baseline_commit"], "engine", "paint.py"], cwd=ROOT)
        subprocess.run(["tar", "xf", "-", "-C", roots["before"]], input=archive, check=True)
        shutil.copytree(ROOT / "engine", roots["after"] / "engine",
                        ignore=shutil.ignore_patterns("bin", "__pycache__"))
        shutil.copy2(ROOT / "paint.py", roots["after"] / "paint.py")
        libraries = {}
        for key, root in roots.items():
            build = json.loads(cli(root, "build"))
            native_id = build["id"]
            identity = "import sys; sys.path.insert(0, sys.argv[1]); import engine; print(engine.ENGINE_ID)"
            engine_id = subprocess.check_output([sys.executable, "-c", identity, root / "engine"], text=True).strip()
            report[key] = dict(engine=engine_id, native=native_id)
            libraries[key] = bind(root, native_id)
        assert report["before"]["native"] != report["after"]["native"]
        standard = layered()
        swept = regrid(standard, 2)
        swept["wet_rework"]["swept_pressure_um"] = 50
        report["checks"] = [
            check_case("overlapping-aged-coats", standard, (116, 86, 16, 16), roots, libraries, work),
            check_case("coarser-swept-overlap", swept, (37, 35, 60, 26), roots, libraries, work),
        ]
        write_report(args.output / "receivers-exact.json", report)
        sample = dense()
        sample.pop("leveling")
        timings = [
            paired("dense-turn", sample, (88, 91, 12, 12), libraries, args.pairs),
            paired("counterweight-wide", wide_fixture(args.archive), (153, 165, 12, 12), libraries, args.pairs),
        ]
    report.pop("checks")
    report["timing_scope"] = "Final stroke only. Uninstrumented native builds with independently replayed exact prefixes."
    report["cases"] = timings
    write_report(args.output / "receivers-timing.json", report)


if __name__ == "__main__":
    main()
