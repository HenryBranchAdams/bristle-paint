"""A bounded, one-sided comparison packet built from shared visual receipts."""

import argparse
import gzip
from io import BytesIO
import json
import os
import sys
from pathlib import Path
from zipfile import ZipFile

import evaluate as ev
from visual_cases import RUBRIC, prepare_side, render

PROTOCOL = Path(__file__).with_name("paint_comparison.v1.json")
PROTOCOL_V2 = PROTOCOL.with_name("paint_comparison.v2.json")
VIEWER = ev.ROOT / "integrations" / "web-viewer"
LIGHTS = {
    "neutral": dict(azimuth=315, elevation=75, key=1.4, fill=1.2),
    "sweep-270": dict(azimuth=270, elevation=23, key=2.2, fill=0.75),
    "sweep-000": dict(azimuth=0, elevation=23, key=2.2, fill=0.75),
}
EXTERNAL_REASON = "No authorized commercial installation was available for this run."
FIELDS = {
    "color": "Unlit sRGB appearance including backing where visible.",
    "free_surface": "Ground-inclusive relief, micrometres relative to specimen datum.",
    "ground": "Colocated ground height in micrometres; subtract from free surface for paint-only thickness.",
    "registration": "Full-canvas top-left native pixels; crop is x, y, width, height.",
}


def read_protocol(version=1):
    protocol = json.loads(PROTOCOL.read_bytes())
    if type(protocol["version"]) is not int or protocol["version"] != 1:
        raise ValueError("unsupported base paint comparison protocol version")
    if version == 1:
        return protocol
    extension = json.loads(PROTOCOL_V2.read_bytes())
    if (version != 2 or extension["version"] != 2
            or extension["extends_sha256"] != ev.sha(PROTOCOL.read_bytes())):
        raise ValueError("incompatible controlled-pair protocol")
    return {
        **protocol, **extension,
        "operations": {name: {**op, **extension["operations"].get(name, {})}
                       for name, op in protocol["operations"].items()},
    }


def pair_cases(protocol):
    return {
        arm["case"]: dict(
            id=arm["case"], adapter="visual-native", tier="paint-comparison-v2",
            entry="native_surface.extract + write_measurement",
            purpose=f"{name}: {arm['label']}",
            source=arm["source"], source_sha256=arm["source_sha256"],
            revisions=[arm["before"], arm["after"]],
            detail_xywh=op["detail_xywh"], split="development", painting=False,
        )
        for name, op in protocol["operations"].items()
        for arm in op.get("arms", [])
    }


def capture_v2(run):
    protocol = read_protocol(2)
    single = {op["bristle"][0] for op in protocol["operations"].values() if op["bristle"]}
    cases = [case for case in ev.REGISTRY["cases"] if case["id"] in single]
    return ev.run_cases(run, "paint-comparison-v2", [*cases, *pair_cases(protocol).values()])


def verified_file(directory, name, digest):
    path = (directory / name).resolve()
    if not path.is_relative_to(directory.resolve()) or ev.sha(path.read_bytes()) != digest:
        raise ValueError(f"artifact failed provenance check: {name}")
    return path


def specimen_fields(path, crop):
    """Describe the retained native fields in the same region as the detail image."""
    import numpy as np

    x, y, w, h = crop
    with ZipFile(path) as archive:
        metadata = json.loads(archive.read("metadata.json"))
        planes = [
            np.load(BytesIO(archive.read(f"{name}.npy")), allow_pickle=False)[y:y+h, x:x+w]
            for name in ("ground_um", "free_surface_um", "amount", "mobile")
        ]
    if any(plane.shape != (h, w) or not np.isfinite(plane).all() for plane in planes):
        raise ValueError("invalid controlled specimen measurement planes")
    ground, free, amount, mobile = planes
    thickness = free - ground
    occupied = amount > 0
    summary = dict(
        time_seconds=metadata["time_seconds"],
        ground_um_range=[float(ground.min()), float(ground.max())],
        painted_sites=int(occupied.sum()),
        mean_paint_thickness_um=float(thickness.mean()),
        peak_paint_thickness_um=float(thickness.max()),
        mean_occupied_thickness_um=float(thickness[occupied].mean()) if occupied.any() else 0.0,
        mobile_amount_fraction=float(mobile.sum() / amount.sum()) if occupied.any() else 0.0,
    )
    return summary, (thickness, occupied)


