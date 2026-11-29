"""Capture registered visual states and assemble a local blinded review."""

import argparse
import gzip
import json
import os
from pathlib import Path
import random
import secrets
import shutil
import subprocess
from dataclasses import replace
from collections import Counter
from tempfile import TemporaryDirectory
from zipfile import ZipFile
from io import BytesIO

import evaluate as ev
from engine import Engine, ENGINE_ID, encode, png
from measurement import write_measurement
from native_surface import decode, encode as wire_encode, extract
from paint import revision_id

RUBRIC = {
    "material": "Locate a ridge, skip, or thick/thin transition and describe its light response.",
    "marks": "Compare direction, pressure, depletion, tool variety and repetition.",
    "edges": "Locate a hard, soft or lost edge and describe the form it creates.",
    "composition": "Consider the whole painting against its stated intent.",
    "defects": "Locate any seam, spike, halo, clipping, smearing or registration defect.",
}


def required_files(case):
    return {
        "render.png",
        "source.json",
        *(
            f"{revision}.{ext}"
            for revision in case["revisions"]
            for ext in ("brsl", "zip")
        ),
    }


def capture(case, source, folder):
    raw = source.read_bytes()
    doc = json.loads(gzip.decompress(raw) if source.suffix == ".gz" else raw)
    actions = doc["actions"]
    with Engine(doc) as engine:
        chain = revision_id(ENGINE_ID, encode(engine.config))
        for rev, action in enumerate(actions, 1):
            engine.apply(action)
            chain = revision_id(chain, encode(action))
            if rev in case["revisions"]:
                surface = extract(
                    engine,
                    painting=case["source_sha256"],
                    epoch="visual-v1",
                    sequence=rev,
                    revision=rev,
                    digest=chain,
                )
                (folder / f"{rev}.brsl").write_bytes(wire_encode(surface))
                write_measurement(folder / f"{rev}.zip", engine, rev, chain)
        if len(actions) != case["revisions"][-1]:
            raise ValueError("final committed revision missing from corpus")
        (folder / "render.png").write_bytes(png(engine.pixels(albedo=True)))
        ev.save(
            folder / "source.json",
            dict(
                seed=engine.config["seed"],
                path=case["source"],
                sha256=case["source_sha256"],
                actions_sha256=ev.sha(encode(actions).encode()),
                rights="Repository study; no external reference image used.",
                support=doc["canvas"]["support"],
                detail_xywh=case["detail_xywh"],
            ),
        )


def render(viewer, jobs, temp, label):
    driver = Path(__file__).with_name("visual_browser.mjs")
    jobfile = temp / f"{label}.json"
    ev.save(jobfile, jobs)
    receipt = subprocess.check_output(["node", driver, viewer, jobfile], text=True)
    result = json.loads(receipt)
    paths = [viewer / "package-lock.json", *sorted((viewer / "src").glob("*.ts")),
             *sorted((viewer / "src").glob("*.json"))]
    result.update(
        viewer_commit=subprocess.check_output(
            ["git", "-C", viewer, "rev-parse", "HEAD"], text=True
        ).strip(),
        sources={str(p.relative_to(viewer)): ev.sha(p.read_bytes()) for p in paths},
        capture_driver_sha256=ev.sha(driver.read_bytes()),
    )
    return result


def snapshots_match(a, b):
    # Engine and history digests may legitimately change under fixed actions.
    def registration(s):
        l = s.layout
        return l.painting, l.canvas, l.view, l.pitch_um, l.datum_um, s.stamp.revision

    if registration(a) != registration(b):
        raise ValueError("incompatible source or native registration")


