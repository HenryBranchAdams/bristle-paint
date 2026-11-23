"""Isolate FFrames camera and light changes on fixed native paint before video encoding."""

import argparse
from pathlib import Path

import numpy as np
from PIL import Image

import evaluate as ev
from performance_cases import summary
from studio_lighting import fframes, frozen_replay, rgb
from visual_cases import prepare_side

CASES = ("visual-sound", "visual-tools")
CODES = np.arange(256, dtype=np.float64) / 255
LINEAR = np.where(CODES <= .04045, CODES / 12.92, ((CODES + .055) / 1.055) ** 2.4)


def reduce2(image):
    h, w, _ = image.shape
    area = LINEAR[image].reshape(h // 2, 2, w // 2, 2, 3).mean(axis=(1, 3))
    codes = np.where(area <= .0031308, 12.92 * area, 1.055 * area ** (1 / 2.4) - .055)
    return np.rint(255 * codes).astype(np.uint8)


def midpoint_residual(images):
    """Use uncompressed sRGB code values and omit the outer eighth on each edge."""
    frames = np.asarray(images, dtype=np.float32)
    dy, dx = (n // 8 for n in frames.shape[1:3])
    frames = frames[:, dy:frames.shape[1] - dy, dx:frames.shape[2] - dx]
    midpoint = (frames[:-2:2] + frames[2::2]) * .5
    err = np.abs(frames[1:-1:2] - midpoint).max(axis=3)
    step, y, x = np.unravel_index(np.argmax(err), err.shape)
    return dict(
        sample_sites=int(err.size),
        mean_code=float(err.mean()),
        p99_code=float(np.quantile(err, .99)),
        sites_at_least_8=int((err >= 8).sum()),
        sites_at_least_16=int((err >= 16).sum()),
        max_code=float(err.max()),
        peak_location=dict(frame=int(2 * step + 1), xy=[int(x + dx), int(y + dy)]),
    )


def sequence(folder, bundle, registration, motion, *, profile, renderer, oversample=1, flat=False, control=False):
    folder.mkdir()
    photos, receipts = [], []
    rect = registration["crop_in_view_xywh"]
    positions = range(-4, 5, 2 if control else 1)
    edge = 4 * max(rect[2:]) * oversample
    for i, step in enumerate(positions):
        tilt = 12 + .4 * step if motion == "camera" else 12
        az = 240.4 + step if motion == "light" else 240.4
        elevation = 46 + .42 * step if motion == "light" else 46
        tag = f"{i:02d}"
        path = folder / f"{tag}.png"
        options = ["--profile", profile, "--crop", *map(str, rect), "--camera-azimuth", "318",
                   "--tilt", str(tilt), "--light", str(az), str(elevation), "--long-edge", str(edge)]
        if renderer == "cpu":
            options.append("--cpu")
        if flat:
            options.append("--flat")
        receipt = fframes(["still", bundle, path, *options], folder, tag)
        if receipt["renderer"] != renderer:
            raise ValueError(f"{renderer} required for {folder.name}; use --cpu-only without a GPU")
        if receipt["registration"] != registration:
            raise ValueError(f"native registration changed in {folder.name}")
        picture = rgb(path)
        if oversample == 2:
            picture = reduce2(picture)
            Image.fromarray(picture).save(folder / f"{tag}-reduced.png")
        photos.append(picture)
        receipts.append(dict(tilt=tilt, azimuth=az, elevation=elevation, sha256=receipt["output_sha256"],
                             wall_s=receipt["wall_s"]))
    stats = midpoint_residual(photos)
    if profile == "neutral-v1" and motion == "light" and any(not np.array_equal(photos[0], frame) for frame in photos[1:]):
        raise ValueError("neutral image responded to light")
    return dict(profile=profile, renderer=renderer, flat=flat, oversample=oversample,
                output_wh=list(reversed(photos[0].shape[:2])), still_cli_s=summary([r["wall_s"] for r in receipts]),
                frames=receipts, **stats)


def run(native, output, *, cpu_only=False):
    output.mkdir()
    records = {case["id"]: case for case in ev.read_receipt(native)["cases"] if case["status"] == "pass"}
    results = {}
    for name in CASES:
        record = records[name]
        revision = record["workload"]["revisions"][-1]
        wire = native / name / f"{revision}.brsl"
        for artifact in (wire, wire.with_suffix(".zip")):
            if ev.sha(artifact.read_bytes()) != record["artifacts"][artifact.name]:
                raise ValueError(f"capture provenance mismatch: {artifact}")
        folder = output / name
        folder.mkdir()
        state, provenance = prepare_side(wire, record, revision, folder / "native", output)
        bundle = folder / "capture"
        frozen_replay(bundle, state)
        rect = record["workload"]["detail_xywh"]
        x, y, w, h = rect
        view_x, view_y, _, _ = state.layout.view
        registration = dict(crop_in_view_xywh=rect, crop_in_source_xywh=[view_x + x, view_y + y, w, h],
                            stored_raster_wh=list(state.layout.canvas), view_xywh=list(state.layout.view),
                            pitch_um=state.layout.pitch_um, datum_um=state.layout.datum_um)
        arms = {}
        extra = [("cpu", "studio-v2"), ("cpu", "motion-v1")]
        if not cpu_only:
            extra.extend([("wgpu", profile) for profile in ("current-v1", "studio-v2", "motion-v1")])
        for motion in ("light", "camera"):
            for factor in (1, 2):
                label = f"cpu-current-{motion}-{factor}x"
                arms[label] = sequence(folder / label, bundle, registration, motion, profile="current-v1",
                                       renderer="cpu", oversample=factor)
            profiles = extra if name == "visual-sound" else [("cpu", "motion-v1")]
            for renderer, profile in profiles:
                label = f"{renderer}-{profile}-{motion}"
                arms[label] = sequence(folder / label, bundle, registration, motion, profile=profile,
                                       renderer=renderer)
            for control, profile, flat in (("neutral", "neutral-v1", False), ("flat", "current-v1", True)):
                label = f"{control}-{motion}"
                arms[label] = sequence(folder / label, bundle, registration, motion, profile=profile,
                                       renderer="cpu", flat=flat, control=True)
        results[name] = dict(native=provenance, revision=revision, revision_id=state.stamp.digest, crop_xywh=rect,
                             rgb_sha256=ev.sha(state.rgb), height_sha256=ev.sha(state.height), arms=arms)
    ev.save(output / "result.json", dict(
        cases=results, native_receipt_sha256=ev.sha((native / "result.json").read_bytes()),
        appearance_catalog_sha256=ev.sha((ev.ROOT / "integrations/web-viewer/src/render-profiles.json").read_bytes()),
        observation="Uncompressed stills at neighboring poses; midpoint residuals contain curvature as well as artifacts.",
        timing="Fresh public still CLI through PNG writing; median is advisory.",
    ))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("native", type=Path, help="run of the visual-corpus selector")
    parser.add_argument("output", type=Path)
    parser.add_argument("--cpu-only", action="store_true")
    args = parser.parse_args()
    run(args.native.resolve(), args.output.resolve(), cpu_only=args.cpu_only)
