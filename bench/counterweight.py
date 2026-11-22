"""Time the final Counterweight passage on identical accumulated paint."""
import argparse
import base64
from contextlib import ExitStack, contextmanager
import ctypes as ct
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import resource
import signal
import sys
import tempfile
import time
from unittest.mock import patch
import zipfile

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))
import engine
from measurement import paint_summary

EVIDENCE = ROOT / "outputs/paint-physics/evidence/counterweight"
GESTURE_SHA = "f86187f0de8b5e43a84f837368a7f41363273cb408b777ee8b1420effa13ad1f"
PASSAGE = (466, 487)  # 1-based, inclusive action numbers. The first action is a 12 s wait.
ROI = (1310, 535, 450, 260)
CROP = (1240, 420, 580, 600)

ACTIVATE = r"""
extern "C" size_t bp_level_existing(Engine *engine) {
    auto &flow = engine->ridge;
    flow.time = engine->time;
    size_t cells = 0;
    for (int y = 0; y < engine->h; ++y) {
        for (int x = 0; x < engine->w; ++x) {
            const auto &c = engine->canvas[flow.index(x,y)];
            if (RidgeFlow::available(c.pass, RidgeFlow::upper(c), c.pass_at, flow.time, engine->open_seconds) ||
                RidgeFlow::available(c.exposed, RidgeFlow::lower(c), c.exposed_at, flow.time, engine->open_seconds) ||
                RidgeFlow::available(c.buried, RidgeFlow::undercoat(c), c.buried_at, flow.time, engine->open_seconds)) {
                flow.mark(x,y);
                ++cells;
            }
        }
    }
    return cells;
}
"""


@contextmanager
def benchmark_kernel(timed=False):
    """Use a temporary production build with the requested benchmark entry points."""
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        source = root / "bristle.cpp"
        source.write_text(engine.SOURCE.read_text() + ACTIVATE)
        for header in engine.SOURCE.parent.glob("*.hpp"):
            (root / header.name).symlink_to(header)
        with ExitStack() as stack:
            stack.enter_context(patch.object(engine, "SOURCE", source))
            if timed:
                from leveling_cost import profile
                lib = stack.enter_context(profile((root / "ridge.hpp").read_text()))
            else:
                stack.enter_context(patch.object(engine, "ROOT", root))
                stack.enter_context(patch.object(engine, "_BINDING", None))
                engine.compile_native(root / "bin" / engine.native_name())
                lib = engine.binding()
            lib.bp_level_existing.argtypes = [ct.c_void_p]
            lib.bp_level_existing.restype = ct.c_size_t
            yield


def document(archive, crop):
    with zipfile.ZipFile(archive) as z:
        raw = z.read("gestures.json")
    if hashlib.sha256(raw).hexdigest() != GESTURE_SHA:
        raise ValueError("expected the original Counterweight gesture archive")
    artwork = json.loads(raw)
    oil = json.loads((ROOT / "studies/artist-flat.json").read_text())
    original = artwork["canvas"]
    if original["pixels_per_unit"] != oil["canvas"]["pixels_per_unit"]:
        raise ValueError("the painting and prepared ground must share a material pitch")
    ground = oil["canvas"]["ground_map"]
    heights = np.frombuffer(base64.b64decode(ground["height_um_f32le"]), "<f4")
    heights = heights.reshape(ground["height"], ground["width"])
    x, y, width, height = crop or (0, 0, original["width"], original["height"])
    sampled = heights[np.ix_(np.arange(y, y + height) % ground["height"],
                             np.arange(x, x + width) % ground["width"])]
    ground.update(width=width, height=height, height_um_f32le=base64.b64encode(sampled.tobytes()).decode())
    oil["canvas"].update(width=width, height=height, paper=original["paper"])
    oil.update(seed=artwork["seed"], brushes=artwork["brushes"], open_seconds=artwork["open_seconds"])
    settings = engine.config_of(oil)["leveling"]
    del oil["leveling"]
    actions = artwork["actions"]
    for action in actions:
        for pose in action.get("points", ()):
            pose[1] -= x
            pose[2] -= y
    roi = [ROI[0] - x, ROI[1] - y, *ROI[2:]]
    return oil, actions, settings, roi


