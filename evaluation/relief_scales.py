"""Inspect one fixed paint sample across delivery scales using the existing visual captures."""

import argparse
import json
from pathlib import Path

import numpy as np

import evaluate as ev
from performance_cases import summary
from studio_lighting import difference, fframes, frozen_replay, inspect_sweep, rgb
from visual_cases import prepare_side

CASES = ("visual-cutbank", "visual-tools", "visual-sound")


def run(native, output, *, cpu_only=False):
    output.mkdir()
    receipt = ev.read_receipt(native)
    cases = {case["id"]: case for case in receipt["cases"] if case["status"] == "pass"}
    results = {}
    for name in CASES:
        record = cases[name]
        rev = record["workload"]["revisions"][-1]
        wire = native / name / f"{rev}.brsl"
        for file in (wire, wire.with_suffix(".zip")):
            if ev.sha(file.read_bytes()) != record["artifacts"][file.name]:
                raise ValueError(f"capture provenance mismatch: {file}")
        folder = output / name
        folder.mkdir()
        state, details = prepare_side(wire, record, rev, folder / "native", output)
        bundle = folder / "capture"
        frozen_replay(bundle, state)
        x, y, w, h = record["workload"]["detail_xywh"]
        rect = [x, y, w, h]
        args = ["--crop", *map(str, rect)]
        lit = ["--profile", "current-v1", "--tilt", "12", "--camera-azimuth", "318", "--light", "240.4", "46"]
        views = {}

        def still(tag, extra):
            return fframes(["still", bundle, folder / f"{tag}.png", *extra], folder, tag)

        views["exact-crop"] = still("exact-crop", [
            "--profile", "neutral-v1", "--output-profile", "native-grid-v1", *args])
        cells = np.frombuffer(state.rgb, dtype=np.uint8).reshape(state.layout.canvas[1], state.layout.canvas[0], 3)
        if not np.array_equal(cells[y:y + h, x:x + w], rgb(folder / "exact-crop.png")):
            raise ValueError("native output reinterpreted crop registration")
        views["overview"] = still("overview", [
            "--cpu", "--long-edge", "420", "--output-profile", "srgb-still-v1"])
        for factor in (1, 2, 4):
            tag = f"crop-{factor}x"
            views[tag] = still(tag, ["--cpu", *args, *lit, "--output-profile", "srgb-still-v1",
                                     "--long-edge", str(max(w, h) * factor)])
            if views[tag]["size"] != [w * factor, h * factor]:
                raise ValueError("output scale confused with native crop")
        # Compare a registered crop against the same pixel rectangle of a full neutral view.
        neutral = ["--cpu", "--profile", "neutral-v1", "--flat"]
        views["full-neutral"] = still("full-neutral", neutral)
        views["crop-neutral"] = still("crop-neutral", [*neutral, *args])
        full = rgb(folder / "full-neutral.png")[y:y + h, x:x + w]
        cropped = rgb(folder / "crop-neutral.png")
        delta = np.abs(full.astype(np.int16) - cropped)
        views["neutral_crop_delta"] = dict(changed_sites=int(np.count_nonzero(delta.max(axis=2))),
                                           mean_abs_code=float(delta.mean()), max_code=int(delta.max()))
        if name != "visual-tools":
            views["delivery"] = still("delivery", ["--cpu", "--long-edge", "2160",
                                                     "--output-profile", "srgb-still-v1"])
        # Upload and renderer costs remain in the public CLI time.
        for backend, switch in (("cpu", ["--cpu"]), ("automatic", [])):
            if backend == "automatic" and cpu_only:
                continue
            repeats = [still(f"{backend}-4x-{i}", [*switch, *args, *lit, "--long-edge", str(4 * max(w, h))])
                       for i in range(3)]
            if len({(r["renderer"], r["output_sha256"]) for r in repeats}) != 1:
                raise ValueError("unstable repeated still on one backend")
            views[f"{backend}-timing"] = dict(repeats=repeats, cli_wall_s=summary([r["wall_s"] for r in repeats]))

        if not cpu_only:
            views["cpu_automatic_4x_delta"] = difference(folder / "cpu-4x-0.png", folder / "automatic-4x-0.png")

        tag = "moving-rake"
        sweep_path = folder / f"{tag}.mp4"
        report = fframes(["render", bundle, sweep_path, "--cpu", *args, "--profile", "current-v1",
                          "--long-edge", str(4 * max(w, h)), "--camera-azimuth", "318",
                          "--tilt", "8", "--tilt-to", "16", "--light", "225", "39",
                          "--light-to", "255", "52", "--fps", "12", "--hold", "1"],
                         folder, tag)
        report["decode"] = inspect_sweep(sweep_path, report)
        catalog_hash = ev.sha((ev.ROOT / "integrations/web-viewer/src/render-profiles.json").read_bytes())
        for view in [report, *(v for v in views.values() if "appearance" in v),
                     *(r for v in views.values() for r in v.get("repeats", []))]:
            if view["registration"]["pitch_um"] != state.layout.pitch_um or view["appearance_catalog_sha256"] != catalog_hash:
                raise ValueError("renderer changed native scale or appearance catalog")
        results[name] = dict(revision=rev, revision_id=state.stamp.digest,
                             native_rgb=ev.sha(state.rgb), native_height=ev.sha(state.height),
                             registration=details, views=views, sweep=report)
    ev.save(output / "result.json", dict(
        native_receipt_sha256=ev.sha((native / "result.json").read_bytes()),
        review="local engineering inspection; human review pending",
        timing="wall time from fresh public CLI through PNG or MP4 writing on shared host",
        cases=results,
    ))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("native", type=Path, help="run of the visual-corpus selector")
    parser.add_argument("output", type=Path)
    parser.add_argument("--cpu-only", action="store_true")
    args = parser.parse_args()
    run(args.native.resolve(), args.output.resolve(), cpu_only=args.cpu_only)
