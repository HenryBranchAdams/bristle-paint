"""Physical layered oil-paint shading grounded in Callewaert et al. (Optics Express, 2020).

Implements four optical mechanisms measured via multi-scale OCT and BRDF fitting on
historical oil paintings (Vermeer's Girl with a Pearl Earring, n = 1.5, F0 = 0.04):

1. Two-layer GGX microfacet + Schlick Fresnel shading:
   - Glossy dielectric top/glaze lobe (alpha_top down to 0.05)
   - Broad pigment underlayer lobe (alpha_sub = 0.50)
   - Energy-conserving (1 - F_l)(1 - F_v) Fresnel attenuation of diffuse return
2. Dual-interface normals:
   - Crisp underlying brushstroke normal N_sub for pigment diffuse & underlayer lobe
   - Surface-tension-leveled air/oil or air/glaze top normal N_top for clearcoat specular
3. Spatially varying roughness maps:
   - Driven directly by engine per-cell roughness (bare ground 0.55, cured/lean 0.42-0.50,
     wet oil-rich impasto 0.12-0.25, glazed surfaces -> 0.05)
4. View- and light-angle Snell-refracted (n = 1.5) Beer-Lambert glaze absorption:
   - Dynamic two-way refracted optical path length through translucent glaze/varnish layers
"""

from __future__ import annotations

import math
import numpy as np
from scipy.ndimage import gaussian_filter


IOR_OIL = 1.5
F0_OIL = ((IOR_OIL - 1.0) / (IOR_OIL + 1.0)) ** 2  # 0.04
ALPHA_GLAZE = 0.05
ALPHA_PIGMENT = 0.50
ALPHA_BARE = 0.55


def srgb_to_linear(c: np.ndarray) -> np.ndarray:
    c = np.clip(c, 0.0, 1.0).astype(np.float32, copy=False)
    return np.where(c <= 0.04045, c / 12.92, np.power((c + 0.055) / 1.055, 2.4))


def linear_to_srgb(c: np.ndarray) -> np.ndarray:
    c = np.clip(c, 0.0, 1.0).astype(np.float32, copy=False)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * np.power(c, 1.0 / 2.4) - 0.055)


def dir_vec(azimuth_deg: float, elevation_deg: float) -> tuple[float, float, float]:
    az = math.radians(azimuth_deg)
    el = math.radians(elevation_deg)
    ce = math.cos(el)
    return ce * math.cos(az), ce * math.sin(az), math.sin(el)


def half_vec(lx: float, ly: float, lz: float,
             vx: float = 0.0, vy: float = 0.0, vz: float = 1.0) -> tuple[float, float, float]:
    hx, hy, hz = lx + vx, ly + vy, lz + vz
    inv = 1.0 / math.sqrt(hx * hx + hy * hy + hz * hz + 1e-12)
    return hx * inv, hy * inv, hz * inv


def schlick_fresnel(cos_theta: np.ndarray, f0: float = F0_OIL) -> np.ndarray:
    ct = np.clip(cos_theta, 0.0, 1.0)
    return f0 + (1.0 - f0) * np.power(1.0 - ct, 5.0)


def ggx_ndf(ndoth: np.ndarray, alpha: np.ndarray | float) -> np.ndarray:
    a = np.maximum(alpha, 0.02)
    a2 = a * a
    nh = np.clip(ndoth, 0.0, 1.0)
    denom = (nh * nh) * (a2 - 1.0) + 1.0
    return a2 / (math.pi * denom * denom + 1e-7)


def ggx_smith_g1(ndotx: np.ndarray, alpha: np.ndarray | float) -> np.ndarray:
    a = np.maximum(alpha, 0.02)
    a2 = a * a
    nx = np.clip(ndotx, 1e-4, 1.0)
    return (2.0 * nx) / (nx + np.sqrt(a2 + (1.0 - a2) * nx * nx) + 1e-7)


