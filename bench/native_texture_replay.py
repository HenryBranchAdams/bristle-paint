"""Export paired native color and topography from a bounded replay."""
import argparse
from array import array
import hashlib
import json
import math
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))
from engine import ENGINE_ID, NATIVE_ID, Engine, png
from measurement import entry, write_plane


LIGHT = dict(azimuth_deg=180, elevation_deg=25, ambient=.4)
PLANES = ("amount", "mobile", "bound", "tracer", "free_surface_um", "firm_surface_um")
MAX_CROP_SITES = 128_000
MAX_FRAMES = 240


def digest(data):
    return hashlib.sha256(data).hexdigest()


def f32le(values):
    if sys.byteorder != "little":
        values = array("f", values)
        values.byteswap()
    return values.tobytes()


def action_state(brush):
    planes = PLANES + (("buried", "buried_tracer") if "wet_rework" in brush.config else ())
    return dict(albedo=digest(brush.pixels(albedo=True)[2]),
                material={name: digest(f32le(brush.surface(name))) for name in planes},
                brush={name: digest(f32le(brush.hair_states(name))) for name in brush.brushes},
                stats=brush.stats())


def baseline(document, actions):
    with Engine(document) as brush:
        states = [action_state(brush)]
        for action in actions:
            brush.apply(action)
            states.append(action_state(brush))
        return states


def frame(archive, brush, crop, index, revision, local_ms, elapsed_ms, phase):
    width, height = crop[2:]
    color = brush.pixels(crop, albedo=True)
    height_values = brush.surface("free_surface_um", crop)
    height_data = f32le(height_values)
    directional = brush.illuminate(color[2], LIGHT, crop)
    folder = f"frames/{index:04d}"
    archive.writestr(entry(folder + "/albedo.png"), png(color))
    write_plane(archive, folder + "/free_surface_um", "<f4", width, height, height_data)
    archive.writestr(entry(folder + "/directional.png"), png((width, height, directional)))
    return dict(folder=folder, revision=revision, local_ms=local_ms, time_ms=elapsed_ms,
                phase=phase, albedo_rgb_sha256=digest(color[2]),
                height_f32le_sha256=digest(height_data), directional_rgb_sha256=digest(directional),
                height_range_um=[min(height_values), max(height_values)])


def run(study, output, crop, every_ms, through=None):
    source = study.read_bytes()
    document = json.loads(source)
    actions = document.pop("actions")
    if through is not None:
        if through < 1 or through > len(actions):
            raise ValueError("--through must identify an existing action")
        actions = actions[:through]
    if "ground_map" not in document["canvas"]:
        raise ValueError("a mapped support is required for micrometre height and directional light")
    if not math.isfinite(every_ms) or not .1 <= every_ms <= 3600000:
        raise ValueError("--every-ms must be from 0.1 to 3,600,000")
    if output.exists():
        raise FileExistsError(output)
    output.parent.mkdir(parents=True, exist_ok=True)

    with Engine(document) as brush:
        rect = brush.rectangle(crop)
        width, height = rect[2:]
        if width*height > MAX_CROP_SITES:
            raise ValueError(f"choose a crop with at most {MAX_CROP_SITES} sites")
        if len(actions) + 1 > MAX_FRAMES:
            raise ValueError(f"choose a prefix with fewer than {MAX_FRAMES} actions")
        ground = brush.config["canvas"]["ground_map"]
        expected = baseline(document, actions)
        frames = []

        with TemporaryDirectory(dir=output.parent, prefix=".texture-replay-") as temp:
            packed = Path(temp) / output.name
            with ZipFile(packed, "w") as archive:
                write_plane(archive, "ground_um", "<f4", width, height,
                            f32le(brush.surface("ground_um", rect)))
                elapsed_ms = 0.
                frames.append(frame(archive, brush, rect, 0, 0, 0., 0., "initial"))
                if action_state(brush) != expected[0]:
                    raise AssertionError("initial observed state changed")

                for revision, action in enumerate(actions, 1):
                    operation = action["op"]
                    duration = (action["points"][-1][0] if operation == "stroke" else
                                action["seconds"] * 1000 if operation == "wait" else 0.)

                    def capture(ms, phase):
                        if len(frames) >= MAX_FRAMES:
                            raise ValueError("frame limit reached; increase --every-ms or use an earlier --through")
                        frames.append(frame(archive, brush, rect, len(frames), revision,
                                            ms, elapsed_ms + ms, phase))

                    def at_sample(ms):
                        # The final native sample precedes action finalization.
                        # Read the boundary after apply so it agrees with public replay.
                        if 0 < ms < duration - 1e-8:
                            capture(ms, operation)

                    if operation == "stroke" or duration:
                        brush.apply(action, observer=at_sample, interval_ms=every_ms)
                        capture(duration, operation + "-end")
                    else:
                        brush.apply(action)
                    elapsed_ms += duration
                    if action_state(brush) != expected[revision]:
                        raise AssertionError(f"observer changed state at action {revision}")

                manifest = dict(format="bristle-native-texture-replay/1",
                                input_study_sha256=digest(source), engine=ENGINE_ID, kernel=NATIVE_ID,
                                canvas_wh=[brush.width, brush.height], crop_xywh=list(rect),
                                pitch_um=1000*ground["mm_per_unit"]/brush.pixels_per_unit,
                                height_datum_um=ground["datum_um"], light=LIGHT,
                                requested_interval_ms=every_ms, frames=frames,
                                actions_verified=len(actions), final_state=expected[-1])
                archive.writestr(entry("manifest.json"), json.dumps(manifest, indent=2) + "\n")
            output.hardlink_to(packed)
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("study", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--crop", type=int, nargs=4, metavar=("X", "Y", "W", "H"), required=True)
    parser.add_argument("--every-ms", type=float, default=100.)
    parser.add_argument("--through", type=int)
    args = parser.parse_args()
    result = run(args.study, args.output, args.crop, args.every_ms, args.through)
    print(f"Exported {len(result['frames'])} frames and verified {result['actions_verified']} actions.")