def peak_mib():
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return peak / (2**20 if sys.platform == "darwin" else 2**10)


def snapshot(paint, roi, output):
    started = time.perf_counter()
    rgb = paint.pixels(roi)
    planes = {name: hashlib.sha256(paint.surface(name, roi)).hexdigest()
              for name in ("amount", "mobile", "bound", "free_surface_um")}
    values = paint_summary(paint, roi)
    seconds = time.perf_counter() - started
    Image.frombytes("RGB", rgb[:2], rgb[2]).save(output)
    return dict(rgb_sha256=hashlib.sha256(rgb[2]).hexdigest(), fields=planes,
                paint_summary=values, inspection_s=seconds, peak_mib=peak_mib())


def write_report(output, values):
    temp = output.with_suffix(".tmp")
    temp.write_text(json.dumps(values, indent=2) + "\n")
    temp.replace(output)


def apply_stroke_range(paint, actions, first, last, report=None, output=None, *, progress=False):
    totals = {op: 0. for op in ("stroke", "wait", "load")}
    for revision in range(first, last + 1):
        action = actions[revision - 1]
        op = action["op"]
        if report is not None and op in ("stroke", "wait"):
            report["in_progress"] = {"revision": revision, "op": op}
            write_report(output, report)
        start = time.perf_counter()
        paint.apply(action)
        elapsed = time.perf_counter() - start
        totals[op] += elapsed
        if report is not None:
            report["actions"].append(dict(revision=revision, op=op, wall_s=elapsed, peak_mib=peak_mib()))
        if progress and revision % 50 == 0:
            print(f"Replayed through action {revision} of {last}, peak {peak_mib():.1f} MiB", flush=True)
    return totals


def run_arm(paint, actions, first, last, roi, settings, timeout, output, timed=False):
    name = "resting" if settings is not None else "fast"
    receipt = output / (name + ".json")
    image = output / (name + ".png")
    receipt.unlink(missing_ok=True)
    image.unlink(missing_ok=True)
    pid = os.fork()
    if pid == 0:
        try:
            record = dict(mode=name, result="running", actions=[])
            if settings is not None:
                begin = time.perf_counter()
                lib = paint.lib
                if not lib.bp_enable_leveling(paint.handle, settings["capillary_rate"], settings["yield_threshold"]):
                    raise MemoryError("resting grid allocation failed")
                lib.bp_ridge_options(paint.handle, settings.get("depth_to_length", 0.),
                                     settings.get("step_control") == "face_mobility",
                                     settings.get("timestep_fraction", 1.))
                record["initial_wet_sites"] = int(lib.bp_level_existing(paint.handle))
                record["activation_s"] = time.perf_counter() - begin
                paint.config["leveling"] = settings
            record["totals_s"] = apply_stroke_range(paint, actions, first, last, record, receipt)
            if timed and settings is not None:
                from leveling_cost import FIELDS
                values = np.zeros(len(FIELDS))
                paint.lib.profile_ridge(paint.handle, values)
                record["resting_phases"] = dict(zip(FIELDS, values.tolist()))
            record.pop("in_progress", None)
            record["end"] = snapshot(paint, roi, image)
            record["stats"] = paint.stats()
            record["result"] = "complete"
            write_report(receipt, record)
        except BaseException:
            import traceback
            traceback.print_exc()
            os._exit(1)
        os._exit(0)
    deadline = time.perf_counter() + timeout
    running = True
    try:
        while True:
            waited, status = os.waitpid(pid, os.WNOHANG)
            if waited:
                running = False
                if status:
                    raise RuntimeError(f"{name} benchmark failed with status {status}")
                break
            if time.perf_counter() >= deadline:
                os.kill(pid, signal.SIGKILL)
                os.waitpid(pid, 0)
                running = False
                partial = json.loads(receipt.read_text()) if receipt.is_file() else dict(mode=name, actions=[])
                partial.update(result="timed out", deadline_wall_s=timeout)
                write_report(receipt, partial)
                break
            time.sleep(.05)
    finally:
        if running:
            os.kill(pid, signal.SIGKILL)
            os.waitpid(pid, 0)
    print(f"{name}: {json.loads(receipt.read_text())['result']}", flush=True)


