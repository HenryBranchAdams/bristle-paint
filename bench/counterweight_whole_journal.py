"""Author and verify a persistent full-size Counterweight oil journal."""

import argparse
from contextlib import closing
import hashlib
import json
from pathlib import Path
import platform
import shutil
from time import perf_counter

from PIL import Image

from counterweight import GESTURE_SHA, PASSAGE, ROOT, document, peak_mib, write_report
from counterweight_journal import cached_times, digest
from engine import ENGINE_ID, NATIVE_ID, compile_native
from paint import Session, existing_native_path, fork, new_session


HELD_OUT_CROP = [1856, 1516, 256, 260]
HELD_OUT_STROKE = 416


def timed(report, name, run):
    start = perf_counter()
    result = run()
    report[name] = perf_counter() - start
    return result


def preview(session, filename, crop=None, *, summary=False):
    request = dict(op="observe", paint_summary=summary)
    if crop is not None:
        request["crop"] = crop
    result = session.handle(request)
    shutil.copyfile(result["image"], filename)
    with Image.open(filename) as image:
        size = image.size
        decoded = hashlib.sha256(image.convert("RGB").tobytes()).hexdigest()
    assert size == ((2400, 2400) if crop is None else tuple(crop[2:]))
    return result, dict(size=size, decoded_rgb_sha256=decoded)


def edit_request(action, revision, revision_id=None):
    request = dict(action, id=f"counterweight/{revision}", if_revision=revision - 1)
    if action["op"] == "stroke":
        request["preview"] = False
    if revision_id is not None:
        request["if_revision_id"] = revision_id
    return request


def held_out_passage(session, actions, output):
    source = actions[HELD_OUT_STROKE - 1]
    brush = source["brush"]
    assert brush == "flat15" and all(action.get("brush") != brush for action in actions[HELD_OUT_STROKE:])
    before, initial = preview(session, output / "Held-out-before.png", HELD_OUT_CROP, summary=True)
    assert before["brushes"][brush]["load"] > 0
    marks = []
    for dx, dy, peak in ((29, 18, .47), (57, 32, .33)):
        stroke = session.handle(dict(op="set-pressure", stroke=source, peak=peak))["stroke"]
        stroke["points"] = [[t, x + dx, y + dy, force, roll, lean]
                            for t, x, y, force, roll, lean in stroke["points"]]
        t, x, y, force, roll, lean = stroke["points"][-1]
        stroke["points"].extend([[t + 40, x - 2, y + 6, force * .4, roll, lean],
                                 [t + 90, x - 4, y + 13, 0., roll, lean]])
        response = session.handle(edit_request(stroke, session.revision + 1, session.digest))
        marks.append(dict(revision=response["revision"], peak=peak, offset_px=[dx, dy],
                          output=response["last_stroke"], remaining_stock=response["brushes"][brush],
                          paint_ledger_residual=response["balance_error"]))
    after, final = preview(session, output / "Held-out-after.png", HELD_OUT_CROP, summary=True)
    assert after["revision"] == before["revision"] + len(marks)
    assert initial["decoded_rgb_sha256"] != final["decoded_rgb_sha256"]
    for data, receipt in ((initial, before), (final, after)):
        data.update(revision_id=receipt["revision_id"], revision=receipt["revision"],
                    paint_summary=receipt["paint_summary"], brush_stock=receipt["brushes"][brush])
    return dict(crop=HELD_OUT_CROP, source_stroke=HELD_OUT_STROKE, source_loads=[414, 415],
                nearby_archived_strokes=[42, 48, 253, 256, 259, 262, 265, 292, 416, 419],
                brush=brush, brush_width_pixels=60, reloaded=False, first=initial, last=final, strokes=marks)


def author(spec, actions, roi, output):
    stored = output / "Counterweight.sqlite"
    prefix, end = PASSAGE[0] - 1, PASSAGE[1]
    report = dict(status="authoring", engine=ENGINE_ID, native=NATIVE_ID, platform=platform.platform(),
                  gesture_sha256=GESTURE_SHA, canvas=[2400, 2400], roi=roi,
                  tip_transfer=spec["canvas"]["ground_map"]["tip_transfer"],
                  pressure_solver=spec["wet_rework"]["pressure_solver"])
    path = output / "receipt.json"
    before, after = (dict(load=0., stroke=0., wait=0.) for _ in range(2))
    write_report(path, report)
    timed(report, "journal_creation_s", lambda: new_session(stored, spec))
    with closing(Session(stored)) as live:
        for i, action in enumerate(actions[:end], 1):
            start = perf_counter()
            reply = live.handle(edit_request(action, i))
            assert reply["revision"] == i
            group = before if i <= prefix else after
            group[action["op"]] += perf_counter() - start
            if i % 50 == 0:
                report.update(revision=i, authoring_prefix_s=before, authoring_passage_s=after,
                              authoring_peak_mib=peak_mib())
                write_report(path, report)
                print(f"Authored action {i} of {end}, peak {peak_mib():.1f} MiB", flush=True)
            if i == prefix:
                initial, report["underpaint"] = timed(report, "live_underpaint_inspection_s", lambda: preview(
                    live, output / "Underpaint.png", roi, summary=True))
                report["underpaint"]["paint_summary"] = initial["paint_summary"]
        report.update(authoring_prefix_s=before, authoring_passage_s=after, authoring_peak_mib=peak_mib())
        full, report["full"] = timed(report, "live_full_inspection_s", lambda: preview(
            live, output / "Counterweight.png"))
        crop, report["detail"] = timed(report, "live_detail_inspection_s", lambda: preview(
            live, output / "Glints.png", roi, summary=True))
        crop_view = {key: value for key, value in crop.items() if key != "paint_summary"}
        report["detail"]["paint_summary"] = crop["paint_summary"]
        report["final"] = digest(live, roi)
        report["inspection_peak_mib"] = peak_mib()
        assert full["revision"] == crop["revision"] == end
        assert full["revision_id"] == crop["revision_id"] == report["final"]["revision_id"]
    report["cached"] = cached_times(stored, full, crop_view, roi)
    report.update(status="authored", revision=end, journal_bytes=stored.stat().st_size)
    write_report(path, report)
    print(f"Authored all {end} actions and saved the painting and verified previews", flush=True)