def controlled_pairs(protocol, states, planes):
    pairs = {}
    for name, op in protocol["operations"].items():
        if "arms" not in op:
            continue
        arms = op["arms"]
        keys = [f"{arm['case']}-{checkpoint}" for arm in arms
                for checkpoint in (arm["before"], arm["after"])]
        references = [states[key] for key in keys]
        signatures = {
            (state["engine"], state["kernel"], tuple(state["native"]["canvas"]),
             state["native"]["pitch_um"], state["native"]["datum_um"], tuple(state["detail_xywh"]))
            for state in references
        }
        if len(signatures) != 1:
            raise ValueError(f"incompatible native registration for {name}")
        before_a, after_a, before_b, after_b = (state["fields_in_detail"] for state in references)
        if name == "ground" and (
            before_a["painted_sites"] or before_b["painted_sites"]
            or before_a["ground_um_range"] != [0, 0]
            or before_b["ground_um_range"][0] == before_b["ground_um_range"][1]
        ):
            raise ValueError("ground pair requires a blank planar control and blank nonflat proxy")
        t0, occupied0 = planes[keys[0]]
        t2, occupied2 = planes[keys[2]]
        t1, painted1 = planes[keys[1]]
        t3, painted3 = planes[keys[3]]
        measurements = dict(
            final_painted_sites=[int(painted1.sum()), int(painted3.sum())],
            final_max_abs_paint_thickness_delta_um=float(abs(t1 - t3).max()),
        )
        if name == "layer-order":
            overlap = occupied0 & occupied2
            if not overlap.any():
                raise ValueError("layer pair bases do not intersect in the comparison crop")
            base_thickness = [float(t[overlap].mean()) for t in (t0, t2)]
            if (base_thickness[0] <= base_thickness[1]
                    or max(before_a["mobile_amount_fraction"], before_b["mobile_amount_fraction"]) > 0.01
                    or min(after_a["mobile_amount_fraction"], after_b["mobile_amount_fraction"]) <= 0.01):
                raise ValueError("layer pair requires ordered settled base thickness and fresh top paint")
            measurements.update(base_overlap_sites=int(overlap.sum()),
                                base_overlap_mean_paint_thickness_um=base_thickness)
        pairs[name] = dict(
            matching=op["matching"], limitation=op["limitation"], measurements=measurements,
            arms=[dict(label=arm["label"], before=f"{arm['case']}-{arm['before']}",
                       after=f"{arm['case']}-{arm['after']}") for arm in arms],
        )
    return pairs