def prepare_side(wire, record, rev, stem, output):
    from replay_ground import restored_full_scan
    import numpy as np
    from PIL import Image

    case = record["workload"]
    s = decode(wire.read_bytes())
    if (
        s.layout.painting,
        s.stamp.revision,
        s.layout.engine,
        s.layout.kernel,
    ) != (
        record["input_sha256"],
        rev,
        record["engine"],
        record["kernel"],
    ):
        raise ValueError("wire identity disagrees with receipt")
    if s.layout.view != (0, 0, *s.layout.canvas):
        raise ValueError("overview requires a full native canvas")
    measurement = wire.with_suffix(".zip")
    with ZipFile(measurement) as bundle:
        meta = json.loads(bundle.read("metadata.json"))
        ground = np.load(BytesIO(bundle.read("ground_um.npy")), allow_pickle=False)
        free = np.load(
            BytesIO(bundle.read("free_surface_um.npy")),
            allow_pickle=False,
        )
    if (
        list(free.shape) != list(reversed(s.layout.canvas))
        or ground.shape != free.shape
        or meta["engine"] != s.layout.engine
        or meta["kernel"] != s.layout.kernel
        or free.tobytes() != s.height
        or (s.ground is not None and ground.tobytes() != s.ground)
        or meta["revision_id"] != s.stamp.digest
        or meta["crop_xywh"] != list(s.layout.view)
    ):
        raise ValueError("measurement and browser snapshot disagree")
    peak_y, peak_x = np.unravel_index(free.argmax(), free.shape)
    evidence = dict(
        wire=os.path.relpath(wire, output),
        measurement=os.path.relpath(measurement, output),
        pitch_um=s.layout.pitch_um,
        datum_um=s.layout.datum_um,
        canvas=s.layout.canvas,
        peak_xy=[int(peak_x), int(peak_y)],
        peak_free_um=float(free.max()),
        ground_at_peak_um=float(ground[peak_y, peak_x]),
    )
    im = Image.frombytes("RGB", s.layout.canvas, s.rgb)
    im.save(stem.with_suffix(".overview.png"))
    x, y, w, h = case["detail_xywh"]
    if min(x, y) < 0 or min(w, h) < 1 or x + w > im.width or y + h > im.height:
        raise ValueError("detail outside native canvas")
    im.crop((x, y, x + w, y + h)).save(stem.with_suffix(".detail.png"))
    # The frozen corpus pairs its v1 snapshot with an independent, registered measurement.
    # Give capable viewers the actual ground while preserving the original wire for old viewers.
    measured = ground.tobytes()
    restored = s.restored_ground if s.restored_ground is not None else restored_full_scan(measured, s.layout)
    prepared = replace(s, ground=measured, restored_ground=restored)
    payload = wire_encode(prepared)
    stem.with_suffix(".prepared.brsl").write_bytes(payload)
    evidence["ground_sha256"] = ev.sha(measured)
    evidence["prepared_wire_sha256"] = ev.sha(payload)
    evidence["restored_ground_sha256"] = ev.sha(restored) if restored is not None else None
    return prepared, evidence