def edit(actions, roi, output):
    stored = output / "Counterweight.sqlite"
    branch = output / "Counterweight-glint-edit.sqlite"
    path = output / "receipt.json"
    report = json.loads(path.read_text())
    expected = report["final"]
    end = PASSAGE[1]
    assert report["native"] == NATIVE_ID and report["engine"] == ENGINE_ID and report["revision"] == end
    timed(report, "fork_creation_s", lambda: fork(stored, end, branch))
    with closing(Session(stored)) as source, closing(Session(branch)) as forked:
        cached = source.handle(dict(op="observe"))
        assert source._engine is None and cached["revision_id"] == expected["revision_id"]
        source_png = Path(cached["image"])
        target, _ = forked.preview_path(end, None, 1, None)
        receipt = json.loads(source.observation_path(source_png).read_text())
        assert cached["revision_id"] == receipt["revision_id"]
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source_png, target)
        receipt["preview"] = str(target)
        write_report(forked.observation_path(target), receipt)
    with closing(Session(branch)) as reopened:
        cached = timed(report, "branch_cached_inspection_s", lambda: reopened.handle(dict(op="observe")))
        assert reopened._engine is None and cached["revision_id"] == expected["revision_id"]
        report.update(status="reconstructing", edited_action=end + 1)
        write_report(path, report)
        print("Verified cached branched image without native state. Reconstructing on the next actual stroke.", flush=True)
        sync = reopened.sync
        pending_events = reopened.pending_events

        def replay_progress():
            for row in pending_events():
                yield row
                if row["rev"] % 50 == 0:
                    print(f"Reconstructed action {row['rev']} of {end}, peak {peak_mib():.1f} MiB", flush=True)

        def verify_reconstruction():
            assert digest(reopened, roi) == expected
            decoded = hashlib.sha256(reopened.engine.pixels()[2]).hexdigest()
            assert decoded == report["full"]["decoded_rgb_sha256"]
            return decoded

        def measure_sync():
            timed(report, "first_edit_reconstruction_s", sync)
            report["first_edit_reconstruction_peak_mib"] = peak_mib()
            report["reconstructed_full_rgb_sha256"] = timed(
                report, "first_edit_reconstruction_verification_s", verify_reconstruction)

        reopened.pending_events = replay_progress
        reopened.sync = measure_sync
        glint = reopened.handle(dict(op="set-pressure", stroke=actions[end - 1], peak=.24))["stroke"]
        reply = timed(report, "first_edit_s_including_verification", lambda: reopened.handle(
            edit_request(glint, end + 1, expected["revision_id"])))
        report["first_edit_s_excluding_verification"] = (report["first_edit_s_including_verification"] -
                                                          report["first_edit_reconstruction_verification_s"])
        reopened.sync = sync
        reopened.pending_events = pending_events
        assert reply["revision"] == end + 1
        result, report["edited_detail"] = timed(report, "edited_detail_inspection_s", lambda: preview(
            reopened, output / "Alternate-glint.png", roi, summary=True))
        report["edited_detail"]["paint_summary"] = result["paint_summary"]
        report["edited_detail"]["revision_id"] = reply["revision_id"]
        report["held_out_passage"] = timed(report, "held_out_passage_s", lambda: held_out_passage(
            reopened, actions, output))
    with closing(Session(stored)) as source:
        assert source.handle(dict(op="observe"))["revision_id"] == expected["revision_id"]
    report.update(status="complete", first_edit_process_peak_mib=peak_mib(), original_preserved=True)
    write_report(path, report)
    print("Reconstructed the full image exactly, then added the alternate glint and held-out passage on the fork",
          flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--output", type=Path, default=ROOT / "outputs/current-oil-counterweight")
    parser.add_argument("--edit", action="store_true", help="measure the first edit after a cached reopen")
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    spec, actions, _, roi = document(args.archive, None)
    if args.edit:
        edit(actions, roi, output)
    else:
        binary = existing_native_path()
        if not binary.is_file():
            compile_native(binary)
        spec.pop("actions", None)
        spec["canvas"]["ground_map"]["tip_transfer"] = "local_relief"
        spec["wet_rework"]["pressure_solver"] = "fast"
        author(spec, actions, roi, output)


if __name__ == "__main__":
    main()