def ggx_specular(ndotl: np.ndarray, ndotv: np.ndarray, ndoth: np.ndarray,
                 vdoth: np.ndarray, alpha: np.ndarray | float,
                 f0: float = F0_OIL) -> tuple[np.ndarray, np.ndarray]:
    """Evaluate Cook-Torrance GGX microfacet specular BRDF * ndotl (irradiance-weighted)."""
    nl = np.clip(ndotl, 0.0, 1.0)
    nv = np.clip(ndotv, 1e-4, 1.0)
    D = ggx_ndf(ndoth, alpha)
    G = ggx_smith_g1(nl, alpha) * ggx_smith_g1(nv, alpha)
    F = schlick_fresnel(vdoth, f0=f0)
    # Irradiance-weighted specular: (D * G * F) / (4 * nv * nl) * nl = (D * G * F) / (4 * nv)
    spec = np.where(nl > 1e-4, (D * G * F) / (4.0 * nv + 1e-5), 0.0)
    return spec, F


def snell_cos_theta(cos_theta_i: np.ndarray, ior: float = IOR_OIL) -> np.ndarray:
    """Refracted cosine inside dielectric of refractive index `ior` via Snell's law."""
    ci = np.clip(cos_theta_i, 0.0, 1.0)
    sin2_i = np.maximum(0.0, 1.0 - ci * ci)
    sin2_t = sin2_i / (ior * ior)
    return np.sqrt(np.maximum(1e-4, 1.0 - sin2_t))


def glaze_transmittance(glaze_abs_rgb: np.ndarray | None,
                        ndotl_top: np.ndarray,
                        ndotv_top: np.ndarray,
                        ior: float = IOR_OIL) -> np.ndarray | float:
    """Two-way Snell-refracted Beer-Lambert transmittance through a translucent glaze layer.

    At normal incidence (theta_l = theta_v = 0), path factor = 1.0 and T = exp(-tau).
    At raking light or grazing view angles, refracted path length grows as
    0.5 * (1 / cos(theta_t,l) + 1 / cos(theta_t,v)), deepening glazed optical absorption.
    """
    if glaze_abs_rgb is None:
        return 1.0
    tau = np.maximum(0.0, glaze_abs_rgb.astype(np.float32, copy=False))
    if not np.any(tau > 1e-6):
        return 1.0
    cos_tl = snell_cos_theta(ndotl_top, ior=ior)
    cos_tv = snell_cos_theta(ndotv_top, ior=ior)
    path_factor = 0.5 * (1.0 / cos_tl + 1.0 / cos_tv)
    return np.exp(-tau * path_factor[..., None])


def _normals_from_height(h_map: np.ndarray, pitch_um: float,
                         relief_gain: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    gy, gx = np.gradient(h_map)
    scale = float(relief_gain) / max(1.0, float(pitch_um))
    nx = -gx * scale
    ny = -gy * scale
    nz = np.ones_like(h_map, dtype=np.float32)
    inv_len = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz + 1e-12)
    return nx * inv_len, ny * inv_len, nz * inv_len


def dual_interface_normals(h_sub: np.ndarray, pitch_um: float, relief_gain: float = 1.0,
                           glaze_um: np.ndarray | None = None,
                           sub_sigma: float = 0.8,
                           top_sigma: float = 2.4) -> tuple[tuple[np.ndarray, np.ndarray, np.ndarray],
                                                            tuple[np.ndarray, np.ndarray, np.ndarray],
                                                            np.ndarray]:
    """Compute crisp pigment-interface normal N_sub and leveled top-interface normal N_top.

    Returns ((nx_sub, ny_sub, nz_sub), (nx_top, ny_top, nz_top), h_sub_smooth).
    """
    h_f = h_sub.astype(np.float32, copy=False)
    h_sub_smooth = gaussian_filter(h_f, sigma=sub_sigma) if sub_sigma > 0 else h_f
    n_sub = _normals_from_height(h_sub_smooth, pitch_um, relief_gain)

    if glaze_um is not None:
        g_f = np.maximum(0.0, glaze_um.astype(np.float32, copy=False))
        # Surface tension levels the air/glaze interface more strongly as glaze thickens
        glaze_level = 1.0 - np.exp(-g_f / 18.0)
        h_top_raw = h_sub_smooth + g_f
        h_leveled_mild = gaussian_filter(h_top_raw, sigma=max(top_sigma, sub_sigma + 0.8))
        h_leveled_strong = gaussian_filter(h_top_raw, sigma=max(top_sigma * 2.5, 4.0))
        h_top = h_leveled_mild * (1.0 - glaze_level) + h_leveled_strong * glaze_level
        # Additional slope flattening under thick self-leveling varnish/glaze
        top_gain = relief_gain * (1.0 - 0.55 * glaze_level)
        gy, gx = np.gradient(h_top)
        scale = top_gain / max(1.0, float(pitch_um))
        nx = -gx * scale
        ny = -gy * scale
        nz = np.ones_like(h_top, dtype=np.float32)
        inv_len = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz + 1e-12)
        n_top = (nx * inv_len, ny * inv_len, nz * inv_len)
    else:
        h_top = gaussian_filter(h_sub_smooth, sigma=max(top_sigma, sub_sigma + 0.8))
        n_top = _normals_from_height(h_top, pitch_um, relief_gain * 0.85)

    return n_sub, n_top, h_sub_smooth


