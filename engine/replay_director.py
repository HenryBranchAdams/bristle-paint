"""Record native frames and stream optional study clips to FFmpeg."""
from __future__ import annotations

from contextlib import contextmanager
from collections.abc import Iterator
from dataclasses import dataclass
import json
from tempfile import TemporaryDirectory
import subprocess
from pathlib import Path
from typing import Callable

import numpy as np
from PIL import Image

from oil_optics import GGXPanelRelighter, extract_optical_fields, studio_lens_frame


@dataclass(frozen=True)
class Shot:
    name: str
    clip: str
    seconds: float
    end_scale: float = 1.0


def write_manifest(path: Path, shots: list[Shot]) -> dict:
    """Keep the painting centered. Each move begins where the previous one ended."""
    scale = 1.0
    sequence = []
    for shot in shots:
        sequence.append(dict(name=shot.name, clip=shot.clip, clip_end_sec=shot.seconds,
                             secs=shot.seconds, scale_start=scale, scale_end=shot.end_scale,
                             focus_x=720, focus_y=1280))
        scale = shot.end_scale
    plan = dict(format="bristle-director-manifest/1", width=1440, height=2560, fps=60,
                crossfade_sec=.35, shots=sequence)
    path.write_text(json.dumps(plan, indent=2))
    return plan


class FluidFrameRecorder:
    """Sample a relit surface at the requested capture size."""

    def __init__(
        self,
        eng,
        native_w: int,
        native_h: int,
        light_az: float = 225.0,
        light_el: float = 26.0,
        cap_w: int = 540,
        cap_h: int = 960,
        relief_gain: float = 0.86,
    ):
        self.eng = eng
        self.native_w = native_w
        self.native_h = native_h
        self.light_az = light_az
        self.light_el = light_el
        self.cap_w = cap_w
        self.cap_h = cap_h
        self.relief_gain = relief_gain

    def snap(self, use_optical_fields: bool = False) -> np.ndarray:
        _, _, raw = self.eng.pixels(albedo=True)
        alb = np.frombuffer(raw, dtype=np.uint8).reshape((self.native_h, self.native_w, 3))
        dep = np.asarray(self.eng.surface("free_surface_um"), dtype=np.float32).reshape((self.native_h, self.native_w))
        sy = max(1, int(round(self.native_h / max(1, self.cap_h))))
        sx = max(1, int(round(self.native_w / max(1, self.cap_w))))
        alb_s = np.ascontiguousarray(alb[::sy, ::sx])
        dep_s = np.ascontiguousarray(dep[::sy, ::sx])
        fields = extract_optical_fields(self.eng, stride=(sy, sx)) if use_optical_fields else None
        rl = GGXPanelRelighter(
            alb_s, dep_s, pitch_um=200.0 * sx, relief_gain=self.relief_gain,
            roughness=fields["roughness"] if fields else None,
            glaze_um=fields["glaze_um"] if fields else None,
            glaze_abs_rgb=fields["glaze_abs_rgb"] if fields else None,
        )
        lit = rl.render(self.light_az, self.light_el)
        if lit.shape[1] != self.cap_w or lit.shape[0] != self.cap_h:
            lit = np.asarray(
                Image.fromarray(lit).resize((self.cap_w, self.cap_h), Image.Resampling.BILINEAR),
                dtype=np.uint8,
            )
        return lit


@contextmanager
def _encoder(out: Path, width: int, height: int, fps: int, *, source: tuple[int, int] | None = None):
    """Only publish a completed clip. Failures leave an earlier render intact."""
    if width <= 0 or height <= 0 or width % 2 or height % 2:
        raise ValueError("H.264 output requires positive even dimensions")
    w, h = source or (width, height)
    scale = ["-vf", f"scale={width}:{height}:flags=lanczos"] if (w, h) != (width, height) else []
    out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out.parent) as folder:
        clip = Path(folder) / out.name
        cmd = ["ffmpeg", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
               "-s", f"{w}x{h}", "-r", str(fps), "-i", "-", *scale,
               "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", "-pix_fmt", "yuv420p", "-an", str(clip)]
        with subprocess.Popen(cmd, stdin=subprocess.PIPE) as proc:
            assert proc.stdin is not None
            yield proc.stdin
        if proc.returncode:
            raise subprocess.CalledProcessError(proc.returncode, cmd)
        clip.replace(out)


def write_act_clip(
    frames: list[np.ndarray],
    out_path: Path,
    target_sec: float,
    vid_w: int = 1440,
    vid_h: int = 2560,
    fps: int = 60,
    smooth_blend: bool = True,
) -> None:
    """Resample saved frames to the requested duration, optionally blending between them."""
    if not frames:
        raise ValueError("a clip needs at least one frame")
    h, w = frames[0].shape[:2]
    if any(f.shape != (h, w, 3) or f.dtype != np.uint8 for f in frames):
        raise ValueError("frames must be equally sized RGB byte arrays")
    count = max(2, round(target_sec * fps))
    with _encoder(out_path, vid_w, vid_h, fps, source=(w, h)) as pipe:
        for i in range(count):
            pos = i / (count - 1) * (len(frames) - 1)
            left = int(pos)
            weight = round((pos - left) * 256)
            if not smooth_blend or weight in (0, 256):
                frame = frames[round(pos)]
            else:
                a, b = frames[left].astype(np.uint16), frames[left+1].astype(np.uint16)
                frame = ((a * (256 - weight) + b * weight + 128) >> 8).astype(np.uint8)
            pipe.write(frame.tobytes())


