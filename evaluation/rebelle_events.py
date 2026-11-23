"""Export and verify a bounded Motion IO fixture using official JSON events."""

import argparse
import gzip
import json
import math
from pathlib import Path, PureWindowsPath
import re

from paint_comparison import EXTERNAL_REASON, PROTOCOL, read_protocol, verified_file
import evaluate as ev

CASE = "visual-profile"
OPERATION = "depletion"
BOOKMARK = "bristle-issue-27-depletion-saved"
EXPORTS = {"rgba": "paint-color.exr", "bump": "paint-relief.exr", "rgba_canvas": "rendered.png"}
FIELDS = {
    "rgba": "Paint color field; retain alpha and verify encoding in the exported file.",
    "bump": "Paint bump without paper texture; units and datum uncalibrated.",
    "rgba_canvas": "Rebelle-rendered canvas, not common-renderer output.",
    "registration": "Full-canvas top-left pixels; EXR window and orientation must be checked.",
}
CAPABILITIES = {
    "motion_io": "Fixture targets Motion IO 8.2+ within major version 8. BOOKMARK is read from stdout.",
    "rebelle_pro_websocket": "Separate transport. File LOAD and SAVE since 8.3; 8.4 restricts paths and defaults to IPv4 loopback. This exporter does not send WebSocket messages.",
    "motion_io_only": "Frame envelope and frame-based replay; rotate_multi_color_brush is documented as Motion IO only.",
    "websocket_only": "SET_ENGINE_PARAMS.show_wet since 8.2.",
    "excluded": "SIMULATION is for watercolor, ink and water. It does not establish oil equivalence.",
}


def target():
    case = next(c for c in ev.REGISTRY["cases"] if c["id"] == CASE)
    source = verified_file(ev.ROOT, case["source"], case["source_sha256"])
    doc = json.loads(gzip.decompress(source.read_bytes()))
    canvas = doc["canvas"]
    scale = canvas["pixels_per_unit"]
    pitch = canvas["ground_map"]["mm_per_unit"] / scale
    load, stroke = doc["actions"][:2]
    return dict(
        source_sha256=case["source_sha256"], case=CASE, revision=2,
        canvas_px=[canvas["width"], canvas["height"]],
        pitch_mm=pitch, paper_srgb=canvas["paper"], seed=doc["seed"],
        path=[[ms, x, y, pressure, rotation]
              for ms, x, y, pressure, rotation in stroke["points"]],
        load=load, brush=stroke["brush"],
    )


def rgb(hex_color):
    return dict(zip("rgb", bytes.fromhex(hex_color.removeprefix("#"))))


