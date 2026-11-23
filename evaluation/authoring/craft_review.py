"""Replay compact fresh-authoring exports into the existing blinded visual packet."""

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile

from craft_trials import MANIFEST, prepare, write_json
import pilot
import visual_cases as visual


def raw_actions(path):
    actions = pilot.read(path)
    if not isinstance(actions, list) or not actions or any(not isinstance(a, dict) for a in actions):
        raise ValueError(f"expected a non-empty exported action list in {path}")
    if not any(action.get("op") == "stroke" for action in actions):
        raise ValueError(f"no painted gestures in {path}")
    return actions


def capture_arm(brief_id, brief, source, folder, output):
    prepare(brief_id, folder)
    blank = folder / "blank.json"
    doc = pilot.read(blank)
    task = pilot.read(folder / "task.json")
    receipt = pilot.read(source / "receipt.json")
    actions_path = source / "actions.json"
    actions = raw_actions(actions_path)
    final_revision = len(actions)
    action_hash = pilot.digest(actions_path)
    for key, expected in (("brief_id", brief_id), ("actions_sha256", action_hash),
                          ("blank_sha256", task["blank_sha256"]), ("final_journal_revision", final_revision)):
        if key in receipt and receipt[key] != expected:
            raise ValueError(f"recorded {key} disagrees with the frozen setup or actions in {source}")

    doc["actions"] = actions
    study = folder / "painting.json"
    write_json(study, doc)
    source_hash = pilot.digest(study)
    revs = [final_revision]
    earlier = receipt.get("first_complete_revision")
    if not isinstance(earlier, int):
        observations = receipt.get("earlier_whole_painting_observations", ())
        history = [*receipt.get("whole_painting_observation_revisions", ()),
                   *receipt.get("earlier_whole_painting_observation_revisions", ()),
                   *(item["revision"] for item in observations)]
        earlier = max((rev for rev in history if isinstance(rev, int) and rev < final_revision), default=0)
    if 0 < earlier < final_revision:
        revs.insert(0, earlier)
    case = dict(source=str(source / "actions.json"), source_sha256=source_hash,
                detail_xywh=brief["details_xywh"][0], revisions=revs)
    visual.capture(case, study, folder)
    wire = folder / f"{final_revision}.brsl"
    state = visual.decode(wire.read_bytes())
    for key, actual in (("native_kernel", state.layout.kernel), ("history_engine", state.layout.engine),
                        ("final_journal_digest", state.stamp.digest)):
        if key in receipt and receipt[key] != actual:
            raise ValueError(f"replay {key} disagrees with author receipt in {source}")
    record = dict(workload=case, input_sha256=source_hash,
                  engine=state.layout.engine, kernel=state.layout.kernel)
    stem = folder / "view"
    _, native = visual.prepare_side(wire, record, final_revision, stem, output)
    with ZipFile(wire.with_suffix(".zip")) as archive:
        metadata = json.loads(archive.read("metadata.json"))
        if metadata["revision_id"] != state.stamp.digest:
            raise ValueError("native fields belong to a different replay revision")
    evidence = dict(native, revision=final_revision, revision_id=state.stamp.digest,
                    engine=state.layout.engine, kernel=state.layout.kernel,
                    author=receipt, actions_sha256=action_hash,
                    blank_sha256=task["blank_sha256"], counts=dict(Counter(a["op"] for a in actions)),
                    preceding_observation_revision=revs[0] if len(revs) == 2 else None,
                    stroke_tools=dict(Counter(a.get("tool", a.get("brush", "flat")) for a in actions if a["op"] == "stroke")),
                    native_rgb_sha256=hashlib.sha256(state.rgb).hexdigest(),
                    native_height_sha256=hashlib.sha256(state.height).hexdigest())
    return evidence, stem, wire


def packet(rows, output):
    spec = pilot.read(MANIFEST)
    output.mkdir(parents=True)
    cases, jobs, cohorts = [], [], {}
    for brief_id, baseline, candidate in rows:
        if brief_id in cohorts or brief_id not in spec["briefs"]:
            raise ValueError(f"unknown or duplicate brief {brief_id}")
        brief = spec["briefs"][brief_id]
        sides = [
            capture_arm(brief_id, brief, Path(source).resolve(), output / brief_id / label, output)
            for label, source in (("baseline", baseline), ("candidate", candidate))
        ]
        evidence, stems, wires = zip(*sides, strict=True)
        for key in ("blank_sha256", "canvas", "pitch_um", "datum_um", "engine", "kernel"):
            if evidence[0][key] != evidence[1][key]:
                raise ValueError(f"incompatible {key} in {brief_id}")
        jobs.extend(dict(wire=str(wire), png=str(stem.with_suffix(".rake.png")), flat=False)
                    for stem, wire in zip(stems, wires, strict=True))
        cohorts[brief_id] = dict(baseline=evidence[0], candidate=evidence[1])
        cases.append((dict(case=brief_id, intent=brief["brief"], painting=True, split="fresh-authoring",
                           revision=[e["revision"] for e in evidence], evidence=evidence), stems))
    profile = visual.render(pilot.ROOT / "integrations/web-viewer", jobs, output, "raking")
    review = output / "review"
    review.mkdir()
    visual.make_review(cases, review, output, "fresh-authoring", [profile], False)
    write_json(output / "comparison.json", dict(
        trial_manifest_sha256=pilot.digest(MANIFEST), cohorts=cohorts, renderer=profile,
        reviewer_policy="Keep the revealed coordinator and model opinions separate from human sign-off.",
    ))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--pair", action="append", nargs=3, required=True,
                        metavar=("BRIEF", "BASELINE_DIR", "CANDIDATE_DIR"))
    args = parser.parse_args()
    packet(args.pair, args.output.resolve())
