"""Validate retained round-relief-02 metadata against the native image and pointer evidence."""
from hashlib import sha256
import json
import math
from pathlib import Path


FACTORY = "Bristle/Bristle Round"
BRUSH_SHA256 = "2c44017185bf2e737d6e55c66928485169b94bdb0ef272649870e0d03626cb91"
PAPER_SHA256 = "055a117cedf02955d4573c8c87b302773860ce4d0a8962f6328f883a6957f6ba"
PAPER = dict(preset="Default/EX00 White Simple", color=dict(r=255, g=255, b=255),
             deckled_edges=False, paper_scale=100, visible=True)
POINTERS = ["POINTER_PRESS"] + ["POINTER_MOVE"] * 8 + ["POINTER_RELEASE"]
SAVES = {
    "paper": {"rgba_canvas": "preset-blank.png"},
    "empty": {"rgba_canvas": "blank.png", "rgba": "blank-layer.png", "bump": "blank-height.exr"},
    "one-stroke": {"rgba_canvas": "finished.png", "rgba": "layer-color.png", "bump": "paint-height.exr"},
}


def validate_reference(directory, pressure_percent, run_number, image_digests, poses):
    """Bind the exact bytes decoded by the scorer to a registered, independently labeled run."""
    directory = Path(directory)
    if type(pressure_percent) is not int or not 0 < pressure_percent <= 100:
        raise ValueError("Round pressure must be a whole percent from 1 to 100")
    case, run = f"round-p{pressure_percent}", f"run-{run_number}"
    capture_bytes = (directory / "capture.json").read_bytes()
    event_bytes = (directory / "events.json").read_bytes()
    events_digest = sha256(event_bytes).hexdigest()
    try:
        capture = json.loads(capture_bytes)
        if type(run_number) is not int or run_number not in (1, 2) or (capture["case"], capture["run"]) != (case, run):
            raise ValueError("Round case or independent run identity differs")
        identity = capture["identity"]
        if (identity["edition_greeting"], identity["version"], identity["build"],
            identity["session_paper"], identity["session_paper_sha256"]) != (
                "Rebelle 8 Pro here", "8.4.1", "8004001.2", "EX00 White Simple.png", PAPER_SHA256):
            raise ValueError("Round application, build or White Simple paper differs")
        if (capture["blank_rgb"] != {"blank.png": [255]*3, "preset-blank.png": [255]*3} or
                capture["blank_alpha_positive"] != 0 or capture["blank_height_nonzero"] != 0):
            raise ValueError("Round capture must report an untouched white blank with zero alpha and height")
        required = {"blank.png", "finished.png", "layer-color.png"}
        if (not required.issubset(image_digests) or capture["sha256"]["events.json"] != events_digest or
                any(capture["sha256"][name] != digest for name, digest in image_digests.items())):
            raise ValueError("Round native image or pointer log digest differs from capture.json")

        events = json.loads(event_bytes)
        run_id = f"{case}-{run}"
        bookmark = run_id + "-one-stroke"
        if (events[0]["received"] != identity["edition_greeting"] or
                events[-2]["sent"] != dict(event_type="BOOKMARK", id=bookmark) or
                json.loads(events[-1]["received"]) != {"id": bookmark} or
                capture["post_save_bookmark_confirmed"] is not True):
            raise ValueError("Round pointer log lacks the run's acknowledged completion bookmark")
        commands = [(row["ms"], row["sent"]) for row in events
                    if "sent" in row and row["sent"]["event_type"] != "BOOKMARK"]
        expected = ["NEW_ARTWORK", "SET_PAPER", "SAVE", "SET_RANDOM_SEED", "SET_BRUSH", "SAVE",
                    *POINTERS, "SAVE"]
        if [event["event_type"] for _, event in commands] != expected or len(poses) != len(POINTERS):
            raise ValueError("Round requires one fresh canvas, one brush setup and ten ordered pointer events")
        setup = [event for _, event in commands[:6]]
        if (setup[0] != dict(event_type="NEW_ARTWORK", width=320, height=260, units="px", dpi=254, paper=PAPER)
                or setup[1] != dict(event_type="SET_PAPER", **PAPER)
                or setup[3] != dict(event_type="SET_RANDOM_SEED", seed=2026)):
            raise ValueError("Round canvas, paper or seed differs from the registered setup")
        asset = capture["installed_asset"]
        brush = setup[4]
        preset = brush["preset"]
        if (capture["preset"] != FACTORY or asset["name"] != "Bristle Round" or
                asset["brush_id"] != "AQUARELLE_PAINT_OIL" or asset["installed_sha256"] != BRUSH_SHA256 or
                not math.isclose(asset["loading"], .85, abs_tol=1e-6) or
                brush != dict(event_type="SET_BRUSH", tool="OIL_AND_ACRYLIC", preset=preset,
                              size_px=40, color=dict(r=66, g=93, b=98))):
            raise ValueError("Round brush, nominal size, saved load or pigment differs")
        if preset != FACTORY and (
                Path(preset).parts[-3:] != ("private-presets", run_id, "Bristle Round.rebelle-brush.png")
                or capture.get("working_copy_initial_sha256") != BRUSH_SHA256):
            raise ValueError("Round private preset lacks a registered run path or factory-origin digest")

        for event, save_id in [(setup[2], "paper"), (setup[5], "empty"), (commands[-1][1], "one-stroke")]:
            if event["id"] != save_id or any(Path(event[channel]["filename"]).name != filename
                                             for channel, filename in SAVES[save_id].items()):
                raise ValueError("Round paper, blank or painted export does not identify its native channels")
        press_ms = commands[6][0]
        offsets = []
        for (ms, event), (expected_ms, x, y, pressure, rotation) in zip(commands[6:-1], poses):
            offset = ms - press_ms
            expected_pressure = 0 if event["event_type"] == "POINTER_RELEASE" else pressure_percent / 100
            if (pressure != expected_pressure or
                    event != dict(event_type=event["event_type"], pos=dict(x=x, y=y),
                                  pressure=pressure, rotation=rotation) or
                    (offsets and offset <= offsets[-1]) or not abs(offset - expected_ms) <= 20):
                raise ValueError("Round pointer pose or send timing differs from the registered stroke")
            offsets.append(offset)
        max_error = max(abs(offset - pose[0]) for offset, pose in zip(offsets, poses))
        if (capture["within_timing_tolerance"] is not True or
                capture["actual_send_ms_from_press"] != [round(offset, 3) for offset in offsets] or
                not math.isclose(capture["maximum_send_error_ms"], max_error, abs_tol=.001)):
            raise ValueError("Round timing receipt differs from the pointer log")
    except (KeyError, IndexError, TypeError, AttributeError) as error:
        raise ValueError(f"{directory}: malformed Round capture or pointer log ({error})") from error

    return dict(case=case, run=run, capture_sha256=sha256(capture_bytes).hexdigest(),
                events_sha256=events_digest, image_sha256=dict(image_digests), maximum_send_error_ms=max_error,
                preset_source="factory" if preset == FACTORY else "registered-private-copy",
                saved_loading=asset["loading"], version=identity["version"], build=identity["build"],
                edition_evidence="Pro session greeting; license entitlement unverified")
