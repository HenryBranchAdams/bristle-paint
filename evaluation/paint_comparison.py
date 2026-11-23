"""A bounded, one-sided comparison packet built from shared visual receipts."""

import argparse
import gzip
import json
import os
import sys
from pathlib import Path

import evaluate as ev
from visual_cases import RUBRIC, prepare_side, render

PROTOCOL = Path(__file__).with_name("paint_comparison.v1.json")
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


def read_protocol():
    protocol = json.loads(PROTOCOL.read_bytes())
    if type(protocol["version"]) is not int or protocol["version"] != 1:
        raise ValueError("unsupported paint comparison protocol version")
    return protocol


def verified_file(directory, name, digest):
    path = (directory / name).resolve()
    if not path.is_relative_to(directory.resolve()) or ev.sha(path.read_bytes()) != digest:
        raise ValueError(f"artifact failed provenance check: {name}")
    return path


def packet(run, output, viewer=VIEWER):
    protocol = read_protocol()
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

    output.mkdir(parents=True)
    (output / "images").mkdir()
    jobs = []
    states = {}
    for name, revisions in sorted(needed.items()):
        case = records.get(name)
        if not case or case["status"] != "pass":
            raise ValueError(f"missing passing visual receipt: {name}")
        workload = case["workload"]
        if (workload.get("adapter"), workload.get("split")) != ("visual-native", "development"):
            raise ValueError(f"expected a development visual case: {name}")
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
    profile = render(viewer, jobs, output, "bristle")
    for state in states.values():
        state["image_sha256"] = {path: ev.sha((output / path).read_bytes())
                                 for path in state["images"].values()}
    external = {app: dict(status="unrun", reason=EXTERNAL_REASON, artifacts={})
                for app in ("Rebelle", "Painter", "Fresco")}
    ev.save(output / "comparison.json", dict(
        version=1, status="bristle-only", protocol=protocol,
        protocol_sha256=ev.sha(PROTOCOL.read_bytes()),
        packet_generator_sha256=ev.sha(Path(__file__).read_bytes()),
        baseline=dict(application="Bristle Paint", commit=receipt["commit"],
                      receipt=os.path.relpath(run / "result.json", output),
                      sha256=ev.sha((run / "result.json").read_bytes()),
                      fields=FIELDS, renderer=profile, light_overrides=LIGHTS, states=states),
        external=external, matching_status="pending-external", rubric=RUBRIC,
        performance_status="unmeasured", cross_render_status="pending-compatible-fields",
    ))
    lines = [
        "# Paint-behavior comparison v1", "",
        "[Comparison and provenance](comparison.json) · "
        f"[Shared Bristle run]({os.path.relpath(run / 'report.md', output)})", "",
        f"Rebelle, Painter and Fresco are unrun. {EXTERNAL_REASON}",
        "Input matching is pending. Numeric cross-engine height comparison is disabled. "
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
        lines.append(f"| {name} | {views} | {op['limitation']} |")
    lines += ["", "## Review rubric", "", *(f"- {text}" for text in RUBRIC.values())]
    (output / "report.md").write_text("\n".join(lines) + "\n")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--viewer", type=Path, default=VIEWER)
    args = parser.parse_args(argv)
    try:
        packet(args.run.resolve(), args.output.resolve(), args.viewer.resolve())
    except (KeyError, ValueError, OSError) as exc:
        print(f"Cannot prepare comparison: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