def resolve_roughness_map(paint_um: np.ndarray,
                          roughness: np.ndarray | None = None,
                          glaze_um: np.ndarray | None = None) -> np.ndarray:
    """Resolve spatially varying top-interface GGX roughness alpha in [0.05, 0.55]."""
    if roughness is not None:
        alpha = np.clip(roughness.astype(np.float32, copy=False), ALPHA_GLAZE, ALPHA_BARE)
    else:
        cov = np.clip(paint_um / 65.0, 0.0, 1.0).astype(np.float32)
        alpha = ALPHA_BARE * (1.0 - cov) + 0.18 * cov
    if glaze_um is not None:
        g_blend = 1.0 - np.exp(-np.maximum(0.0, glaze_um.astype(np.float32, copy=False)) / 18.0)
        alpha = alpha * (1.0 - g_blend) + ALPHA_GLAZE * g_blend
    return np.clip(alpha, ALPHA_GLAZE, ALPHA_BARE)


def extract_optical_fields(eng, crop=None) -> dict[str, np.ndarray]:
    """Read per-cell optical planes from a Bristle Paint Engine instance as 2D/3D numpy arrays."""
    _, _, w, h = eng.rectangle(crop)
    roughness = np.asarray(eng.surface("roughness", crop=crop), dtype=np.float32).reshape(h, w)
    film_fraction = np.asarray(eng.surface("film_fraction", crop=crop), dtype=np.float32).reshape(h, w)
    glaze_um = np.asarray(eng.surface("glaze_um", crop=crop), dtype=np.float32).reshape(h, w)
    abs_r = np.asarray(eng.surface("glaze_abs_r", crop=crop), dtype=np.float32).reshape(h, w)
    abs_g = np.asarray(eng.surface("glaze_abs_g", crop=crop), dtype=np.float32).reshape(h, w)
    abs_b = np.asarray(eng.surface("glaze_abs_b", crop=crop), dtype=np.float32).reshape(h, w)
    glaze_abs_rgb = np.stack([abs_r, abs_g, abs_b], axis=-1)
    return {
        "roughness": roughness,
        "film_fraction": film_fraction,
        "glaze_um": glaze_um,
        "glaze_abs_rgb": glaze_abs_rgb,
    }



