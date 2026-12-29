"""Export contemporaneous native RGB, surface and light over a replay interval."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from .engine import ENGINE_ID, NATIVE_ID, Engine, light_config, number, png, wait_seconds
from .measurement import entry, f32le, write_plane
from .replay_ground import restored_ground

MAX_CROP_SITES = 128_000
MAX_FRAMES = 240


def action_duration(action):
    if not isinstance(action, dict):
        raise ValueError("action must be an object")
    if action.get("op") == "stroke":
        try:
            return number(action["points"][-1][0], "time in ms", 0, 3600000)
        except (IndexError, TypeError):
            raise ValueError("a stroke needs timed poses") from None
    if action.get("op") == "wait":
        return 1000 * wait_seconds(action["seconds"])
    return 0


def visible(action, span):
    """A glaze can change color without taking any time on the brush clock."""
    return action.get("op") in ("stroke", "glaze") or span > 0


def height_halo(rect, width, height):
    x, y, w, h = rect
    left, top = max(0, x - 1), max(0, y - 1)
    return left, top, min(width, x + w + 1) - left, min(height, y + h + 1) - top


def observe_actions(brush, timed, after, interval, capture, *, detail=(), brush_samples=0, before_lift=None):
    """Read both during native motion and after each visible action is finalized."""
    elapsed = 0.
    capture(after, 0., 0., "start")
    for revision, (action, span) in enumerate(timed, after + 1):
        operation = action["op"]
        track_tip = before_lift if operation == "stroke" and "tool" not in action else None
        end_data = {}

        def observe(ms, action=action, revision=revision, elapsed=elapsed, span=span,
                    track_tip=track_tip, end_data=end_data):
            operation = action["op"]
            if track_tip is not None and ms >= span - 1e-8:
                # A dab has only this callback. Save contact now, but wait for
                # the engine to finish the stroke before reading paint fields.
                end_data.update(track_tip(action))
            elif ms == 0 and operation == "stroke":
                capture(revision, elapsed, ms, "stroke-start", changed_only=True)
            elif 0 < ms < span - 1e-8:
                capture(revision, elapsed + ms, ms, operation)

        interior = span > 0 and (operation == "stroke" or "leveling" in brush.config)
        # Very short accents may otherwise be over in one observation.
        # An explicit passage interval always takes precedence.
        step = interval
        if brush_samples and operation == "stroke" and "tool" not in action and span > 0:
            step = min(step, max(.1, span / brush_samples))
        step = next((ms for start, end, ms in detail if start < revision <= end), step)
        brush.apply(action, observer=observe if interior or track_tip is not None else None, interval_ms=step)
        elapsed += span
        if visible(action, span):
            capture(revision, elapsed, span, operation + "-end", **end_data)


def write_replay(document, output, crop, interval, light, after, history):
    """Write an archive from the complete state, observing only the requested passage."""
    if output.exists():
        raise FileExistsError(f"destination already exists: {output}")
    number(interval, "capture interval in ms", .1, 3600000)
    actions = document.get("actions", [])
    canvas = document["canvas"]
    if "ground_map" not in canvas:
        raise ValueError("texture replay needs a mapped support with physical height and pitch")
    timed = [(action, action_duration(action)) for action in actions[after:]]
    if sum(visible(action, span) for action, span in timed) >= MAX_FRAMES:
        raise ValueError(f"choose a passage with fewer than {MAX_FRAMES} timed or stroke actions")

    with Engine(document) as brush:
        lamp = brush.current_light() if light is None else light_config(light, canvas)
        if lamp is None:
            # Version 1 texture archives have always included a directional inspection.
            lamp = dict(azimuth_deg=180, elevation_deg=25, ambient=.4)
        shadow = lamp.get("cast_shadow")
        casts_shadow = isinstance(shadow, dict) and shadow["direct_fraction"] > 0 and shadow["elevation_low_deg"] < 90
        rect = brush.rectangle(crop)
        if rect[2] * rect[3] > MAX_CROP_SITES:
            raise ValueError(f"choose a crop with at most {MAX_CROP_SITES} sites")
        halo = height_halo(rect, brush.width, brush.height)
        for action in actions[:after]:
            brush.apply(action)
        start_ms = 1000 * brush.stats()["time_seconds"]
        frames = []
        ground = brush.config["canvas"]["ground_map"]
        output.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=output.parent, prefix=".texture-replay-") as temp:
            packed = Path(temp) / "replay.zip"
            parallel = bool(timed) and rect[2] * rect[3] >= 16_384
            writer = ThreadPoolExecutor(max_workers=1) if parallel else nullcontext()
            with ZipFile(packed, "w") as archive, writer as worker:
                pending = None

                def save_frame(folder, color, heights, lit):
                    archive.writestr(entry(folder + "/albedo.png"), png(color))
                    write_plane(archive, folder + "/free_surface_um", "<f4", *halo[2:], heights)
                    archive.writestr(entry(folder + "/directional.png"), png((*rect[2:], lit)))

                def capture(revision, time_ms, local_ms, phase, *, changed_only=False):
                    nonlocal pending
                    color = brush.pixels(rect, albedo=True)
                    heights = f32le(brush.surface("free_surface_um", halo))
                    albedo_hash, height_hash = sha256(color[2]).hexdigest(), sha256(heights).hexdigest()
                    same_material = (changed_only and frames[-1]["albedo_rgb_sha256"] == albedo_hash
                                     and frames[-1]["height_f32le_sha256"] == height_hash)
                    if same_material and not casts_shadow:
                        return
                    # Occluders beyond the height halo can change the cropped light at touchdown.
                    lit = brush.illuminate(color[2], lamp, rect)
                    lit_hash = sha256(lit).hexdigest()
                    if same_material and frames[-1]["directional_rgb_sha256"] == lit_hash:
                        return
                    if len(frames) >= MAX_FRAMES:
                        raise ValueError("frame limit reached; use a shorter passage or increase --every-ms")
                    folder = f"frames/{len(frames):04d}"
                    # Overlap compression with the next observation. Wait for the
                    # previous frame to bound memory and preserve entry order.
                    if worker is None:
                        save_frame(folder, color, heights, lit)
                    else:
                        if pending is not None:
                            pending.result()
                        pending = worker.submit(save_frame, folder, color, heights, lit)
                    frames.append(dict(folder=folder, revision=revision, phase=phase,
                                       time_ms=round(time_ms, 9), local_ms=round(local_ms, 9),
                                       albedo_rgb_sha256=albedo_hash, height_f32le_sha256=height_hash,
                                       directional_rgb_sha256=lit_hash))

                write_plane(archive, "ground_um", "<f4", *halo[2:], f32le(brush.surface("ground_um", halo)))
                replacement = restored_ground(brush, halo)
                if replacement is not None:
                    write_plane(archive, "restored_ground_um", "<f4", *halo[2:], replacement)
                observe_actions(brush, timed, after, interval, capture)
                if pending is not None:
                    pending.result()

                metadata = dict(format="bristle-texture-replay/1", engine=ENGINE_ID, kernel=NATIVE_ID,
                                history=history, canvas_wh=[brush.width, brush.height], crop_xywh=list(rect),
                                height_xywh=list(halo), height_datum_um=ground["datum_um"],
                                pitch_um=1000 * ground["mm_per_unit"] / brush.pixels_per_unit,
                                light=lamp, start_time_ms=start_ms, interval_ms=interval, frames=frames,
                                final_stats=brush.stats())
                if replacement is not None:
                    metadata["restored_ground_sha256"] = sha256(replacement).hexdigest()
                archive.writestr(entry("manifest.json"), json.dumps(metadata, indent=2) + "\n")
            output.hardlink_to(packed)
    return dict(bundle=str(output.resolve()), frames=len(frames), crop_xywh=list(rect), **history)