def packet(base, candidate, output, viewer, candidate_viewer=None, flat=False):
    import numpy as np

    if candidate_viewer or flat:
        if base != candidate:
            raise ValueError(
                "renderer comparisons require a single frozen native receipt"
            )
        route = "fixed-native"
    else:
        route = "fixed-actions"
    if ev.compare(base, candidate, output):
        raise ValueError("common comparison rejected receipts; inspect report.md")
    comparison = json.loads((output / "comparison.json").read_bytes())
    records = []
    for side in ("baseline", "candidate"):
        records.append(
            {
                c["id"]: c
                for c in comparison[side]["cases"]
                if c["workload"].get("adapter") == "visual-native"
            }
        )
    if not records[0] or records[0].keys() != records[1].keys():
        raise ValueError("matching visual-native case sets required")
    review = output / "review"
    review.mkdir()
    pairs = []
    jobs = [[], []]
    with TemporaryDirectory() as scratch:
        temp = Path(scratch)
        for name in sorted(records[0]):
            a, b = (r[name] for r in records)
            case = a["workload"]
            if case != b["workload"] or any(r["status"] != "pass" for r in (a, b)):
                raise ValueError(f"incomplete or different visual workload: {name}")
            for rev in case["revisions"]:
                states = []
                sides = []
                evidence = []
                for i, folder in enumerate((base, candidate)):
                    wire = folder / name / f"{rev}.brsl"
                    stem = temp / f"{i}-{name}-{rev}"
                    state, provenance = prepare_side(
                        wire, records[i][name], rev, stem, output
                    )
                    states.append(state)
                    evidence.append(provenance)
                    jobs[i].append(
                        dict(
                            wire=str(wire),
                            preparedWire=str(stem.with_suffix(".prepared.brsl")),
                            png=str(stem.with_suffix(".rake.png")),
                            flat=bool(i and flat),
                        )
                    )
                    sides.append(stem)
                snapshots_match(*states)
                heights = [
                    np.frombuffer(s.height, dtype="<f4").astype(float) for s in states
                ]
                colors = [
                    np.frombuffer(s.rgb, dtype=np.uint8).reshape(-1, 3) for s in states
                ]
                info = dict(
                    case=name,
                    revision=rev,
                    split=case["split"],
                    intent=case["purpose"],
                    painting=case["painting"],
                    detail_xywh=case["detail_xywh"],
                    changed_rgb_sites=int(
                        np.count_nonzero(np.any(colors[0] != colors[1], axis=1))
                    ),
                    max_height_delta_um=float(np.max(np.abs(heights[0] - heights[1]))),
                    evidence=evidence,
                    render_profiles=["baseline", "candidate"],
                    flat_height=[False, flat],
                    wire_sha256=[r["artifacts"][f"{rev}.brsl"] for r in (a, b)],
                )
                pairs.append((info, sides))
        # Submit exactly the same native state and rendering settings for both tie arms.
        control_index = next(
            (
                i
                for i, pair in enumerate(pairs)
                if pair[0]["case"] == "visual-tools" and pair[0]["revision"] == 4
            ),
            len(pairs) - 1,
        )
        original, stems = pairs[control_index]
        control = dict(jobs[0][control_index])
        flat_stem = temp / "flat"
        tie_stem = temp / "repeat"
        for stem, flag in ((flat_stem, True), (tie_stem, False)):
            for ext in ("overview", "detail"):
                shutil.copyfile(
                    stems[0].with_suffix(f".{ext}.png"), stem.with_suffix(f".{ext}.png")
                )
            jobs[0].append(
                dict(control, png=str(stem.with_suffix(".rake.png")), flat=flag)
            )
        profiles = [
            render(viewer, jobs[0], temp, "baseline"),
            render(candidate_viewer or viewer, jobs[1], temp, "candidate"),
        ]
        if route == "fixed-actions" and profiles[0] != profiles[1]:
            raise ValueError("fixed-actions renderer profiles differ")
        for info, _ in pairs:
            info["wire_version"] = [2 if profile["preparedGround"] else 1 for profile in profiles]
            for side, version in enumerate(info["wire_version"]):
                if version == 2:
                    info["wire_sha256"][side] = info["evidence"][side]["prepared_wire_sha256"]
        same = stems[0].with_suffix(".rake.png").read_bytes()
        if (
            same != tie_stem.with_suffix(".rake.png").read_bytes()
            or same == flat_stem.with_suffix(".rake.png").read_bytes()
        ):
            raise ValueError("capture failed repeated-render or flat-height control")
        for kind, stem in (("tie", tie_stem), ("flat-height", flat_stem)):
            pairs.append(
                (
                    dict(
                        original,
                        control=kind,
                        render_profiles=["baseline", "baseline"],
                        flat_height=[False, kind == "flat-height"],
                        evidence=[original["evidence"][0]] * 2,
                        wire_sha256=[original["wire_sha256"][0]] * 2,
                        wire_version=[original["wire_version"][0]] * 2,
                        changed_rgb_sites=0,
                        max_height_delta_um=0,
                    ),
                    [stems[0], stem],
                )
            )
        make_review(pairs, review, output, route, profiles, flat)
    with (output / "report.md").open("a") as report:
        report.write(
            "\n[Blinded packet](review/index.html) · [Blank ballot](review/ballot.json) · "
            "[Controls](controls.md) · [Reveal and provenance](reveal.json) · [Review results](results.json)\n"
        )