def fixture(version, preset, width, output_dir):
    match = re.fullmatch(r"8\.(\d+)(?:\.\d+)?", version)
    if not match or int(match[1]) < 2:
        raise ValueError("fixture requires a declared Motion IO 8.2+ version in major version 8")
    if not preset.strip() or not 1 <= width <= 320:
        raise ValueError("provide an installed oil preset and brush size from 1 to 320 px")
    path = Path(output_dir)
    windows = PureWindowsPath(output_dir)
    if not (path.is_absolute() or windows.is_absolute()) or ".." in re.split(r"[/\\]", output_dir):
        raise ValueError("vendor output directory must be absolute and contain no parent traversal")
    if windows.is_absolute() and not path.is_absolute():
        path = windows

    t = target()
    events = [
        dict(event_type="NEW_ARTWORK", width=t["canvas_px"][0], height=t["canvas_px"][1],
             units="px", dpi=round(25.4 / t["pitch_mm"]),
             paper=dict(color=rgb(t["paper_srgb"]), deckled_edges=False)),
        dict(event_type="SET_RANDOM_SEED", seed=t["seed"]),
        dict(event_type="SET_BRUSH", tool="OIL_AND_ACRYLIC", preset=preset,
             size_px=width, color=rgb(t["load"]["color"])),
    ]
    # One timestamp per 5 ms frame preserves the native command offsets.
    frames = [dict(events=[]) for _ in range(t["path"][-1][0] // 5 + 1)]
    frames[0]["events"].extend(events)
    for index, (ms, x, y, pressure, rotation) in enumerate(t["path"]):
        kind = ("PRESS" if index == 0 else "RELEASE" if index == len(t["path"]) - 1 else "MOVE")
        frames[ms // 5]["events"].append(dict(event_type=f"POINTER_{kind}", pos=dict(x=x, y=y),
                                              pressure=pressure, rotation=rotation))
    frames.append(dict(events=[
        dict(event_type="SAVE", **{field: dict(filename=str(path / filename))
                                   for field, filename in EXPORTS.items()}),
        dict(event_type="BOOKMARK", id=BOOKMARK),
    ]))
    return dict(frames=frames)


def export(output, version, preset, width, vendor_output):
    events = fixture(version, preset, width, vendor_output)
    output.mkdir(parents=True)
    ev.save(output / "events.json", events)
    ev.save(output / "manifest.json", dict(
        version=1, operation=OPERATION, status="unrun", reason=EXTERNAL_REASON,
        application="Rebelle Motion IO", target_version=version, preset=preset, size_px=width,
        output_dir=vendor_output, events_sha256=ev.sha((output / "events.json").read_bytes()),
        protocol_sha256=ev.sha(PROTOCOL.read_bytes()), frame_interval_ms=5,
        target=target(), exports=EXPORTS, fields=FIELDS,
        capabilities=CAPABILITIES,
        limits=["Frame indices encode command timing; application playback and oil timing are unverified.",
                "Preset size is a command; measure visible width on the exported mark.",
                "Native mass and Rebelle loading are not calibrated. Paper treatments differ.",
                "Native rendered light settings and Rebelle default rendered settings differ."],
    ))


def validate_export(directory):
    manifest = json.loads((directory / "manifest.json").read_bytes())
    if (type(manifest["version"]) is not int or manifest["version"] != 1
            or manifest["status"] != "unrun" or manifest["operation"] != OPERATION
            or manifest["application"] != "Rebelle Motion IO" or manifest["target"] != target()
            or manifest["protocol_sha256"] != ev.sha(PROTOCOL.read_bytes())
            or manifest["exports"] != EXPORTS or manifest["frame_interval_ms"] != 5):
        raise ValueError("incompatible Motion IO manifest")
    events = verified_file(directory, "events.json", manifest["events_sha256"])
    expected = fixture(manifest["target_version"], manifest["preset"], manifest["size_px"],
                       manifest["output_dir"])
    if json.loads(events.read_bytes()) != expected:
        raise ValueError("events differ from the supported Motion IO fixture")
    return manifest


def validate_capture(directory, fixture_dir, bristle_packet):
    """Check a locally retained fixture execution and classify reported matching."""
    from PIL import Image

    manifest = validate_export(fixture_dir)
    capture = json.loads((directory / "capture.json").read_bytes())
    t = manifest["target"]
    identity = (capture["application"], capture["application_version"], capture["events_sha256"])
    if type(capture["version"]) is not int or capture["version"] != 1 or identity != (
        manifest["application"], manifest["target_version"], manifest["events_sha256"]
    ):
        raise ValueError("capture version or fixture identity differs")
    for field in ("operator", "asset_rights", "technique", "loading", "ground", "lighting",
                  "export_settings", "material_limits"):
        if not isinstance(capture[field], str) or not capture[field].strip():
            raise ValueError(f"capture requires {field}")
    if type(capture["exit_code"]) is not int or capture["exit_code"] != 0:
        raise ValueError("application did not exit successfully")
    artifacts = capture["artifacts"]
    if set(artifacts) != {*EXPORTS.values(), "stdout.log"}:
        raise ValueError("missing or unexpected Motion IO evidence")
    paths = {name: verified_file(directory, name, digest) for name, digest in artifacts.items()}
    if not any(BOOKMARK in line and "BOOKMARK" in line
               for line in paths["stdout.log"].read_text().splitlines()):
        raise ValueError("missing completion BOOKMARK in retained stdout")
    for field in ("rgba", "bump"):
        with paths[EXPORTS[field]].open("rb") as stream:
            if stream.read(4) != b"\x76\x2f\x31\x01":
                raise ValueError(f"{field} is missing an OpenEXR header")
    with Image.open(paths[EXPORTS["rgba_canvas"]]) as image:
        if image.format != "PNG" or list(image.size) != t["canvas_px"]:
            raise ValueError("rendered capture has wrong format or framing")
        image.load()

    packet = json.loads((bristle_packet / "comparison.json").read_bytes())
    if packet["version"] != 1 or packet["protocol_sha256"] != manifest["protocol_sha256"]:
        raise ValueError("Bristle packet uses a different comparison protocol")
    state = packet["baseline"]["states"][f"{CASE}-2"]
    if (state["source"]["sha256"], state["native"]["canvas"],
            state["native"]["pitch_um"]) != (t["source_sha256"], t["canvas_px"], 1000 * t["pitch_mm"]):
        raise ValueError("Bristle state does not match fixture registration")
    overview = state["images"]["overview"]
    verified_file(bristle_packet, overview, state["image_sha256"][overview])

    policy = read_protocol()["matching"]
    mode, attempts = capture["preset_mode"], capture["attempts"]
    if type(attempts) is not int or not (
        (mode == "default" and attempts == 0)
        or (mode == "tuned" and 1 <= attempts <= policy["tuned_attempt_limit"])
    ):
        raise ValueError("invalid default/tuned attempt count")
    widths = capture["visible_width_px"]
    if len(widths) != 2 or not all(type(w) in (int, float) and math.isfinite(w) and w > 0
                                   for w in widths):
        raise ValueError("provide positive observed Bristle and Rebelle widths")
    pitch = capture["pitch_mm"]
    if pitch is not None and (type(pitch) not in (int, float) or not math.isfinite(pitch) or pitch <= 0):
        raise ValueError("invalid external physical pitch")
    matching = dict(
        input_path="same declared position/pressure/rotation commands; actual playback timing unverified",
        width_within_tolerance=abs(widths[1] / widths[0] - 1)
        <= policy["visible_width_relative_tolerance"],
        scale_within_tolerance=None if pitch is None else abs(pitch / t["pitch_mm"] - 1)
        <= policy["physical_scale_relative_tolerance"],
        lighting="application-specific",
        ground="different treatment",
        height="qualitative only",
    )
    return dict(version=1, status="partial-match", operation=OPERATION, matching=matching,
                fields=FIELDS, provenance=capture, fixture=manifest,
                bristle_overview_sha256=state["image_sha256"][overview])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    writer = commands.add_parser("export")
    writer.add_argument("directory", type=Path)
    writer.add_argument("--version", required=True)
    writer.add_argument("--preset", required=True)
    writer.add_argument("--size-px", required=True, type=int)
    writer.add_argument("--vendor-output", required=True)
    checker = commands.add_parser("validate")
    checker.add_argument("directory", type=Path)
    capture = commands.add_parser("capture-check")
    capture.add_argument("directory", type=Path)
    capture.add_argument("fixture", type=Path)
    capture.add_argument("bristle_packet", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == "export":
            export(args.directory, args.version, args.preset, args.size_px, args.vendor_output)
        elif args.command == "validate":
            validate_export(args.directory)
            print("Valid documented event fixture. External execution remains unrun.")
        else:
            print(json.dumps(validate_capture(args.directory, args.fixture, args.bristle_packet), indent=2))
    except (KeyError, TypeError, ValueError, OSError) as exc:
        parser.exit(1, f"Rebelle evidence error: {exc}\n")


if __name__ == "__main__":
    main()
