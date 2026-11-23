"""Offline fixed-native comparison of paint finish, using the visual evaluation corpus."""

import argparse
from io import BytesIO
import json
from pathlib import Path
from zipfile import ZipFile

import numpy as np

import evaluate as ev
from studio_lighting import VIEWER, difference
from visual_cases import prepare_side, render

CASES = ("visual-tools", "visual-cutbank", "visual-sound")
BASE = "constant"
THICKNESS = "depth-v1"
MOBILE = "bulk-mobile-v1"
SOFT_COAT = "uniform-softcoat-v1"
GATE = "depth-softcoat-v1"
PROFILE = dict(
    version=1,
    purpose="Heuristic appearance study with no measured gloss calibration",
    sample_channels="Linear RGBA8; red is clearcoat multiplier and green is roughness multiplier",
    depth="free_surface_um minus registered ground_um at positive amount sites",
    depth_transition_um=[0, 40],
    ground_and_body_roughness=[0.87, 0.64],
    ground_and_body_clearcoat=[0.018, 0.12],
    mobile="Age-weighted mobile / stored amount, a bulk inventory ratio including underlayers",
    mobile_body_roughness_delta=-0.04,
    mobile_body_clearcoat_delta=0.04,
    uniform_diagnostic_clearcoat_roughness=0.22,
    depth_gate=dict(constant_body_roughness=0.73, ground_and_body_clearcoat=[0.018, 0.10]),
)


def plane(archive, name, shape):
    data = np.load(BytesIO(archive.read(name + ".npy")), allow_pickle=False)
    if data.shape != shape or data.dtype != np.dtype("<f4") or not np.isfinite(data).all():
        raise ValueError(f"invalid registered plane: {name}")
    return data


def positive_depth(source, shape):
    with ZipFile(source) as pack:
        amount = plane(pack, "amount", shape)
        mobile = plane(pack, "mobile", shape)
        relief = plane(pack, "free_surface_um", shape) - plane(pack, "ground_um", shape)
    if np.any(amount < 0) or np.any(mobile < 0) or np.any(mobile - amount > 1e-4):
        raise ValueError("invalid paint inventory")
    fraction = np.divide(mobile, amount, out=np.zeros_like(mobile), where=amount > 0)
    return amount > 0, np.where(amount > 0, relief.clip(min=0), 0), fraction.clip(0, 1)


def finish(thickness, mobile_ratio, *, gate=False):
    # The smooth transition interpolates material response; native fields stay untouched.
    t = np.clip(thickness / PROFILE["depth_transition_um"][1], 0, 1)
    t = t * t * (3 - 2 * t)
    near, far = PROFILE["ground_and_body_roughness"]
    rough = near + (far - near) * t
    near, far = PROFILE["ground_and_body_clearcoat"]
    coat = near + (far - near) * t
    if mobile_ratio is not None:
        rough += PROFILE["mobile_body_roughness_delta"] * mobile_ratio * t
        coat += PROFILE["mobile_body_clearcoat_delta"] * mobile_ratio * t
    if gate:
        rough.fill(PROFILE["depth_gate"]["constant_body_roughness"])
        near, far = PROFILE["depth_gate"]["ground_and_body_clearcoat"]
        coat = near + (far - near) * t
    rgba = np.empty((*thickness.shape, 4), dtype=np.uint8)
    rgba[..., 0] = np.rint(255 * coat)
    rgba[..., 1] = np.rint(255 * rough)
    rgba[..., 2:] = [0, 255]
    return rgba