def make_review(pairs, review, output, route, profiles, flat):
    from html import escape
    import numpy as np
    from PIL import Image

    rng = random.SystemRandom()
    rng.shuffle(pairs)
    packet_id = secrets.token_hex(16)
    ballot = dict(packet=packet_id, rubric="visual/1", reviewer="", rows=[])
    reveal = {}
    html = [
        "<meta charset=utf-8><title>Paired paint review</title>",
        "<style>body{font:16px system-ui;max-width:1000px;margin:auto}table{width:100%;table-layout:fixed}img{max-width:100%;height:auto}td{text-align:center}section{break-inside:avoid}</style>",
        '<h1>Paired paint review</h1><p>Use the <a href="ballot.json">ballot</a>. For each dimension choose left, right, tie or unable. Give a localized reason and a reviewer ID.</p>',
        *[f"<p><b>{k.title()}</b> {v}</p>" for k, v in RUBRIC.items()],
    ]
    for n, (info, stems) in enumerate(pairs, 1):
        key = f"pair-{n:03}"
        order = [0, 1]
        rng.shuffle(order)
        dims = [k for k in RUBRIC if k != "composition" or info["painting"]]
        reveal[key] = dict(info, candidate_side=("left", "right")[order.index(1)])
        html.append(
            f"<section><h2>{key}</h2><p>{escape(info['intent'])}</p><table><tr><th>Left</th><th>Right</th></tr>"
        )
        reveal[key]["images"] = {}
        for view in ("overview", "rake", "detail"):
            html.append(f'<tr><th colspan="2">{view.title()}</th></tr><tr>')
            for side, i in zip(("left", "right"), order):
                filename = f"{key}-{side}-{view}.png"
                shutil.copyfile(stems[i].with_suffix(f".{view}.png"), review / filename)
                reveal[key]["images"][filename] = ev.sha(
                    (review / filename).read_bytes()
                )
                html.append(f'<td><img alt="{side} {view}" src="{filename}"></td>')
            with (
                Image.open(stems[0].with_suffix(f".{view}.png")) as first,
                Image.open(stems[1].with_suffix(f".{view}.png")) as second,
            ):
                if first.size != second.size:
                    raise ValueError("paired pixel dimensions differ")
                diff = np.any(
                    np.asarray(first.convert("RGB"))
                    != np.asarray(second.convert("RGB")),
                    axis=2,
                )
                reveal[key].setdefault("changed_image_sites", {})[view] = int(
                    diff.sum()
                )
            html.append("</tr>")
        html.append("</table></section>")
        for dim in dims:
            ballot["rows"].append(dict(pair=key, dimension=dim, choice="", reason=""))
    (review / "index.html").write_text("\n".join(html))
    lines = ["# Control reveal", "", "Withhold this page from blinded reviewers.", ""]
    for key, info in reveal.items():
        if "control" in info:
            count = info["changed_image_sites"]["rake"]
            if bool(count) != (info["control"] == "flat-height"):
                raise ValueError(
                    "decoded raking pixels disagree with diagnostic control"
                )
            lines.extend(
                [
                    f"## {key} · {info['control']}",
                    "",
                    f"{info['case']} revision {info['revision']}. Test arm on the "
                    f"{info['candidate_side']}. Changed raking pixels: {count}.",
                    "",
                    f"![Left](review/{key}-left-rake.png) ![Right](review/{key}-right-rake.png)",
                    "",
                ]
            )
    (output / "controls.md").write_text("\n".join(lines))
    ev.save(review / "ballot.json", ballot)
    ev.save(
        output / "reveal.json",
        dict(
            packet=packet_id,
            route=route,
            profiles=profiles,
            candidate_flat=flat,
            pairs=reveal,
            common_receipts="comparison.json",
            packet_generator_sha256=ev.sha(Path(__file__).read_bytes()),
            fframes_driver=shutil.which("fframes-cargo") or shutil.which("cargo"),
        ),
    )
    ev.save(
        output / "results.json",
        dict(packet=packet_id, rubric="visual/1", reviewers=0, counts=[], judgments=[]),
    )


