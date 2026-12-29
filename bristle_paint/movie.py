"""Stream the same lit canvas used for PNGs, keeping every finished stroke."""
from hashlib import sha256
from math import isfinite
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from .engine import number, png, reduce_view
from .film_view import turned_light
from .texture_replay import action_duration, visible


def write_movie(destination: Path, engine, steps, native_pixels, fps, speed, *, view_divisor=1, light_turn=0., light=None):
    fps = number(60 if fps is None else fps, "fps", 1, 240, True)
    speed = 10 if speed is None else speed
    if not isfinite(speed) or speed <= 0:
        raise ValueError("speed must be a finite positive number")
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(f"destination already exists: {destination}")
    encoder = shutil.which("ffmpeg")
    if not encoder:
        raise RuntimeError("install FFmpeg with libx264 to render an MP4")

    def pixels():
        return reduce_view(native_pixels(light=light) if light is not None else native_pixels(), view_divisor)

    width, height, blank = pixels()
    # 4:2:0 needs even dimensions. Extend the edge instead of scaling the painting.
    filters = (f"pad=ceil(iw/2)*2:ceil(ih/2)*2,fillborders=right={width%2}:bottom={height%2},"
               "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=destination.parent) as scratch:
        output = Path(scratch).resolve() / "replay.mp4"
        command = [encoder, "-v", "error", "-nostdin", "-f", "rawvideo", "-pix_fmt", "rgb24",
                   "-video_size", f"{width}x{height}", "-framerate", str(fps), "-i", "pipe:0",
                   "-vf", filters, "-colorspace", "bt709", "-color_primaries", "bt709",
                   "-color_trc", "iec61966-2-1", "-c:v", "libx264", "-crf", "14",
                   "-preset", "veryfast", "-movflags", "+faststart", output]
        with subprocess.Popen(command, stdin=subprocess.PIPE) as process:
            stream = process.stdin
            assert stream is not None
            frames = strokes = 0

            def send(rgb):
                nonlocal frames
                stream.write(rgb)
                frames += 1

            send(blank)
            last = blank
            for action in steps:
                span = action_duration(action)
                if action.get("op") == "stroke":
                    # Space observations across this pull. Never replace a release
                    # with an earlier sample, even for a fraction of a frame.
                    strokes += 1
                    ticks = max(1, round(span / max(.1, 1000 * speed / fps)))
                    interval = max(.1, span / ticks)
                    seen = 0

                    def moving(ms, interval=interval, ticks=ticks):
                        nonlocal seen
                        tick = int(ms / interval + 1e-8)
                        if seen < tick < ticks:
                            send(pixels()[2])
                            seen = tick

                    engine.apply(action, observer=moving if ticks > 1 else None, interval_ms=interval)
                    last = pixels()[2]
                    send(last)
                else:
                    engine.apply(action)
                    if visible(action, span):
                        # Drying still happens in full. Show only a changed surface.
                        current = pixels()[2]
                        if current != last:
                            send(current)
                            last = current
            if light_turn:
                # A quarter turn per second. Only the light moves over the last paint surface.
                w, h, pigment = native_pixels(albedo=True)
                initial = light if light is not None else engine.current_light()
                ticks = max(1, round(abs(light_turn) * fps / 90))
                for i in range(1, ticks + 1):
                    lamp = turned_light(initial, light_turn * (i / ticks))
                    last = reduce_view((w, h, engine.illuminate(pigment, lamp)), view_divisor)[2]
                    send(last)
            for _ in range(round(.75 * fps)):
                send(last)
        if process.returncode:
            raise RuntimeError(f"FFmpeg exited with status {process.returncode}")
        os.link(output, destination)
    return dict(video=str(destination.resolve()), fps=fps, frames=frames, strokes=strokes,
                image_sha256=sha256(png((width, height, last))).hexdigest())