def inspect(native, output):
    output.mkdir()
    source = ev.read_receipt(native)
    cases = {case["id"]: case for case in source["cases"] if case["status"] == "pass"}
    findings, jobs = {}, []
    for name in CASES:
        case = cases[name]
        rev = case["workload"]["revisions"][-1]
        wire = native / name / f"{rev}.brsl"
        path = wire.with_suffix(".zip")
        for item in (wire, path):
            if case["artifacts"][item.name] != ev.sha(item.read_bytes()):
                raise ValueError(f"capture provenance mismatch: {item}")
        folder = output / name
        folder.mkdir()
        state, info = prepare_side(wire, case, rev, folder / "native", output)
        w, h = state.layout.canvas
        occupied, thickness, mobile = positive_depth(path, (h, w))
        reworked = np.zeros_like(occupied)
        if name == "visual-tools":
            before = native / name / f"{case['workload']['revisions'][-2]}.zip"
            if case["artifacts"][before.name] != ev.sha(before.read_bytes()):
                raise ValueError("pad start provenance mismatch")
            _, start_depth, _ = positive_depth(before, (h, w))
            reworked = (start_depth - thickness) > 0.5
        groups = dict(exposed=~occupied, thin=occupied & (thickness <= 5),
                      loaded=thickness >= 30, reworked=reworked)
        maps = {THICKNESS: finish(thickness, None), MOBILE: finish(thickness, mobile),
                GATE: finish(thickness, None, gate=True)}
        identity = dict(rgb=ev.sha(state.rgb), height=ev.sha(state.height), rev=rev, history=state.stamp.digest)
        finding = dict(input=identity, registration=info, raw_extra_bytes_per_native_site=4,
                       mapping={}, comparisons={}, cases={
                           tag: {"sites": int(mask.sum()), "mean_um": float(thickness[mask].mean()) if mask.any() else None}
                           for tag, mask in groups.items()})
        if name == "visual-tools" and any(not mask.any() for mask in groups.values()):
            raise ValueError("tool coupon lacks a named finish condition")
        findings[name] = finding
        for variant, array in maps.items():
            file = folder / f"{variant}.rgba"
            file.write_bytes(array.tobytes())
            finding["mapping"][variant] = dict(
                sha256=ev.sha(array.tobytes()),
                input_fields=["free_surface_um", "ground_um", "amount", *(["mobile"] if variant == MOBILE else [])],
                groups={tag: {"roughness": float(array[..., 1][mask].mean() / 255),
                              "clearcoat": float(array[..., 0][mask].mean() / 255)}
                        for tag, mask in groups.items() if mask.any()})

        x, y, cw, ch = case["workload"]["detail_xywh"]
        overview = dict(tilt=12, azimuth=318, zoom=1)
        detail = dict(overview, zoom=0.85 * min(w / cw, h / ch), aim=[x + cw / 2, y + ch / 2])
        glint = dict(azimuth=138, elevation=75, key=2.2, fill=0.75)
        views = [
            ("neutral", "neutral-v1", overview, None),
            ("rake", "raking-v1", overview, None),
            ("detail", "raking-v1", detail, None),
            ("glint", "current-v1", detail, glint),
        ]
        for variant in (BASE, THICKNESS, MOBILE, SOFT_COAT, GATE):
            selected = views
            if name != "visual-sound" and variant in (BASE, THICKNESS, SOFT_COAT):
                selected = [*views, *( (f"tilt-{tilt}", "current-v1", {**detail, "tilt": tilt}, glint)
                                       for tilt in (8, 16) )]
            for view, appearance, camera, light in selected:
                job = dict(wire=str(wire), png=str(folder / f"{variant}-{view}.png"),
                           appearance=appearance, camera=camera, light=light, flat=False)
                if variant in maps:
                    job.update(finish=str(folder / f"{variant}.rgba"), finishRevision=identity["history"],
                               finishSha256=finding["mapping"][variant]["sha256"])
                if variant in (SOFT_COAT, GATE):
                    job.update(coatRoughness=PROFILE["uniform_diagnostic_clearcoat_roughness"],
                               finishRevision=identity["history"])
                jobs.append(job)

    browser = render(VIEWER, jobs, output, "finish-jobs")
    images = {}
    for job, result in zip(jobs, browser["results"], strict=True):
        file = Path(result["image"])
        name = file.parent.name
        if result["native"] != findings[name]["input"]:
            raise ValueError("appearance comparison changed the saved state")
        if "finish" in job or "coatRoughness" in job:
            expected = 0 if job["appearance"] == "neutral-v1" else 1
            if result["finishApplications"] != expected:
                raise ValueError("finish was not applied exactly to the lit paint material")
        result["image"] = str(file.relative_to(output))
        images[result["image"]] = ev.sha(file.read_bytes())

    for name, finding in findings.items():
        folder = output / name
        prefixes = ((THICKNESS, BASE), (MOBILE, THICKNESS), (SOFT_COAT, BASE), (GATE, SOFT_COAT))
        for variant, reference in prefixes:
            scores = {view: difference(folder / f"{reference}-{view}.png", folder / f"{variant}-{view}.png")
                      for view in ("neutral", "rake", "detail", "glint")}
            if scores["neutral"]["changed_pixels"] or not scores["glint"]["changed_pixels"]:
                raise ValueError("finish should affect lit albedo rendering only")
            finding["comparisons"][variant] = scores
    ev.save(output / "result.json", dict(
        review="engineering study; physical gloss and independent visual review unavailable",
        settings=PROFILE, study_sha256=ev.sha(Path(__file__).read_bytes()), browser=browser,
        cases=findings, images=images,
    ))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("native", type=Path, help="run of the visual-corpus selector")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    inspect(args.native.resolve(), args.output.resolve())