def tally(packet_dir, ballots, output):
    key = json.loads((packet_dir / "reveal.json").read_bytes())
    template = json.loads((packet_dir / "review/ballot.json").read_bytes())
    expected = {
        (pair, dim)
        for pair, info in key["pairs"].items()
        for dim in RUBRIC
        if dim != "composition" or info["painting"]
    }
    if {(r["pair"], r["dimension"]) for r in template["rows"]} != expected:
        raise ValueError("incomplete packet template")
    for info in key["pairs"].values():
        for filename, digest in info["images"].items():
            if ev.sha((packet_dir / "review" / filename).read_bytes()) != digest:
                raise ValueError("packet image differs from reveal")
    reviewers, judgments, counts = set(), [], Counter()
    for path in ballots:
        b = json.loads(path.read_bytes())
        reviewer = b["reviewer"].strip()
        if (
            b["packet"] != key["packet"]
            or b["rubric"] != template["rubric"]
            or not reviewer
            or reviewer in reviewers
        ):
            raise ValueError("wrong packet/rubric or missing/duplicate reviewer")
        reviewers.add(reviewer)
        seen = set()
        for row in b["rows"]:
            pair, dim = row["pair"], row["dimension"]
            cell = pair, dim
            if cell not in expected or cell in seen or not row["reason"].strip():
                raise ValueError(
                    "unknown/duplicate dimension or missing localized reason"
                )
            seen.add(cell)
            choice = row["choice"]
            if choice not in ("left", "right", "tie", "unable"):
                raise ValueError("invalid blinded choice")
            info = key["pairs"][pair]
            outcome = choice
            if choice in ("left", "right"):
                outcome = "win" if choice == info["candidate_side"] else "loss"
            counts[pair, dim, outcome] += 1
            judgments.append(
                dict(
                    row,
                    case=info["case"],
                    revision=info["revision"],
                    split=info["split"],
                    reviewer=reviewer,
                    outcome=outcome,
                    control=info.get("control"),
                )
            )
        if seen != expected:
            raise ValueError(
                "incomplete ballot; use unable for an unjudgeable dimension"
            )
    result = dict(
        packet=key["packet"],
        rubric=template["rubric"],
        reviewers=len(reviewers),
        counts=[
            dict(pair=p, dimension=d, outcome=o, n=n)
            for (p, d, o), n in sorted(counts.items())
        ],
        judgments=judgments,
    )
    with output.open("x") as stream:
        json.dump(result, stream, indent=2)
    if output.resolve().parent == packet_dir.resolve():
        with (packet_dir / "report.md").open("a") as report:
            report.write(
                f"\n[Human results ({len(reviewers)} reviewers)](<{output.name}>)\n"
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    compare = commands.add_parser("packet")
    for name in ("baseline", "candidate", "output"):
        compare.add_argument(name, type=Path)
    compare.add_argument(
        "--viewer", type=Path, default=ev.ROOT / "integrations/web-viewer"
    )
    compare.add_argument("--candidate-viewer", type=Path)
    compare.add_argument(
        "--flat", action="store_true", help="fixed-native candidate flat diagnostic"
    )
    score = commands.add_parser("tally")
    score.add_argument("packet", type=Path)
    score.add_argument("output", type=Path)
    score.add_argument("ballots", type=Path, nargs="+")
    args = parser.parse_args()
    if args.command == "packet":
        packet(
            args.baseline.resolve(),
            args.candidate.resolve(),
            args.output.resolve(),
            args.viewer.resolve(),
            args.candidate_viewer.resolve() if args.candidate_viewer else None,
            args.flat,
        )
    else:
        tally(args.packet, args.ballots, args.output)
