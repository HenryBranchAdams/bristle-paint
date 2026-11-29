"""Compare render profiles on identical native states from the visual evaluation suite."""

import argparse
from dataclasses import replace
from pathlib import Path
import json
import os
import subprocess
import sys
from time import perf_counter

import numpy as np
from PIL import Image

import evaluate as ev
from native_surface import decode, encode
from performance_cases import summary
from relief_replay import write_archive
from visual_cases import prepare_side, render

VIEWER = ev.ROOT / "integrations/web-viewer"
CASES = ("visual-cutbank", "visual-tools")
STUDIO = "studio-v2"
SWEEP = ((8, 225, 39), (10, 233, 42), (12, 240.4, 46), (14, 247, 49), (16, 255, 52))


def frozen_replay(directory, state):
    layout, stamp = state.layout, state.stamp

    def record(writer):
        ground = {}
        if getattr(state, "ground", None) is not None:
            ground["ground_f32le"] = writer.ground(state.ground)
        if getattr(state, "restored_ground", None) is not None:
            ground["restored_ground_f32le"] = writer.ground(state.restored_ground)
        writer.frame(state.rgb, state.height, dict(
            revision=stamp.revision, native_ms=stamp.native_ms, local_ms=0, phase="start",
        ))
        return dict(source=dict(engine=layout.engine, kernel=layout.kernel,
                                history=dict(end_revision_id=stamp.digest)),
                    source_canvas_wh=list(layout.canvas), capture_xywh=list(layout.capture),
                    view_xywh=list(layout.view), revision=stamp.revision, datum_um=layout.datum_um,
                    pitch_um=layout.pitch_um, start_time_ms=stamp.native_ms, interval_ms=100, **ground)

    write_archive(directory, layout.canvas, record)
    frame = json.loads((directory / "manifest.json").read_bytes())["frames"][0]
    if (frame["albedo_sha256"], frame["surface_sha256"]) != (ev.sha(state.rgb), ev.sha(state.height)):
        raise ValueError("FFrames capture changed native color or height")


def rgb(path):
    with Image.open(path) as image:
        return np.asarray(image.convert("RGB"))


def difference(first, second):
    delta = np.abs(rgb(first).astype(np.int16) - rgb(second))
    return dict(changed_pixels=int(np.count_nonzero(delta.max(axis=2))),
                mean_abs_channel=float(delta.mean()), max_channel=int(delta.max()))


def inspect_sweep(path, report):
    probe = json.loads(subprocess.check_output([
        "ffprobe", "-v", "error", "-select_streams", "v:0", "-of", "json",
        "-show_entries", "stream=codec_name,width,height,avg_frame_rate,pix_fmt,color_range,color_space,color_transfer,color_primaries",
        path,
    ]))["streams"][0]
    width, height = report["size"]
    if (probe["codec_name"], probe["width"], probe["height"], probe["avg_frame_rate"]) != (
            "h264", width, height, "12/1"):
        raise ValueError("unexpected sweep encoding")
    decoded = subprocess.check_output([
        "ffmpeg", "-v", "error", "-i", path, "-map", "0:v:0", "-f", "rawvideo", "-pix_fmt", "rgb24", "-",
    ])
    pixels = np.frombuffer(decoded, dtype=np.uint8).reshape(-1, height, width, 3)
    if len(pixels) != report["frames"] or len(pixels) < 2 or np.array_equal(pixels[0], pixels[-1]):
        raise ValueError("incomplete moving sweep")
    steps = [
        float(np.abs(after.astype(np.int16) - before).mean())
        for before, after in zip(pixels[:-1], pixels[1:])
    ]
    return dict(stream=probe, decoded_sha256=ev.sha(decoded), mean_adjacent_frame_delta=summary(steps))