def _try_native_ggx_shade(
    albedo_u8: np.ndarray,
    depth_um: np.ndarray,
    pitch_um: float,
    relief_gain: float,
    azimuth_deg: float,
    elevation_deg: float,
    sub_sigma: float,
    top_sigma: float,
    ao_sigma: float,
    ao_strength: float,
    ao_scale_um: float,
    cov_scale_um: float,
    roughness: np.ndarray | None,
    glaze_um: np.ndarray | None,
    glaze_abs_rgb: np.ndarray | None,
    view_dir: tuple[float, float, float],
) -> np.ndarray | None:
    """Fast native C++ OpenMP path for two-layer Callewaert GGX shading."""
    try:
        from engine import binding
        lib = binding()
        fn = getattr(lib, "bp_shade_oil_ggx", None)
        if fn is None:
            return None
    except Exception:
        return None
    if depth_um.ndim != 2 or not depth_um.size:
        raise ValueError("depth_um must be a nonempty 2D plane")
    h, w = depth_um.shape
    for name, data, shape in (
        ("albedo_u8", albedo_u8, (h, w, 3)),
        ("roughness", roughness, (h, w)),
        ("glaze_um", glaze_um, (h, w)),
        ("glaze_abs_rgb", glaze_abs_rgb, (h, w, 3)),
    ):
        if (name == "albedo_u8" or data is not None) and np.shape(data) != shape:
            raise ValueError(f"{name} must have shape {shape}")
    alb_c = np.ascontiguousarray(albedo_u8, dtype=np.uint8)
    dep_c = np.ascontiguousarray(depth_um, dtype=np.float32)
    rgh_c = np.ascontiguousarray(roughness, dtype=np.float32) if roughness is not None else None
    glz_c = np.ascontiguousarray(glaze_um, dtype=np.float32) if glaze_um is not None else None
    abs_c = (np.ascontiguousarray(glaze_abs_rgb, dtype=np.float32)
             if glaze_abs_rgb is not None and np.any(glaze_abs_rgb > 1e-6) else None)
    out = np.empty((h, w, 3), dtype=np.uint8)
    vx, vy, vz = view_dir
    fn(
        int(w), int(h),
        alb_c.ctypes.data, dep_c.ctypes.data,
        float(pitch_um), float(relief_gain),
        float(azimuth_deg), float(elevation_deg),
        float(sub_sigma), float(top_sigma), float(ao_sigma),
        float(ao_strength), float(ao_scale_um), float(cov_scale_um),
        rgh_c.ctypes.data if rgh_c is not None else 0,
        glz_c.ctypes.data if glz_c is not None else 0,
        abs_c.ctypes.data if abs_c is not None else 0,
        float(vx), float(vy), float(vz),
        out.ctypes.data,
    )
    return out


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
    """Two-layer GGX + Fresnel (n=1.5) studio oil shader with dual-interface normals and glaze optics."""
    ground_arr = np.asarray(ground_um, dtype=np.float32)
    paint_um = np.maximum(0.0, free_surface_um.astype(np.float32, copy=False) - ground_arr)
    h_eff = ground_relief_fraction * ground_arr + paint_um
    native = _try_native_ggx_shade(
        albedo_u8, h_eff, pitch_um, relief_gain, azimuth_deg, elevation_deg,
        sub_sigma, top_sigma, ao_sigma, 0.11, 45.0, 65.0,
        roughness, glaze_um, glaze_abs_rgb, view_dir,
    )
    if native is not None:
        return native

    (nx_s, ny_s, nz_s), (nx_t, ny_t, nz_t), h_sub_smooth = dual_interface_normals(
        h_eff, pitch_um, relief_gain=relief_gain, glaze_um=glaze_um,
        sub_sigma=sub_sigma, top_sigma=top_sigma,
    )

    alb = srgb_to_linear(albedo_u8.astype(np.float32) / 255.0)
    vx, vy, vz = view_dir
    v_norm = math.sqrt(vx * vx + vy * vy + vz * vz + 1e-12)
    vx, vy, vz = vx / v_norm, vy / v_norm, vz / v_norm

    kx, ky, kz = dir_vec(azimuth_deg, elevation_deg)
    fx, fy, fz = dir_vec(112.0, 37.0)
    px, py, pz = dir_vec(302.0, 58.0)

    # Underlying pigment interface diffuse lighting (uses crisp brushstroke normal N_sub)
    ndotl_key_s = np.clip(nx_s * kx + ny_s * ky + nz_s * kz, 0.0, 1.0)
    ndotl_fill_s = np.clip(nx_s * fx + ny_s * fy + nz_s * fz, 0.0, 1.0)
    ndotv_s = np.clip(nx_s * vx + ny_s * vy + nz_s * vz, 1e-4, 1.0)

    # Top dielectric interface cosines (uses leveled normal N_top)
    ndotl_key_t = np.clip(nx_t * kx + ny_t * ky + nz_t * kz, 0.0, 1.0)
    ndotl_panel_t = np.clip(nx_t * px + ny_t * py + nz_t * pz, 0.0, 1.0)
    ndotv_t = np.clip(nx_t * vx + ny_t * vy + nz_t * vz, 1e-4, 1.0)

    # Gentle furrow ambient occlusion on thick paint
    h_macro = gaussian_filter(h_sub_smooth, sigma=ao_sigma)
    furrow = np.clip((h_macro - h_sub_smooth) / 45.0, 0.0, 1.0)
    ao = 1.0 - 0.11 * furrow

    # Spatially varying top roughness + broad pigment underlayer roughness
    alpha_top = resolve_roughness_map(paint_um, roughness=roughness, glaze_um=glaze_um)
    paint_mask = np.clip(paint_um / 65.0, 0.0, 1.0)
    if glaze_um is not None:
        paint_mask = np.maximum(paint_mask, 1.0 - np.exp(-np.maximum(0.0, glaze_um) / 12.0))
    if sub_sigma >= 0.8:
        paint_mask = gaussian_filter(paint_mask, sigma=1.0)

    # Half vectors
    hkx, hky, hkz = half_vec(kx, ky, kz, vx, vy, vz)
    hpx, hpy, hpz = half_vec(px, py, pz, vx, vy, vz)

    ndoth_key_t = np.clip(nx_t * hkx + ny_t * hky + nz_t * hkz, 0.0, 1.0)
    ndoth_panel_t = np.clip(nx_t * hpx + ny_t * hpy + nz_t * hpz, 0.0, 1.0)
    vdoth_key = max(0.0, min(1.0, vx * hkx + vy * hky + vz * hkz))
    vdoth_panel = max(0.0, min(1.0, vx * hpx + vy * hpy + vz * hpz))

    ndoth_key_s = np.clip(nx_s * hkx + ny_s * hky + nz_s * hkz, 0.0, 1.0)

    # Two-layer GGX specular:
    # 1) Top glossy dielectric clearcoat / glaze lobe (N_top, spatially varying alpha_top)
    spec_key_top, _ = ggx_specular(ndotl_key_t, ndotv_t, ndoth_key_t, vdoth_key, alpha_top)
    spec_panel_top, _ = ggx_specular(ndotl_panel_t, ndotv_t, ndoth_panel_t, vdoth_panel,
                                     np.maximum(alpha_top, 0.14))
    # 2) Broad pigment underlayer microfacet lobe (N_sub, alpha_sub = 0.50)
    spec_key_sub, _ = ggx_specular(ndotl_key_s, ndotv_s, ndoth_key_s, vdoth_key, ALPHA_PIGMENT)

    # Energy-conserving Fresnel transmission through top air/oil boundary
    fresnel_l = schlick_fresnel(ndotl_key_t, f0=F0_OIL)
    fresnel_v = schlick_fresnel(ndotv_t, f0=F0_OIL)
    fresnel_transmit = (1.0 - fresnel_l * paint_mask) * (1.0 - fresnel_v * paint_mask)

    # Snell-refracted Beer-Lambert glaze absorption (angle-dependent!)
    trans_key = glaze_transmittance(glaze_abs_rgb, ndotl_key_t, ndotv_t, ior=IOR_OIL)
    trans_fill = glaze_transmittance(glaze_abs_rgb, np.clip(nx_t * fx + ny_t * fy + nz_t * fz, 0.0, 1.0),
                                     ndotv_t, ior=IOR_OIL)
    trans_amb = glaze_transmittance(glaze_abs_rgb, np.full_like(ndotv_t, 0.7071), ndotv_t, ior=IOR_OIL)

    key_tint = np.array([1.02, 1.00, 0.96], dtype=np.float32)
    fill_tint = np.array([0.94, 0.97, 1.03], dtype=np.float32)

    diffuse = (
        0.54 * ao[..., None] * trans_amb
        + 0.56 * ndotl_key_s[..., None] * key_tint * ao[..., None] * fresnel_transmit[..., None] * trans_key
        + 0.18 * ndotl_fill_s[..., None] * fill_tint * trans_fill
    )

    # Combine calibrated dielectric clearcoat + subtle pigment satin lobe
    # Soft-compress extreme grazing GGX peaks so gallery highlights stay buttery, never clipped
    spec_top = paint_mask * (0.28 * spec_key_top + 0.12 * spec_panel_top)
    spec_sub = paint_mask * 0.18 * spec_key_sub * fresnel_transmit
    spec_total = spec_top / (1.0 + 0.85 * spec_top) + spec_sub

    lit = alb * diffuse + spec_total[..., None] * key_tint
    lit = lit / (1.0 + 0.10 * np.maximum(lit - 0.90, 0.0))
    return (linear_to_srgb(lit) * 255.0 + 0.5).astype(np.uint8)


