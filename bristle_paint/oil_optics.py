"""Prepare the paint surface for the native lighting and camera kernels."""
from __future__ import annotations

import ctypes as ct
from typing import TypedDict

import numpy as np

from .engine import binding


class OpticalFields(TypedDict):
    roughness: np.ndarray
    glaze_um: np.ndarray
    glaze_abs_rgb: np.ndarray


def extract_optical_fields(eng, crop=None, *, stride: tuple[int, int] = (1, 1)) -> OpticalFields:
    _, _, w, h = eng.rectangle(crop)

    def plane(name: str) -> np.ndarray:
        return np.asarray(eng.surface(name, crop=crop), dtype=np.float32).reshape(h, w)[::stride[0], ::stride[1]]

    return {
        "roughness": plane("roughness"),
        "glaze_um": plane("glaze_um"),
        "glaze_abs_rgb": np.stack([plane("glaze_abs_" + c) for c in "rgb"], axis=-1),
    }


def shade_oil_ggx(albedo_u8: np.ndarray,
                  free_surface_um: np.ndarray,
                  ground_um: np.ndarray | float,
                  pitch_um: float,
                  ground_relief_fraction: float = 0.04,
                  relief_gain: float = 0.95,
                  azimuth_deg: float = 240.4,
                  elevation_deg: float = 46.0,
                  sub_sigma: float = 1.2,
                  top_sigma: float = 2.6,
                  ao_sigma: float = 4.2,
                  roughness: np.ndarray | None = None,
                  glaze_um: np.ndarray | None = None,
                  glaze_abs_rgb: np.ndarray | None = None,
                  view_dir: tuple[float, float, float] = (0.0, 0.0, 1.0)) -> np.ndarray:
    """Subtract the ground before shading, retaining a share of its relief."""
    ground = np.asarray(ground_um, dtype=np.float32)
    if ground.ndim and ground.shape != free_surface_um.shape:
        raise ValueError("ground_um must be a scalar or match free_surface_um")
    paint = np.maximum(0.0, free_surface_um.astype(np.float32, copy=False) - ground)
    panel = GGXPanelRelighter(albedo_u8, ground_relief_fraction * ground + paint, pitch_um,
                              relief_gain, roughness, glaze_um, glaze_abs_rgb, sub_sigma, top_sigma, view_dir)
    return panel._shade(azimuth_deg, elevation_deg, ao_sigma, 0.11, 45.0, 65.0)


class GGXPanelRelighter:
    """Use the coated, unlit RGB from engine.pixels(albedo=True).

    Roughness describes the finished surface. Absorption adds only the extra
    distance travelled through the coating when the light or viewer moves.
    """

    def __init__(self, albedo_u8: np.ndarray, depth_um: np.ndarray, pitch_um: float,
                 relief_gain: float = 1.08,
                 roughness: np.ndarray | None = None,
                 glaze_um: np.ndarray | None = None,
                 glaze_abs_rgb: np.ndarray | None = None,
                 sub_sigma: float = 0.35,
                 top_sigma: float = 1.6,
                 view_dir: tuple[float, float, float] = (0.0, 0.0, 1.0)):
        if depth_um.ndim != 2 or not depth_um.size:
            raise ValueError("depth_um must be a nonempty 2D plane")
        h, w = depth_um.shape
        for name, data, shape in (
            ("albedo_u8", albedo_u8, (h, w, 3)),
            ("roughness", roughness, (h, w)),
            ("glaze_um", glaze_um, (h, w)),
            ("glaze_abs_rgb", glaze_abs_rgb, (h, w, 3)),
        ):
            if data is None and name != "albedo_u8":
                continue
            if data is None or np.shape(data) != shape:
                raise ValueError(f"{name} must have shape {shape}")
        self.albedo = np.ascontiguousarray(albedo_u8, dtype=np.uint8)
        self.depth = np.ascontiguousarray(depth_um, dtype=np.float32)
        self.pitch = float(pitch_um)
        self.gain = float(relief_gain)
        self.sub_sigma = float(sub_sigma)
        self.top_sigma = float(top_sigma)
        self.roughness = None if roughness is None else np.ascontiguousarray(roughness, dtype=np.float32)
        self.glaze = None if glaze_um is None else np.ascontiguousarray(glaze_um, dtype=np.float32)
        self.absorption = None
        if glaze_abs_rgb is not None and np.any(glaze_abs_rgb > 1e-6):
            self.absorption = np.ascontiguousarray(np.maximum(0., glaze_abs_rgb), dtype=np.float32)
        self.view = view_dir

    def render(self, azimuth_deg: float, elevation_deg: float) -> np.ndarray:
        return self._shade(azimuth_deg, elevation_deg, 2.2, 0.12, 42., 55.)

    def _shade(self, azimuth: float, elevation: float, ao_sigma: float, ao_strength: float,
               ao_scale_um: float, coverage_um: float) -> np.ndarray:
        h, w = self.depth.shape
        out = np.empty((h, w, 3), dtype=np.uint8)
        vx, vy, vz = self.view
        binding().bp_shade_oil_ggx(
            w, h, self.albedo.ctypes.data, self.depth.ctypes.data, self.pitch, self.gain,
            float(azimuth), float(elevation), self.sub_sigma, self.top_sigma,
            float(ao_sigma), ao_strength, ao_scale_um, coverage_um,
            self.roughness.ctypes.data if self.roughness is not None else 0,
            self.glaze.ctypes.data if self.glaze is not None else 0,
            self.absorption.ctypes.data if self.absorption is not None else 0,
            float(vx), float(vy), float(vz), out.ctypes.data,
        )
        return out


def studio_lens_frame(
    src_rgb: np.ndarray,
    out_w: int,
    out_h: int,
    aim_x: float = 0.5,
    aim_y: float = 0.5,
    zoom: float = 1.0,
    tilt_x: float = 0.0,
    tilt_y: float = 0.0,
    roll: float = 0.0,
    focus_x: float | None = None,
    focus_y: float | None = None,
    blur_strength: float = 0.0,
    vignette_strength: float = 0.0,
) -> np.ndarray:
    """Apply the native camera and focus effects derived from mrsarac/ff-tracking."""
    lib = binding()
    src_c = np.ascontiguousarray(src_rgb, dtype=np.uint8)
    if src_c.ndim != 3 or src_c.shape[2] != 3 or min(src_c.shape[:2]) < 2:
        raise ValueError("src_rgb must be an RGB image at least 2x2")
    if out_w <= 0 or out_h <= 0:
        raise ValueError("output dimensions must be positive")
    src_h, src_w = src_c.shape[:2]
    out = np.empty((out_h, out_w, 3), dtype=np.uint8)
    fx = aim_x if focus_x is None else focus_x
    fy = aim_y if focus_y is None else focus_y
    lib.bp_studio_lens_frame(
        src_c.ctypes.data_as(ct.c_void_p), int(src_w), int(src_h),
        out.ctypes.data_as(ct.c_void_p), int(out_w), int(out_h),
        float(aim_x), float(aim_y), float(zoom),
        float(tilt_x), float(tilt_y), float(roll),
        float(fx), float(fy), float(blur_strength), float(vignette_strength),
    )
    return out