def fframes(args, directory, tag):
    started = perf_counter()
    with (directory / f"{tag}.stderr").open("wb") as log:
        result = subprocess.check_output([sys.executable, ev.ROOT / "paint.py", "relief-replay", *args],
                                         stderr=log, cwd=ev.ROOT, timeout=240)
    elapsed = perf_counter() - started
    return dict(json.loads(result), wall_s=elapsed, output_sha256=ev.sha(Path(args[2]).read_bytes()))


def study(output, native, *, browser_only=False):
    output.mkdir()
    catalog_bytes = (VIEWER / "src/render-profiles.json").read_bytes()
    catalog = json.loads(catalog_bytes)
    candidate = ev.read_receipt(native)
    records = {case["id"]: case for case in candidate["cases"] if case["status"] == "pass"}
    jobs, saved = [], {}
    for case in CASES:
        record = records[case]
        rev = record["workload"]["revisions"][-1]
        wire = native / case / f"{rev}.brsl"
        for path in (wire, wire.with_suffix(".zip")):
            if ev.sha(path.read_bytes()) != record["artifacts"][path.name]:
                raise ValueError(f"mismatched capture artifact {path.name}")
        case_dir = output / case
        case_dir.mkdir()
        state, provenance = prepare_side(wire, record, rev, case_dir / "native", output)
        altered = replace(state, layout=replace(state.layout, epoch="studio-replacement-v1"),
                          ground=None, restored_ground=None)
        replacement = case_dir / "replacement.brsl"
        replacement.write_bytes(encode(altered))
        bundle = case_dir / "native-replay"
        frozen_replay(bundle, state)
        saved[case] = dict(provenance, revision=rev, revision_id=state.stamp.digest,
                           rgb_sha256=ev.sha(state.rgb), height_sha256=ev.sha(state.height))
        width, height = state.layout.canvas
        x, y, w, h = record["workload"]["detail_xywh"]
        detail = dict(tilt=12, azimuth=318, zoom=0.85 * min(width / w, height / h),
                      aim=[x + w / 2, y + h / 2])
        overview = dict(tilt=8, azimuth=318, zoom=1)
        for profile in catalog["profiles"]:
            for name, camera in (("overview", overview), ("detail", detail)):
                stem = f"{profile['id']}-{name}"
                job = dict(wire=str(wire), png=str(case_dir / f"web-{stem}.png"),
                           appearance=profile["id"], camera=camera, flat=False)
                if name == "overview" and profile["id"] in ("current-v1", STUDIO, "motion-v1"):
                    job["replacement"] = str(replacement)
                jobs.append(job)
        for idx, (tilt, azimuth, elevation) in enumerate(SWEEP):
            jobs.append(dict(wire=str(wire), png=str(case_dir / f"web-sweep-{idx}.png"),
                             appearance=STUDIO, camera={**detail, "tilt": tilt}, flat=False,
                             light={"azimuth": azimuth, "elevation": elevation}))
        for tag, profile, flat in (("neutral-relight", "neutral-v1", False), ("rake-flat", "raking-v1", True)):
            jobs.append(dict(wire=str(wire), png=str(case_dir / f"web-{tag}.png"), appearance=profile,
                             camera=detail, flat=flat, light={"azimuth": 115, "elevation": 55} if not flat else None))

        if not browser_only:
            reports = {}
            for profile in catalog["profiles"]:
                for label, rect, tilt in (("overview", [0, 0, width, height], 0), ("detail", [x, y, w, h], 12)):
                    tag = f"fframes-{profile['id']}-{label}"
                    reports[tag] = fframes(["still", bundle, case_dir / f"{tag}.png", "--cpu",
                                            "--profile", profile["id"], "--crop", *map(str, rect),
                                            "--long-edge", "480", "--tilt", str(tilt), "--camera-azimuth", "318"],
                                           case_dir, tag)
            for tag, opts in (("fframes-neutral-relight", ["--profile", "neutral-v1", "--light", "115", "55"]),
                              ("fframes-rake-flat", ["--profile", "raking-v1", "--flat"])):
                reports[tag] = fframes(["still", bundle, case_dir / f"{tag}.png", "--cpu", *opts,
                                        "--crop", *map(str, [x, y, w, h]), "--long-edge", "480",
                                        "--tilt", "12", "--camera-azimuth", "318"], case_dir, tag)
            tag = "fframes-neutral-native-flat"
            reports[tag] = fframes(["still", bundle, case_dir / f"{tag}.png", "--cpu",
                                    "--profile", "neutral-v1", "--flat"], case_dir, tag)
            tag = "fframes-studio-sweep"
            reports[tag] = fframes(["render", bundle, case_dir / f"{tag}.mp4", "--cpu",
                                    "--profile", STUDIO, "--crop", *map(str, [x, y, w, h]),
                                    "--long-edge", "384", "--camera-azimuth", "318",
                                    "--tilt", "8", "--tilt-to", "16", "--light", "225", "39",
                                    "--light-to", "255", "52", "--fps", "12", "--hold", "1"],
                                   case_dir, tag)
            for report in reports.values():
                if report["appearance_catalog_sha256"] != ev.sha(catalog_bytes):
                    raise ValueError("FFrames used a different render profile catalog")
            reports[tag]["decoded"] = inspect_sweep(case_dir / f"{tag}.mp4", reports[tag])
            ev.save(case_dir / "fframes.json", reports)

    browser = render(VIEWER, jobs, output, "browser-jobs")
    if browser["appearanceCatalogSha256"] != ev.sha(catalog_bytes):
        raise ValueError("browser used a different render profile catalog")
    for result in browser["results"]:
        result["image"] = os.path.relpath(result["image"], output)
        identity = result["native"]
        expected = saved[Path(result["image"]).parent.name]
        if [identity["rgb"], identity["height"], identity["history"], identity["rev"]] != [
                expected["rgb_sha256"], expected["height_sha256"], expected["revision_id"], expected["revision"]]:
            raise ValueError("browser rendered a different native state")
        result["sync_render_ms"] = summary(result.pop("samplesMs"))
    ev.save(output / "browser.json", browser)
    checks = {}
    for case in CASES:
        path = output / case
        checks[case] = {}
        for backend in ("web",) if browser_only else ("web", "fframes"):
            neutral = difference(path / f"{backend}-neutral-v1-detail.png", path / f"{backend}-neutral-relight.png")
            flat = difference(path / f"{backend}-raking-v1-detail.png", path / f"{backend}-rake-flat.png")
            studio = difference(path / f"{backend}-current-v1-detail.png", path / f"{backend}-{STUDIO}-detail.png")
            if neutral["changed_pixels"] or not flat["changed_pixels"] or not studio["changed_pixels"]:
                raise ValueError(f"inoperative render control for {case}/{backend}")
            checks[case][backend] = dict(neutral_relight=neutral, flatten_rake=flat, studio_delta=studio)
        if not browser_only:
            checks[case]["fframes"]["native_neutral_flat"] = difference(
                path / "native.overview.png", path / "fframes-neutral-native-flat.png")
        checks[case]["web"]["successive_sweep"] = [
            difference(path / f"web-sweep-{i-1}.png", path / f"web-sweep-{i}.png")
            for i in range(1, len(SWEEP))
        ]
    ev.save(output / "result.json", dict(review="engineering inspection, independent review pending",
                                        capture_commit=candidate["commit"], catalog_sha256=ev.sha(catalog_bytes),
                                        profiles=catalog, native=saved, checks=checks))
    print(f"Studio evidence and controls: {output}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("native", type=Path, help="visual evaluation run with visual-cutbank and visual-tools")
    parser.add_argument("output", type=Path)
    parser.add_argument("--browser-only", action="store_true")
    args = parser.parse_args()
    study(args.output.resolve(), args.native.resolve(), browser_only=args.browser_only)