class GGXPanelRelighter:
    """Fast frame-by-frame raking-light relighter using the Callewaert et al. (2020) optics."""

    def __init__(self, albedo_u8: np.ndarray, depth_um: np.ndarray, pitch_um: float,
                 relief_gain: float = 1.08,
                 roughness: np.ndarray | None = None,
                 glaze_um: np.ndarray | None = None,
                 glaze_abs_rgb: np.ndarray | None = None,
                 sub_sigma: float = 0.35,
                 top_sigma: float = 1.6,
                 view_dir: tuple[float, float, float] = (0.0, 0.0, 1.0)):
        self._native_args = (
            np.ascontiguousarray(albedo_u8, dtype=np.uint8),
            np.ascontiguousarray(depth_um, dtype=np.float32),
            float(pitch_um), float(relief_gain),
            float(sub_sigma), float(top_sigma),
            None if roughness is None else np.ascontiguousarray(roughness, dtype=np.float32),
            None if glaze_um is None else np.ascontiguousarray(glaze_um, dtype=np.float32),
            (None if glaze_abs_rgb is None or not np.any(glaze_abs_rgb > 1e-6)
             else np.ascontiguousarray(np.maximum(0.0, glaze_abs_rgb), dtype=np.float32)),
            tuple(float(v) for v in view_dir),
        )
        # Check if native C++ OpenMP shader is ready; skip heavy NumPy precompute when available
        try:
            from engine import binding
            if getattr(binding(), "bp_shade_oil_ggx", None) is not None:
                self._use_native = True
                return
        except Exception:
            pass
        self._use_native = False
        depth_f = depth_um.astype(np.float32, copy=False)
        (self.nx_s, self.ny_s, self.nz_s), (self.nx_t, self.ny_t, self.nz_t), h_sub = dual_interface_normals(
            depth_f, pitch_um, relief_gain=relief_gain, glaze_um=glaze_um,
            sub_sigma=sub_sigma, top_sigma=top_sigma,
        )
        self.alb = srgb_to_linear(albedo_u8.astype(np.float32) / 255.0)
        h_macro = gaussian_filter(h_sub, sigma=2.2)
        furrow = np.clip((h_macro - h_sub) / 42.0, 0.0, 1.0)
        self.ao = (1.0 - 0.12 * furrow)[..., None]

        self.alpha_top = resolve_roughness_map(depth_f, roughness=roughness, glaze_um=glaze_um)
        self.paint_mask = np.clip(depth_f / 55.0, 0.0, 1.0)
        if glaze_um is not None:
            self.paint_mask = np.maximum(self.paint_mask, 1.0 - np.exp(-np.maximum(0.0, glaze_um) / 12.0))

        self.glaze_abs_rgb = (None if glaze_abs_rgb is None or not np.any(glaze_abs_rgb > 1e-6)
                              else np.maximum(0.0, glaze_abs_rgb.astype(np.float32, copy=False)))

        vx, vy, vz = view_dir
        v_norm = math.sqrt(vx * vx + vy * vy + vz * vz + 1e-12)
        self.vx, self.vy, self.vz = vx / v_norm, vy / v_norm, vz / v_norm
        self.ndotv_s = np.clip(self.nx_s * self.vx + self.ny_s * self.vy + self.nz_s * self.vz, 1e-4, 1.0)
        self.ndotv_t = np.clip(self.nx_t * self.vx + self.ny_t * self.vy + self.nz_t * self.vz, 1e-4, 1.0)
        self.fresnel_v_term = 1.0 - schlick_fresnel(self.ndotv_t, f0=F0_OIL) * self.paint_mask

        fx, fy, fz = dir_vec(112.0, 37.0)
        px, py, pz = dir_vec(302.0, 58.0)
        ndotl_fill_s = np.clip(self.nx_s * fx + self.ny_s * fy + self.nz_s * fz, 0.0, 1.0)
        ndotl_fill_t = np.clip(self.nx_t * fx + self.ny_t * fy + self.nz_t * fz, 0.0, 1.0)
        fill_tint = np.array([0.94, 0.97, 1.03], dtype=np.float32)

        trans_amb = glaze_transmittance(self.glaze_abs_rgb, np.full_like(self.ndotv_t, 0.7071), self.ndotv_t)
        trans_fill = glaze_transmittance(self.glaze_abs_rgb, ndotl_fill_t, self.ndotv_t)
        self.base_diff = 0.54 * self.ao * trans_amb + 0.18 * ndotl_fill_s[..., None] * fill_tint * trans_fill

        ndotl_panel_t = np.clip(self.nx_t * px + self.ny_t * py + self.nz_t * pz, 0.0, 1.0)
        hpx, hpy, hpz = half_vec(px, py, pz, self.vx, self.vy, self.vz)
        ndoth_panel_t = np.clip(self.nx_t * hpx + self.ny_t * hpy + self.nz_t * hpz, 0.0, 1.0)
        vdoth_panel = max(0.0, min(1.0, self.vx * hpx + self.vy * hpy + self.vz * hpz))
        spec_p, _ = ggx_specular(ndotl_panel_t, self.ndotv_t, ndoth_panel_t, vdoth_panel,
                                 np.maximum(self.alpha_top, 0.14))
        self.spec_panel_term = 0.12 * spec_p
        self.key_tint = np.array([1.02, 1.00, 0.96], dtype=np.float32)

    def render(self, azimuth_deg: float, elevation_deg: float) -> np.ndarray:
        if getattr(self, "_use_native", False):
            alb, dep, pitch_um, relief_gain, sub_s, top_s, rgh, glz, gabs, vdir = self._native_args
            out = _try_native_ggx_shade(
                alb, dep, pitch_um, relief_gain, azimuth_deg, elevation_deg,
                sub_s, top_s, 2.2, 0.12, 42.0, 55.0, rgh, glz, gabs, vdir,
            )
            if out is not None:
                return out
        kx, ky, kz = dir_vec(azimuth_deg, elevation_deg)
        ndotl_key_s = np.clip(self.nx_s * kx + self.ny_s * ky + self.nz_s * kz, 0.0, 1.0)
        ndotl_key_t = np.clip(self.nx_t * kx + self.ny_t * ky + self.nz_t * kz, 0.0, 1.0)

        fresnel_l = schlick_fresnel(ndotl_key_t, f0=F0_OIL)
        fresnel_transmit = (1.0 - fresnel_l * self.paint_mask) * self.fresnel_v_term
        trans_key = glaze_transmittance(self.glaze_abs_rgb, ndotl_key_t, self.ndotv_t)

        diffuse = (self.base_diff
                   + 0.56 * ndotl_key_s[..., None] * self.key_tint * self.ao
                   * fresnel_transmit[..., None] * trans_key)

        hkx, hky, hkz = half_vec(kx, ky, kz, self.vx, self.vy, self.vz)
        ndoth_key_t = np.clip(self.nx_t * hkx + self.ny_t * hky + self.nz_t * hkz, 0.0, 1.0)
        ndoth_key_s = np.clip(self.nx_s * hkx + self.ny_s * hky + self.nz_s * hkz, 0.0, 1.0)
        vdoth_key = max(0.0, min(1.0, self.vx * hkx + self.vy * hky + self.vz * hkz))

        spec_key_top, _ = ggx_specular(ndotl_key_t, self.ndotv_t, ndoth_key_t, vdoth_key, self.alpha_top)
        spec_key_sub, _ = ggx_specular(ndotl_key_s, self.ndotv_s, ndoth_key_s, vdoth_key, ALPHA_PIGMENT)

        spec_top = self.paint_mask * (0.28 * spec_key_top + self.spec_panel_term)
        spec_sub = self.paint_mask * 0.18 * spec_key_sub * fresnel_transmit
        spec_total = spec_top / (1.0 + 0.85 * spec_top) + spec_sub

        lit = self.alb * diffuse + spec_total[..., None] * self.key_tint
        lit = lit / (1.0 + 0.10 * np.maximum(lit - 0.90, 0.0))
        return (linear_to_srgb(lit) * 255.0 + 0.5).astype(np.uint8)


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
    """3D ray-plane virtual camera + golden-angle Vogel-spiral optical DOF rack focus.

    OpenMP C++ port of mrsarac/ff-tracking's lens.sksl camera & rack-focus math,
    stripped of all CRT/HUD/LED/scanline effects for museum-grade oil painting reels.
    """
    import ctypes as ct
    from engine import binding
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