def make_plate(source, output):
    artwork = Image.open(source).convert("RGB")
    scale = 0.16
    artwork = artwork.resize((round(artwork.width * scale), round(artwork.height * scale)), Image.Resampling.LANCZOS)
    canvas = Image.new("RGB", (artwork.width + 482, 585), "white")
    draw = ImageDraw.Draw(canvas)
    draw.text((9, 6), "Counterweight (archived painting)", fill="black")
    canvas.paste(artwork, (9, 24))
    x, y, width, height = ROI
    draw.rectangle((9 + round(x * scale), 24 + round(y * scale),
                    9 + round((x + width) * scale), 24 + round((y + height) * scale)),
                   outline="#fff5d6", width=2)
    left = artwork.width + 23
    for title, key, y in (("Replayed underpaint before the final passage", "prefix", 6),
                          ("Same site after the final passage, fast mode", "fast", 295)):
        draw.text((left, y), title, fill="black")
        with Image.open(output / (key + ".png")) as crop:
            canvas.paste(crop, (left, y + 18))
    canvas.save(output / "painting-context.png")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, help="Counterweight - Stroke Record.zip")
    parser.add_argument("--output", type=Path, help="folder for images and receipts")
    parser.add_argument("--whole", action="store_true", help="replay the full 2400 × 2400 canvas")
    parser.add_argument("--current-oil", action="store_true", help="use the saved local tip transfer and fast pressure solve")
    parser.add_argument("--first", type=int, default=PASSAGE[0])
    parser.add_argument("--last", type=int, default=PASSAGE[1])
    parser.add_argument("--deadline", type=float, default=75., help="wall seconds allowed in each arm after the prefix")
    parser.add_argument("--profile-wait", type=float, metavar="SECONDS",
                        help="profile a short wait from the chosen branch boundary instead of playing the passage")
    parser.add_argument("--source-image", type=Path, help="original Counterweight PNG for the context plate")
    args = parser.parse_args()
    if not PASSAGE[0] <= args.first <= args.last <= PASSAGE[1] or not math.isfinite(args.deadline) or args.deadline <= 0:
        parser.error("select a valid action range in the final passage and a positive deadline")
    timed = args.profile_wait is not None
    if timed and (not math.isfinite(args.profile_wait) or args.profile_wait <= 0):
        parser.error("the profiled wait duration must be positive")
    output = args.output or (EVIDENCE / "profile" if timed else EVIDENCE)
    output.mkdir(parents=True, exist_ok=True)
    crop = None if args.whole else CROP
    spec, actions, settings, roi = document(args.archive, crop)
    if args.current_oil:
        spec["canvas"]["ground_map"]["tip_transfer"] = "local_relief"
        spec["wet_rework"]["pressure_solver"] = "fast"
    last = args.last
    if timed:
        actions[args.first - 1] = {"op": "wait", "seconds": args.profile_wait}
        last = args.first
    print(f"Replaying {args.first - 1} actions on a {spec['canvas']['width']} × {spec['canvas']['height']} canvas", flush=True)
    with benchmark_kernel(timed), engine.Engine(spec) as paint:
        prefix = apply_stroke_range(paint, actions, 1, args.first - 1, progress=args.whole)
        start = snapshot(paint, roi, output / "prefix.png")
        write_report(output / "prefix.json", dict(gesture_sha256=GESTURE_SHA, native_id=engine.NATIVE_ID,
                     platform=platform.platform(), revision=args.first - 1, last_action=last,
                     profile_wait_seconds=args.profile_wait,
                     tip_transfer=spec["canvas"]["ground_map"].get("tip_transfer"),
                     pressure_solver=spec["wet_rework"].get("pressure_solver"),
                     settings=settings, crop=crop, roi=ROI, prefix_s=prefix, start=start))
        print(f"Completed common prefix through action {args.first - 1}", flush=True)
        run_arm(paint, actions, args.first, last, roi, None, args.deadline, output)
        run_arm(paint, actions, args.first, last, roi, settings, args.deadline, output, timed=timed)
    if args.source_image and not timed and (output / "fast.png").is_file():
        make_plate(args.source_image, output)


if __name__ == "__main__":
    main()