def _interpolated_relight_frames(
    relighter: GGXPanelRelighter,
    az_el_fn: Callable[[float], tuple[float, float]],
    n_frames: int,
    relight_stride: int = 4,
) -> Iterator[np.ndarray]:
    """Keep only the adjacent keyframes, even for a long or high-resolution shot."""
    if n_frames < 1:
        return
    stride = max(1, relight_stride)
    left = relighter.render(*az_el_fn(0.))
    yield left
    for start in range(0, n_frames - 1, stride):
        end = min(start + stride, n_frames - 1)
        right = relighter.render(*az_el_fn(end / (n_frames - 1)))
        for i in range(start + 1, end):
            alpha = (i - start) / (end - start)
            yield (left.astype(np.float32) * (1 - alpha) + right.astype(np.float32) * alpha).astype(np.uint8)
        yield right
        left = right


def write_studio_lens_hook(
    relighter: GGXPanelRelighter,
    out_path: Path,
    duration_sec: float = 1.4,
    light_az: float = 225.0,
    light_el: float = 26.0,
    aim_start: tuple[float, float] = (0.50, 0.44),
    aim_end: tuple[float, float] = (0.50, 0.52),
    focus_xy: tuple[float, float] = (0.50, 0.48),
    vid_w: int = 1440,
    vid_h: int = 2560,
    fps: int = 60,
    relight_stride: int = 4,
) -> None:
    """Sweep the light across a detail at the start of the film."""
    n_frames = max(2, int(round(duration_sec * fps)))

    def _az_el(u: float) -> tuple[float, float]:
        s = u * u * (3.0 - 2.0 * u)
        return (light_az - 14.0 + 28.0 * s, light_el - 4.0 + 6.0 * s)

    lit_frames = _interpolated_relight_frames(relighter, _az_el, n_frames, relight_stride=relight_stride)
    with _encoder(out_path, vid_w, vid_h, fps) as pipe:
        for i, lit in enumerate(lit_frames):
            u = i / max(1, n_frames - 1)
            s = u * u * (3.0 - 2.0 * u)
            frame = studio_lens_frame(
                lit, out_w=vid_w, out_h=vid_h,
                aim_x=aim_start[0] + (aim_end[0] - aim_start[0]) * s,
                aim_y=aim_start[1] + (aim_end[1] - aim_start[1]) * s,
                zoom=1.36 - 0.10 * s, tilt_x=-0.05 + 0.10 * s, tilt_y=0.02,
                focus_x=focus_xy[0], focus_y=focus_xy[1],
                blur_strength=0.14, vignette_strength=0.10,
            )
            pipe.write(frame.tobytes())


def write_studio_lens_reveal(
    relighter: GGXPanelRelighter,
    out_path: Path,
    duration_sec: float = 5.2,
    light_az: float = 225.0,
    *,
    aim_start: tuple[float, float] = (0.48, 0.38),
    aim_mid: tuple[float, float] = (0.50, 0.56),
    focus_xy: tuple[float, float] = (0.50, 0.48),
    vid_w: int = 1440,
    vid_h: int = 2560,
    fps: int = 60,
    relight_stride: int = 4,
) -> None:
    """Move across the paint and pull back to the whole panel."""
    n_frames = max(2, int(round(duration_sec * fps)))

    def _az_el(u: float) -> tuple[float, float]:
        # Smooth continuous raking-light arc across the glossy impasto relief
        s = u * u * (3.0 - 2.0 * u)
        az = light_az - 26.0 + 52.0 * s
        el = 17.0 + 11.0 * np.sin(np.pi * s)
        return (float(az), float(el))

    lit_frames = _interpolated_relight_frames(relighter, _az_el, n_frames, relight_stride=relight_stride)
    with _encoder(out_path, vid_w, vid_h, fps) as pipe:
        for i, lit in enumerate(lit_frames):
            u = i / max(1, n_frames - 1)
            if u < 0.42:
                t = u / 0.42
                ts = t * t * (3.0 - 2.0 * t)
                frame = studio_lens_frame(
                    lit, out_w=vid_w, out_h=vid_h,
                    aim_x=aim_start[0] + (aim_mid[0] - aim_start[0]) * ts,
                    aim_y=aim_start[1] + (aim_mid[1] - aim_start[1]) * ts,
                    zoom=1.48 - 0.16 * ts, tilt_x=-0.07 + 0.14 * ts, tilt_y=0.02 * (1.0 - ts),
                    focus_x=focus_xy[0], focus_y=focus_xy[1],
                    blur_strength=0.14 * (1.0 - 0.4 * ts), vignette_strength=0.08,
                )
            elif u < 0.78:
                t = (u - 0.42) / 0.36
                ts = t * t * (3.0 - 2.0 * t)
                frame = studio_lens_frame(
                    lit, out_w=vid_w, out_h=vid_h,
                    aim_x=aim_mid[0] + (0.50 - aim_mid[0]) * ts,
                    aim_y=aim_mid[1] + (0.50 - aim_mid[1]) * ts,
                    zoom=1.32 - 0.32 * ts, tilt_x=0.07 * (1.0 - ts), tilt_y=0.0,
                    focus_x=0.50, focus_y=0.50,
                    blur_strength=0.08 * (1.0 - ts), vignette_strength=0.08 * (1.0 - ts),
                )
            else:
                # Final serene full-panel gallery hold while raking light finishes its gentle gleam
                frame = studio_lens_frame(
                    lit, out_w=vid_w, out_h=vid_h,
                    aim_x=0.50, aim_y=0.50, zoom=1.00, tilt_x=0.0, tilt_y=0.0,
                    focus_x=0.50, focus_y=0.50, blur_strength=0.0, vignette_strength=0.0,
                )
            pipe.write(frame.tobytes())
