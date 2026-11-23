"""Bridge two sealed final authoring states to a visual/1 ballot (operator CLI)."""
import argparse
import json
from pathlib import Path
import tempfile
from zipfile import ZipFile

import pilot
import visual_cases as visual


def arm(folder, side, packet):
    row = pilot.read(folder / "receipt.json")
    if not (folder / "seal.sha256").is_file() or row["attempt"] != folder.name or row["status"] != "complete":
        raise ValueError("select a sealed, completed attempt by its recorded ID")

    def registered(name):
        path = folder / name
        if (not path.resolve().is_relative_to(folder) or
                row["artifacts"].get(name) != pilot.digest(path)):
            raise ValueError(f"unregistered attempt artifact: {name}")
        return path

    def reopened_head(name):
        head, measurement = map(json.loads, registered(f"{name}-reopen.out").read_bytes().splitlines())
        if (not measurement["ok"]
                or (head["revision"], head["revision_id"]) != (measurement["revision"], measurement["revision_id"])):
            raise ValueError("reopened measurement disagrees with its journal head")
        return head

    task_path = registered("artist/task.json")
    task = pilot.read(task_path)
    # Only the versioned public brief can supply text to the blinded packet.
    public = {p.stem:p for p in (pilot.HERE / "tasks").glob("*.json")}.get(row["task"])
    if public is None or task != pilot.read(public) or pilot.digest(task_path) != row["pins"]["task_sha256"]:
        raise ValueError("unknown task version")
    assignment = row["assignment"]
    prefix = f"review/{assignment}/"
    assigned = pilot.read(registered(prefix + "assignment.json"))
    if (assigned["assignment"], assigned["rubric"], assigned["brief"]) != (assignment, task["rubric"], task["brief"]):
        raise ValueError("assignment disagrees with sealed task")

    if (row["pins"]["budget"] != task["budget"] or row["pins"]["fixture_sha256"] != task["fixture_sha256"]
            or pilot.digest(registered("artist/" + task["fixture"])) != task["fixture_sha256"]):
        raise ValueError("task and registered start or budget disagree")
    if task["kind"] == "revision":
        source_head = reopened_head("before")
        with ZipFile(registered("before.zip")) as source:
            if (source_head["revision_id"] != task["revision_id"]
                    or json.loads(source.read("metadata.json"))["revision"] != source_head["revision"]):
                raise ValueError("revision source differs from task")
            for name, member in [("before.png","appearance.png"), ("before.npy","free_surface_um.npy")]:
                if (pilot.digest(registered(prefix + name)) != assigned["assets"][name]
                        or visual.ev.sha(source.read(member)) != assigned["assets"][name]):
                    raise ValueError("registered source assets disagree")
    study = registered("after.json")
    native = packet / side
    native.mkdir()
    final_head = reopened_head("after")
    with ZipFile(registered("after.zip")) as archive:
        meta = json.loads(archive.read("metadata.json"))
        rev = meta["revision"]
        if final_head["revision_id"] != row["final_revision_id"] or final_head["revision"] != rev:
            raise ValueError("capture disagrees with sealed journal head")
        width, height = meta["canvas_size"]
        crop = task.get("target_xywh", [width//4, height//4, max(1,width//2), max(1,height//2)])
        case = dict(source="after.json", source_sha256=pilot.digest(study), detail_xywh=crop, revisions=[rev])
        visual.capture(case, study, native)
        wire = native / f"{rev}.brsl"
        with ZipFile(wire.with_suffix(".zip")) as replay:
            if json.loads(replay.read("metadata.json")) != meta:
                raise ValueError("recapture registration differs from sealed measurement")
            for asset, field in [("after.png","appearance.png"), ("after.npy","free_surface_um.npy")]:
                data = archive.read(field)
                if (pilot.digest(registered(prefix + asset)) != assigned["assets"][asset]
                        or visual.ev.sha(data) != assigned["assets"][asset] or data != replay.read(field)):
                    raise ValueError(f"registered {asset} differs from native recapture")

    stem = native / "view"
    record = dict(workload=case, input_sha256=case["source_sha256"], engine=meta["engine"], kernel=meta["kernel"])
    state, provenance = visual.prepare_side(wire, record, rev, stem, packet)
    provenance.update(attempt=row["attempt"], assignment=assignment, seal=pilot.digest(folder/"receipt.json"),
                      registered_final_assets={k:v for k,v in assigned["assets"].items() if k.startswith("after.")},
                      revision=rev, revision_id=meta["revision_id"], journal_revision_id=final_head["revision_id"],
                      wire_sha256=pilot.digest(wire))
    return task, row["pins"], state, provenance, stem, wire


def bridge(cohort, left_id, right_id, output):
    cohort, output = cohort.resolve(), output.resolve()
    if output.is_relative_to(cohort) or output.exists():
        raise ValueError("choose a fresh packet directory outside the sealed cohort")
    if left_id == right_id or any(Path(x).name != x or x in ("", ".", "..") for x in (left_id, right_id)):
        raise ValueError("select two distinct attempt IDs")
    seals = {p.parent.name: pilot.digest(p) for p in cohort.glob("*/receipt.json")}
    inventory = pilot.summarize(cohort)  # Verify seals and registered artifacts, retain all outcomes.
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as scratch:
        packet = Path(scratch) / "packet"
        packet.mkdir()
        sides = [arm(cohort / attempt, side, packet)
                 for attempt, side in zip((left_id,right_id), ("baseline","candidate"))]
        tasks, pins, states, provenance, stems, wires = zip(*sides)
        if pins[0] != pins[1] or tasks[0] != tasks[1]:
            raise ValueError("attempts have different task, budget, engine, or renderer pins")
        if pins[0]["library_sha256"] != pilot.digest(Path(visual.ev.engine.binding()._name)):
            raise ValueError("executing native library differs from sealed attempts")
        layouts = [(s.layout.canvas, s.layout.view, s.layout.pitch_um, s.layout.datum_um,
                    s.layout.engine, s.layout.kernel) for s in states]
        if layouts[0] != layouts[1]:
            raise ValueError("incompatible native framing")
        task = tasks[0]
        jobs = [dict(wire=str(w), png=str(p.with_suffix(".rake.png")), flat=False) for w,p in zip(wires, stems)]
        profile = visual.render(pilot.ROOT/"integrations/web-viewer", jobs, Path(scratch), "render")
        profile["overview"] = "native unlit sRGB"
        profile["detail"] = "1:1 native unlit crop"
        revisions = [p["revision"] for p in provenance]
        info = dict(case=task["id"], revision=revisions[0] if revisions[0] == revisions[1] else revisions, split="authoring", painting=task["kind"]=="original",
                    intent=task["brief"]+" "+task["success_checks"], evidence=provenance)
        review = packet / "review"
        review.mkdir()
        visual.make_review([(info, stems)], review, packet, "sealed-authoring", [profile], False)
        reveal = pilot.read(packet/"reveal.json")
        public_pairs = []
        for key, pair in reveal["pairs"].items():
            public_pairs.append(dict(pair=key, intent=info["intent"], images=pair["images"],
                                     detail_xywh=pilot.read(stems[0].parent/"source.json")["detail_xywh"]))
        pilot.save(review/"packet.json", dict(packet=reveal["packet"], rubric="visual/1",
                   authoring_rubric=task["rubric"], dimensions={r["dimension"]: visual.RUBRIC[r["dimension"]] for r in pilot.read(review/"ballot.json")["rows"]},
                   views={"overview":profile["overview"], "detail":profile["detail"], "rake":"640 × 360 WebGL2 raking light"},
                   pairs=public_pairs, ballot="ballot.json"))
        pilot.save(packet/"comparison.json", dict(cohort=inventory, selected=[left_id,right_id],
                   verified_receipts=seals, human_judgments=None))
        (packet/"report.md").write_text("# Sealed authoring comparison\n\n"
            "Raking view uses the visual/1 WebGL2 renderer. Only review/ goes to reviewers.\n\n"
            "Human reviewers: 0. No human judgments are available. See results.json for returned ballots.\n")
        if (pilot.summarize(cohort) != inventory or
                any(pilot.digest(cohort/k/"receipt.json") != h for k,h in seals.items())):
            raise ValueError("cohort changed during packet production")
        packet.rename(output)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("cohort", type=Path)
    p.add_argument("first")
    p.add_argument("second")
    p.add_argument("output", type=Path)
    args = p.parse_args()
    bridge(args.cohort,args.first,args.second,args.output)