def packet(run, output, viewer=VIEWER, version=1):
    protocol = read_protocol(version)
    pairs_expected = pair_cases(protocol)
    receipt = ev.read_receipt(run)
    records = {case["id"]: case for case in receipt["cases"]}
    needed = {}
    crops = {}
    for op in protocol["operations"].values():
        if op["bristle"]:
            case, rev = op["bristle"]
            needed.setdefault(case, set()).update([rev, op.get("before", rev)])
            if "detail_xywh" in op:
                crop = op["detail_xywh"]
                if crops.setdefault((case, rev), crop) != crop:
                    raise ValueError("operations declare different crops for one checkpoint")

    for name, workload in pairs_expected.items():
        needed[name] = set(workload["revisions"])

    output.mkdir(parents=True)
    (output / "images").mkdir()
    jobs = []
    states = {}
    planes = {}
    for name, revisions in sorted(needed.items()):
        case = records.get(name)
        if not case or case["status"] != "pass":
            raise ValueError(f"missing passing visual receipt: {name}")
        workload = case["workload"]
        if (workload.get("adapter"), workload.get("split")) != ("visual-native", "development"):
            raise ValueError(f"expected a development visual case: {name}")
        if name in pairs_expected and workload != pairs_expected[name]:
            raise ValueError(f"receipt does not use the pinned v2 workload: {name}")
        if not revisions.issubset(workload["revisions"]):
            raise ValueError(f"receipt is missing required revisions for {name}")
        folder = run / name
        for item, digest in case["artifacts"].items():
            verified_file(folder, item, digest)
        provenance = json.loads((folder / "source.json").read_bytes())
        if (provenance["path"], provenance["sha256"], provenance["detail_xywh"]) != (
            workload["source"], case["input_sha256"], workload["detail_xywh"]
        ):
            raise ValueError(f"source metadata disagrees with receipt: {name}")
        source = verified_file(ev.ROOT, provenance["path"], provenance["sha256"])
        raw = source.read_bytes()
        doc = json.loads(gzip.decompress(raw) if source.suffix == ".gz" else raw)
        for rev in sorted(revisions):
            key = f"{name}-{rev}"
            stem = output / "images" / key
            wire = folder / f"{rev}.brsl"
            crop = crops.get((name, rev), workload["detail_xywh"])
            framing = dict(case, workload=dict(workload, detail_xywh=crop))
            surface, native = prepare_side(wire, framing, rev, stem, output)
            images = {view: f"images/{key}.{view}.png" for view in ("overview", "detail", "rake")}
            if [name, rev] == protocol["operations"]["relight"]["bristle"]:
                images.update({view: f"images/{key}.{view}.png" for view in LIGHTS})
            for view in sorted(images.keys() - {"overview", "detail"}):
                jobs.append(dict(wire=str(wire), png=str(output / images[view]), flat=False,
                                 light=LIGHTS.get(view)))
            states[key] = dict(
                revision=rev, revision_id=surface.stamp.digest, source=provenance,
                engine=case["engine"], kernel=case["kernel"], native=native,
                artifacts={item: case["artifacts"][item] for item in
                           ("source.json", f"{rev}.brsl", f"{rev}.zip")},
                inputs={k: doc[k] for k in ("brushes", "tools", "brush_profiles") if k in doc},
                actions=doc["actions"][:rev], detail_xywh=crop, images=images,
            )
            if name in pairs_expected:
                fields, planes[key] = specimen_fields(wire.with_suffix(".zip"), crop)
                states[key].update(
                    canvas={**doc["canvas"], "ground_map": {
                        field: value for field, value in doc["canvas"]["ground_map"].items()
                        if field != "height_um_f32le"
                    }},
                    material={field: doc[field] for field in
                              ("open_seconds", "wet_rework", "charge_calibration")},
                    fields_in_detail=fields,
                )
    pairs = controlled_pairs(protocol, states, planes)
    profile = render(viewer, jobs, output, "bristle")
    for state in states.values():
        state["image_sha256"] = {path: ev.sha((output / path).read_bytes())
                                 for path in state["images"].values()}
    external = {app: dict(status="unrun", reason=EXTERNAL_REASON, artifacts={})
                for app in ("Rebelle", "Painter", "Fresco")}
    pair_data = {"bristle_pairs": pairs} if version == 2 else {}
    protocol_path = PROTOCOL_V2 if version == 2 else PROTOCOL
    ev.save(output / "comparison.json", dict(
        version=version, status="bristle-only", protocol=protocol,
        protocol_sha256=ev.sha(protocol_path.read_bytes()),
        packet_generator_sha256=ev.sha(Path(__file__).read_bytes()),
        baseline=dict(application="Bristle Paint", commit=receipt["commit"],
                      receipt=os.path.relpath(run / "result.json", output),
                      sha256=ev.sha((run / "result.json").read_bytes()),
                      fields=FIELDS, renderer=profile, light_overrides=LIGHTS, states=states),
        external=external, matching_status="pending-external", rubric=RUBRIC,
        performance_status="unmeasured", cross_render_status="pending-compatible-fields",
        **pair_data,
    ))
    lines = [
        f"# Paint-behavior comparison v{version}", "",
        "[Comparison and provenance](comparison.json) · "
        f"[Shared Bristle run]({os.path.relpath(run / 'report.md', output)})", "",
        f"Rebelle, Painter and Fresco are unrun. {EXTERNAL_REASON}",
        "External input matching is pending. Numeric cross-engine height comparison is disabled. "
        "Performance and physical accuracy are unmeasured.", "",
        "| Operation | Bristle views | Limitation |", "| --- | --- | --- |",
    ]
    for name, op in protocol["operations"].items():
        views = "Pending"
        if op["bristle"]:
            case, rev = op["bristle"]
            images = states[f"{case}-{rev}"]["images"]
            views = " · ".join(f"[{view}]({path})" for view, path in images.items())
            if "before" in op:
                before = states[f"{case}-{op['before']}"]["images"]
                views = f"[before overview]({before['overview']}) · [before detail]({before['detail']}) · " + views
        if name in pairs:
            views = " · ".join(f"[{arm['label']}](#{arm['label']})" for arm in pairs[name]["arms"])
        lines.append(f"| {name} | {views} | {op['limitation']} |")
    for name, pair in pairs.items():
        lines += ["", f"## Controlled Bristle pair — {name}", "", pair["matching"]]
        first = states[pair["arms"][0]["before"]]
        native = first["native"]
        registration = " × ".join(str(side) for side in native["canvas"])
        lines += ["", f"Registration is {registration} native pixels at {native['pitch_um']:g} µm/px, "
                  f"datum {native['datum_um']:g} µm, detail crop {first['detail_xywh']} (xywh). "
                  "Both arms use the same viewer, camera and raking light."]
        measurements = pair["measurements"]
        if "base_overlap_sites" in measurements:
            thick, thin = measurements["base_overlap_mean_paint_thickness_um"]
            lines.append(f"The isolated bases share {measurements['base_overlap_sites']} painted sites "
                         f"in the crop, averaging {thick:.2f} µm (thick) and {thin:.2f} µm (thin).")
        for arm in pair["arms"]:
            lines += ["", f"### {arm['label']}", ""]
            for phase in ("before", "after"):
                state = states[arm[phase]]
                native = state["native"]
                images = " · ".join(f"[{view}]({path})" for view, path in state["images"].items())
                fields = state["fields_in_detail"]
                lines.append(
                    f"- {phase.capitalize()} (r{state['revision']}, t={fields['time_seconds']:.3f} s) "
                    f"{images} · [native fields]({native['measurement']}) · "
                    f"{fields['mean_paint_thickness_um']:.2f} µm mean paint thickness over the crop "
                    f"and {fields['mobile_amount_fraction']:.1%} mobile amount."
                )
    lines += ["", "## Review rubric", "", *(f"- {text}" for text in RUBRIC.values())]
    (output / "report.md").write_text("\n".join(lines) + "\n")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--viewer", type=Path, default=VIEWER)
    parser.add_argument("--protocol-version", choices=(1, 2), type=int, default=1)
    parser.add_argument("--capture", action="store_true", help="first capture the opt-in v2 case set")
    args = parser.parse_args(argv)
    try:
        run = args.run.resolve()
        if args.capture:
            if args.protocol_version != 2:
                parser.error("--capture requires --protocol-version 2")
            if capture_v2(run):
                return 1
        packet(run, args.output.resolve(), args.viewer.resolve(), args.protocol_version)
    except (KeyError, ValueError, OSError) as exc:
        print(f"Cannot prepare comparison: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
