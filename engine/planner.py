"""Semantic & structural painting planner for Bristle Paint.

Promotes core painterly choreography out of ad-hoc work scripts into engine/:
- tapered_stroke_poses: pressure-ramped entry/exit lift-off + ferrule twist (eliminates blunt pill caps)
- organic_backdrop_pass: Plastic-constant R2 criss-cross wrist-arc washes (bans horizontal scanlines)
- atmospheric_crossgrain_pass: mask-safe wet cross-grain and mop knitting for ribbed skies
- mop_scumble_pass: ultra-low-load soft dry-brush blending for velvety skin & seamless skies
- normalized_region_pass: per-region normalized-error painting so low-contrast forms never starve
- adaptive_residual_pass: multi-round perceptual-error + coverage-deficit gap-healing painter
  with adaptive short-plane chisel fallback (eliminates breather gaps on complex anatomy)
- lost_and_found_glaze_pass: edge-preserving wet-on-wet optical glazing for velvety transitions
- maulstick_line_pass: coherent straight-edge architectural & horizon strokes with human pressure taper
- ActTelemetryRecorder: auto-tracks per-act stroke centroids & emits director_manifest.json for bristle_director
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from scipy.ndimage import distance_transform_edt, gaussian_filter, gaussian_filter1d, label, sobel

try:
    from oil_mixture import mix_oil_subtractive
except ImportError:
    from engine.oil_mixture import mix_oil_subtractive

# Plastic constant R2 quasi-random sequence constants (guarantees zero periodic grid rows)
_R2_A1 = 0.7548776662466927
_R2_A2 = 0.5698402909980532


@dataclass(frozen=True)
class PlannerResolution:
    """Uniformly map a painting recipe from its design canvas to a native canvas.

    Planner geometry is expressed in pixels, while studies are commonly drafted
    at 540x960 and delivered at 1080x1920.  Scaling only the canvas makes every
    brush and path half as large in the final composition.  This helper keeps
    mark geometry invariant without increasing stroke counts: a 2x-wide brush
    covers 4x the pixels on a 4x-larger canvas.
    """

    width: int
    height: int
    design_width: int = 540
    design_height: int = 960

    def __post_init__(self):
        for name, value in (("width", self.width), ("height", self.height),
                            ("design_width", self.design_width), ("design_height", self.design_height)):
            if type(value) is not int or value <= 0:
                raise ValueError(f"{name} must be a positive integer")
        sx = self.width / float(self.design_width)
        sy = self.height / float(self.design_height)
        if abs(sx - sy) > max(sx, sy) * 0.01:
            raise ValueError("native and design canvases must have the same aspect ratio")

    @property
    def scale(self) -> float:
        return 0.5 * (
            self.width / float(self.design_width)
            + self.height / float(self.design_height)
        )

    def px(self, value: float, minimum: float = 1.0) -> float:
        """Scale a continuous pixel-space length."""
        return max(float(minimum), float(value) * self.scale)

    def step(self, value: float, minimum: int = 1) -> int:
        """Scale and round discrete grid spacing or integer radii."""
        return max(int(minimum), int(round(float(value) * self.scale)))

    def brushes(self, widths: dict[str, float]) -> dict[str, float]:
        """Return a scaled brush-width mapping without mutating the recipe."""
        return {name: self.px(width) for name, width in widths.items()}


def _rgb_to_hex(rgb) -> str:
    return "#{:02x}{:02x}{:02x}".format(
        int(np.clip(round(float(rgb[0])), 0, 255)),
        int(np.clip(round(float(rgb[1])), 0, 255)),
        int(np.clip(round(float(rgb[2])), 0, 255)),
    )


def _perceptual_color_dist(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Fast redmean perceptual color distance (weights luminance & warm skin hues accurately)."""
    rmean = 0.5 * (a[..., 0] + b[..., 0])
    dr = a[..., 0] - b[..., 0]
    dg = a[..., 1] - b[..., 1]
    db = a[..., 2] - b[..., 2]
    wr = 2.0 + rmean / 256.0
    wg = 4.0
    wb = 2.0 + (255.0 - rmean) / 256.0
    return np.sqrt(np.maximum(0.0, (wr * dr * dr + wg * dg * dg + wb * db * db) / 9.0))


def compute_edge_and_tangents(ref_rgb: np.ndarray, sigma_grad: float = 1.1, sigma_tensor: float = 3.0):
    """Compute edge magnitude and coherent structure-tensor tangent field (tx, ty)."""
    arr = np.asarray(ref_rgb, dtype=np.float32)
    lum = 0.299 * arr[..., 0] + 0.587 * arr[..., 1] + 0.114 * arr[..., 2]
    sm = gaussian_filter(lum, sigma=sigma_grad)
    gx = sobel(sm, axis=1) / 8.0
    gy = sobel(sm, axis=0) / 8.0
    edge = np.hypot(gx, gy)

    jxx = gaussian_filter(gx * gx, sigma=sigma_tensor)
    jxy = gaussian_filter(gx * gy, sigma=sigma_tensor)
    jyy = gaussian_filter(gy * gy, sigma=sigma_tensor)
    theta = 0.5 * np.arctan2(2.0 * jxy, jxx - jyy)
    # Tangent is perpendicular to dominant gradient direction
    tx = -np.sin(theta).astype(np.float32)
    ty = np.cos(theta).astype(np.float32)
    return edge.astype(np.float32), tx, ty


def compute_structure_coherence(ref_rgb: np.ndarray, sigma_grad: float = 1.1, sigma_tensor: float = 3.0) -> np.ndarray:
    """Compute normalized structure-tensor coherence in [0, 1].

    High values (~0.5-1.0) indicate strong directional edges/contours (eyelids, ribs, jewelry);
    low values (~0.0-0.35) indicate isotropic or domed smooth planes (foreheads, skies, smooth stone)
    where tangent-following would otherwise swirl around radial gradients.
    """
    arr = np.asarray(ref_rgb, dtype=np.float32)
    lum = 0.299 * arr[..., 0] + 0.587 * arr[..., 1] + 0.114 * arr[..., 2]
    sm = gaussian_filter(lum, sigma=sigma_grad)
    gx = sobel(sm, axis=1) / 8.0
    gy = sobel(sm, axis=0) / 8.0
    jxx = gaussian_filter(gx * gx, sigma=sigma_tensor)
    jxy = gaussian_filter(gx * gy, sigma=sigma_tensor)
    jyy = gaussian_filter(gy * gy, sigma=sigma_tensor)
    aniso = np.hypot(jxx - jyy, 2.0 * jxy)
    trace = jxx + jyy + 1e-4
    return np.clip(aniso / trace, 0.0, 1.0).astype(np.float32)


def _sample_clean_color(ref_rgb: np.ndarray, edge_map: np.ndarray, ix: int, iy: int, edge_stop: float) -> np.ndarray:
    """Edge-preserving 3x3 median pigment sampler to prevent single-pixel off-value specks."""
    h, w = ref_rgb.shape[:2]
    y0, y1 = max(0, iy - 1), min(h, iy + 2)
    x0, x1 = max(0, ix - 1), min(w, ix + 2)
    patch = ref_rgb[y0:y1, x0:x1].reshape(-1, 3)
    if float(edge_map[iy, ix]) < edge_stop * 0.45:
        ep = edge_map[y0:y1, x0:x1].reshape(-1)
        keep = ep <= edge_stop
        if np.any(keep):
            patch = patch[keep]
    return np.median(patch, axis=0).astype(np.float32)


def _resample_path_xy(points_xy: list[tuple[float, float]], min_points: int = 7) -> list[tuple[float, float]]:
    """Arc-length subdivide short paths so entry/exit pressure tapering is smooth rather than a blunt 3-point pill."""
    n = len(points_xy)
    if n >= min_points or n < 2:
        return points_xy
    dists = [0.0]
    for i in range(n - 1):
        dists.append(dists[-1] + math.hypot(points_xy[i + 1][0] - points_xy[i][0], points_xy[i + 1][1] - points_xy[i][1]))
    total = dists[-1]
    if total < 1e-4:
        return points_xy
    out = []
    for k in range(min_points):
        target = total * (k / float(min_points - 1))
        seg = 0
        while seg < n - 2 and dists[seg + 1] < target:
            seg += 1
        seg_len = max(1e-6, dists[seg + 1] - dists[seg])
        u = min(1.0, max(0.0, (target - dists[seg]) / seg_len))
        x = points_xy[seg][0] + u * (points_xy[seg + 1][0] - points_xy[seg][0])
        y = points_xy[seg][1] + u * (points_xy[seg + 1][1] - points_xy[seg][1])
        out.append((x, y))
    return out


def _smooth_and_clamp_path(
    points_xy: list[tuple[float, float]],
    max_turn_rad: float = 0.26,
    smooth_iters: int = 2,
    min_chord_ratio: float = 0.58,
) -> list[tuple[float, float]] | None:
    """Iter 80: Anti-bristle-comb curvature clamp & Gaussian path smoother.

    Eliminates 1-px normal crest-snapping zigzags (>30 deg bends) and tight self-folding
    'scratched wool' loops on small bright specular patches (forehead, glass, water glints)
    so oil-flat-v3 and palette-knife ribbons lay single, buttery, unbroken curved strokes.
    Returns None if the path folds back on itself (chord / arc_len < min_chord_ratio).
    """
    if len(points_xy) < 3:
        return points_xy
    pts = [list(p) for p in points_xy]
    # Endpoint-anchored 1-2-1 Gaussian smoothing removes sub-step crest-snapping jitter
    for _ in range(max(0, int(smooth_iters))):
        nxt = [pts[0]]
        for i in range(1, len(pts) - 1):
            nxt.append([
                0.25 * pts[i - 1][0] + 0.50 * pts[i][0] + 0.25 * pts[i + 1][0],
                0.25 * pts[i - 1][1] + 0.50 * pts[i][1] + 0.25 * pts[i + 1][1],
            ])
        nxt.append(pts[-1])
        pts = nxt

    # Reject tight self-folding 'scratched wool' U-turns AFTER jitter smoothing
    sm_arc = sum(
        math.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1])
        for i in range(len(pts) - 1)
    )
    sm_chord = math.hypot(pts[-1][0] - pts[0][0], pts[-1][1] - pts[0][1])
    if sm_arc < 1e-4 or (sm_chord / sm_arc) < float(min_chord_ratio):
        return None

    # Strict per-step curvature clamp using original segment lengths (bounded, zero drift!)
    clamped = [(float(pts[0][0]), float(pts[0][1])), (float(pts[1][0]), float(pts[1][1]))]
    prev_dx = pts[1][0] - pts[0][0]
    prev_dy = pts[1][1] - pts[0][1]
    prev_n = math.hypot(prev_dx, prev_dy)
    if prev_n < 1e-5:
        prev_dx, prev_dy = 1.0, 0.0
    else:
        prev_dx, prev_dy = prev_dx / prev_n, prev_dy / prev_n

    for i in range(2, len(pts)):
        dx = pts[i][0] - pts[i - 1][0]
        dy = pts[i][1] - pts[i - 1][1]
        seg_l = math.hypot(dx, dy)
        if seg_l < 1e-4:
            continue
        ux, uy = dx / seg_l, dy / seg_l
        dot = max(-1.0, min(1.0, prev_dx * ux + prev_dy * uy))
        ang = math.acos(dot)
        if ang > max_turn_rad:
            cross = prev_dx * uy - prev_dy * ux
            sign = 1.0 if cross >= 0.0 else -1.0
            ca, sa = math.cos(sign * max_turn_rad), math.sin(sign * max_turn_rad)
            ux = prev_dx * ca - prev_dy * sa
            uy = prev_dx * sa + prev_dy * ca
        nx = clamped[-1][0] + ux * seg_l
        ny = clamped[-1][1] + uy * seg_l
        clamped.append((float(nx), float(ny)))
        prev_dx, prev_dy = ux, uy

    if len(clamped) < 3:
        return None
    arc_len = sum(
        math.hypot(clamped[i + 1][0] - clamped[i][0], clamped[i + 1][1] - clamped[i][1])
        for i in range(len(clamped) - 1)
    )
    chord = math.hypot(clamped[-1][0] - clamped[0][0], clamped[-1][1] - clamped[0][1])
    if arc_len < 1e-4 or (chord / arc_len) < float(min_chord_ratio):
        return None
    return clamped


def tapered_stroke_poses(
    points_xy: list[tuple[float, float]],
    duration_ms: float = 75.0,
    p_peak: float = 0.48,
    p_end: float = 0.10,
    taper_exp: float = 1.30,
    ferrule_twist_deg: float = 0.0,
) -> list[list[float]]:
    """Build 5-element [ms, x, y, pressure, angle_deg] poses with smooth tip-lift tapering."""
    n = len(points_xy)
    if n < 2:
        raise ValueError("stroke requires at least 2 points")
    poses = []
    for i, (x, y) in enumerate(points_xy):
        t = i / float(n - 1)
        if i == 0:
            dx, dy = points_xy[1][0] - x, points_xy[1][1] - y
        elif i == n - 1:
            dx, dy = x - points_xy[n - 2][0], y - points_xy[n - 2][1]
        else:
            dx, dy = points_xy[i + 1][0] - points_xy[i - 1][0], points_xy[i + 1][1] - points_xy[i - 1][1]
        ang = math.degrees(math.atan2(dy, dx)) + ferrule_twist_deg * (t - 0.5)
        env = math.sin(math.pi * t) ** taper_exp
        p = p_end + (p_peak - p_end) * env
        poses.append([round(t * duration_ms, 1), round(float(x), 2), round(float(y), 2), round(float(p), 3), round(ang, 1)])
    return poses


class ActTelemetryRecorder:
    """Tracks per-act stroke centroids & bounding boxes and exports director_manifest.json."""

    def __init__(self, native_w: int, native_h: int, out_w: int = 1440, out_h: int = 2560):
        self.native_w = native_w
        self.native_h = native_h
        self.out_w = out_w
        self.out_h = out_h
        self._acts: list[dict] = []
        self._current: dict | None = None

    def begin_act(self, name: str, clip_file: str, duration_sec: float, zoom_hint: float | None = None):
        self._current = {
            "name": name,
            "clip": clip_file,
            "duration_sec": float(duration_sec),
            "zoom_hint": zoom_hint,
            "xs": [],
            "ys": [],
            "widths": [],
        }

    def record_stroke(self, cx: float, cy: float, brush_width_px: float = 10.0):
        if self._current is not None:
            self._current["xs"].append(float(cx))
            self._current["ys"].append(float(cy))
            self._current["widths"].append(float(brush_width_px))

    def end_act(self, clip_duration_sec: float | None = None):
        if self._current is None:
            return
        cur = self._current
        xs = np.array(cur["xs"], dtype=np.float32)
        ys = np.array(cur["ys"], dtype=np.float32)
        ws = np.array(cur["widths"], dtype=np.float32)
        if len(xs) > 0:
            fx = float(np.median(xs) / self.native_w * self.out_w)
            fy = float(np.median(ys) / self.native_h * self.out_h)
            spread = max(float(np.percentile(xs, 85) - np.percentile(xs, 15)) / self.native_w,
                         float(np.percentile(ys, 85) - np.percentile(ys, 15)) / self.native_h)
            med_w = float(np.median(ws))
            if cur["zoom_hint"] is not None:
                z0 = float(cur["zoom_hint"])
            elif med_w < 8.0 and spread < 0.45:
                z0 = float(np.clip(0.85 / max(spread, 0.30), 1.85, 2.65))
            elif spread < 0.60:
                z0 = float(np.clip(0.90 / max(spread, 0.45), 1.30, 1.85))
            else:
                z0 = 1.04
        else:
            fx, fy, z0 = self.out_w * 0.5, self.out_h * 0.5, 1.00

        z1 = round(min(2.80, z0 + 0.14) if z0 > 1.2 else max(1.00, z0 - 0.04), 3)
        self._acts.append({
            "name": cur["name"],
            "clip": cur["clip"],
            "clip_end_sec": round(float(clip_duration_sec or cur["duration_sec"]) - 0.04, 3),
            "secs": round(float(cur["duration_sec"]), 3),
            "scale_start": round(z0, 3),
            "scale_end": z1,
            "focus_x": round(fx, 1),
            "focus_y": round(fy, 1),
            "ease_out": z0 <= 1.2,
            "stroke_count": len(cur["xs"]),
        })
        self._current = None

    def write_manifest(
        self,
        out_path: str | Path,
        hook_clip: str = "s0_hook.mp4",
        hook_secs: float = 1.5,
        reveal_clip: str = "s7_reveal.mp4",
        reveal_secs: float = 5.2,
        hero_image: str = "final_hero.png",
        bg_hex: str = "#10141a",
        enable_3d_tilt: bool = False,
        calm_framing: bool = True,
        crossfade_sec: float = 0.35,
    ) -> dict:
        act_shots = []
        n_acts = len(self._acts)
        for idx, act in enumerate(self._acts):
            a = dict(act)
            if calm_framing:
                # Calm gallery framing: full-panel framing in Acts 1-4 (no 1.85-2.07x head-chopping teleports),
                # subtle breathing zoom (<=1.14x) centered gently near the focal region in late detail acts.
                if idx < max(1, n_acts - 2):
                    a["scale_start"] = 1.00
                    a["scale_end"] = 1.03 if (idx % 2 == 0) else 1.00
                    a["focus_x"] = round(self.out_w * 0.5, 1)
                    a["focus_y"] = round(self.out_h * 0.5, 1)
                    a["ease_out"] = True
                else:
                    # Gentle focal push-in (capped <=1.14x, damped 25% toward center so nothing is cropped off)
                    fx = float(a.get("focus_x", self.out_w * 0.5))
                    fy = float(a.get("focus_y", self.out_h * 0.5))
                    a["focus_x"] = round(self.out_w * 0.5 + 0.28 * (fx - self.out_w * 0.5), 1)
                    a["focus_y"] = round(self.out_h * 0.5 + 0.28 * (fy - self.out_h * 0.5), 1)
                    a["scale_start"] = 1.02
                    a["scale_end"] = 1.12 if idx == n_acts - 2 else 1.06
                    a["ease_out"] = True
            act_shots.append(a)

        shots = [
            {
                "name": "cold_open_hook",
                "clip": hook_clip,
                "clip_end_sec": round(hook_secs - 0.02, 3),
                "secs": round(hook_secs, 3),
                "scale_start": 1.00,
                "scale_end": 1.00,
                "focus_x": self.out_w * 0.5,
                "focus_y": self.out_h * 0.5,
                "ease_out": True,
            },
            *act_shots,
            {
                "name": "raking_light_reveal",
                "clip": reveal_clip,
                "clip_end_sec": round(reveal_secs - 0.04, 3),
                "secs": round(reveal_secs, 3),
                "scale_start": 1.00,
                "scale_end": 1.00,
                "focus_x": self.out_w * 0.5,
                "focus_y": self.out_h * 0.5,
                "ease_out": True,
            },
        ]
        manifest = {
            "format": "bristle-director-manifest/1",
            "width": self.out_w,
            "height": self.out_h,
            "fps": 60,
            "bg_hex": bg_hex,
            "hero_image": hero_image,
            "enable_3d_tilt": bool(enable_3d_tilt),
            "crossfade_sec": round(float(crossfade_sec), 3),
            "shots": shots,
        }
        Path(out_path).write_text(json.dumps(manifest, indent=2))
        return manifest


def _current_albedo(eng, w: int, h: int) -> np.ndarray:
    pix = eng.pixels(albedo=True)
    raw = pix[2] if isinstance(pix, tuple) else pix
    return np.frombuffer(raw, dtype=np.uint8).reshape((h, w, 3)).astype(np.float32)


def _current_depth_um(eng, w: int, h: int) -> np.ndarray:
    return np.asarray(eng.surface("free_surface_um"), dtype=np.float32).reshape((h, w))


def _wrist_arc_xy(cx: float, cy: float, length: float, angle_rad: float, bend: float, w: int, h: int, n_pts: int = 9):
    ca, sa = math.cos(angle_rad), math.sin(angle_rad)
    pts = []
    for i in range(n_pts):
        s = (i / float(n_pts - 1) - 0.5) * 2.0
        lx = s * (length * 0.5)
        ly = bend * (1.0 - s * s)
        px = float(np.clip(cx + lx * ca - ly * sa, 1.0, w - 2.0))
        py = float(np.clip(cy + lx * sa + ly * ca, 1.0, h - 2.0))
        pts.append((px, py))
    return pts


def organic_backdrop_pass(
    eng,
    ref_rgb: np.ndarray,
    brush: str,
    n_strokes: int = 320,
    len_range: tuple[float, float] = (130.0, 220.0),
    angle_range_deg: tuple[float, float] = (16.0, 42.0),
    bend_range: tuple[float, float] = (-24.0, 24.0),
    amount: float = 0.78,
    coat: float = 0.14,
    p_peak: float = 0.54,
    dur_ms: float = 120.0,
    weight_map: np.ndarray | None = None,
    min_weight: float = 0.15,
    rng_seed: int = 101,
    heal_bare_um: float = 0.0,
    fast_native: bool = False,
    native_width_px: float = 128.0,
    native_depth_um: float = 28.0,
    flow_aligned: bool = False,
    flow_color_tol: float = 42.0,
    sweeping_curtain: bool = False,
    telemetry: ActTelemetryRecorder | None = None,
    on_stroke=None,
) -> int:
    """Plastic-constant R2 criss-cross wrist-arc backdrop pass (permanently bans scanlines).

    When ``heal_bare_um > 0``, the final 25% of strokes dynamically target remaining
    uncovered/thin-ground pixels (``free_surface_um < heal_bare_um``) so even high-res
    1080x1920 panels achieve near-zero bare ground in fewer Act 2 strokes.
    """
    h, w = ref_rgb.shape[:2]
    rng = np.random.default_rng(rng_seed)
    ftx = fty = None
    if flow_aligned or sweeping_curtain:
        _, ftx, fty = compute_edge_and_tangents(ref_rgb, sigma_grad=2.2, sigma_tensor=7.0)
    if sweeping_curtain and fast_native:
        # Ordered top-to-bottom continuous atmospheric tonal imprimatura curtain (0.0% bare holes, zero polka-dot blobs!)
        ref_soft = np.stack([gaussian_filter(ref_rgb[..., ch], sigma=14.0) for ch in range(3)], axis=-1)
        w_px = float(native_width_px)
        row_step = max(14.0, w_px * 0.34)
        seg_len = max(210.0, w_px * 2.8)
        step_x = max(78.0, seg_len * 0.46)
        placed = 0
        ys_grid = np.arange(0.0, h + row_step * 0.5, row_step)
        for r_i, y_base in enumerate(ys_grid):
            xs_grid = np.arange(-step_x * 0.25, w + step_x * 0.6, step_x)
            if r_i % 2 == 1:
                xs_grid = xs_grid[::-1]
            for x0 in xs_grid:
                cx = float(np.clip(x0 + rng.uniform(-8.0, 8.0), 2.0, w - 3.0))
                cy = float(np.clip(y_base + rng.uniform(-row_step * 0.18, row_step * 0.18), 2.0, h - 3.0))
                if weight_map is not None and weight_map[int(cy), int(cx)] < min_weight:
                    continue
                pts = [(cx, cy)]
                px_c, py_c = cx, cy
                dir_sign = -1.0 if (r_i % 2 == 1) else 1.0
                sub_step = 20.0
                n_steps = max(6, int(round(seg_len / sub_step)))
                for s_i in range(n_steps):
                    ix, iy = int(np.clip(px_c, 0, w - 1)), int(np.clip(py_c, 0, h - 1))
                    ux, uy = float(ftx[iy, ix]), float(fty[iy, ix])
                    if ux * dir_sign < 0.0:
                        ux, uy = -ux, -uy
                    dx = 0.78 * dir_sign + 0.22 * ux
                    dy = 0.22 * uy + 0.04 * math.sin(s_i * 0.6 + r_i)
                    nrm = math.hypot(dx, dy) + 1e-6
                    nx = float(np.clip(px_c + (dx / nrm) * sub_step, 1.0, w - 2.0))
                    ny = float(np.clip(py_c + (dy / nrm) * sub_step, 1.0, h - 2.0))
                    pts.append((nx, ny))
                    px_c, py_c = nx, ny
                samp = np.array([ref_soft[int(np.clip(pt[1], 0, h - 1)), int(np.clip(pt[0], 0, w - 1))] for pt in pts], dtype=np.float32)
                col = _rgb_to_hex(samp.mean(axis=0))
                eng.broad_wash_stroke(
                    pts, col,
                    width_px=float(w_px * rng.uniform(1.02, 1.18)),
                    depth_um=float(native_depth_um * rng.uniform(0.90, 1.10)),
                    opacity=float(rng.uniform(0.76, 0.88)),
                    seed=int(rng.integers(1, 1_000_000)),
                )
                placed += 1
                if telemetry is not None:
                    telemetry.record_stroke(cx, cy, w_px)
                if on_stroke is not None:
                    on_stroke(placed)
        return placed
    placed = 0
    k = 0
    max_attempts = n_strokes * 6
    heal_start = int(n_strokes * 0.72) if heal_bare_um > 0.0 else n_strokes + 1
    bare_pts = None
    bare_idx = 0
    while placed < n_strokes and k < max_attempts:
        k += 1
        if placed >= heal_start:
            if bare_pts is None or (placed - heal_start) % 16 == 0 or bare_idx >= len(bare_pts):
                dep = _current_depth_um(eng, w, h)
                mask_bare = dep < heal_bare_um
                if weight_map is not None:
                    mask_bare &= (weight_map >= min_weight)
                # Subsample on a 12px stride so healing strokes distribute across distinct gaps
                ys_b, xs_b = np.where(mask_bare[::12, ::12])
                if len(xs_b) > 0:
                    order = rng.permutation(len(xs_b))
                    bare_pts = [(float(xs_b[idx] * 12 + 6), float(ys_b[idx] * 12 + 6)) for idx in order]
                    bare_idx = 0
                else:
                    bare_pts = []
                    bare_idx = 0
            if bare_pts and bare_idx < len(bare_pts):
                cx, cy = bare_pts[bare_idx]
                bare_idx += 1
            else:
                u = (0.5 + k * _R2_A1) % 1.0
                v = (0.5 + k * _R2_A2) % 1.0
                cx, cy = u * w, v * h
        else:
            u = (0.5 + k * _R2_A1) % 1.0
            v = (0.5 + k * _R2_A2) % 1.0
            cx = u * w
            cy = v * h
        ix, iy = int(np.clip(cx, 0, w - 1)), int(np.clip(cy, 0, h - 1))
        if weight_map is not None and weight_map[iy, ix] < min_weight:
            continue
        sign = 1.0 if (placed % 2 == 0) else -1.0
        if flow_aligned and ftx is not None and fty is not None:
            # Follow smooth macro structure-tensor flow & stop at color boundaries (zero +-45 deg plaid!)
            seed_col = ref_rgb[iy, ix]
            max_half_len = min(float(rng.uniform(len_range[0], len_range[1])) * 0.5,
                               max(24.0, float(native_width_px) * 2.4))
            step_f = max(4.0, max_half_len / 5.0)
            n_half = max(2, int(round(max_half_len / step_f)))
            pts_fwd, pts_bwd = [(cx, cy)], []
            vx0, vy0 = float(ftx[iy, ix]), float(fty[iy, ix])
            n0 = math.hypot(vx0, vy0)
            if n0 < 1e-4:
                a0 = math.radians(sign * float(rng.uniform(angle_range_deg[0], angle_range_deg[1])))
                vx0, vy0 = math.cos(a0), math.sin(a0)
            else:
                vx0, vy0 = vx0 / n0, vy0 / n0
            for direction, bucket in ((1.0, pts_fwd), (-1.0, pts_bwd)):
                px, py = cx, cy
                dx, dy = vx0 * direction, vy0 * direction
                for _ in range(n_half):
                    nx = float(np.clip(px + dx * step_f, 1.0, w - 2.0))
                    ny = float(np.clip(py + dy * step_f, 1.0, h - 2.0))
                    nix, niy = int(nx), int(ny)
                    if weight_map is not None and weight_map[niy, nix] < min_weight * 0.6:
                        break
                    if float(np.linalg.norm(ref_rgb[niy, nix] - seed_col)) > flow_color_tol:
                        break
                    bucket.append((nx, ny))
                    px, py = nx, ny
                    tvx, tvy = float(ftx[niy, nix]), float(fty[niy, nix])
                    if dx * tvx + dy * tvy < 0.0:
                        tvx, tvy = -tvx, -tvy
                    ndx, ndy = 0.65 * dx + 0.35 * tvx, 0.65 * dy + 0.35 * tvy
                    dn = math.hypot(ndx, ndy)
                    if dn > 1e-5:
                        dx, dy = ndx / dn, ndy / dn
            pts = list(reversed(pts_bwd)) + pts_fwd
            if len(pts) < 3:
                ang = math.atan2(vy0, vx0)
                pts = _wrist_arc_xy(cx, cy, max(22.0, float(native_width_px) * 1.4), ang, 0.0, w, h, n_pts=5)
        else:
            ang = math.radians(sign * float(rng.uniform(angle_range_deg[0], angle_range_deg[1])))
            length = float(rng.uniform(len_range[0], len_range[1]))
            bend = float(rng.uniform(bend_range[0], bend_range[1]))
            pts = _wrist_arc_xy(cx, cy, length, ang, bend, w, h, n_pts=9)
        poses = tapered_stroke_poses(pts, duration_ms=dur_ms, p_peak=p_peak, p_end=0.12, ferrule_twist_deg=sign * 8.0)

        hex_col = _rgb_to_hex(ref_rgb[iy, ix])
        if fast_native and hasattr(eng, "broad_wash_stroke"):
            eng.broad_wash_stroke(
                pts, hex_col,
                width_px=float(native_width_px),
                depth_um=float(native_depth_um),
                opacity=float(amount),
                bristle_rib_strength=0.22,
                seed=int(rng_seed + placed * 17),
            )
        else:
            eng.apply({"op": "wipe", "brush": brush})
            eng.apply({"op": "load", "brush": brush, "color": hex_col, "amount": amount, "coat_fraction": coat})
            eng.apply({"op": "stroke", "brush": brush, "points": poses})
        placed += 1
        if telemetry:
            telemetry.record_stroke(cx, cy, brush_width_px=80.0)
        if on_stroke:
            on_stroke(placed)
    return placed


def mop_scumble_pass(
    eng,
    ref_rgb: np.ndarray,
    brush: str = "soft_blender",
    n_strokes: int = 80,
    weight_map: np.ndarray | None = None,
    min_weight: float = 0.25,
    rng_seed: int = 202,
    telemetry: ActTelemetryRecorder | None = None,
    on_stroke=None,
) -> int:
    """Ultra-low-load optical mop-blending pass for velvety skin & seamless twilight skies."""
    return organic_backdrop_pass(
        eng, ref_rgb, brush=brush, n_strokes=n_strokes,
        len_range=(90.0, 165.0), angle_range_deg=(18.0, 48.0), bend_range=(-22.0, 22.0),
        amount=0.10, coat=0.05, p_peak=0.34, dur_ms=115.0,
        weight_map=weight_map, min_weight=min_weight, rng_seed=rng_seed,
        telemetry=telemetry, on_stroke=on_stroke,
    )


def atmospheric_crossgrain_pass(
    eng,
    ref_rgb: np.ndarray,
    weight_map: np.ndarray,
    n_strokes: int = 72,
    base_width_px: float = 42.0,
    length_range: tuple[float, float] = (85.0, 190.0),
    cross_angle_deg: tuple[float, float] = (10.0, 32.0),
    depth_um: float = 24.0,
    opacity: float = 0.16,
    mop_strength: float = 0.23,
    rng_seed: int = 91,
    telemetry: ActTelemetryRecorder | None = None,
    on_stroke=None,
) -> int:
    """Break parallel wash ribs with mask-safe, multi-scale wet cross-grain.

    Colors come from a softly blurred target so the pass changes mark direction
    without repainting the atmosphere as a new value design. Alternating
    oblique wrist arcs interrupt a single dominant grain, then a restrained
    badger-mop pass knits each wet crossing into the underlying film. Stroke
    centers follow the R2 sequence and all brush and mop footprints remain
    inside ``weight_map``.
    """
    ref = np.asarray(ref_rgb, dtype=np.float32)
    mask = np.asarray(weight_map, dtype=np.float32) > 0.25
    if ref.ndim != 3 or ref.shape[2] != 3 or mask.shape != ref.shape[:2]:
        raise ValueError("reference and weight_map dimensions must match")
    if n_strokes < 1 or base_width_px <= 0.0 or depth_um <= 0.0:
        raise ValueError("stroke count, width and depth must be positive")
    if len(length_range) != 2 or length_range[0] <= 0.0 or length_range[1] < length_range[0]:
        raise ValueError("length_range must be ordered and positive")
    if len(cross_angle_deg) != 2 or cross_angle_deg[0] < 0.0 or cross_angle_deg[1] < cross_angle_deg[0]:
        raise ValueError("cross_angle_deg must be ordered and non-negative")
    if not 0.0 <= opacity <= 1.0 or not 0.0 <= mop_strength <= 1.0:
        raise ValueError("opacity and mop_strength must be between zero and one")

    h, w = mask.shape
    clearance = distance_transform_edt(mask)
    sigma = max(1.0, base_width_px * 0.22)
    ref_soft = np.stack([gaussian_filter(ref[..., channel], sigma=sigma) for channel in range(3)], axis=-1)
    _, tx, ty = compute_edge_and_tangents(ref_soft, sigma_grad=2.0, sigma_tensor=5.0)
    rng = np.random.default_rng(rng_seed)
    placed = 0
    attempts = 0
    while placed < n_strokes and attempts < n_strokes * 12:
        attempts += 1
        u = (0.5 + attempts * _R2_A1) % 1.0
        v = (0.5 + attempts * _R2_A2) % 1.0
        cx, cy = u * (w - 1), v * (h - 1)
        ix, iy = int(round(cx)), int(round(cy))
        width = base_width_px * float(rng.uniform(0.48, 1.18))
        mop_radius = width * float(rng.uniform(0.28, 0.40))
        # Native broad wash bounds include the half-width plus a 0.14-width
        # oval endcap. Keep a little extra room for raster rounding.
        footprint = max(width * 0.70, mop_radius) + 2.0
        if clearance[iy, ix] < footprint:
            continue

        flow_angle = math.atan2(float(ty[iy, ix]), float(tx[iy, ix]))
        sign = -1.0 if placed % 2 else 1.0
        angle = flow_angle + sign * math.radians(float(rng.uniform(*cross_angle_deg)))
        length = float(rng.uniform(*length_range)) * (0.78 + 0.34 * width / base_width_px)
        bend = sign * float(rng.uniform(0.08, 0.24)) * length
        points = _wrist_arc_xy(cx, cy, length, angle, bend, w, h, n_pts=9)
        px = np.clip(np.rint([point[0] for point in points]).astype(int), 0, w - 1)
        py = np.clip(np.rint([point[1] for point in points]).astype(int), 0, h - 1)
        if np.any(clearance[py, px] < footprint):
            continue

        sample = ref_soft[py, px].mean(axis=0)
        color = _rgb_to_hex(sample)
        touched = eng.broad_wash_stroke(
            points, color,
            width_px=width,
            depth_um=depth_um * float(rng.uniform(0.86, 1.14)),
            opacity=opacity * float(rng.uniform(0.78, 1.12)),
            bristle_rib_strength=0.04,
            seed=rng_seed * 1009 + placed,
        )
        if touched <= 0:
            continue
        eng.soft_mop_stroke(
            points,
            radius_px=mop_radius,
            strength=mop_strength * float(rng.uniform(0.82, 1.18)),
            ridge_leveling=0.06,
        )
        placed += 1
        if telemetry:
            telemetry.record_stroke(cx, cy, brush_width_px=width)
        if on_stroke:
            on_stroke(placed)
    return placed


def polygonal_oil_plane_pass(
    eng,
    polygon_xy,
    color: str,
    depth_um: float = 24.0,
    opacity: float = 0.88,
    edge_feather_px: float = 1.5,
    texture_strength: float = 0.18,
    rng_seed: int = 1,
    telemetry: ActTelemetryRecorder | None = None,
    on_stroke=None,
) -> int:
    """Paint one convex polygon as a fused, mask-clipped oil plane.

    Long architectural facets are easy to approximate with parallel strokes,
    but their exposed starts, stops and lane gaps read as a digital comb. The
    engine instead deposits one continuous physical film into the polygon:
    pigment, relief, wet age and later pickup remain part of the normal paint
    state. Low-frequency thickness variation avoids both a sterile vector fill
    and visible longitudinal lanes.
    """
    polygon = np.asarray(polygon_xy, dtype=np.float64)
    if polygon.ndim != 2 or polygon.shape[1] != 2 or len(polygon) < 3:
        raise ValueError("polygon_xy must contain at least three (x, y) points")
    if not np.isfinite(polygon).all():
        raise ValueError("polygon_xy must contain finite coordinates")
    if depth_um <= 0.0 or edge_feather_px < 0.0 or not 0.0 <= opacity <= 1.0:
        raise ValueError("plane material and geometry controls are invalid")
    if not 0.0 <= texture_strength <= 0.35:
        raise ValueError("texture_strength must be between zero and 0.35")

    hx = color.lstrip("#")
    if len(hx) != 6:
        raise ValueError("color must be a six-digit hex value")
    touched = eng.polygonal_oil_plane(
        polygon, color,
        depth_um=depth_um,
        opacity=opacity,
        edge_feather_px=edge_feather_px,
        texture_strength=texture_strength,
        seed=rng_seed,
    )
    if touched <= 0:
        return 0
    center = polygon.mean(axis=0)
    if telemetry:
        telemetry.record_stroke(
            float(center[0]), float(center[1]),
            brush_width_px=max(1.0, float(np.min(np.ptp(polygon, axis=0)))),
        )
    if on_stroke:
        on_stroke(1)
    return 1


def breaking_water_pass(
    eng, center_xy, width_px, reflected_colors, *,
    water_color="#194456", foam_color="#b5dbcb", rng_seed=96,
    telemetry=None, on_stroke=None, impact_left=False, reflection_slope=None,
) -> int:
    """Carry a silhouette down into chop, then turn a breaker across its foot.

    Supply the object's left-to-right colors at a horizontal waterline.
    Ripples share a lateral displacement across all facets at each depth.
    Their broken reflections stay below contact, while the incoming water
    and foam deliberately overlap the object. Set impact_left to move the
    breaking shoulder to the left without reversing the reflected colors.
    Set reflection_slope to the local wave dy/dx in image coordinates for
    tapered, broken reflections on the swell. None retains the flat facets.
    """
    center = np.asarray(center_xy, dtype=float)
    colors = tuple(reflected_colors)
    if center.shape != (2,) or not np.isfinite(center).all():
        raise ValueError("center_xy must be a finite pair")
    if not colors or not math.isfinite(width_px) or width_px <= 0:
        raise ValueError("provide a positive width and reflected colors")
    if reflection_slope is not None and not math.isfinite(reflection_slope):
        raise ValueError("reflection_slope must be finite")
    rng = np.random.default_rng(rng_seed)
    rand = rng.uniform
    count = 0

    def record(label, path, width):
        nonlocal count
        count += 1
        if telemetry:
            telemetry.record_stroke(*path.mean(axis=0), brush_width_px=width)
        if on_stroke:
            on_stroke(label)

    # Keep dark and light facets aligned near shore, letting increasingly
    # large gaps open between the more distant ripples.
    ripples = []
    y = 0.
    while y < .91:
        height = rand(.035, .095) * (1 + y)
        shift = rand(-.18, .18) * y
        lean = rand(-.09, .09)
        for i, color in enumerate(colors):
            left = i / len(colors) - .5 + shift
            right = left + 1 / len(colors)
            bottom = y + height * rand(.8, 1.18)
            seed = int(rng.integers(2**31))
            if reflection_slope is not None:
                # Defer these marks until the wave face exists. Use the same
                # per-facet seeds so changing geometry never rerolls the foam.
                ripples.append((left, right, y, bottom, color, seed))
                continue
            path = center + width_px * np.array([
                (left, y), (right, y), (right + lean, bottom),
                (left + lean, bottom + .012),
            ])
            if eng.polygonal_oil_plane(
                path, color, depth_um=23 * (1 - .84*y), opacity=.58 * (1 - y),
                edge_feather_px=max(.5, width_px * .045), seed=seed,
            ):
                record("reflection", path, width_px / len(colors))
        y += height * (.76 + 1.3*y)

    def drag(label, path, color, width, depth, opacity):
        if impact_left:
            path = path * [-1., 1.]
        points = center + width_px * path
        size = max(1., width_px * width)
        if eng.broad_wash_stroke(
            points, color, width_px=size, depth_um=depth, opacity=opacity,
            bristle_rib_strength=.09, seed=int(rng.integers(2**31)),
        ):
            record(label, points, size)

    # A rising shoulder on the impact side and a lower, trailing tongue.
    shoulder = rand(.25, .44)
    height = rand(.12, .22)
    spread = rand(.14, .26)

    def crest(x):
        return -.13 - .13*x - height*np.exp(-((x - shoulder)/spread)**2)

    for _ in range(6):
        x = np.linspace(-1.12, 1.12, 33)
        line = crest(x) + rand(.04, .21) + rand(-.08, .08)*x
        drag("swell", np.column_stack((x, line)), water_color, rand(.21, .33), 56, .85)
    for left, right, top, bottom, color, seed in ripples:
        local = np.random.default_rng(seed)
        # Long pulled points follow the current. Shorter return strokes
        # leave wedges of the underlying water visible between them.
        for j in range(3):
            mid = (left + right)/2 + local.uniform(-.38, .38)*(right-left)
            span = min(.4, right-left)*local.uniform(.32, .92)
            thickness = (bottom-top)*local.uniform(.22, .67)
            slope = reflection_slope + local.uniform(-.16, .16)
            t = np.linspace(-1., 1., 11)
            x = mid + span*t
            line = top + (bottom-top)*(j+.5)/3 + slope*(x-mid)
            line += span*local.uniform(-.16, .09)*(1-t*t)
            profile = thickness*(1-t*t)*(1+local.uniform(-.75, .75)*t)
            x = np.r_[x, x[-2:0:-1]]
            edge = np.r_[line-.54*profile, (line+.46*profile)[-2:0:-1]]
            path = center + width_px*np.column_stack((x, np.maximum(0, edge)))
            if eng.polygonal_oil_plane(
                path, color, depth_um=34*(1-.60*top), opacity=.84-.47*top,
                edge_feather_px=max(.5, width_px*thickness*.72),
                seed=int(local.integers(2**31)),
            ):
                record("reflection", path, 2*span*width_px)
    for i in range(144):
        impact = i < 96
        u = rand(-.92, .84) if i % 3 else rng.normal(shoulder, .13)
        span = rand(.05, .26) if impact else rand(.13, .71)
        x = np.linspace(u - span/2, u + span/2, 9)
        if impact:
            line = crest(x) + rng.normal(.02, .064) + rand(-.64, .58)*(x-u)
        else:
            line = rand(.05, .85) - rand(.06, .35)*x
        line += rand(-.026, .026) * np.sin(np.linspace(0, np.pi, len(x)))
        drag("foam", np.column_stack((x, line)), foam_color if i % 4 else water_color,
             rand(.018, .077) if impact else rand(.01, .038),
             rand(70, 125), rand(.38, .95) if impact else rand(.15, .49))
    return count


def architectural_beacon_pass(
    eng,
    base_xy,
    tower_top_xy,
    base_width_px: float = 92.0,
    top_width_px: float = 54.0,
    shadow_color: str = "#06131b",
    mid_color: str = "#17313a",
    light_color: str = "#31515a",
    lamp_color: str = "#ffd477",
    beam_end_xy=None,
    crisp_masonry: bool = False,
    polygonal_facets: bool = False,
    edge_brush: str = "rigger_2",
    rng_seed: int = 93,
    telemetry: ActTelemetryRecorder | None = None,
    on_plane=None,
) -> int:
    """Build a tapered beacon from connected light, midtone and shadow planes.

    The tower is grounded by one continuous dark silhouette, then modeled with
    offset longitudinal planes.  A projecting deck, enclosed lantern room,
    mullions and roof give the top a readable architectural hierarchy instead
    of a single soft column.  All marks remain physical broad-wash strokes.
    ``on_plane`` receives a stable semantic label for study telemetry.
    """
    base = np.asarray(base_xy, dtype=np.float64)
    top = np.asarray(tower_top_xy, dtype=np.float64)
    if base.shape != (2,) or top.shape != (2,) or np.linalg.norm(top - base) < 8.0:
        raise ValueError("base_xy and tower_top_xy must be distinct 2D points")
    if base_width_px <= 0.0 or top_width_px <= 0.0 or top_width_px > base_width_px:
        raise ValueError("tower widths must be positive and taper toward the top")

    tangent = (top - base) / np.linalg.norm(top - base)
    normal = np.array([-tangent[1], tangent[0]])
    rng = np.random.default_rng(rng_seed)
    placed = 0

    def wash(label, points, color, width, depth, opacity=0.94):
        nonlocal placed
        touched = eng.broad_wash_stroke(
            np.asarray(points, dtype=np.float64), color,
            width_px=max(1.0, float(width)), depth_um=float(depth),
            opacity=float(opacity), bristle_rib_strength=0.015,
            seed=rng_seed * 1009 + placed,
        )
        if touched <= 0:
            return
        placed += 1
        center = np.asarray(points, dtype=np.float64)[len(points) // 2]
        if telemetry:
            telemetry.record_stroke(float(center[0]), float(center[1]), brush_width_px=float(width))
        if on_plane:
            on_plane(label)

    # Continuous narrow scaffold plus overlapping wash masses produces a
    # genuinely tapered silhouette without opening gaps at the joins.
    centerline = np.array([base, base * .67 + top * .33, base * .34 + top * .66, top])
    wash("silhouette", centerline, shadow_color, top_width_px * .72, 76, .98)
    for index in range(3):
        t = (index + .5) / 3.0
        width = base_width_px * (1.0 - t) + top_width_px * t
        wash("tower_mass", centerline[index:index + 2], shadow_color, width, 78, .96)
    if polygonal_facets:
        facets = (
            (-.55, -.04, "light", light_color, .72),
            (-.18, .34, "midtone", mid_color, .80),
            (.16, .55, "shadow", shadow_color, .88),
        )
        for left, right, label, color, opacity in facets:
            polygon = np.array([
                base + normal * (left * base_width_px),
                top + normal * (left * top_width_px),
                top + normal * (right * top_width_px),
                base + normal * (right * base_width_px),
            ])
            strokes = polygonal_oil_plane_pass(
                eng, polygon, color,
                depth_um=38.0,
                opacity=opacity,
                edge_feather_px=max(1.0, .0135 * (base_width_px + top_width_px)),
                texture_strength=.18,
                rng_seed=int(abs(polygon).sum() * 1009) & 0xFFFFFFFF,
                telemetry=telemetry,
            )
            placed += strokes
            if strokes and on_plane:
                on_plane(label)
        # The facets end beneath broken surf rather than exposing three
        # tapered ribbon tails at the tower's water contact.
        for index, (rise, color, width) in enumerate(((4, "#183b47", 13),
                                                       (14, "#0f3341", 9),
                                                       (25, "#28515a", 6))):
            center = base + tangent * rise
            offsets = (-.86, -.43, 0., .43, .86)
            lift = (0., 3.5, -2.0, 2.5, 0.)
            surf_path = [center + normal * (offset * base_width_px) + tangent * lift_px
                         for offset, lift_px in zip(offsets, lift)]
            wash("waterline", surf_path,
                 color, width, 34 + index * 4, .68 - index * .11)
    else:
        wash("shadow", centerline + normal * top_width_px * .23, shadow_color,
             .38 * (base_width_px + top_width_px), 82, .98)
        wash("midtone", centerline - normal * top_width_px * .08, mid_color,
             .31 * (base_width_px + top_width_px), 66, .91)
        wash("light", centerline - normal * top_width_px * .31, light_color,
             .14 * (base_width_px + top_width_px), 58, .78)

    if crisp_masonry:
        if edge_brush not in eng.brushes:
            raise ValueError(f"unknown edge brush: {edge_brush}")
        widths = np.linspace(base_width_px, top_width_px, len(centerline))
        edge_centerline = centerline.copy()
        edge_centerline[0] = base + tangent * 18.0
        for u, label, color in ((-.48, "edge_light", light_color),
                                (.08, "facet_seam", mid_color),
                                (.48, "edge_shadow", mid_color)):
            path = edge_centerline + normal * (u * widths)[:, None]
            eng.apply({"op": "wipe", "brush": edge_brush})
            eng.apply({"op": "load", "brush": edge_brush, "color": color,
                       "amount": .28, "coat_fraction": .08})
            eng.apply({"op": "stroke", "brush": edge_brush, "points":
                       tapered_stroke_poses([tuple(point) for point in path],
                                            duration_ms=680.0, p_peak=.27, p_end=.08)})
            placed += 1
            if on_plane:
                on_plane(label)
        for index, (rise, color, width) in enumerate(((4, "#183b47", 11),
                                                       (14, "#0f3341", 8),
                                                       (25, "#28515a", 6))):
            center = base + tangent * rise
            wash("waterline", [center - normal * base_width_px * .82,
                                center + normal * base_width_px * .82],
                 color, width, 30 + index * 4, .62 - index * .10)

    deck = top + tangent * 2.0
    room_base = top + tangent * 10.0
    room_top = top + tangent * 42.0
    roof = top + tangent * 50.0
    wash("deck", [deck - normal * top_width_px * .72, deck + normal * top_width_px * .72],
         shadow_color, top_width_px * .18, 94, .98)
    wash("lantern", [room_base, room_top], lamp_color, top_width_px * .72, 102, .90)
    wash("lantern_shadow", [room_base + normal * top_width_px * .20,
                             room_top + normal * top_width_px * .20],
         mid_color, top_width_px * .25, 76, .84)
    for offset in (-.34, .0, .34):
        wash("mullion", [room_base + normal * top_width_px * offset,
                          room_top + normal * top_width_px * offset],
             shadow_color, top_width_px * .055, 118, .98)
    wash("roof", [roof - normal * top_width_px * .61, roof + normal * top_width_px * .61],
         shadow_color, top_width_px * .24, 108, .98)
    wash("lamp_core", [room_base - normal * top_width_px * .12,
                        room_top - normal * top_width_px * .12],
         "#fff2b0", top_width_px * .18, 126, .92)

    if beam_end_xy is not None:
        beam_end = np.asarray(beam_end_xy, dtype=np.float64)
        if beam_end.shape != (2,):
            raise ValueError("beam_end_xy must be a 2D point")
        aperture = (room_base + room_top) * .5 - normal * top_width_px * .28
        bend = aperture * .55 + beam_end * .45 + normal * rng.normal(0.0, top_width_px * .05)
        wash("beam_halo", [aperture, bend, beam_end], lamp_color,
             top_width_px * .30, 38, .14)
        wash("beam_core", [aperture, bend, beam_end], "#fff0a8",
             top_width_px * .075, 72, .40)
    return placed


def pressure_branching_lightning_pass(
    eng,
    start_xy,
    end_xy,
    color: str = "#d7e6ff",
    core_color: str = "#fff3c7",
    trunk_width_px: float = 5.0,
    generations: int = 4,
    width_decay: float = 0.56,
    branch_probability: float = 0.68,
    rng_seed: int = 92,
    telemetry: ActTelemetryRecorder | None = None,
    on_segment=None,
) -> int:
    """Paint a jagged lightning tree whose pressure and branch width decay.

    The main channel is split into independently tapered physical strokes, so
    it narrows toward ground instead of reading as one constant-width wire.
    Side channels recurse with shorter reach, lower opacity, and deterministic
    angular jitter. ``on_segment`` receives ``(width, angle, generation)`` for
    measurement without exposing the random generator.
    """
    start = np.asarray(start_xy, dtype=np.float64)
    end = np.asarray(end_xy, dtype=np.float64)
    if start.shape != (2,) or end.shape != (2,) or np.linalg.norm(end - start) < 2.0:
        raise ValueError("start_xy and end_xy must be distinct 2D points")
    if trunk_width_px <= 0.0 or generations < 1 or not 0.0 < width_decay < 1.0:
        raise ValueError("lightning width and generation controls are invalid")
    if not 0.0 <= branch_probability <= 1.0:
        raise ValueError("branch_probability must be between zero and one")

    rng = np.random.default_rng(rng_seed)
    delta = end - start
    distance = float(np.linalg.norm(delta))
    tangent = delta / distance
    normal = np.array([-tangent[1], tangent[0]])
    nodes = [start]
    for i in range(1, 11):
        t = i / 10.0
        envelope = math.sin(math.pi * t) ** 0.65
        nodes.append(start + delta * t + normal * rng.normal(0.0, distance * 0.045 * envelope))

    segments: list[tuple[np.ndarray, np.ndarray, float, int, float]] = []
    for i in range(len(nodes) - 1):
        t = i / max(1, len(nodes) - 2)
        width = trunk_width_px * (1.0 - 0.68 * t)
        segments.append((nodes[i], nodes[i + 1], width, 0, 1.0 - 0.24 * t))

    frontier = [(nodes[i], nodes[i + 1] - nodes[i], trunk_width_px * (1.0 - 0.68 * i / 9.0), 1)
                for i in range(2, 9)]
    for generation in range(1, generations):
        next_frontier = []
        for origin, parent_vec, parent_width, _ in frontier:
            if rng.random() > branch_probability * (0.88 ** (generation - 1)):
                continue
            parent_angle = math.atan2(float(parent_vec[1]), float(parent_vec[0]))
            sign = -1.0 if rng.random() < 0.5 else 1.0
            angle = parent_angle + sign * rng.uniform(0.42, 1.08)
            length = distance * rng.uniform(0.055, 0.15) * (0.66 ** (generation - 1))
            finish = origin + length * np.array([math.cos(angle), math.sin(angle)])
            width = max(0.55, parent_width * width_decay)
            segments.append((origin, finish, width, generation, 0.76 * (0.82 ** generation)))
            next_frontier.append((finish, finish - origin, width, generation + 1))
        frontier = next_frontier

    placed = 0
    # A lightning channel is one continuous discharge, even when its pressure
    # varies sharply.  Ground the independently tapered trunk marks with a
    # hairline channel so their naturally soft stroke ends cannot open into
    # conspicuous dotted gaps at acute joints.  Successively shorter passes
    # retain the broad-to-fine hierarchy without reverting to a uniform wire.
    trunk_path = np.asarray(nodes, dtype=np.float64)
    scaffold_passes = (
        (trunk_path, trunk_width_px * 0.28, 0.70),
        (trunk_path[:8], trunk_width_px * 0.39, 0.42),
        (trunk_path[:5], trunk_width_px * 0.50, 0.30),
    )
    for scaffold_index, (path, width, opacity) in enumerate(scaffold_passes):
        eng.broad_wash_stroke(
            path, core_color, width_px=width, depth_um=104.0,
            opacity=opacity, bristle_rib_strength=0.0,
            seed=rng_seed * 811 + scaffold_index,
        )

    for index, (p0, p1, width, generation, opacity) in enumerate(segments):
        midpoint = 0.5 * (p0 + p1)
        vec = p1 - p0
        length = max(1e-6, float(np.linalg.norm(vec)))
        side = np.array([-vec[1], vec[0]]) / length
        midpoint = midpoint + side * rng.normal(0.0, length * 0.07)
        path = np.vstack((p0, midpoint, p1))
        angle = math.atan2(float(vec[1]), float(vec[0]))
        if generation == 0:
            eng.broad_wash_stroke(path, color, width_px=width * 1.75,
                                  depth_um=72.0, opacity=0.22 * opacity,
                                  bristle_rib_strength=0.0,
                                  seed=rng_seed * 1009 + index)
        touched = eng.broad_wash_stroke(
            path, core_color if generation == 0 else color,
            width_px=width, depth_um=128.0 * (0.88 ** generation),
            opacity=opacity, bristle_rib_strength=0.0,
            seed=rng_seed * 2027 + index,
        )
        if touched <= 0:
            continue
        placed += 1
        if telemetry:
            telemetry.record_stroke(float(p0[0]), float(p0[1]), brush_width_px=width)
        if on_segment:
            on_segment(width, angle, generation)
    return placed


def lost_and_found_glaze_pass(
    eng,
    ref_rgb: np.ndarray,
    edge_map: np.ndarray,
    tx: np.ndarray,
    ty: np.ndarray,
    brush: str = "soft_blender",
    weight_map: np.ndarray | None = None,
    edge_protect_thresh: float = 14.0,
    n_strokes: int = 120,
    step_px: float = 4.0,
    max_steps: int = 16,
    amount: float = 0.22,
    coat: float = 0.36,
    p_peak: float = 0.32,
    km_underpaint_blend: float = 0.25,
    rng_seed: int = 255,
    telemetry: ActTelemetryRecorder | None = None,
    on_stroke=None,
) -> int:
    """Edge-preserving wet-on-wet optical glazing & blending pass (velvety skin & tenebrism).

    Places smooth tangent-following thin glazes strictly inside low-edge tonal transitions
    while protecting crisp focal contours (eyes, lips, jewelry, architectural edges).
    """
    h, w = ref_rgb.shape[:2]
    rng = np.random.default_rng(rng_seed)
    soft_zone = np.clip(1.0 - edge_map / max(1.0, edge_protect_thresh), 0.0, 1.0)
    if weight_map is not None:
        soft_zone = soft_zone * weight_map

    cur = _current_albedo(eng, w, h)
    placed = 0
    k = 0
    max_attempts = n_strokes * 8
    while placed < n_strokes and k < max_attempts:
        k += 1
        u = (0.5 + k * _R2_A1) % 1.0
        v = (0.5 + k * _R2_A2) % 1.0
        sx = float(np.clip(u * w, 2.0, w - 3.0))
        sy = float(np.clip(v * h, 2.0, h - 3.0))
        ix0, iy0 = int(sx), int(sy)
        if soft_zone[iy0, ix0] < 0.35:
            continue

        pts_fwd, pts_bwd = [(sx, sy)], []
        for direction, bucket in ((1.0, pts_fwd), (-1.0, pts_bwd)):
            px, py = sx, sy
            prev_dx = float(tx[iy0, ix0]) * direction
            prev_dy = float(ty[iy0, ix0]) * direction
            if math.hypot(prev_dx, prev_dy) < 1e-4:
                ang = float(rng.uniform(0.0, math.pi))
                prev_dx, prev_dy = math.cos(ang) * direction, math.sin(ang) * direction
            for _ in range(max_steps // 2):
                nx, ny = px + prev_dx * step_px, py + prev_dy * step_px
                if not (2.0 <= nx < w - 2.0 and 2.0 <= ny < h - 2.0):
                    break
                nix, niy = int(nx), int(ny)
                if soft_zone[niy, nix] < 0.20:
                    break
                bucket.append((nx, ny))
                px, py = nx, ny
                vx, vy = float(tx[niy, nix]), float(ty[niy, nix])
                if prev_dx * vx + prev_dy * vy < 0.0:
                    vx, vy = -vx, -vy
                dx = 0.90 * prev_dx + 0.10 * vx
                dy = 0.90 * prev_dy + 0.10 * vy
                nrm = math.hypot(dx, dy)
                if nrm > 1e-5:
                    prev_dx, prev_dy = dx / nrm, dy / nrm

        path = list(reversed(pts_bwd)) + pts_fwd
        if len(path) < 4:
            continue
        cols = np.array([ref_rgb[int(py), int(px)] for px, py in path], dtype=np.float32)
        target_col = np.median(cols, axis=0)
        if km_underpaint_blend > 0.0:
            target_col = np.array(mix_oil_subtractive(target_col, cur[iy0, ix0], km_underpaint_blend), dtype=np.float32)

        poses = tapered_stroke_poses(path, duration_ms=95.0, p_peak=p_peak, p_end=0.08, taper_exp=1.45)
        eng.apply({"op": "wipe", "brush": brush})
        eng.apply({"op": "load", "brush": brush, "color": _rgb_to_hex(target_col), "amount": amount, "coat_fraction": coat})
        eng.apply({"op": "stroke", "brush": brush, "points": poses})
        placed += 1
        if telemetry:
            telemetry.record_stroke(sx, sy, brush_width_px=24.0)
        if on_stroke:
            on_stroke(placed)
    return placed


def _chain_spatial_candidates(candidates: list[tuple[float, float, float]], max_strokes: int, neighbor_radius: float = 120.0):
    """Order candidate seeds into human-like local brush trajectories rather than random global jumps."""
    if len(candidates) <= 2:
        return candidates
    candidates.sort(key=lambda t: t[0], reverse=True)
    pool = candidates[: max(max_strokes * 3, 600)]
    xs = np.array([c[1] for c in pool], dtype=np.float32)
    ys = np.array([c[2] for c in pool], dtype=np.float32)
    used = np.zeros(len(pool), dtype=bool)
    ordered = []
    cur_idx = 0
    r2 = neighbor_radius * neighbor_radius
    for _ in range(len(pool)):
        used[cur_idx] = True
        ordered.append(pool[cur_idx])
        if len(ordered) >= max_strokes * 2:
            break
        dx = xs - xs[cur_idx]
        dy = ys - ys[cur_idx]
        d2 = dx * dx + dy * dy
        d2[used] = 1e12
        near = np.where(d2 <= r2)[0]
        if len(near) > 0:
            cur_idx = int(near[0])
        else:
            rem = np.where(~used)[0]
            if len(rem) == 0:
                break
            cur_idx = int(rem[0])
    return ordered


def normalized_region_pass(
    eng,
    ref_rgb: np.ndarray,
    edge_map: np.ndarray,
    tx: np.ndarray,
    ty: np.ndarray,
    brush: str,
    weight_map: np.ndarray,
    brush_width_px: float = 8.0,
    grid_step: int = 7,
    max_steps: int = 15,
    step_px: float = 2.6,
    color_tol: float = 30.0,
    norm_err_thresh: float = 0.22,
    abs_err_floor: float = 4.5,
    edge_stop: float = 64.0,
    min_steps: int = 5,
    amount: float = 0.74,
    coat: float = 0.14,
    p_peak: float = 0.45,
    dur_ms: float = 72.0,
    max_strokes: int = 350,
    is_knife: bool = False,
    km_underpaint_blend: float = 0.0,
    full_coverage: bool = False,
    modulate_by_lum: bool = True,
    refresh_every: int = 90,
    coherence: np.ndarray | None = None,
    coherence_thresh: float = 0.36,
    planar_angle_deg: float = -26.0,
    wet_carry: bool = True,
    wet_carry_tol: float = 36.0,
    rng_seed: int = 303,
    telemetry: ActTelemetryRecorder | None = None,
    on_stroke=None,
) -> int:
    """Normalized-error region painter with live error refresh, spatial chaining, and fat-over-lean gloss modulation."""
    h, w = ref_rgb.shape[:2]
    rng = np.random.default_rng(rng_seed)
    mask_bool = weight_map > 0.25
    if not mask_bool.any():
        return 0
    coh_map = coherence if coherence is not None else compute_structure_coherence(ref_rgb)
    base_planar_rad = math.radians(planar_angle_deg)

    def compute_err():
        c = _current_albedo(eng, w, h)
        re = _perceptual_color_dist(c, ref_rgb)
        p90_val = float(np.percentile(re[mask_bool], 90)) + 1e-4
        return c, re, (re / p90_val) * weight_map

    cur, raw_err, norm_err = compute_err()

    ys = np.arange(grid_step // 2, h, grid_step)
    xs = np.arange(grid_step // 2, w, grid_step)
    jit = max(1, int(grid_step * 0.42))
    candidates = []
    for gy in ys:
        for gx in xs:
            sx = float(np.clip(gx + int(rng.integers(-jit, jit + 1)), 1, w - 2))
            sy = float(np.clip(gy + int(rng.integers(-jit, jit + 1)), 1, h - 2))
            ix, iy = int(sx), int(sy)
            if weight_map[iy, ix] < 0.25:
                continue
            sc = float(norm_err[iy, ix])
            if full_coverage or (sc >= norm_err_thresh and float(raw_err[iy, ix]) >= abs_err_floor):
                candidates.append((sc + float(rng.uniform(0.0, 0.04)), sx, sy))

    if not candidates:
        return 0
    if full_coverage:
        dep_map = _current_depth_um(eng, w, h)
        uncovered = [c for c in candidates if dep_map[int(c[2]), int(c[1])] < 24.0]
        covered = [c for c in candidates if dep_map[int(c[2]), int(c[1])] >= 24.0]
        rng.shuffle(uncovered)
        rng.shuffle(covered)
        candidates = uncovered + covered
    else:
        candidates = _chain_spatial_candidates(candidates, max_strokes, neighbor_radius=max(90.0, brush_width_px * 12.0))

    placed = 0
    prev_col = None
    carry_streak = 0
    for _, sx, sy in candidates:
        if placed >= max_strokes:
            break
        if not full_coverage and placed > 0 and placed % refresh_every == 0:
            cur, raw_err, norm_err = compute_err()
        ix0, iy0 = int(sx), int(sy)
        if not full_coverage and (float(norm_err[iy0, ix0]) < norm_err_thresh * 0.85 or float(raw_err[iy0, ix0]) < abs_err_floor):
            continue

        seed_col = _sample_clean_color(ref_rgb, edge_map, ix0, iy0, edge_stop)
        seed_edge = float(edge_map[iy0, ix0])
        seed_coh = float(coh_map[iy0, ix0])
        # Low-coherence domed/smooth planes use clean directional planar brushwork instead of radial swirls
        p_ang = base_planar_rad + float(rng.uniform(-0.18, 0.18))
        pl_dx, pl_dy = math.cos(p_ang), math.sin(p_ang)
        t_dx, t_dy = float(tx[iy0, ix0]), float(ty[iy0, ix0])
        if seed_coh < coherence_thresh:
            w_t = max(0.0, seed_coh / max(1e-4, coherence_thresh)) ** 2 * 0.35
            if t_dx * pl_dx + t_dy * pl_dy < 0.0:
                t_dx, t_dy = -t_dx, -t_dy
            init_dx = (1.0 - w_t) * pl_dx + w_t * t_dx
            init_dy = (1.0 - w_t) * pl_dy + w_t * t_dy
        else:
            init_dx, init_dy = t_dx, t_dy
        inrm = math.hypot(init_dx, init_dy)
        if inrm < 1e-5:
            init_dx, init_dy = pl_dx, pl_dy
        else:
            init_dx, init_dy = init_dx / inrm, init_dy / inrm

        pts_fwd, pts_bwd = [(sx, sy)], []
        for direction, bucket in ((1.0, pts_fwd), (-1.0, pts_bwd)):
            px, py = sx, sy
            prev_dx = init_dx * direction
            prev_dy = init_dy * direction
            for _ in range(max_steps // 2):
                nx, ny = px + prev_dx * step_px, py + prev_dy * step_px
                if not (1.0 <= nx < w - 1.0 and 1.0 <= ny < h - 1.0):
                    break
                nix, niy = int(nx), int(ny)
                if weight_map[niy, nix] < 0.15:
                    break
                if seed_edge < edge_stop * 0.45 and float(edge_map[niy, nix]) > edge_stop:
                    break
                if float(np.linalg.norm(ref_rgb[niy, nix] - seed_col)) > color_tol:
                    break
                bucket.append((nx, ny))
                px, py = nx, ny
                loc_coh = float(coh_map[niy, nix])
                if loc_coh >= coherence_thresh:
                    vx, vy = float(tx[niy, nix]), float(ty[niy, nix])
                    if prev_dx * vx + prev_dy * vy < 0.0:
                        vx, vy = -vx, -vy
                    alpha = 0.38 * min(1.0, loc_coh / max(0.55, coherence_thresh))
                    dx = (1.0 - alpha) * prev_dx + alpha * vx
                    dy = (1.0 - alpha) * prev_dy + alpha * vy
                    nrm = math.hypot(dx, dy)
                    if nrm < 1e-5:
                        break
                    prev_dx, prev_dy = dx / nrm, dy / nrm
        path = list(reversed(pts_bwd)) + pts_fwd
        if len(path) < min_steps:
            continue

        cols = np.array([ref_rgb[int(py), int(px)] for px, py in path], dtype=np.float32)
        target_col = 0.35 * seed_col + 0.65 * np.median(cols, axis=0)
        if km_underpaint_blend > 0.0:
            under_col = cur[iy0, ix0]
            target_col = np.array(mix_oil_subtractive(target_col, under_col, km_underpaint_blend), dtype=np.float32)

        s_amt, s_coat, s_p = float(amount), float(coat), float(p_peak)
        if modulate_by_lum and not is_knife:
            lum_n = float(0.299 * target_col[0] + 0.587 * target_col[1] + 0.114 * target_col[2]) / 255.0
            s_amt = float(np.clip(amount * (0.76 + 0.42 * lum_n), 0.30, 0.96))
            s_coat = float(np.clip(coat * (1.85 - 1.15 * lum_n), 0.06, 0.52))
            s_p = float(np.clip(p_peak * (0.86 + 0.24 * lum_n), 0.22, 0.72))

        hex_col = _rgb_to_hex(target_col)
        poses = tapered_stroke_poses(path, duration_ms=dur_ms, p_peak=s_p, p_end=0.11, ferrule_twist_deg=float(rng.uniform(-6.0, 6.0)))
        if is_knife:
            eng.apply({"op": "wipe", "tool": brush, "fraction": 1.0})
            eng.apply({"op": "load", "tool": brush, "color": hex_col, "amount": s_amt})
            eng.apply({"op": "stroke", "tool": brush, "points": poses})
        else:
            do_carry = (
                wet_carry
                and prev_col is not None
                and carry_streak < 4
                and float(np.linalg.norm(target_col - prev_col)) <= wet_carry_tol
            )
            if do_carry:
                eng.apply({"op": "load", "brush": brush, "color": hex_col,
                           "amount": float(np.clip(s_amt * 0.72, 0.25, 0.92)),
                           "coat_fraction": float(np.clip(s_coat * 1.45, 0.08, 0.50))})
                carry_streak += 1
            else:
                eng.apply({"op": "wipe", "brush": brush})
                eng.apply({"op": "load", "brush": brush, "color": hex_col, "amount": s_amt, "coat_fraction": s_coat})
                carry_streak = 0
            eng.apply({"op": "stroke", "brush": brush, "points": poses})
            prev_col = target_col.copy()

        placed += 1
        if telemetry:
            telemetry.record_stroke(sx, sy, brush_width_px=brush_width_px)
        if on_stroke:
            on_stroke(placed)
    return placed


def _trace_ribbon(component, clearance, step):
    """Trace one open, unbranched form using a clearance-weighted grid path."""
    from scipy.sparse import csr_matrix
    from scipy.sparse.csgraph import dijkstra

    # Keep the graph small at delivery resolution. Anchor the sampling grid
    # at the bounding box, independent of the position on the panel.
    ys, xs = np.where(component)
    stride = max(1, int(step / 2))
    grid = np.s_[ys.min():ys.max()+1:stride, xs.min():xs.max()+1:stride]
    y, x = np.where(component[grid])
    if len(x) < 3:
        return None
    ids = np.full(component[grid].shape, -1, dtype=int)
    ids[y, x] = np.arange(len(x))
    xy = np.column_stack((x, y)) * stride + [xs.min(), ys.min()]
    radius = clearance[xy[:, 1], xy[:, 0]]
    edges = []
    for dy, dx in ((0, 1), (1, 0), (1, 1), (1, -1)):
        a = ids[:len(ids)-dy, max(0, -dx):ids.shape[1]-max(0, dx)]
        b = ids[dy:, max(0, dx):ids.shape[1]-max(0, -dx)]
        valid = (a >= 0) & (b >= 0)
        edges.append((a[valid], b[valid]))
    i, j = (np.concatenate(parts) for parts in zip(*edges))
    length = np.linalg.norm(xy[i] - xy[j], axis=1)
    graph = csr_matrix((length, (i, j)), shape=(len(x), len(x)))

    # Two sweeps locate the tips. Use the penalty only for the final path,
    # otherwise a short route to a thin edge can outrank the other tip.
    tip = int(radius.argmax())
    for _ in range(2):
        dist = dijkstra(graph, directed=False, indices=tip)
        if not np.isfinite(dist).all():
            return None
        start, tip = tip, int(dist.argmax())
    cost = length / np.maximum(1., np.minimum(radius[i], radius[j]))**2
    weighted = csr_matrix((cost, (i, j)), shape=graph.shape)
    _, prev = dijkstra(weighted, directed=False, indices=start, return_predecessors=True)
    route = [tip]
    while route[-1] != start:
        route.append(prev[route[-1]])
    points = gaussian_filter1d(xy[route].astype(float), 1.5 * step / stride, axis=0, mode="nearest")
    arc = np.r_[0., np.cumsum(np.linalg.norm(np.diff(points, axis=0), axis=1))]
    samples = np.arange(0., arc[-1], step)
    if len(samples) < 3:
        return None
    center = np.column_stack([np.interp(samples, arc, c) for c in points.T])
    dx, dy = np.gradient(center, axis=0).T
    normals = np.column_stack((-dy, dx)) / np.maximum(np.hypot(dx, dy)[:, None], 1e-8)
    return samples, center, normals


def connected_ribbon_fill_pass(
    eng,
    ref_rgb: np.ndarray,
    brush: str,
    weight_map: np.ndarray,
    brush_width_px: float = 10.0,
    lane_spacing: float = 0.42,
    step_px: float = 3.0,
    min_len_px: float = 36.0,
    min_elongation: float = 2.8,
    max_strokes: int = 24,
    amount: float = 0.82,
    coat: float = 0.12,
    p_peak: float = 0.48,
    edge_clearance: float = 0.26,
    fuse_lanes: bool = True,
    fusion_radius_scale: float = 1.45,
    fusion_strength: float = 0.20,
    fusion_ridge_leveling: float = 0.04,
    fusion_scumble_opacity: float = 0.45,
    fusion_scumble_depth_um: float = 12.0,
    telemetry: ActTelemetryRecorder | None = None,
    on_stroke=None,
    *,
    trace_curve: bool = False,
) -> int:
    """Fill elongated masks with connected longitudinal ribbons.

    Grid-seeded residual painters can turn a narrow blade, billet, rope, or limb
    into a ladder of short transverse corrections.  This pass estimates a
    component's dominant axis, follows its locally binned centerline, and lays
    parallel long strokes along that axis. The fusion stage then lays
    overlapping pigment-aware films and optically knits them with a badger mop
    along the component centerline, so adjacent lanes read as one
    painted mass rather than a mechanical comb. Every loaded stroke and fusion
    path keeps a distance-transform clearance from the mask edge. This limits
    placement, but displaced wet paint can travel beyond the bristle tips.

    Set trace_curve for open hooks or S bends. This uses arc length relative
    to diameter for elongation and offsets each lane along local normals.
    Use a smaller brush on narrow forms (allow roughly four brush widths
    across the mask for multiple lanes). Closed loops and branching forms
    need separate masks. By default use PCA.
    """
    ref = np.asarray(ref_rgb, dtype=np.float32)
    mask = np.asarray(weight_map, dtype=np.float32) > 0.25
    if ref.ndim != 3 or ref.shape[2] != 3 or mask.shape != ref.shape[:2]:
        raise ValueError("reference and weight_map dimensions must match")
    if brush_width_px <= 0 or step_px <= 0 or min_len_px <= 0:
        raise ValueError("ribbon geometry must be positive")
    if lane_spacing <= 0 or min_elongation <= 1.0 or max_strokes < 1:
        raise ValueError("lane_spacing must be positive, min_elongation > 1 and max_strokes >= 1")
    if not 0.20 <= edge_clearance <= 0.50:
        raise ValueError("edge_clearance must be between 0.20 and 0.50")
    if fusion_radius_scale <= 0.0 or not 0.0 <= fusion_strength <= 1.0:
        raise ValueError("fusion radius must be positive and strength must be between 0 and 1")
    if not 0.0 <= fusion_ridge_leveling <= 1.0:
        raise ValueError("fusion_ridge_leveling must be between 0 and 1")
    if not 0.0 <= fusion_scumble_opacity <= 1.0 or fusion_scumble_depth_um < 0.0:
        raise ValueError("fusion scumble opacity must be between 0 and 1 and depth must be non-negative")

    h, w = mask.shape
    labels, n_components = label(mask)
    clearance_map = distance_transform_edt(mask)
    min_area = max(12, int(round(brush_width_px * min_len_px * 0.55)))
    candidates: list[tuple[float, list[tuple[float, float]], np.ndarray, int, float]] = []
    fusion_paths: dict[int, tuple[float, list[list[tuple[float, float]]]]] = {}

    for component_id in range(1, n_components + 1):
        ys, xs = np.where(labels == component_id)
        if len(xs) < min_area:
            continue
        if trace_curve:
            trace = _trace_ribbon(labels == component_id, clearance_map, step_px)
            if trace is None:
                continue
            sample_t, center_xy, normal = trace
            t_min = 0.
            if sample_t[-1] < max(min_len_px, 2 * min_elongation * clearance_map[ys, xs].max()):
                continue
        else:
            xy = np.column_stack((xs, ys)).astype(np.float64)
            center = xy.mean(axis=0)
            centered = xy - center
            covariance = centered.T @ centered / max(1, len(xy) - 1)
            eigenvalues, eigenvectors = np.linalg.eigh(covariance)
            order = np.argsort(eigenvalues)[::-1]
            major = float(eigenvalues[order[0]])
            minor = max(1e-6, float(eigenvalues[order[1]]))
            if major / minor < float(min_elongation) ** 2:
                continue
            axis = eigenvectors[:, order[0]].astype(np.float64)
            if axis[0] < 0.0 or (abs(axis[0]) < 1e-8 and axis[1] < 0.0):
                axis = -axis
            normal = np.array([-axis[1], axis[0]], dtype=np.float64)
            t_all = centered @ axis
            n_all = centered @ normal
            t_min, t_max = float(t_all.min()), float(t_all.max())
            if t_max - t_min < min_len_px:
                continue

            sample_t = np.arange(t_min + step_px * 0.5, t_max, step_px, dtype=np.float64)
            if len(sample_t) < 3:
                continue
            center_n = np.full(len(sample_t), np.nan, dtype=np.float64)
            half = max(step_px * 0.65, 1.25)
            for i, tv in enumerate(sample_t):
                nearby = np.abs(t_all - tv) <= half
                if np.any(nearby):
                    center_n[i] = float(np.median(n_all[nearby]))
            valid = np.isfinite(center_n)
            if np.count_nonzero(valid) < 3:
                continue
            center_n[~valid] = np.interp(sample_t[~valid], sample_t[valid], center_n[valid])
            center_n = gaussian_filter1d(center_n, sigma=1.15, mode="nearest")

            center_xy = center[None, :] + sample_t[:, None] * axis[None, :] + center_n[:, None] * normal[None, :]
        cx = np.clip(np.rint(center_xy[:, 0]).astype(int), 0, w - 1)
        cy = np.clip(np.rint(center_xy[:, 1]).astype(int), 0, h - 1)
        center_clear = clearance_map[cy, cx]
        usable = center_clear[center_clear > 0]
        if len(usable) == 0:
            continue
        safe_radius = max(1.0, brush_width_px * edge_clearance)
        if trace_curve:
            # A loaded brush can displace wet underpaint well beyond the
            # bristle tips on turns. Cap the extra allowance in native
            # pixels so a wider brush at 4K still reaches the shoulders.
            safe_radius += min(brush_width_px + 2.5, 10.5)
        lane_span = max(0.0, float(np.percentile(usable, 55)) - safe_radius)
        spacing = max(1.0, brush_width_px * lane_spacing)
        lane_count = max(1, 1 + 2 * int(math.floor(lane_span / spacing)))
        offsets = (np.arange(lane_count, dtype=np.float64) - 0.5 * (lane_count - 1)) * spacing

        if fuse_lanes and lane_count > 1:
            desired_radius = brush_width_px * fusion_radius_scale
            available_radius = max(1.0, float(np.percentile(usable, 35)) - 0.75)
            if trace_curve:
                available_radius = max(1., available_radius - step_px - 1.)
            fusion_radius = min(desired_radius, available_radius)
            fused_segments: list[list[tuple[float, float]]] = []
            fused_segment: list[tuple[float, float]] = []
            component = labels == component_id
            for px, py in center_xy:
                ix = int(np.clip(round(float(px)), 0, w - 1))
                iy = int(np.clip(round(float(py)), 0, h - 1))
                safe = component[iy, ix] and clearance_map[iy, ix] >= fusion_radius + 0.5
                if safe:
                    fused_segment.append((float(px), float(py)))
                elif fused_segment:
                    fused_segments.append(fused_segment)
                    fused_segment = []
            if fused_segment:
                fused_segments.append(fused_segment)
            fused_segments = [
                path for path in fused_segments
                if len(path) >= 3 and sum(
                    math.hypot(path[i + 1][0] - path[i][0], path[i + 1][1] - path[i][1])
                    for i in range(len(path) - 1)
                ) >= min_len_px
            ]
            if fused_segments:
                fusion_paths[component_id] = (fusion_radius, fused_segments)

        # Outer masses first, brightest/most central lane last.
        offsets = sorted(offsets, key=lambda value: (abs(value), value), reverse=True)
        component = labels == component_id
        for lane_index, offset in enumerate(offsets):
            # Sub-pixel wrist drift keeps adjacent lanes from becoming a
            # mechanically equidistant comb while remaining deterministic.
            phase = component_id * 0.73 + lane_index * 2.3999632297
            wavelength = max(70.0, brush_width_px * 14.0)
            wobble = brush_width_px * 0.085 * np.sin(
                (sample_t - t_min) * (2.0 * math.pi / wavelength) + phase
            )
            if trace_curve:
                lane_xy = center_xy + (offset + wobble)[:, None] * normal
            else:
                lane_xy = center[None, :] + sample_t[:, None] * axis[None, :] + (
                    center_n + offset + wobble
                )[:, None] * normal[None, :]
            segments: list[list[tuple[float, float]]] = []
            segment: list[tuple[float, float]] = []
            for px, py in lane_xy:
                ix = int(np.clip(round(float(px)), 0, w - 1))
                iy = int(np.clip(round(float(py)), 0, h - 1))
                safe = component[iy, ix] and clearance_map[iy, ix] >= safe_radius
                if safe:
                    segment.append((float(px), float(py)))
                elif segment:
                    segments.append(segment)
                    segment = []
            if segment:
                segments.append(segment)

            for path in segments:
                arc_len = sum(
                    math.hypot(path[i + 1][0] - path[i][0], path[i + 1][1] - path[i][1])
                    for i in range(len(path) - 1)
                )
                if len(path) < 3 or arc_len < min_len_px:
                    continue
                if lane_index % 2:
                    path = list(reversed(path))
                colors = np.array([
                    ref[int(np.clip(round(py), 0, h - 1)), int(np.clip(round(px), 0, w - 1))]
                    for px, py in path
                ])
                target = np.median(colors, axis=0)
                lane_fraction = abs(float(offset)) / max(spacing, lane_span, 1.0)
                candidates.append((arc_len, path, target, component_id, lane_fraction))

    candidates.sort(key=lambda item: (-item[0], item[1][0][1], item[1][0][0]))
    placed = 0
    painted_components: set[int] = set()
    for arc_len, path, target, component_id, lane_fraction in candidates[:max_strokes]:
        lum = float(0.299 * target[0] + 0.587 * target[1] + 0.114 * target[2]) / 255.0
        stroke_amount = float(np.clip(amount * (0.80 + 0.34 * lum), 0.25, 0.96))
        stroke_coat = float(np.clip(coat * (1.70 - 0.95 * lum), 0.06, 0.44))
        stroke_pressure = float(np.clip(p_peak * (1.02 - 0.16 * lane_fraction), 0.18, 0.78))
        duration = float(np.clip(arc_len * 3.8, 95.0, 2400.0))
        eng.apply({"op": "wipe", "brush": brush})
        eng.apply({
            "op": "load", "brush": brush, "color": _rgb_to_hex(target),
            "amount": stroke_amount, "coat_fraction": stroke_coat,
        })
        eng.apply({
            "op": "stroke", "brush": brush,
            "points": tapered_stroke_poses(path, duration_ms=duration, p_peak=stroke_pressure, p_end=0.10),
        })
        placed += 1
        painted_components.add(component_id)
        if telemetry:
            telemetry.record_stroke(
                float(np.mean([p[0] for p in path])),
                float(np.mean([p[1] for p in path])),
                brush_width_px=brush_width_px,
            )
        if on_stroke:
            on_stroke(placed)

    fused = 0
    if fuse_lanes:
        for component_id in sorted(painted_components):
            if component_id not in fusion_paths:
                continue
            radius, paths = fusion_paths[component_id]
            for path in paths:
                chunk_size = max(3, int(round(brush_width_px * 8.0 / step_px)))
                start = 0
                while start < len(path) - 1:
                    stop = min(len(path), start + chunk_size)
                    chunk = path[start:stop]
                    if len(chunk) < 2:
                        break
                    colors = np.array([
                        ref[int(np.clip(round(py), 0, h - 1)), int(np.clip(round(px), 0, w - 1))]
                        for px, py in chunk
                    ])
                    target = np.median(colors, axis=0)
                    if fusion_scumble_opacity > 0.0 and fusion_scumble_depth_um > 0.0:
                        scumbled = eng.broad_wash_stroke(
                            chunk,
                            _rgb_to_hex(target),
                            width_px=2.0 * radius * 0.96,
                            depth_um=fusion_scumble_depth_um,
                            opacity=fusion_scumble_opacity,
                            bristle_rib_strength=0.0,
                            seed=component_id * 1009 + start,
                        )
                        if scumbled > 0:
                            fused += 1
                            if telemetry:
                                telemetry.record_stroke(
                                    float(np.mean([p[0] for p in chunk])),
                                    float(np.mean([p[1] for p in chunk])),
                                    brush_width_px=2.0 * radius,
                                )
                            if on_stroke:
                                on_stroke(placed + fused)
                    if stop >= len(path):
                        break
                    start = stop - 1
                if eng.soft_mop_stroke(
                    path,
                    radius_px=radius,
                    strength=fusion_strength,
                    ridge_leveling=fusion_ridge_leveling,
                ) <= 0:
                    continue
                fused += 1
                if telemetry:
                    telemetry.record_stroke(
                        float(np.mean([p[0] for p in path])),
                        float(np.mean([p[1] for p in path])),
                        brush_width_px=2.0 * radius,
                    )
                if on_stroke:
                    on_stroke(placed + fused)
    return placed + fused


def curvature_tapered_foam_pass(
    eng,
    centerline_xy,
    colors: list[str] | tuple[str, ...],
    n_strokes: int = 240,
    width_px: float = 9.0,
    length_px: float = 16.0,
    depth_um: float = 90.0,
    opacity: float = 0.80,
    tip_fraction: float = 0.18,
    curvature_gain: float = 0.65,
    normal_jitter_px: float = 7.0,
    rng_seed: int = 90,
    telemetry: ActTelemetryRecorder | None = None,
    on_stroke=None,
) -> int:
    """Lay broken foam marks that narrow at open tips and swell on tight turns.

    ``centerline_xy`` must be ordered along one open crest.  Sampling is
    stratified by arc length, which avoids the accidental clumps and bald
    intervals produced by independent uniform picks.  The tip envelope changes
    both mark width and length.  Local turning rate adds restrained thickness
    where a wave folds most sharply.
    """
    points = np.asarray(centerline_xy, dtype=np.float64)
    palette = tuple(colors)
    if points.ndim != 2 or points.shape[1] != 2 or len(points) < 3:
        raise ValueError("centerline_xy must contain at least three (x, y) points")
    if not palette or n_strokes < 1 or width_px <= 0.0 or length_px <= 0.0:
        raise ValueError("foam palette, stroke count and geometry must be positive")
    if not 0.0 <= tip_fraction < 0.5 or curvature_gain < 0.0:
        raise ValueError("tip_fraction must be in [0, 0.5) and curvature_gain non-negative")
    if depth_um <= 0.0 or not 0.0 <= opacity <= 1.0 or normal_jitter_px < 0.0:
        raise ValueError("foam material and jitter values are invalid")

    segment = np.linalg.norm(np.diff(points, axis=0), axis=1)
    arc = np.r_[0.0, np.cumsum(segment)]
    if arc[-1] < 1e-4:
        return 0
    sample_count = max(len(points), int(math.ceil(arc[-1] / max(1.0, width_px * 0.35))))
    sample_arc = np.linspace(0.0, arc[-1], sample_count)
    center = np.column_stack([np.interp(sample_arc, arc, points[:, i]) for i in range(2)])
    center = gaussian_filter1d(center, sigma=max(0.7, sample_count / 360.0), axis=0, mode="nearest")
    tangent = np.gradient(center, axis=0)
    tangent /= np.maximum(np.linalg.norm(tangent, axis=1)[:, None], 1e-8)
    normal = np.column_stack((-tangent[:, 1], tangent[:, 0]))
    angle = np.unwrap(np.arctan2(tangent[:, 1], tangent[:, 0]))
    turning = np.abs(np.gradient(angle))
    turn_scale = max(1e-8, float(np.percentile(turning, 90)))
    turning = np.clip(turning / turn_scale, 0.0, 1.0)

    rng = np.random.default_rng(rng_seed)
    # One sample per stratum retains continuous coverage without a mechanical
    # cadence. The permutation changes stroke order while preserving placement.
    u = (np.arange(n_strokes, dtype=np.float64) + rng.uniform(0.12, 0.88, n_strokes)) / n_strokes
    rng.shuffle(u)
    placed = 0
    for stroke_index, position in enumerate(u):
        idx = min(sample_count - 1, int(round(position * (sample_count - 1))))
        if tip_fraction > 0.0:
            tip = float(np.clip(min(position, 1.0 - position) / tip_fraction, 0.0, 1.0))
            tip = tip * tip * (3.0 - 2.0 * tip)
        else:
            tip = 1.0
        curve = 0.78 + curvature_gain * float(turning[idx])
        local_width = width_px * (0.16 + 0.84 * tip) * curve * float(rng.uniform(0.72, 1.18))
        local_length = length_px * (0.24 + 0.76 * tip) * (0.82 + 0.35 * turning[idx])
        origin = center[idx] + normal[idx] * rng.normal(0.0, normal_jitter_px * (0.30 + 0.70 * tip))
        half = 0.5 * local_length
        bend = normal[idx] * rng.uniform(-0.22, 0.22) * local_length
        stroke = np.vstack((origin - tangent[idx] * half, origin + bend, origin + tangent[idx] * half))
        touched = eng.broad_wash_stroke(
            stroke,
            palette[int(rng.integers(len(palette)))],
            width_px=max(1.0, local_width),
            depth_um=depth_um,
            opacity=opacity,
            bristle_rib_strength=0.12,
            seed=rng_seed * 1009 + stroke_index,
        )
        if touched <= 0:
            continue
        placed += 1
        if telemetry:
            telemetry.record_stroke(float(origin[0]), float(origin[1]), brush_width_px=local_width)
        if on_stroke:
            on_stroke(placed)
    return placed


def adaptive_residual_pass(
    eng,
    ref_rgb: np.ndarray,
    edge_map: np.ndarray,
    tx: np.ndarray,
    ty: np.ndarray,
    brush: str,
    weight_map: np.ndarray,
    brush_width_px: float = 6.0,
    n_rounds: int = 3,
    strokes_per_round: int = 160,
    min_spacing_px: float | None = None,
    max_steps: int = 14,
    step_px: float = 2.2,
    color_tol: float = 34.0,
    abs_err_floor: float = 4.0,
    edge_stop: float = 58.0,
    min_depth_um: float = 22.0,
    gap_bonus: float = 1.65,
    edge_boost: float = 0.45,
    amount: float = 0.74,
    coat: float = 0.14,
    p_peak: float = 0.44,
    dur_ms: float = 68.0,
    is_knife: bool = False,
    km_underpaint_blend: float = 0.0,
    modulate_by_lum: bool = True,
    coherence: np.ndarray | None = None,
    coherence_thresh: float = 0.36,
    planar_angle_deg: float = -26.0,
    coherent_flow: bool = True,
    wet_carry: bool = True,
    wet_carry_tol: float = 34.0,
    min_path_len_px: float | None = None,
    allow_dot_fallback: bool = False,
    wet_knit_blend: float = 0.0,
    feathered_ends: bool = False,
    strict_ribbon_gate: bool = False,
    rng_seed: int = 505,
    telemetry: ActTelemetryRecorder | None = None,
    on_stroke=None,
) -> int:
    """Multi-round saliency & coverage-deficit gap-healing painter.

    Replaces static grid-sampling with live multi-round residual peak hunting:
    - Refreshes BOTH albedo perceptual error and paint depth_um each round
    - Prioritizes thin/bare breather gaps (depth_um < min_depth_um) and high-saliency edges
    - Uses adaptive short-plane chisel fallback in tight anatomical pockets (never silently
      drops narrow focal details like eye corners, eyelids, or catchlights)
    """
    h, w = ref_rgb.shape[:2]
    rng = np.random.default_rng(rng_seed)
    mask_bool = weight_map > 0.25
    if not mask_bool.any():
        return 0

    coh_map = coherence if coherence is not None else compute_structure_coherence(ref_rgb)
    if coherent_flow:
        # Smooth macro flow tensor eliminates noisy 1:1 criss-cross hatch lines on skin/smooth curves
        _, tx_flow, ty_flow = compute_edge_and_tangents(ref_rgb, sigma_grad=2.0, sigma_tensor=6.0)
        tx_use, ty_use = tx_flow, ty_flow
        jitter_rad = 0.055
    else:
        tx_use, ty_use = tx, ty
        jitter_rad = 0.18
    base_planar_rad = math.radians(planar_angle_deg)
    spacing = float(min_spacing_px if min_spacing_px is not None else max(2.5, brush_width_px * 0.75))
    stride = max(2, int(round(spacing * 0.85)))
    edge_p95 = float(np.percentile(edge_map[mask_bool], 95)) + 1e-4
    norm_edge = np.clip(edge_map / edge_p95, 0.0, 1.5)

    total_placed = 0
    for r_idx in range(n_rounds):
        cur = _current_albedo(eng, w, h)
        dep = _current_depth_um(eng, w, h)
        perr = _perceptual_color_dist(cur, ref_rgb)
        p90_err = float(np.percentile(perr[mask_bool], 90)) + 1e-4
        thin_deficit = np.clip((min_depth_um - dep) / max(1.0, min_depth_um), 0.0, 1.0)

        priority = ((perr / p90_err) + gap_bonus * thin_deficit) * weight_map * (1.0 + edge_boost * norm_edge)
        # Subsample with random phase offset per round so no grid ever aligns across rounds
        off_y = int(rng.integers(0, stride))
        off_x = int(rng.integers(0, stride))
        ys = np.arange(off_y + 1, h - 1, stride)
        xs = np.arange(off_x + 1, w - 1, stride)
        sub_p = priority[np.ix_(ys, xs)]
        sub_w = weight_map[np.ix_(ys, xs)]
        sub_e = perr[np.ix_(ys, xs)]
        sub_t = thin_deficit[np.ix_(ys, xs)]

        valid = (sub_w > 0.25) & ((sub_e >= abs_err_floor) | (sub_t > 0.25))
        vy, vx = np.where(valid)
        if len(vx) == 0:
            break

        scores = sub_p[vy, vx]
        order = np.argsort(scores)[::-1]
        # Spatial NMS suppression within current round so strokes fan out across worst pockets
        claimed = np.zeros((h, w), dtype=bool)
        sup_rad = max(2, int(round(spacing * 0.65)))
        round_seeds = []
        for idx in order:
            sy = int(ys[vy[idx]])
            sx = int(xs[vx[idx]])
            if claimed[sy, sx]:
                continue
            claimed[max(0, sy - sup_rad):min(h, sy + sup_rad + 1),
                    max(0, sx - sup_rad):min(w, sx + sup_rad + 1)] = True
            round_seeds.append((float(scores[idx]), float(sx), float(sy)))
            if len(round_seeds) >= strokes_per_round:
                break

        if not round_seeds:
            break
        ordered_seeds = _chain_spatial_candidates(round_seeds, strokes_per_round, neighbor_radius=max(75.0, brush_width_px * 10.0))

        prev_col_r = None
        carry_streak_r = 0
        for _, sx, sy in ordered_seeds:
            ix0, iy0 = int(sx), int(sy)
            raw_seed_col = ref_rgb[iy0, ix0]
            seed_col = raw_seed_col if strict_ribbon_gate else _sample_clean_color(ref_rgb, edge_map, ix0, iy0, edge_stop)
            seed_edge = float(edge_map[iy0, ix0])
            seed_coh = float(coh_map[iy0, ix0])
            p_ang = base_planar_rad + float(rng.uniform(-jitter_rad, jitter_rad))
            pl_dx, pl_dy = math.cos(p_ang), math.sin(p_ang)
            t_dx, t_dy = float(tx_use[iy0, ix0]), float(ty_use[iy0, ix0])
            if seed_coh < coherence_thresh:
                w_t = max(0.0, seed_coh / max(1e-4, coherence_thresh)) ** 2 * 0.35
                if t_dx * pl_dx + t_dy * pl_dy < 0.0:
                    t_dx, t_dy = -t_dx, -t_dy
                init_dx = (1.0 - w_t) * pl_dx + w_t * t_dx
                init_dy = (1.0 - w_t) * pl_dy + w_t * t_dy
            else:
                init_dx, init_dy = t_dx, t_dy
            inrm = math.hypot(init_dx, init_dy)
            if inrm < 1e-4:
                init_dx, init_dy = pl_dx, pl_dy
            else:
                init_dx, init_dy = init_dx / inrm, init_dy / inrm

            pts_fwd, pts_bwd = [(sx, sy)], []
            for direction, bucket in ((1.0, pts_fwd), (-1.0, pts_bwd)):
                px, py = sx, sy
                prev_dx = init_dx * direction
                prev_dy = init_dy * direction
                for _ in range(max_steps // 2):
                    nx, ny = px + prev_dx * step_px, py + prev_dy * step_px
                    if not (1.0 <= nx < w - 1.0 and 1.0 <= ny < h - 1.0):
                        break
                    nix, niy = int(nx), int(ny)
                    if weight_map[niy, nix] < 0.15:
                        break
                    if seed_edge < edge_stop * 0.45 and float(edge_map[niy, nix]) > edge_stop:
                        break
                    if float(np.linalg.norm(ref_rgb[niy, nix] - seed_col)) > color_tol:
                        break
                    bucket.append((nx, ny))
                    px, py = nx, ny
                    loc_coh = float(coh_map[niy, nix])
                    if loc_coh >= coherence_thresh:
                        vx_t, vy_t = float(tx_use[niy, nix]), float(ty_use[niy, nix])
                        if prev_dx * vx_t + prev_dy * vy_t < 0.0:
                            vx_t, vy_t = -vx_t, -vy_t
                        alpha = 0.40 * min(1.0, loc_coh / max(0.55, coherence_thresh))
                        dx = (1.0 - alpha) * prev_dx + alpha * vx_t
                        dy = (1.0 - alpha) * prev_dy + alpha * vy_t
                        nrm = math.hypot(dx, dy)
                        if nrm < 1e-5:
                            break
                        prev_dx, prev_dy = dx / nrm, dy / nrm

            path = list(reversed(pts_bwd)) + pts_fwd
            arc_len = sum(
                math.hypot(path[i + 1][0] - path[i][0], path[i + 1][1] - path[i][1])
                for i in range(len(path) - 1)
            )
            min_len_req = float(min_path_len_px) if min_path_len_px is not None else max(7.0, brush_width_px * 1.6)
            if (len(path) < 3 or arc_len < min_len_req) and strict_ribbon_gate:
                # Iter 78: Global Anti-Rice-Grain Ribbon Continuity Gate.
                # Attempt relaxed structure-tensor chaining before rejecting isolated <min_len_req speckles
                # so filigree, lace, embroidery, and water glints never shatter into synthetic short ticks.
                pts_fwd2, pts_bwd2 = [(sx, sy)], []
                rel_tol = float(color_tol) * 1.48
                rel_edge = float(edge_stop) * 1.35
                for direction, bucket in ((1.0, pts_fwd2), (-1.0, pts_bwd2)):
                    px, py = sx, sy
                    prev_dx, prev_dy = init_dx * direction, init_dy * direction
                    for _ in range(max_steps // 2 + 2):
                        nx, ny = px + prev_dx * step_px, py + prev_dy * step_px
                        if not (1.0 <= nx < w - 1.0 and 1.0 <= ny < h - 1.0):
                            break
                        nix, niy = int(nx), int(ny)
                        if weight_map[niy, nix] < 0.15:
                            break
                        if seed_edge < rel_edge * 0.45 and float(edge_map[niy, nix]) > rel_edge:
                            break
                        if float(np.linalg.norm(ref_rgb[niy, nix] - seed_col)) > rel_tol:
                            break
                        bucket.append((nx, ny))
                        px, py = nx, ny
                        vx_t, vy_t = float(tx_use[niy, nix]), float(ty_use[niy, nix])
                        if prev_dx * vx_t + prev_dy * vy_t < 0.0:
                            vx_t, vy_t = -vx_t, -vy_t
                        dx = 0.65 * prev_dx + 0.35 * vx_t
                        dy = 0.65 * prev_dy + 0.35 * vy_t
                        nrm = math.hypot(dx, dy)
                        if nrm < 1e-5:
                            break
                        prev_dx, prev_dy = dx / nrm, dy / nrm
                path2 = list(reversed(pts_bwd2)) + pts_fwd2
                arc_len2 = sum(
                    math.hypot(path2[i + 1][0] - path2[i][0], path2[i + 1][1] - path2[i][1])
                    for i in range(len(path2) - 1)
                )
                if len(path2) >= 3 and arc_len2 >= min_len_req:
                    path, arc_len = path2, arc_len2
                else:
                    continue
            elif len(path) < 3 or arc_len < min_len_req:
                if allow_dot_fallback:
                    dx, dy = init_dx, init_dy
                    half_l = max(2.0, step_px * 1.2)
                    path = [
                        (float(np.clip(sx - dx * half_l, 1.0, w - 2.0)), float(np.clip(sy - dy * half_l, 1.0, h - 2.0))),
                        (sx, sy),
                        (float(np.clip(sx + dx * half_l, 1.0, w - 2.0)), float(np.clip(sy + dy * half_l, 1.0, h - 2.0))),
                    ]
                    arc_len = 2.0 * half_l
                elif brush_width_px >= 3.5:
                    # Clean directional chisel dab (>=8.5px, never a <7.5px confetti dot!) so high-contrast
                    # focal features (carved gold, eyes, foam crests) never starve under strict min_len
                    dx, dy = init_dx, init_dy
                    half_l = max(4.4, min_len_req * 0.52)
                    path = [
                        (float(np.clip(sx - dx * half_l, 1.0, w - 2.0)), float(np.clip(sy - dy * half_l, 1.0, h - 2.0))),
                        (sx, sy),
                        (float(np.clip(sx + dx * half_l, 1.0, w - 2.0)), float(np.clip(sy + dy * half_l, 1.0, h - 2.0))),
                    ]
                    arc_len = 2.0 * half_l
                else:
                    continue

            cols = np.array([ref_rgb[int(py), int(px)] for px, py in path], dtype=np.float32)
            target_col = 0.35 * seed_col + 0.65 * np.median(cols, axis=0)
            eff_km = float(km_underpaint_blend)
            if wet_knit_blend > 0.0 and not is_knife:
                smooth_w = max(0.0, 1.0 - seed_edge / max(1.0, edge_stop * 0.25))
                eff_km = min(0.50, eff_km + float(wet_knit_blend) * smooth_w)
            if eff_km > 0.0:
                target_col = np.array(mix_oil_subtractive(target_col, cur[iy0, ix0], eff_km), dtype=np.float32)

            s_amt, s_coat, s_p = float(amount), float(coat), float(p_peak)
            if modulate_by_lum and not is_knife:
                lum_n = float(0.299 * target_col[0] + 0.587 * target_col[1] + 0.114 * target_col[2]) / 255.0
                s_amt = float(np.clip(amount * (0.78 + 0.40 * lum_n), 0.30, 0.96))
                s_coat = float(np.clip(coat * (1.80 - 1.10 * lum_n), 0.06, 0.52))
                s_p = float(np.clip(p_peak * (0.86 + 0.24 * lum_n), 0.22, 0.72))

            hex_col = _rgb_to_hex(target_col)
            eff_dur = max(float(dur_ms), arc_len * 3.2)
            if feathered_ends and not is_knife:
                pose_path = _resample_path_xy(path, min_points=7)
                poses = tapered_stroke_poses(
                    pose_path, duration_ms=eff_dur, p_peak=s_p, p_end=0.06, taper_exp=1.55,
                    ferrule_twist_deg=float(rng.uniform(-5.0, 5.0)),
                )
            else:
                poses = tapered_stroke_poses(path, duration_ms=eff_dur, p_peak=s_p, p_end=0.13, ferrule_twist_deg=float(rng.uniform(-5.0, 5.0)))
            if is_knife:
                eng.apply({"op": "wipe", "tool": brush, "fraction": 1.0})
                eng.apply({"op": "load", "tool": brush, "color": hex_col, "amount": s_amt})
                eng.apply({"op": "stroke", "tool": brush, "points": poses})
            else:
                do_carry = (
                    wet_carry
                    and prev_col_r is not None
                    and carry_streak_r < 4
                    and float(np.linalg.norm(target_col - prev_col_r)) <= wet_carry_tol
                )
                if do_carry:
                    eng.apply({"op": "load", "brush": brush, "color": hex_col,
                               "amount": float(np.clip(s_amt * 0.72, 0.25, 0.92)),
                               "coat_fraction": float(np.clip(s_coat * 1.45, 0.08, 0.50))})
                    carry_streak_r += 1
                else:
                    eng.apply({"op": "wipe", "brush": brush})
                    eng.apply({"op": "load", "brush": brush, "color": hex_col, "amount": s_amt, "coat_fraction": s_coat})
                    carry_streak_r = 0
                eng.apply({"op": "stroke", "brush": brush, "points": poses})
                prev_col_r = target_col.copy()

            total_placed += 1
            if telemetry:
                telemetry.record_stroke(sx, sy, brush_width_px=brush_width_px)
            if on_stroke:
                on_stroke(total_placed)
    return total_placed


def maulstick_line_pass(
    eng,
    ref_rgb: np.ndarray,
    edge_map: np.ndarray,
    tx: np.ndarray,
    ty: np.ndarray,
    brush: str = "micro_liner",
    weight_map: np.ndarray | None = None,
    edge_thresh: float = 20.0,
    min_len_px: float = 18.0,
    max_len_px: float = 64.0,
    step_px: float = 2.0,
    color_tol: float = 28.0,
    amount: float = 0.76,
    coat: float = 0.10,
    p_peak: float = 0.40,
    max_strokes: int = 160,
    rng_seed: int = 404,
    telemetry: ActTelemetryRecorder | None = None,
    on_stroke=None,
) -> int:
    """Pull crisp hand-guided straight architectural/horizon lines along dominant linear edges."""
    h, w = ref_rgb.shape[:2]
    rng = np.random.default_rng(rng_seed)
    score = edge_map.copy()
    if weight_map is not None:
        score = score * weight_map
    ys, xs = np.where(score >= edge_thresh)
    if len(xs) == 0:
        return 0
    order = np.argsort(score[ys, xs])[::-1]
    used = np.zeros((h, w), dtype=bool)
    placed = 0

    for idx in order:
        if placed >= max_strokes:
            break
        sx, sy = int(xs[idx]), int(ys[idx])
        if used[sy, sx]:
            continue
        dx, dy = float(tx[sy, sx]), float(ty[sy, sx])
        norm = math.hypot(dx, dy)
        if norm < 1e-4:
            continue
        dx, dy = dx / norm, dy / norm
        seed_col = ref_rgb[sy, sx]

        pts_fwd, pts_bwd = [(float(sx), float(sy))], []
        max_steps_half = int(max_len_px / (2.0 * step_px))
        for sign, bucket in ((1.0, pts_fwd), (-1.0, pts_bwd)):
            for step_i in range(1, max_steps_half + 1):
                nx = sx + sign * dx * step_px * step_i
                ny = sy + sign * dy * step_px * step_i
                if not (1.0 <= nx < w - 1.0 and 1.0 <= ny < h - 1.0):
                    break
                nix, niy = int(nx), int(ny)
                if weight_map is not None and weight_map[niy, nix] < 0.20:
                    break
                if edge_map[niy, nix] < edge_thresh * 0.45:
                    break
                if float(np.linalg.norm(ref_rgb[niy, nix] - seed_col)) > color_tol:
                    break
                bucket.append((nx, ny))

        path = list(reversed(pts_bwd)) + pts_fwd
        length = math.hypot(path[-1][0] - path[0][0], path[-1][1] - path[0][1])
        if length < min_len_px:
            continue
        for px, py in path:
            ix, iy = int(px), int(py)
            used[max(0, iy - 4) : min(h, iy + 5), max(0, ix - 4) : min(w, ix + 5)] = True

        jittered = [
            (float(np.clip(px + rng.normal(0.0, 0.25), 1.0, w - 2.0)),
             float(np.clip(py + rng.normal(0.0, 0.25), 1.0, h - 2.0)))
            for px, py in path
        ]
        cols = np.array([ref_rgb[int(py), int(px)] for px, py in path], dtype=np.float32)
        hex_col = _rgb_to_hex(cols.mean(axis=0))
        eff_dur = max(64.0, length * 3.8)
        poses = tapered_stroke_poses(jittered, duration_ms=eff_dur, p_peak=p_peak, p_end=0.22)
        eng.apply({"op": "wipe", "brush": brush})
        eng.apply({"op": "load", "brush": brush, "color": hex_col, "amount": amount, "coat_fraction": coat})
        eng.apply({"op": "stroke", "brush": brush, "points": poses})
        placed += 1
        if telemetry:
            telemetry.record_stroke(sx, sy, brush_width_px=2.0)
        if on_stroke:
            on_stroke(placed)
    return placed



def auto_maulstick_pass(
    eng,
    ref_rgb: np.ndarray,
    edge_map: np.ndarray,
    tx: np.ndarray,
    ty: np.ndarray,
    brush: str = "chisel_4",
    weight_map: np.ndarray | None = None,
    coherence: np.ndarray | None = None,
    edge_thresh: float = 22.0,
    coherence_thresh: float = 0.65,
    straight_cos: float = 0.94,
    min_len_px: float = 36.0,
    max_len_px: float = 240.0,
    step_px: float = 2.0,
    color_tol: float = 38.0,
    amount: float = 0.86,
    coat: float = 0.08,
    p_peak: float = 0.46,
    p_end: float = 0.22,
    max_strokes: int = 90,
    brush_width_px: float = 4.0,
    rng_seed: int = 761,
    telemetry: ActTelemetryRecorder | None = None,
    on_stroke=None,
) -> int:
    """Detect high-coherence straight geometric edges (blades, bows, masts, mullions) and paint
    them with unbroken, arc-length-scaled maulstick sweeps (zero wobble, zero beading)."""
    h, w = ref_rgb.shape[:2]
    coh_map = coherence if coherence is not None else compute_structure_coherence(ref_rgb)
    nms = _nms_edge_ridges(edge_map, tx, ty)
    score = nms * (coh_map >= float(coherence_thresh)).astype(np.float32)
    if weight_map is not None:
        score = score * weight_map
    ys, xs = np.where(score >= float(edge_thresh))
    if len(xs) == 0:
        return 0

    order = np.argsort(score[ys, xs])[::-1]
    used = np.zeros((h, w), dtype=bool)
    placed = 0
    max_steps_half = max(4, int(max_len_px / (2.0 * step_px)))

    for idx in order:
        if placed >= max_strokes:
            break
        sx, sy = int(xs[idx]), int(ys[idx])
        if used[sy, sx]:
            continue
        dx, dy = float(tx[sy, sx]), float(ty[sy, sx])
        nrm = math.hypot(dx, dy)
        if nrm < 1e-4:
            continue
        dx, dy = dx / nrm, dy / nrm
        seed_col = ref_rgb[sy, sx]

        pts_fwd, pts_bwd = [(float(sx), float(sy))], []
        for sign, bucket in ((1.0, pts_fwd), (-1.0, pts_bwd)):
            for step_i in range(1, max_steps_half + 1):
                nx = sx + sign * dx * step_px * step_i
                ny = sy + sign * dy * step_px * step_i
                if not (1.0 <= nx < w - 1.0 and 1.0 <= ny < h - 1.0):
                    break
                nix, niy = int(nx), int(ny)
                if weight_map is not None and weight_map[niy, nix] < 0.25:
                    break
                if edge_map[niy, nix] < edge_thresh * 0.42:
                    break
                # Enforce tangent straightness so curved organic edges stay out of maulstick pass
                lt_x, lt_y = float(tx[niy, nix]), float(ty[niy, nix])
                lnrm = math.hypot(lt_x, lt_y)
                if lnrm < 1e-4 or abs((lt_x * dx + lt_y * dy) / lnrm) < float(straight_cos):
                    break
                if float(np.linalg.norm(ref_rgb[niy, nix] - seed_col)) > float(color_tol):
                    break
                bucket.append((nx, ny))

        raw_path = list(reversed(pts_bwd)) + pts_fwd
        length = math.hypot(raw_path[-1][0] - raw_path[0][0], raw_path[-1][1] - raw_path[0][1])
        if length < float(min_len_px):
            continue

        # Exact laser-straight endpoints subdivided evenly at ~3.0 px spacing (zero wobble!)
        x0, y0 = raw_path[0]
        x1, y1 = raw_path[-1]
        n_sub = max(8, int(round(length / 3.0)) + 1)
        straight_path = [
            (x0 + (x1 - x0) * (k / float(n_sub - 1)), y0 + (y1 - y0) * (k / float(n_sub - 1)))
            for k in range(n_sub)
        ]
        for px, py in straight_path:
            ix, iy = int(px), int(py)
            used[max(0, iy - 3):min(h, iy + 4), max(0, ix - 3):min(w, ix + 4)] = True

        cols = np.array([ref_rgb[int(py), int(px)] for px, py in straight_path], dtype=np.float32)
        hex_col = _rgb_to_hex(np.median(cols, axis=0))
        eff_dur = max(72.0, length * 3.8)
        poses = tapered_stroke_poses(straight_path, duration_ms=eff_dur, p_peak=p_peak, p_end=p_end, taper_exp=1.15)
        eng.apply({"op": "wipe", "brush": brush})
        eng.apply({"op": "load", "brush": brush, "color": hex_col, "amount": amount, "coat_fraction": coat})
        eng.apply({"op": "stroke", "brush": brush, "points": poses})
        placed += 1
        if telemetry:
            telemetry.record_stroke(float(sx), float(sy), brush_width_px=brush_width_px)
        if on_stroke:
            on_stroke(placed)
    return placed

def velvet_skin_pass(
    eng,
    ref_rgb: np.ndarray,
    edge_map: np.ndarray,
    tx: np.ndarray,
    ty: np.ndarray,
    skin_weight: np.ndarray,
    brushes: tuple[str, str, str] = ("skin_flat_14", "skin_flat_8", "skin_micro_4"),
    mop_brush: str = "skin_flat_8",
    edge_protect_mask: np.ndarray | None = None,
    counts: tuple[int, int, int] = (460, 520, 380),
    mop_count: int = 110,
    rng_seed: int = 707,
    telemetry: "ActTelemetryRecorder | None" = None,
    on_stroke=None,
) -> int:
    """Porcelain-velvet optical skin/smooth-surface pass (v2 — opaque-first + edge-locked).

    RSI fixes proven in Iteration 62:
      1. Never apply `km_underpaint_blend` over a dark wet imprimatura (causes muddy grey).
         First seal 100% of skin with opaque `full_coverage=True` compliant-dense planes
         (`amount=0.90, coat=0.30, km_underpaint_blend=0.0`), then cure (`wait 240s`).
      2. Model warm/cool cheek, nose, and collarbone half-tones over the cured opaque seal
         with dense compliant-dense passes (`amount=0.84 -> 0.76`).
      3. Never run 150px `mop_scumble_pass` across small facial anatomy; use short,
         edge-locked `lost_and_found_glaze_pass` (max ~22 px) strictly inside non-feature
         skin so eyes, nostrils, and lips stay razor-sharp.
    """
    b_broad, b_mid, b_fine = brushes
    c_broad, c_mid, c_fine = counts
    n = 0
    # 1) Opaque full-coverage skin seal (zero dark ground bleed, zero grey mud)
    n += normalized_region_pass(
        eng, ref_rgb, edge_map, tx, ty, b_broad, skin_weight,
        brush_width_px=15.0, grid_step=7, max_steps=14, step_px=2.6,
        color_tol=34.0, norm_err_thresh=0.08, abs_err_floor=3.0, edge_stop=58.0,
        min_steps=4, amount=0.90, coat=0.30, p_peak=0.46, dur_ms=76.0,
        max_strokes=c_broad, km_underpaint_blend=0.0, full_coverage=True,
        modulate_by_lum=True, refresh_every=120, rng_seed=rng_seed,
        telemetry=telemetry, on_stroke=on_stroke,
    )
    eng.apply({"op": "wait", "seconds": 240.0})
    # 2) Mid half-tone optical planes (warm rose/ochre to cool pearl-grey cheek modeling)
    n += normalized_region_pass(
        eng, ref_rgb, edge_map, tx, ty, b_mid, skin_weight,
        brush_width_px=8.2, grid_step=5, max_steps=12, step_px=2.1,
        color_tol=26.0, norm_err_thresh=0.09, abs_err_floor=2.8, edge_stop=52.0,
        min_steps=4, amount=0.84, coat=0.26, p_peak=0.42, dur_ms=64.0,
        max_strokes=c_mid, km_underpaint_blend=0.0, full_coverage=True,
        modulate_by_lum=True, refresh_every=110, rng_seed=rng_seed + 17,
        telemetry=telemetry, on_stroke=on_stroke,
    )
    # 3) Fine velvet optical refinement
    n += normalized_region_pass(
        eng, ref_rgb, edge_map, tx, ty, b_fine, skin_weight,
        brush_width_px=4.2, grid_step=4, max_steps=10, step_px=1.7,
        color_tol=20.0, norm_err_thresh=0.10, abs_err_floor=2.5, edge_stop=46.0,
        min_steps=3, amount=0.76, coat=0.22, p_peak=0.38, dur_ms=54.0,
        max_strokes=c_fine, km_underpaint_blend=0.0, full_coverage=False,
        modulate_by_lum=True, refresh_every=100, rng_seed=rng_seed + 31,
        telemetry=telemetry, on_stroke=on_stroke,
    )
    # 4) Short edge-locked optical glaze strictly inside smooth skin (never crosses contours!)
    glaze_w = skin_weight.copy()
    if edge_protect_mask is not None:
        glaze_w = np.where(edge_protect_mask, 0.0, glaze_w)
    if float(glaze_w.max()) > 0.35 and mop_count > 0:
        n += lost_and_found_glaze_pass(
            eng, ref_rgb, edge_map, tx, ty, brush=mop_brush,
            weight_map=glaze_w, edge_protect_thresh=14.0,
            n_strokes=mop_count, step_px=2.2, max_steps=10,
            amount=0.32, coat=0.28, p_peak=0.34, km_underpaint_blend=0.0,
            rng_seed=rng_seed + 53, telemetry=telemetry, on_stroke=on_stroke,
        )
    return n


def _nms_edge_ridges(edge_map: np.ndarray, tx: np.ndarray, ty: np.ndarray) -> np.ndarray:
    """Non-maximum suppression of edge_map perpendicular to local tangent (tx, ty)."""
    h, w = edge_map.shape
    # Normal vector to tangent (tx, ty) is (-ty, tx)
    nx = -ty
    ny = tx
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    x1 = np.clip(np.rint(xx + nx).astype(np.int32), 0, w - 1)
    y1 = np.clip(np.rint(yy + ny).astype(np.int32), 0, h - 1)
    x2 = np.clip(np.rint(xx - nx).astype(np.int32), 0, w - 1)
    y2 = np.clip(np.rint(yy - ny).astype(np.int32), 0, h - 1)
    e1 = edge_map[y1, x1]
    e2 = edge_map[y2, x2]
    is_ridge = (edge_map >= e1) & (edge_map >= e2)
    return np.where(is_ridge, edge_map, 0.0).astype(np.float32)


def contour_chain_pass(
    eng,
    ref_rgb: np.ndarray,
    edge_map: np.ndarray,
    tx: np.ndarray,
    ty: np.ndarray,
    brush: str = "rigger_1px",
    weight_map: np.ndarray | None = None,
    high_thresh: float = 28.0,
    low_thresh: float = 12.0,
    min_len_px: float = 14.0,
    max_len_px: float = 160.0,
    step_px: float = 2.0,
    color_tol: float = 34.0,
    amount: float = 0.86,
    coat: float = 0.16,
    p_peak: float = 0.44,
    p_end: float = 0.14,
    dur_ms: float = 65.0,
    max_strokes: int = 320,
    sample_side_px: float = 0.0,
    rng_seed: int = 808,
    telemetry: "ActTelemetryRecorder | None" = None,
    on_stroke=None,
) -> int:
    """Continuous vector contour polyline painter (RSI Paradigm Breakthrough #1).

    Replaces fragmented point-seeded dashes on crisp edges with a non-max-suppressed
    edge-ridge tracer that walks bidirectionally along unbroken contours (facial rims,
    eyelids, beak, feather shafts, talons, botanical stems, Gothic mullions) and
    paints each contour in a single authoritative continuous stroke.
    """
    h, w = ref_rgb.shape[:2]
    rng = np.random.default_rng(rng_seed)
    ridges = _nms_edge_ridges(edge_map, tx, ty)
    if weight_map is not None:
        ridges = ridges * (np.asarray(weight_map, dtype=np.float32) > 0.25)

    # Seed from strongest ridge pixels sorted descending
    ys, xs = np.where(ridges >= high_thresh)
    if len(xs) == 0:
        return 0
    scores = ridges[ys, xs]
    order = np.argsort(scores)[::-1]
    xs, ys = xs[order], ys[order]

    visited = np.zeros((h, w), dtype=np.uint8)
    max_steps_half = max(3, int(round((max_len_px * 0.5) / max(0.8, step_px))))
    placed = 0

    for idx in range(len(xs)):
        if placed >= max_strokes:
            break
        sx, sy = int(xs[idx]), int(ys[idx])
        if visited[sy, sx]:
            continue

        # Sample seed color (optionally offset slightly along edge normal for crisp side-edge paint)
        c0 = _sample_clean_color(ref_rgb, edge_map, sx, sy, 60.0)
        pts_fwd: list[tuple[float, float]] = [(float(sx), float(sy))]
        pts_bwd: list[tuple[float, float]] = []

        for direction, bucket in ((1.0, pts_fwd), (-1.0, pts_bwd)):
            px, py = float(sx), float(sy)
            vx, vy = float(tx[sy, sx]) * direction, float(ty[sy, sx]) * direction
            nrm0 = math.hypot(vx, vy)
            if nrm0 < 1e-4:
                continue
            vx, vy = vx / nrm0, vy / nrm0
            for _ in range(max_steps_half):
                nx_f = px + vx * step_px
                ny_f = py + vy * step_px
                if not (2.0 <= nx_f < w - 2.0 and 2.0 <= ny_f < h - 2.0):
                    break
                # Snap within 1-px normal neighborhood to peak ridge so curve stays locked on edge
                best_x, best_y, best_e = nx_f, ny_f, float(edge_map[int(ny_f), int(nx_f)])
                perp_x, perp_y = -vy, vx
                for off in (-1.0, 1.0):
                    cx_f = nx_f + perp_x * off
                    cy_f = ny_f + perp_y * off
                    if 2.0 <= cx_f < w - 2.0 and 2.0 <= cy_f < h - 2.0:
                        ce = float(edge_map[int(cy_f), int(cx_f)])
                        if ce > best_e:
                            best_e, best_x, best_y = ce, cx_f, cy_f
                ix, iy = int(best_x), int(best_y)
                if best_e < low_thresh or visited[iy, ix]:
                    break
                if weight_map is not None and weight_map[iy, ix] < 0.20:
                    break
                c_here = _sample_clean_color(ref_rgb, edge_map, ix, iy, 60.0)
                if float(np.linalg.norm(c_here - c0)) > color_tol:
                    break
                bucket.append((best_x, best_y))
                px, py = best_x, best_y
                tvx, tvy = float(tx[iy, ix]), float(ty[iy, ix])
                if vx * tvx + vy * tvy < 0.0:
                    tvx, tvy = -tvx, -tvy
                dx = 0.72 * vx + 0.28 * tvx
                dy = 0.72 * vy + 0.28 * tvy
                dn = math.hypot(dx, dy)
                if dn > 1e-5:
                    vx, vy = dx / dn, dy / dn

        path = list(reversed(pts_bwd)) + pts_fwd
        arc_len = (len(path) - 1) * step_px
        if arc_len < min_len_px or len(path) < 4:
            visited[max(0, sy - 2):min(h, sy + 3), max(0, sx - 2):min(w, sx + 3)] = 1
            continue

        # Mark 2-px corridor around traced contour as visited
        for px, py in path:
            ix, iy = int(px), int(py)
            visited[max(0, iy - 2):min(h, iy + 3), max(0, ix - 2):min(w, ix + 3)] = 1

        # Optional sub-pixel smooth sampling & subtle organic hand micro-tremor
        if sample_side_px != 0.0:
            shifted = []
            for k_i, (px, py) in enumerate(path):
                ix, iy = int(px), int(py)
                nx_s = float(np.clip(px - float(ty[iy, ix]) * sample_side_px, 1.0, w - 2.0))
                ny_s = float(np.clip(py + float(tx[iy, ix]) * sample_side_px, 1.0, h - 2.0))
                shifted.append((nx_s, ny_s))
            path = shifted

        cols = np.array([_sample_clean_color(ref_rgb, edge_map, int(px), int(py), 60.0) for px, py in path], dtype=np.float32)
        hex_col = _rgb_to_hex(np.median(cols, axis=0))
        poses = tapered_stroke_poses(path, duration_ms=max(dur_ms, arc_len * 3.6), p_peak=p_peak, p_end=p_end)
        eng.apply({"op": "wipe", "brush": brush})
        eng.apply({"op": "load", "brush": brush, "color": hex_col, "amount": amount, "coat_fraction": coat})
        eng.apply({"op": "stroke", "brush": brush, "points": poses})
        placed += 1
        if telemetry:
            mx, my = path[len(path) // 2]
            telemetry.record_stroke(mx, my, brush_width_px=2.0)
        if on_stroke:
            on_stroke(placed)

    return placed


def planar_shape_pass(
    eng,
    ref_rgb: np.ndarray,
    edge_map: np.ndarray,
    tx: np.ndarray,
    ty: np.ndarray,
    brush: str = "flat_med",
    weight_map: np.ndarray | None = None,
    brush_width_px: float = 16.0,
    value_levels: int = 8,
    grid_step: int = 12,
    max_strokes: int = 320,
    min_len_px: float = 16.0,
    max_len_px: float = 64.0,
    step_px: float = 2.6,
    edge_stop: float = 42.0,
    amount: float = 0.78,
    coat: float = 0.13,
    p_peak: float = 0.45,
    dur_ms: float = 70.0,
    planar_angle_deg: float = -24.0,
    coherence: np.ndarray | None = None,
    coherence_thresh: float = 0.36,
    rng_seed: int = 808,
    telemetry: ActTelemetryRecorder | None = None,
    on_stroke=None,
) -> int:
    """Clean Chris Fornataro / Paint Coach value-plane block-in.

    Quantizes smoothed luminance into discrete value planes and lays down crisp
    edge-clamped flat strokes strictly within each value band—preventing muddy
    cross-boundary smearing and choppy overlapping dabs.
    """
    h, w = ref_rgb.shape[:2]
    rng = np.random.default_rng(rng_seed)
    wmap = np.ones((h, w), dtype=np.float32) if weight_map is None else weight_map
    mask_bool = wmap > 0.25
    if not mask_bool.any():
        return 0

    coh_map = coherence if coherence is not None else compute_structure_coherence(ref_rgb)
    sm_rgb = np.stack([gaussian_filter(ref_rgb[..., c], sigma=1.6) for c in range(3)], axis=-1)
    lum = 0.299 * sm_rgb[..., 0] + 0.587 * sm_rgb[..., 1] + 0.114 * sm_rgb[..., 2]
    plane_id = np.clip((lum / 256.0 * value_levels).astype(np.int32), 0, value_levels - 1)

    cur = _current_albedo(eng, w, h)
    perr = _perceptual_color_dist(cur, sm_rgb)
    base_rad = math.radians(planar_angle_deg)

    ys = np.arange(grid_step // 2, h, grid_step)
    xs = np.arange(grid_step // 2, w, grid_step)
    jit = max(1, int(grid_step * 0.35))
    candidates = []
    for gy in ys:
        for gx in xs:
            sx = float(np.clip(gx + int(rng.integers(-jit, jit + 1)), 2, w - 3))
            sy = float(np.clip(gy + int(rng.integers(-jit, jit + 1)), 2, h - 3))
            ix, iy = int(sx), int(sy)
            if wmap[iy, ix] < 0.25:
                continue
            candidates.append((float(perr[iy, ix]) * float(wmap[iy, ix]), sx, sy))
    if not candidates:
        return 0
    candidates = _chain_spatial_candidates(candidates, max_strokes, neighbor_radius=max(80.0, brush_width_px * 8.0))

    placed = 0
    max_half = max(3, int(round(max_len_px / (2.0 * step_px))))
    for _, sx, sy in candidates:
        if placed >= max_strokes:
            break
        ix0, iy0 = int(sx), int(sy)
        pid0 = int(plane_id[iy0, ix0])
        seed_coh = float(coh_map[iy0, ix0])
        p_ang = base_rad + float(rng.uniform(-0.14, 0.14))
        dx0, dy0 = (float(tx[iy0, ix0]), float(ty[iy0, ix0])) if seed_coh >= coherence_thresh else (math.cos(p_ang), math.sin(p_ang))
        nrm = math.hypot(dx0, dy0)
        if nrm < 1e-4:
            dx0, dy0 = math.cos(p_ang), math.sin(p_ang)
        else:
            dx0, dy0 = dx0 / nrm, dy0 / nrm

        pts_fwd, pts_bwd = [(sx, sy)], []
        for sign, bucket in ((1.0, pts_fwd), (-1.0, pts_bwd)):
            px, py = sx, sy
            dx, dy = dx0 * sign, dy0 * sign
            for _ in range(max_half):
                nx, ny = px + dx * step_px, py + dy * step_px
                if not (2.0 <= nx < w - 2.0 and 2.0 <= ny < h - 2.0):
                    break
                nix, niy = int(nx), int(ny)
                if wmap[niy, nix] < 0.20:
                    break
                if int(plane_id[niy, nix]) != pid0:
                    break
                if float(edge_map[niy, nix]) > edge_stop:
                    break
                bucket.append((nx, ny))
                px, py = nx, ny

        path = list(reversed(pts_bwd)) + pts_fwd
        if len(path) < 3:
            continue
        arc_len = sum(math.hypot(path[i + 1][0] - path[i][0], path[i + 1][1] - path[i][1]) for i in range(len(path) - 1))
        if arc_len < min_len_px:
            continue

        cols = np.array([sm_rgb[int(y), int(x)] for x, y in path], dtype=np.float32)
        target_col = np.median(cols, axis=0)
        lum_n = float(0.299 * target_col[0] + 0.587 * target_col[1] + 0.114 * target_col[2]) / 255.0
        s_amt = float(np.clip(amount * (0.78 + 0.38 * lum_n), 0.32, 0.94))
        s_coat = float(np.clip(coat * (1.80 - 1.10 * lum_n), 0.06, 0.48))

        hex_col = _rgb_to_hex(target_col)
        poses = tapered_stroke_poses(path, duration_ms=dur_ms, p_peak=p_peak, p_end=0.11, ferrule_twist_deg=float(rng.uniform(-4.0, 4.0)))
        eng.apply({"op": "wipe", "brush": brush})
        eng.apply({"op": "load", "brush": brush, "color": hex_col, "amount": s_amt, "coat_fraction": s_coat})
        eng.apply({"op": "stroke", "brush": brush, "points": poses})
        placed += 1
        if telemetry:
            telemetry.record_stroke(sx, sy, brush_width_px=brush_width_px)
        if on_stroke:
            on_stroke(placed)
    return placed


def silhouette_tuck_pass(
    eng,
    ref_rgb: np.ndarray,
    edge_map: np.ndarray,
    tx: np.ndarray,
    ty: np.ndarray,
    bg_mask: np.ndarray,
    brush: str = "chisel_10",
    rim_band_px: int = 24,
    brush_width_px: float = 10.0,
    n_rounds: int = 2,
    strokes_per_round: int = 160,
    halo_err_thresh: float = 14.0,
    min_depth_um: float = 16.0,
    max_steps: int = 12,
    step_px: float = 2.6,
    color_tol: float = 28.0,
    amount: float = 0.78,
    coat: float = 0.16,
    p_peak: float = 0.44,
    dur_ms: float = 68.0,
    rng_seed: int = 909,
    telemetry: ActTelemetryRecorder | None = None,
    on_stroke=None,
) -> int:
    """Carve background cleanly up to high-contrast subject silhouettes and heal bare backdrop corners.

    Detects two background defects after Act 2/3:
      1. Floating light halos outside a bright subject rim (live perceptual error > halo_err_thresh
         caused by wide Act 2 wash_flat bleed).
      2. Unpainted bare/thin specks in far dark corners (depth_um < min_depth_um).
    Strictly clamps every stroke vertex inside bg_mask (> 0.55) so it never encroaches on the subject.
    """
    h, w = ref_rgb.shape[:2]
    rng = np.random.default_rng(rng_seed)
    bg_f = np.asarray(bg_mask, dtype=np.float32)
    valid_bg = bg_f > 0.55
    if not valid_bg.any():
        return 0
    if rim_band_px > 0:
        from scipy.ndimage import binary_dilation
        fg_est = bg_f < 0.50
        if fg_est.any():
            rim_band = binary_dilation(fg_est, iterations=int(rim_band_px)) & valid_bg
            if rim_band.any():
                valid_bg = rim_band

    spacing = max(4.0, brush_width_px * 0.80)
    stride = max(3, int(round(spacing * 0.85)))
    total_placed = 0

    for _ in range(n_rounds):
        cur = _current_albedo(eng, w, h)
        dep = _current_depth_um(eng, w, h)
        perr = _perceptual_color_dist(cur, ref_rgb)
        thin_def = np.clip((min_depth_um - dep) / max(1.0, min_depth_um), 0.0, 1.0)
        halo_def = np.clip((perr - halo_err_thresh * 0.5) / max(1.0, halo_err_thresh), 0.0, 4.0)
        priority = (2.2 * halo_def + 1.4 * thin_def) * bg_f

        off_y = int(rng.integers(0, stride))
        off_x = int(rng.integers(0, stride))
        ys = np.arange(off_y + 2, h - 2, stride)
        xs = np.arange(off_x + 2, w - 2, stride)
        sub_p = priority[np.ix_(ys, xs)]
        sub_b = valid_bg[np.ix_(ys, xs)]
        sub_e = perr[np.ix_(ys, xs)]
        sub_t = thin_def[np.ix_(ys, xs)]

        need = sub_b & ((sub_e >= halo_err_thresh) | (sub_t > 0.25))
        vy, vx = np.where(need)
        if len(vx) == 0:
            break

        scores = sub_p[vy, vx]
        order = np.argsort(scores)[::-1]
        claimed = np.zeros((h, w), dtype=bool)
        sup_rad = max(3, int(round(spacing * 0.65)))
        seeds = []
        for idx in order:
            sy = int(ys[vy[idx]])
            sx = int(xs[vx[idx]])
            if claimed[sy, sx]:
                continue
            claimed[max(0, sy - sup_rad):min(h, sy + sup_rad + 1),
                    max(0, sx - sup_rad):min(w, sx + sup_rad + 1)] = True
            seeds.append((float(scores[idx]), float(sx), float(sy)))
            if len(seeds) >= strokes_per_round:
                break
        if not seeds:
            break
        ordered = _chain_spatial_candidates(seeds, strokes_per_round, neighbor_radius=max(90.0, brush_width_px * 10.0))

        for _, sx, sy in ordered:
            ix0, iy0 = int(sx), int(sy)
            seed_col = _sample_clean_color(ref_rgb, edge_map, ix0, iy0, 55.0)
            # Align stroke along nearby silhouette tangent if present, else gentle organic wrist arc
            dx0, dy0 = float(tx[iy0, ix0]), float(ty[iy0, ix0])
            if math.hypot(dx0, dy0) < 0.15:
                ang = float(rng.uniform(-0.65, 0.65))
                dx0, dy0 = math.cos(ang), math.sin(ang)
            else:
                nrm = math.hypot(dx0, dy0)
                dx0, dy0 = dx0 / nrm, dy0 / nrm

            pts_fwd, pts_bwd = [(sx, sy)], []
            for sign, bucket in ((1.0, pts_fwd), (-1.0, pts_bwd)):
                px, py = sx, sy
                dx, dy = dx0 * sign, dy0 * sign
                for _ in range(max_steps // 2):
                    nx, ny = px + dx * step_px, py + dy * step_px
                    if not (2.0 <= nx < w - 2.0 and 2.0 <= ny < h - 2.0):
                        break
                    nix, niy = int(nx), int(ny)
                    if bg_f[niy, nix] < 0.55:
                        break
                    if float(np.linalg.norm(ref_rgb[niy, nix] - seed_col)) > color_tol:
                        break
                    bucket.append((nx, ny))
                    px, py = nx, ny
            path = list(reversed(pts_bwd)) + pts_fwd
            if len(path) < 3:
                half_l = max(2.2, step_px * 1.1)
                p1 = (float(np.clip(sx - dx0 * half_l, 2.0, w - 3.0)), float(np.clip(sy - dy0 * half_l, 2.0, h - 3.0)))
                p2 = (float(np.clip(sx + dx0 * half_l, 2.0, w - 3.0)), float(np.clip(sy + dy0 * half_l, 2.0, h - 3.0)))
                if bg_f[int(p1[1]), int(p1[0])] < 0.50:
                    p1 = (sx, sy)
                if bg_f[int(p2[1]), int(p2[0])] < 0.50:
                    p2 = (sx, sy)
                path = [p1, (sx, sy), p2]

            cols = np.array([ref_rgb[int(py), int(px)] for px, py in path], dtype=np.float32)
            hex_col = _rgb_to_hex(0.40 * seed_col + 0.60 * np.median(cols, axis=0))
            poses = tapered_stroke_poses(path, duration_ms=dur_ms, p_peak=p_peak, p_end=0.11, ferrule_twist_deg=float(rng.uniform(-4.0, 4.0)))
            eng.apply({"op": "wipe", "brush": brush})
            eng.apply({"op": "load", "brush": brush, "color": hex_col, "amount": amount, "coat_fraction": coat})
            eng.apply({"op": "stroke", "brush": brush, "points": poses})
            total_placed += 1
            if telemetry:
                telemetry.record_stroke(sx, sy, brush_width_px=brush_width_px)
            if on_stroke:
                on_stroke(total_placed)
    return total_placed


def wet_feather_blend_pass(
    eng,
    ref_rgb: np.ndarray,
    edge_map: np.ndarray,
    tx: np.ndarray,
    ty: np.ndarray,
    brush: str = "soft_blender",
    weight_map: np.ndarray | None = None,
    edge_protect_thresh: float = 16.0,
    n_strokes: int = 80,
    min_len_px: float = 28.0,
    max_len_px: float = 72.0,
    step_px: float = 3.2,
    p_peak: float = 0.24,
    dur_ms: float = 72.0,
    trace_amount: float = 0.0,
    use_soft_mop: bool = False,
    mop_radius_px: float = 30.0,
    mop_strength: float = 0.34,
    mop_ridge_leveling: float = 0.14,
    rng_seed: int = 955,
    telemetry: ActTelemetryRecorder | None = None,
    on_stroke=None,
) -> int:
    """True clean-brush physical wet-on-wet smear/feathering pass.

    Wipes the brush clean and drags it lightly (amount=0.0 or trace) strictly inside
    low-edge regions (edge_map < edge_protect_thresh) so the C++ wet-rework engine
    physically blends adjacent wet oil strokes into buttery optical gradients (skin,
    smoke, fiery glow, calm water) without stamping new opaque paint slabs.
    """
    h, w = ref_rgb.shape[:2]
    rng = np.random.default_rng(rng_seed)
    wmap = np.ones((h, w), dtype=np.float32) if weight_map is None else np.asarray(weight_map, dtype=np.float32)
    smooth_zone = (wmap > 0.35) & (edge_map < edge_protect_thresh)
    ys, xs = np.where(smooth_zone)
    if len(xs) == 0:
        return 0

    placed = 0
    order = rng.permutation(len(xs))
    used = np.zeros((h, w), dtype=bool)
    sup = max(6, int(round(min_len_px * 0.45)))

    for idx in order:
        if placed >= n_strokes:
            break
        sx, sy = int(xs[idx]), int(ys[idx])
        if used[sy, sx]:
            continue
        used[max(0, sy - sup):min(h, sy + sup + 1), max(0, sx - sup):min(w, sx + sup + 1)] = True

        target_len = float(rng.uniform(min_len_px, max_len_px))
        max_half = max(3, int(round(target_len / (2.0 * step_px))))
        dx0, dy0 = float(tx[sy, sx]), float(ty[sy, sx])
        if math.hypot(dx0, dy0) < 0.15:
            ang = float(rng.uniform(0.0, math.pi))
            dx0, dy0 = math.cos(ang), math.sin(ang)
        else:
            nrm = math.hypot(dx0, dy0)
            dx0, dy0 = dx0 / nrm, dy0 / nrm

        pts_fwd, pts_bwd = [(float(sx), float(sy))], []
        for sign, bucket in ((1.0, pts_fwd), (-1.0, pts_bwd)):
            px, py = float(sx), float(sy)
            dx, dy = dx0 * sign, dy0 * sign
            for _ in range(max_half):
                nx, ny = px + dx * step_px, py + dy * step_px
                if not (2.0 <= nx < w - 2.0 and 2.0 <= ny < h - 2.0):
                    break
                nix, niy = int(nx), int(ny)
                if wmap[niy, nix] < 0.25 or float(edge_map[niy, nix]) >= edge_protect_thresh * 1.15:
                    break
                bucket.append((nx, ny))
                px, py = nx, ny
        path = list(reversed(pts_bwd)) + pts_fwd
        if len(path) < 4:
            continue

        if use_soft_mop and hasattr(eng, "soft_mop_stroke"):
            eng.soft_mop_stroke(
                path,
                radius_px=float(mop_radius_px),
                strength=float(mop_strength),
                ridge_leveling=float(mop_ridge_leveling),
            )
        else:
            poses = tapered_stroke_poses(path, duration_ms=dur_ms, p_peak=p_peak, p_end=0.06, ferrule_twist_deg=float(rng.uniform(-3.0, 3.0)))
            eng.apply({"op": "wipe", "brush": brush})
            if trace_amount > 0.0:
                hex_col = _rgb_to_hex(_sample_clean_color(ref_rgb, edge_map, sx, sy, edge_protect_thresh * 1.5))
                eng.apply({"op": "load", "brush": brush, "color": hex_col, "amount": float(trace_amount), "coat_fraction": 0.45})
            eng.apply({"op": "stroke", "brush": brush, "points": poses})
        placed += 1
        if telemetry:
            telemetry.record_stroke(float(sx), float(sy), brush_width_px=24.0)
        if on_stroke:
            on_stroke(placed)
    return placed


def refine_silhouette_mask(
    ref_rgb: np.ndarray,
    coarse_mask: np.ndarray,
    bg_sample_mask: np.ndarray | None = None,
    color_thresh: float = 24.0,
    erode_core_px: int = 0,
    smooth_sigma: float = 1.6,
) -> np.ndarray:
    """Snap a coarse geometric hero mask onto the true foreground silhouette.

    Eliminates rectangular bounding-box stroke bleed into dark/uniform backdrops by
    comparing pixels inside ``coarse_mask`` against the local background color ring
    immediately outside it, followed by morphological cleanup.
    """
    from scipy.ndimage import binary_closing, binary_dilation, binary_erosion, binary_opening

    coarse_b = coarse_mask > 0.45
    if not np.any(coarse_b):
        return np.zeros(ref_rgb.shape[:2], dtype=np.float32)

    if bg_sample_mask is not None and np.any(bg_sample_mask > 0.5):
        ring = bg_sample_mask > 0.5
    else:
        ring = binary_dilation(coarse_b, iterations=18) & (~binary_dilation(coarse_b, iterations=4))
    if not np.any(ring):
        return np.clip(gaussian_filter(coarse_b.astype(np.float32), sigma=smooth_sigma), 0.0, 1.0)

    bg_pixels = ref_rgb[ring]
    bg_med = np.median(bg_pixels, axis=0)
    bg_mad = np.median(np.abs(bg_pixels - bg_med), axis=0) + 6.0
    # Normalized RGB distance from the local background distribution
    diff = np.linalg.norm((ref_rgb - bg_med) / (bg_mad / 12.0 + 0.5), axis=-1)
    raw_dist = np.linalg.norm(ref_rgb - bg_med, axis=-1)
    fg = coarse_b & ((raw_dist > float(color_thresh)) | (diff > float(color_thresh) * 1.15))

    if erode_core_px > 0:
        core = binary_erosion(coarse_b, iterations=int(erode_core_px))
        fg = fg | core

    fg = binary_opening(fg, iterations=2)
    fg = binary_closing(fg, iterations=4)
    fg = fg & coarse_b
    return np.clip(gaussian_filter(fg.astype(np.float32), sigma=smooth_sigma), 0.0, 1.0)


def low_edge_soft_mop_pass(
    eng,
    ref_rgb: np.ndarray,
    edge_map: np.ndarray,
    tx: np.ndarray,
    ty: np.ndarray,
    region_mask: np.ndarray,
    n_strokes: int = 180,
    radius_px: float = 12.0,
    strength: float = 0.20,
    ridge_leveling: float = 0.10,
    edge_percentile: float = 55.0,
    stroke_len_px: float = 28.0,
    rng_seed: int = 909,
    telemetry: ActTelemetryRecorder | None = None,
) -> int:
    """Post-detail badger-hair soft-mop pass restricted strictly to low-edge interior pockets.

    Dissolves harsh chisel/micro-flat hatch seams on luminous skin, glossy wet muscles, or smooth
    water midtones into buttery Sargent/Daria Callie transitions while NEVER touching sharp focal
    edges (eyes, lashes, specular rims, or foam crests).
    """
    h, w = ref_rgb.shape[:2]
    mask_bool = region_mask > 0.35
    if not mask_bool.any():
        return 0
    edge_thresh = float(np.percentile(edge_map[mask_bool], edge_percentile))
    smooth_interior = mask_bool & (edge_map <= max(6.0, edge_thresh))
    ys, xs = np.where(smooth_interior)
    if len(xs) < 10:
        return 0

    _, tx_s, ty_s = compute_edge_and_tangents(ref_rgb, sigma_grad=2.0, sigma_tensor=6.0)
    rng = np.random.default_rng(rng_seed)
    idx = rng.choice(len(xs), size=min(n_strokes, len(xs)), replace=False)
    placed = 0
    for k in idx:
        sx, sy = float(xs[k]), float(ys[k])
        ix, iy = int(sx), int(sy)
        ang = math.atan2(float(ty_s[iy, ix]), float(tx_s[iy, ix])) + float(rng.uniform(-0.08, 0.08))
        pts = _wrist_arc_xy(sx, sy, float(rng.uniform(0.75, 1.25) * stroke_len_px), ang,
                            float(rng.uniform(-0.10, 0.10)), w, h, n_pts=7)
        # Abort if midpoint or endpoints cross a sharp focal edge
        if any(edge_map[int(py), int(px)] > edge_thresh * 1.45 for px, py in pts):
            continue
        eng.soft_mop_stroke(pts, radius_px=radius_px, strength=strength, ridge_leveling=ridge_leveling)
        placed += 1
        if telemetry:
            telemetry.record_stroke(sx, sy, brush_width_px=radius_px * 1.4)
    return placed




def wet_seam_knit_pass(
    eng,
    ref_rgb: np.ndarray,
    edge_map: np.ndarray,
    tx: np.ndarray,
    ty: np.ndarray,
    region_mask: np.ndarray,
    n_rounds: int = 2,
    strokes_per_round: int = 160,
    radius_px: float = 8.5,
    strength: float = 0.22,
    ridge_leveling: float = 0.10,
    stroke_len_px: float = 22.0,
    edge_ratio_guard: float = 1.15,
    max_ref_edge: float = 16.0,
    min_seam_score: float = 1.5,
    rng_seed: int = 915,
    telemetry: ActTelemetryRecorder | None = None,
) -> int:
    """Edge-discrepancy targeted badger-hair mop pass that hunts artificial dab seams.

    Unlike random low-edge mopping, computes live canvas gradient (`cur_edge`) vs. reference
    gradient (`edge_map`) each round and places flow-aligned `soft_mop_stroke` passes strictly
    where painted dab seams exceed reference edges (`cur_edge > ref_edge * edge_ratio_guard`)
    while protecting real focal edges (`ref_edge <= max_ref_edge`).
    """
    h, w = ref_rgb.shape[:2]
    mask_bool = region_mask > 0.35
    if not mask_bool.any():
        return 0
    from scipy.ndimage import maximum_filter
    _, tx_s, ty_s = compute_edge_and_tangents(ref_rgb, sigma_grad=2.0, sigma_tensor=6.0)
    # Dilate sharp reference edges by brush radius so mop skirts NEVER blur eyes, lips, or focal rims
    guard_r = max(2, int(math.ceil(radius_px * 1.15)))
    dilated_ref_edge = maximum_filter(edge_map, size=2 * guard_r + 1)
    safe_zone = mask_bool & (dilated_ref_edge <= float(max_ref_edge))
    rng = np.random.default_rng(rng_seed)
    sup_rad = max(3, int(round(radius_px * 0.85)))
    placed = 0
    for _ in range(n_rounds):
        cur = _current_albedo(eng, w, h)
        cur_edge, _, _ = compute_edge_and_tangents(cur, sigma_grad=1.1, sigma_tensor=3.0)
        seam_score = np.maximum(0.0, cur_edge - edge_map * float(edge_ratio_guard))
        seam_score = np.where(safe_zone, seam_score, 0.0)
        ys, xs = np.where(seam_score >= float(min_seam_score))
        if len(xs) == 0:
            break
        scores = seam_score[ys, xs]
        order = np.argsort(scores)[::-1]
        claimed = np.zeros((h, w), dtype=bool)
        round_placed = 0
        for idx in order:
            sy, sx = int(ys[idx]), int(xs[idx])
            if claimed[sy, sx]:
                continue
            ang = math.atan2(float(ty_s[sy, sx]), float(tx_s[sy, sx])) + float(rng.uniform(-0.08, 0.08))
            pts = _wrist_arc_xy(
                float(sx), float(sy),
                float(rng.uniform(0.75, 1.25) * stroke_len_px),
                ang, float(rng.uniform(-0.10, 0.10)), w, h, n_pts=7,
            )
            if any(dilated_ref_edge[int(py), int(px)] > float(max_ref_edge) * 1.15 for px, py in pts):
                continue
            claimed[max(0, sy - sup_rad):min(h, sy + sup_rad + 1),
                    max(0, sx - sup_rad):min(w, sx + sup_rad + 1)] = True
            eng.soft_mop_stroke(pts, radius_px=radius_px, strength=strength, ridge_leveling=ridge_leveling)
            placed += 1
            round_placed += 1
            if telemetry:
                telemetry.record_stroke(float(sx), float(sy), brush_width_px=radius_px * 1.4)
            if round_placed >= strokes_per_round:
                break
        if round_placed == 0:
            break
    return placed



def velvet_relief_level_pass(
    eng,
    ref_rgb: np.ndarray,
    edge_map: np.ndarray,
    tx: np.ndarray,
    ty: np.ndarray,
    smooth_region_mask: np.ndarray,
    n_rounds: int = 2,
    strokes_per_round: int = 160,
    radius_px: float = 8.0,
    ridge_leveling: float = 0.58,
    pigment_strength: float = 0.10,
    stroke_len_px: float = 20.0,
    max_ref_edge: float = 12.0,
    min_ridge_um: float = 12.0,
    rng_seed: int = 918,
    telemetry: ActTelemetryRecorder | None = None,
) -> int:
    """Porcelain-skin & smooth-plane relief governance pass.

    Inspects the live paint heightfield (`free_surface_um`) each round, computes local high-frequency
    impasto roughness (`|depth - gaussian_filter(depth, 3.0)|`), and applies high-`ridge_leveling`,
    ultra-low-`pigment_strength` badger-hair `soft_mop_stroke` passes strictly across rough ridges
    inside smooth skin/porcelain/water interiors while preserving 100% of sharp focal edges via a
    radius-dilated `maximum_filter` guard. Eliminates chalky GGX micro-shadows on faces at 1:1 4K.
    """
    from scipy.ndimage import maximum_filter
    h, w = ref_rgb.shape[:2]
    mask_bool = smooth_region_mask > 0.35
    if not mask_bool.any():
        return 0
    _, tx_s, ty_s = compute_edge_and_tangents(ref_rgb, sigma_grad=2.0, sigma_tensor=6.0)
    guard_r = max(2, int(math.ceil(radius_px * 1.15)))
    dilated_ref_edge = maximum_filter(edge_map, size=2 * guard_r + 1)
    safe_zone = mask_bool & (dilated_ref_edge <= float(max_ref_edge))
    rng = np.random.default_rng(rng_seed)
    sup_rad = max(3, int(round(radius_px * 0.80)))
    placed = 0

    for _ in range(n_rounds):
        dep = _current_depth_um(eng, w, h)
        smooth_dep = gaussian_filter(dep, 3.0)
        relief_dev = np.abs(dep - smooth_dep)
        score = np.where(safe_zone, relief_dev, 0.0)
        ys, xs = np.where(score >= float(min_ridge_um))
        if len(xs) == 0:
            break
        order = np.argsort(score[ys, xs])[::-1]
        claimed = np.zeros((h, w), dtype=bool)
        round_placed = 0
        for idx in order:
            sy, sx = int(ys[idx]), int(xs[idx])
            if claimed[sy, sx]:
                continue
            ang = math.atan2(float(ty_s[sy, sx]), float(tx_s[sy, sx])) + float(rng.uniform(-0.08, 0.08))
            pts = _wrist_arc_xy(
                float(sx), float(sy),
                float(rng.uniform(0.75, 1.25) * stroke_len_px),
                ang, float(rng.uniform(-0.08, 0.08)), w, h, n_pts=7,
            )
            if any(dilated_ref_edge[int(py), int(px)] > float(max_ref_edge) * 1.15 for px, py in pts):
                continue
            claimed[max(0, sy - sup_rad):min(h, sy + sup_rad + 1),
                    max(0, sx - sup_rad):min(w, sx + sup_rad + 1)] = True
            eng.soft_mop_stroke(
                pts, radius_px=radius_px, strength=pigment_strength, ridge_leveling=ridge_leveling,
            )
            placed += 1
            round_placed += 1
            if telemetry:
                telemetry.record_stroke(float(sx), float(sy), brush_width_px=radius_px * 1.4)
            if round_placed >= strokes_per_round:
                break
        if round_placed == 0:
            break
    return placed


def flesh_fusion_pass(
    eng,
    ref_rgb: np.ndarray,
    edge_map: np.ndarray,
    tx: np.ndarray,
    ty: np.ndarray,
    skin_mask: np.ndarray,
    protected_feature_mask: np.ndarray | None = None,
    brush: str = "chisel_4",
    brush_width_px: float = 4.0,
    n_rounds: int = 2,
    strokes_per_round: int = 120,
    radius_px: float = 5.0,
    stroke_len_px: float = 28.0,
    edge_ratio_guard: float = 1.12,
    max_ref_edge: float = 15.0,
    min_seam_score: float = 2.0,
    scumble_amount: float = 0.12,
    scumble_coat: float = 0.58,
    mop_strength: float = 0.16,
    ridge_leveling: float = 0.12,
    rng_seed: int = 985,
    telemetry: ActTelemetryRecorder | None = None,
    on_stroke=None,
) -> int:
    """Fuse pill-like flesh highlights into long, directional wet skin planes.

    The pass compares live paint edges with the reference, then lays a thin
    target-colored scumble along the local structure tensor and immediately
    feathers it with the native soft mop.  A radius-dilated guard protects
    supplied anatomical features and sharp reference edges.
    """
    from scipy.ndimage import maximum_filter

    h, w = ref_rgb.shape[:2]
    skin = np.asarray(skin_mask) > 0.35
    if skin.shape != (h, w):
        raise ValueError("skin_mask must match the reference height and width")
    if protected_feature_mask is None:
        protected = np.zeros((h, w), dtype=bool)
    else:
        protected = np.asarray(protected_feature_mask) > 0.35
        if protected.shape != (h, w):
            raise ValueError("protected_feature_mask must match the reference height and width")
    if not np.any(skin):
        return 0
    if brush not in getattr(eng, "brushes", {}):
        raise ValueError(f"flesh_fusion_pass needs configured brush {brush!r}")
    if not hasattr(eng, "soft_mop_stroke"):
        raise ValueError("flesh_fusion_pass needs native soft_mop_stroke")

    # The native mop and loaded chisel both extend beyond the path centreline.
    # Guard the whole skirt, not only exact feature pixels, so eyelids and lip
    # transitions keep their surrounding form as well as their centre colors.
    guard_r = max(3, int(math.ceil(radius_px * 1.60)) + 1)
    sharp = edge_map > float(max_ref_edge)
    guarded = maximum_filter(sharp | protected, size=2 * guard_r + 1)
    safe = skin & (~guarded)
    if not np.any(safe):
        return 0

    _, tx_s, ty_s = compute_edge_and_tangents(ref_rgb, sigma_grad=2.0, sigma_tensor=6.0)
    rng = np.random.default_rng(rng_seed)
    claimed_radius = max(3, int(round(radius_px * 1.25)))
    placed = 0

    for _ in range(max(1, int(n_rounds))):
        cur = _current_albedo(eng, w, h)
        cur_edge, _, _ = compute_edge_and_tangents(cur, sigma_grad=1.0, sigma_tensor=3.0)
        seam_score = np.maximum(0.0, cur_edge - edge_map * float(edge_ratio_guard))
        seam_score = np.where(safe, seam_score, 0.0)
        ys, xs = np.where(seam_score >= float(min_seam_score))
        if len(xs) == 0:
            break
        order = np.argsort(seam_score[ys, xs])[::-1]
        claimed = np.zeros((h, w), dtype=bool)
        round_placed = 0
        for idx in order:
            sy, sx = int(ys[idx]), int(xs[idx])
            if claimed[sy, sx]:
                continue
            ang = math.atan2(float(ty_s[sy, sx]), float(tx_s[sy, sx]))
            ang += float(rng.uniform(-0.055, 0.055))
            pts = _wrist_arc_xy(
                float(sx), float(sy),
                float(rng.uniform(0.85, 1.20) * stroke_len_px),
                ang, float(rng.uniform(-0.055, 0.055)), w, h, n_pts=9,
            )
            if len(pts) < 5 or any(not safe[int(py), int(px)] for px, py in pts):
                continue
            target = np.median(
                np.asarray([ref_rgb[int(py), int(px)] for px, py in pts], dtype=np.float32),
                axis=0,
            )
            poses = tapered_stroke_poses(
                pts, duration_ms=max(72.0, stroke_len_px * 3.4),
                p_peak=0.22, p_end=0.08, taper_exp=1.45,
                ferrule_twist_deg=float(rng.uniform(-2.0, 2.0)),
            )
            eng.apply({"op": "wipe", "brush": brush})
            eng.apply({
                "op": "load", "brush": brush, "color": _rgb_to_hex(target),
                "amount": float(scumble_amount), "coat_fraction": float(scumble_coat),
            })
            eng.apply({"op": "stroke", "brush": brush, "points": poses})
            eng.soft_mop_stroke(
                pts, radius_px=float(radius_px), strength=float(mop_strength),
                ridge_leveling=float(ridge_leveling),
            )
            claimed[
                max(0, sy - claimed_radius):min(h, sy + claimed_radius + 1),
                max(0, sx - claimed_radius):min(w, sx + claimed_radius + 1),
            ] = True
            placed += 1
            round_placed += 1
            if telemetry:
                telemetry.record_stroke(float(sx), float(sy), brush_width_px=brush_width_px)
            if on_stroke:
                on_stroke(placed)
            if round_placed >= strokes_per_round:
                break
        if round_placed == 0:
            break
    return placed


def selective_gloss_glaze_pass(
    eng,
    ref_rgb: np.ndarray,
    tx: np.ndarray,
    ty: np.ndarray,
    gloss_mask: np.ndarray,
    n_strokes: int = 240,
    width_px: float = 28.0,
    thickness_um: float = 16.0,
    cap_um: float = 28.0,
    tint_strength: float = 0.0,
    stroke_len_px: float = 55.0,
    rng_seed: int = 919,
    telemetry: ActTelemetryRecorder | None = None,
) -> int:
    """Applies feathered stand-oil / translucent glaze strokes along coherent flow lines.

    Creates authentic Old Master fat-over-lean optical contrast: matte lean imprimatura (~0.50)
    in shadows/skies vs. gleaming glossy wet highlights, water glints, or varnished focal planes
    (effective alpha_top ~0.12-0.22, pushing roughness_dr > 0.20).
    """
    h, w = ref_rgb.shape[:2]
    mask_bool = gloss_mask > 0.35
    ys, xs = np.where(mask_bool)
    if len(xs) < 10:
        return 0
    rng = np.random.default_rng(rng_seed)
    idx = rng.choice(len(xs), size=min(n_strokes, len(xs)), replace=False)
    placed = 0
    for k in idx:
        sx, sy = float(xs[k]), float(ys[k])
        ix, iy = int(sx), int(sy)
        ang = math.atan2(float(ty[iy, ix]), float(tx[iy, ix])) + float(rng.uniform(-0.10, 0.10))
        pts = _wrist_arc_xy(sx, sy, float(rng.uniform(0.75, 1.30) * stroke_len_px), ang,
                            float(rng.uniform(-0.12, 0.12)), w, h, n_pts=7)
        col_hex = _rgb_to_hex(ref_rgb[iy, ix]) if tint_strength > 0.0 else None
        eng.glaze_stroke(
            pts,
            width_px=float(rng.uniform(0.85, 1.20) * width_px),
            thickness_um=thickness_um,
            color_hex=col_hex,
            opacity=tint_strength,
            cap_um=cap_um,
        )
        placed += 1
        if telemetry:
            telemetry.record_stroke(sx, sy, brush_width_px=width_px)
    return placed



def specular_ribbon_pass(
    eng,
    ref_rgb: np.ndarray,
    edge_map: np.ndarray,
    tx: np.ndarray,
    ty: np.ndarray,
    region_mask: np.ndarray,
    brush: str = "chisel_4",
    brush_width_px: float = 4.0,
    min_lum_pct: float = 76.0,
    min_err: float = 10.0,
    min_len_px: float = 14.0,
    max_len_px: float = 72.0,
    step_px: float = 1.8,
    color_tol: float = 36.0,
    amount: float = 0.86,
    coat: float = 0.08,
    p_peak: float = 0.45,
    wet_knit_blend: float = 0.0,
    max_strokes: int = 160,
    coherence: np.ndarray | None = None,
    rng_seed: int = 925,
    telemetry: ActTelemetryRecorder | None = None,
    on_stroke=None,
) -> int:
    """Iso-luminance specular & hair-lock ribbon painter (Iter 77).

    Replaces fragmented 4-8 px highlight flecks on nose bridges, hair locks, gilded filigree,
    and water glints with unbroken, feathered, arc-length-scaled oil ribbons (>= 14 px) that
    lock onto the bright luminance ridge crest and carry wet pigment smoothly across curves.
    """
    h, w = ref_rgb.shape[:2]
    mask_bool = region_mask > 0.35
    if not mask_bool.any():
        return 0
    lum = (0.299 * ref_rgb[..., 0] + 0.587 * ref_rgb[..., 1] + 0.114 * ref_rgb[..., 2])
    lum_thresh = float(np.percentile(lum[mask_bool], min_lum_pct))
    cur = _current_albedo(eng, w, h)
    perr = _perceptual_color_dist(cur, ref_rgb)
    coh_map = coherence if coherence is not None else compute_structure_coherence(ref_rgb)
    _, tx_s, ty_s = compute_edge_and_tangents(ref_rgb, sigma_grad=1.6, sigma_tensor=4.5)

    # Seed on high-luminance ridges with remaining residual error
    cand = mask_bool & (lum >= lum_thresh) & (perr >= float(min_err))
    ys, xs = np.where(cand)
    if len(xs) == 0:
        return 0
    scores = perr[ys, xs] * (0.6 + 0.4 * coh_map[ys, xs])
    order = np.argsort(scores)[::-1]
    visited = np.zeros((h, w), dtype=bool)
    max_steps_half = max(4, int(round((max_len_px * 0.5) / max(1.0, step_px))))
    rng = np.random.default_rng(rng_seed)
    placed = 0
    prev_col = None

    for idx in order:
        if placed >= max_strokes:
            break
        sx, sy = int(xs[idx]), int(ys[idx])
        if visited[sy, sx]:
            continue
        seed_col = ref_rgb[sy, sx]
        seed_lum = float(lum[sy, sx])
        pts_fwd: list[tuple[float, float]] = [(float(sx), float(sy))]
        pts_bwd: list[tuple[float, float]] = []

        for direction, bucket in ((1.0, pts_fwd), (-1.0, pts_bwd)):
            px, py = float(sx), float(sy)
            vx, vy = float(tx_s[sy, sx]) * direction, float(ty_s[sy, sx]) * direction
            nrm0 = math.hypot(vx, vy)
            if nrm0 < 1e-4:
                continue
            vx, vy = vx / nrm0, vy / nrm0
            for _ in range(max_steps_half):
                nx_f = px + vx * step_px
                ny_f = py + vy * step_px
                if not (2.0 <= nx_f < w - 2.0 and 2.0 <= ny_f < h - 2.0):
                    break
                # Snap within 1-px normal window to brightest luminance crest (keeps ribbon on specular!)
                best_x, best_y, best_l = nx_f, ny_f, float(lum[int(ny_f), int(nx_f)])
                perp_x, perp_y = -vy, vx
                for off in (-1.0, 1.0):
                    cx_f = nx_f + perp_x * off
                    cy_f = ny_f + perp_y * off
                    if 2.0 <= cx_f < w - 2.0 and 2.0 <= cy_f < h - 2.0:
                        cl = float(lum[int(cy_f), int(cx_f)])
                        if cl > best_l:
                            best_l, best_x, best_y = cl, cx_f, cy_f
                ix, iy = int(best_x), int(best_y)
                if visited[iy, ix] or region_mask[iy, ix] < 0.25:
                    break
                if best_l < max(lum_thresh * 0.82, seed_lum - 48.0):
                    break
                if float(np.linalg.norm(ref_rgb[iy, ix] - seed_col)) > float(color_tol):
                    break
                bucket.append((best_x, best_y))
                px, py = best_x, best_y
                tvx, tvy = float(tx_s[iy, ix]), float(ty_s[iy, ix])
                if vx * tvx + vy * tvy < 0.0:
                    tvx, tvy = -tvx, -tvy
                dx = 0.70 * vx + 0.30 * tvx
                dy = 0.70 * vy + 0.30 * tvy
                dn = math.hypot(dx, dy)
                if dn > 1e-5:
                    vx, vy = dx / dn, dy / dn

        path = list(reversed(pts_bwd)) + pts_fwd
        arc_len = sum(
            math.hypot(path[i + 1][0] - path[i][0], path[i + 1][1] - path[i][1])
            for i in range(len(path) - 1)
        )
        if arc_len < float(min_len_px) or len(path) < 4:
            visited[max(0, sy - 2):min(h, sy + 3), max(0, sx - 2):min(w, sx + 3)] = True
            continue

        for px, py in path:
            ix, iy = int(px), int(py)
            visited[max(0, iy - 3):min(h, iy + 4), max(0, ix - 3):min(w, ix + 4)] = True

        cols = np.array([ref_rgb[int(py), int(px)] for px, py in path], dtype=np.float32)
        target_col = np.median(cols, axis=0)
        if wet_knit_blend > 0.0:
            cur_cols = np.array([cur[int(py), int(px)] for px, py in path], dtype=np.float32)
            under_col = np.median(cur_cols, axis=0)
            target_col = np.array(mix_oil_subtractive(target_col, under_col, float(wet_knit_blend)), dtype=np.float32)
        hex_col = _rgb_to_hex(target_col)
        eff_dur = max(68.0, arc_len * 3.6)
        smooth_path = _smooth_and_clamp_path(path, max_turn_rad=0.26, smooth_iters=2, min_chord_ratio=0.58)
        if smooth_path is None:
            continue
        pose_path = _resample_path_xy(smooth_path, min_points=7)
        poses = tapered_stroke_poses(
            pose_path, duration_ms=eff_dur, p_peak=p_peak, p_end=0.13, taper_exp=1.30,
            ferrule_twist_deg=float(rng.uniform(-3.0, 3.0)),
        )
        if prev_col is not None and float(np.linalg.norm(target_col - prev_col)) <= 28.0:
            eng.apply({"op": "load", "brush": brush, "color": hex_col,
                       "amount": float(np.clip(amount * 0.78, 0.35, 0.94)),
                       "coat_fraction": float(np.clip(coat * 1.25, 0.06, 0.35))})
        else:
            eng.apply({"op": "wipe", "brush": brush})
            eng.apply({"op": "load", "brush": brush, "color": hex_col, "amount": amount, "coat_fraction": coat})
        eng.apply({"op": "stroke", "brush": brush, "points": poses})
        prev_col = target_col
        placed += 1
        if telemetry:
            telemetry.record_stroke(float(sx), float(sy), brush_width_px=brush_width_px)
        if on_stroke:
            on_stroke(placed)
    return placed

def focal_micro_detail_pass(
    eng,
    ref_rgb: np.ndarray,
    edge_map: np.ndarray,
    tx: np.ndarray,
    ty: np.ndarray,
    focal_feature_mask: np.ndarray,
    micro_brush: str = "micro_flat",
    rigger_brush: str = "rigger_1px",
    planar_cover_brush: str | None = None,
    planar_cover_width_px: float = 6.0,
    planar_grid_step: int = 5,
    planar_max_strokes: int = 420,
    mid_brush: str | None = None,
    mid_width_px: float = 5.0,
    mid_rounds: int = 2,
    mid_strokes_per_round: int = 220,
    micro_width_px: float = 2.4,
    n_rounds: int = 3,
    strokes_per_round: int = 240,
    rigger_strokes: int = 180,
    use_liner_contours: bool = False,
    skin_polish_strokes: int = 0,
    wet_knit_blend: float = 0.0,
    feathered_ends: bool = True,
    ribbon_mode: bool = True,
    miniature_mode: bool | str = "auto",
    auto_mid_bridge: bool = True,
    mid_bridge_brush: str | None = None,
    coherence: np.ndarray | None = None,
    rng_seed: int = 930,
    telemetry: ActTelemetryRecorder | None = None,
    on_stroke=None,
) -> int:
    """Dedicated high-precision focal modeling & drawing pass for eyes, faces, hands, and fine metalwork.

    Optional Stage 1 (`mid_brush`, e.g. chisel_5): dense mid-scale planar modeling inside the focal mask
    so cheek/brow/nose/lip tonal planes reach <20 RMSE before micro-detailing.
    Stage 2: clean-wiped (`wet_carry=False`), tight-tolerance `micro_flat` residual pass.
    Stage 3: continuous-contact `oil-flat-v3` contour chains (`p_end=0.24, step_px=1.2`).
    Optional Stage 4 (`skin_polish_strokes > 0`): gentle badger-hair soft-mop strictly on low-edge
    interior planes (never touching eyes, lips, or sharp anatomical rims).
    """
    focal_area = int(np.sum(focal_feature_mask > 0.35))
    is_mini = (miniature_mode is True) or (miniature_mode == "auto" and 0 < focal_area < 26000)
    eff_grid = min(planar_grid_step, 4) if is_mini else planar_grid_step
    eff_planar_step = 1.4 if is_mini else 2.1
    n_planar = 0
    if planar_cover_brush:
        n_planar = normalized_region_pass(
            eng, ref_rgb, edge_map, tx, ty,
            brush=planar_cover_brush, weight_map=focal_feature_mask,
            brush_width_px=planar_cover_width_px, grid_step=eff_grid,
            max_steps=13, step_px=eff_planar_step, color_tol=24.0 if is_mini else 26.0,
            norm_err_thresh=0.05 if is_mini else 0.06, abs_err_floor=2.0 if is_mini else 2.5,
            max_strokes=planar_max_strokes,
            full_coverage=True, amount=0.82 if is_mini else 0.80, coat=0.12, p_peak=0.44, dur_ms=64.0,
            wet_carry=True, wet_carry_tol=24.0 if is_mini else 26.0, coherence=coherence,
            rng_seed=rng_seed - 23, telemetry=telemetry, on_stroke=on_stroke,
        )
    eff_mid_brush = mid_brush
    eff_mid_width = mid_width_px
    if eff_mid_brush is None and auto_mid_bridge and planar_cover_width_px >= 5.5 and micro_width_px <= 2.6:
        avail_brushes = getattr(eng, "brushes", None) or getattr(eng, "tools", {}) or {}
        if mid_bridge_brush and mid_bridge_brush in avail_brushes:
            eff_mid_brush = mid_bridge_brush
            eff_mid_width = min(mid_width_px, 4.0)
        else:
            for cand_name, cand_w in (("chisel_4", 4.0), ("chisel_5", 4.6), ("micro_flat", 3.6)):
                if cand_name in avail_brushes and cand_name != micro_brush and cand_name != planar_cover_brush:
                    eff_mid_brush = cand_name
                    eff_mid_width = cand_w
                    break
    n_mid = 0
    if eff_mid_brush:
        n_mid = adaptive_residual_pass(
            eng, ref_rgb, edge_map, tx, ty,
            brush=eff_mid_brush, weight_map=focal_feature_mask,
            brush_width_px=eff_mid_width, n_rounds=mid_rounds, strokes_per_round=mid_strokes_per_round,
            max_steps=11 if is_mini else 12,
            step_px=1.5 if is_mini else 2.0,
            color_tol=22.0 if is_mini else 26.0,
            abs_err_floor=2.2 if is_mini else 3.0,
            edge_stop=72.0 if is_mini else 48.0,
            min_depth_um=28.0,
            gap_bonus=1.5, edge_boost=0.60 if is_mini else 0.55,
            amount=0.82 if is_mini else 0.80, coat=0.11, p_peak=0.44, dur_ms=64.0,
            coherent_flow=True, wet_carry=not is_mini, wet_carry_tol=24.0,
            min_path_len_px=max(6.0, eff_mid_width * 1.5) if is_mini else max(9.0, eff_mid_width * 1.9),
            allow_dot_fallback=False,
            wet_knit_blend=wet_knit_blend, feathered_ends=feathered_ends,
            coherence=coherence, rng_seed=rng_seed - 11, telemetry=telemetry, on_stroke=on_stroke,
        )
    micro_tol = 26.0 if is_mini else (32.0 if ribbon_mode else 24.0)
    micro_min_len = max(4.0, micro_width_px * 1.8) if is_mini else (
        max(13.0, micro_width_px * 3.0) if ribbon_mode else max(8.0, micro_width_px * 2.0)
    )
    n_micro = adaptive_residual_pass(
        eng, ref_rgb, edge_map, tx, ty,
        brush=micro_brush, weight_map=focal_feature_mask,
        brush_width_px=micro_width_px, n_rounds=n_rounds, strokes_per_round=strokes_per_round,
        max_steps=11 if is_mini else (14 if ribbon_mode else 11),
        step_px=1.2 if is_mini else (1.8 if ribbon_mode else 1.7),
        color_tol=micro_tol,
        abs_err_floor=2.0 if is_mini else 2.5, edge_stop=96.0 if is_mini else (48.0 if ribbon_mode else 46.0), min_depth_um=24.0,
        gap_bonus=1.6 if is_mini else 1.4, edge_boost=0.65, amount=0.86 if is_mini else 0.84,
        coat=0.09, p_peak=0.44, dur_ms=64.0,
        coherent_flow=True, wet_carry=bool(ribbon_mode and not is_mini), wet_carry_tol=30.0,
        min_path_len_px=micro_min_len, allow_dot_fallback=False,
        wet_knit_blend=wet_knit_blend * 0.5, feathered_ends=feathered_ends,
        strict_ribbon_gate=bool(ribbon_mode and not is_mini),
        coherence=coherence, rng_seed=rng_seed, telemetry=telemetry, on_stroke=on_stroke,
    )
    contour_brush = rigger_brush if use_liner_contours else micro_brush
    n_cont = contour_chain_pass(
        eng, ref_rgb, edge_map, tx, ty,
        brush=contour_brush, weight_map=focal_feature_mask,
        high_thresh=20.0 if is_mini else 24.0, low_thresh=8.0 if is_mini else 10.0,
        min_len_px=6.5 if is_mini else (14.0 if ribbon_mode else 10.0),
        max_len_px=42.0 if is_mini else (64.0 if ribbon_mode else 56.0),
        step_px=1.0 if is_mini else (1.3 if ribbon_mode else 1.2),
        color_tol=26.0 if is_mini else (34.0 if ribbon_mode else 24.0),
        amount=0.86, coat=0.08, p_peak=0.45, p_end=0.24, dur_ms=64.0,
        max_strokes=rigger_strokes, rng_seed=rng_seed + 17, telemetry=telemetry, on_stroke=on_stroke,
    )
    n_pol = 0
    if skin_polish_strokes > 0:
        n_pol = low_edge_soft_mop_pass(
            eng, ref_rgb, edge_map, tx, ty, focal_feature_mask,
            n_strokes=skin_polish_strokes, radius_px=6.5, strength=0.14, ridge_leveling=0.08,
            edge_percentile=40.0, stroke_len_px=16.0, rng_seed=rng_seed + 31, telemetry=telemetry,
        )
    return n_planar + n_mid + n_micro + n_cont + n_pol


def anatomical_liner_pass(
    eng,
    ref_rgb: np.ndarray,
    edge_map: np.ndarray,
    tx: np.ndarray,
    ty: np.ndarray,
    focal_mask: np.ndarray,
    brush: str = "sable_3",
    brush_width_px: float = 3.0,
    dark_lum_pct: float = 32.0,
    dark_contrast_thresh: float = 16.0,
    min_err: float = 10.0,
    min_len_px: float = 7.5,
    max_len_px: float = 46.0,
    step_px: float = 1.4,
    color_tol: float = 38.0,
    amount: float = 0.90,
    coat: float = 0.12,
    p_peak: float = 0.50,
    wet_knit_blend: float = 0.22,
    chromatic_shadow: bool = True,
    max_dark_strokes: int = 85,
    n_rounds: int = 2,
    catchlight_max: int = 6,
    catchlight_contrast: float = 42.0,
    miniature_mode: bool | str = "auto",
    rng_seed: int = 942,
    telemetry: ActTelemetryRecorder | None = None,
    on_stroke=None,
) -> int:
    """Fine sable anatomical dark-accent & catchlight liner (Iter 78).

    Traces dark anatomical valleys (eyelids, pupils, lash lines, eyebrows, nostril wings,
    lip partings, hand finger creases) by snapping 1-px normal to the deepest local
    luminance valley crest, keeping portrait eyes and mouths razor-sharp in dramatic
    chiaroscuro without stipple dots. Also places restrained luminous eye catchlights
    strictly on extreme local luminance peaks.
    """
    h, w = ref_rgb.shape[:2]
    mask_bool = focal_mask > 0.35
    if not mask_bool.any():
        return 0
    focal_area = int(mask_bool.sum())
    is_mini = (miniature_mode is True) or (miniature_mode == "auto" and 0 < focal_area < 26000)
    if is_mini:
        min_len_px = min(float(min_len_px), 4.5)
        step_px = min(float(step_px), 1.0)
    lum = (0.299 * ref_rgb[..., 0] + 0.587 * ref_rgb[..., 1] + 0.114 * ref_rgb[..., 2]).astype(np.float32)
    local_mean_lum = gaussian_filter(lum, sigma=2.6 if is_mini else 4.2)
    dark_depth = local_mean_lum - lum  # positive inside dark anatomical crevices/eyelids/lips
    dark_thresh = float(np.percentile(lum[mask_bool], dark_lum_pct))
    _, tx_s, ty_s = compute_edge_and_tangents(ref_rgb, sigma_grad=1.2, sigma_tensor=3.2)
    rng = np.random.default_rng(rng_seed)
    placed = 0
    max_steps_half = max(3, int(round((max_len_px * 0.5) / max(0.8, step_px))))

    for _rnd in range(max(1, int(n_rounds))):
        if placed >= max_dark_strokes:
            break
        cur = _current_albedo(eng, w, h)
        perr = _perceptual_color_dist(cur, ref_rgb)
        cand = mask_bool & (lum <= dark_thresh) & (dark_depth >= float(dark_contrast_thresh)) & (perr >= float(min_err))
        ys, xs = np.where(cand)
        if len(xs) == 0:
            break
        scores = dark_depth[ys, xs] * (0.5 + 0.5 * (perr[ys, xs] / (float(np.percentile(perr[ys, xs], 90)) + 1e-4)))
        order = np.argsort(scores)[::-1]
        visited = np.zeros((h, w), dtype=bool)
        round_cap = max_dark_strokes if _rnd == int(n_rounds) - 1 else max(1, (max_dark_strokes * (_rnd + 1)) // max(1, int(n_rounds)))

        for idx in order:
            if placed >= round_cap:
                break
            sx, sy = int(xs[idx]), int(ys[idx])
            if visited[sy, sx]:
                continue
            seed_col = ref_rgb[sy, sx]
            seed_lum = float(lum[sy, sx])
            pts_fwd: list[tuple[float, float]] = [(float(sx), float(sy))]
            pts_bwd: list[tuple[float, float]] = []

            for direction, bucket in ((1.0, pts_fwd), (-1.0, pts_bwd)):
                px, py = float(sx), float(sy)
                vx, vy = float(tx_s[sy, sx]) * direction, float(ty_s[sy, sx]) * direction
                nrm0 = math.hypot(vx, vy)
                if nrm0 < 1e-4:
                    continue
                vx, vy = vx / nrm0, vy / nrm0
                for _ in range(max_steps_half):
                    nx_f = px + vx * step_px
                    ny_f = py + vy * step_px
                    if not (2.0 <= nx_f < w - 2.0 and 2.0 <= ny_f < h - 2.0):
                        break
                    # Snap 1-px normal to deepest dark valley crest
                    best_x, best_y, best_l = nx_f, ny_f, float(lum[int(ny_f), int(nx_f)])
                    perp_x, perp_y = -vy, vx
                    for off in (-1.0, 1.0):
                        cx_f = nx_f + perp_x * off
                        cy_f = ny_f + perp_y * off
                        if 2.0 <= cx_f < w - 2.0 and 2.0 <= cy_f < h - 2.0:
                            cl = float(lum[int(cy_f), int(cx_f)])
                            if cl < best_l:
                                best_l, best_x, best_y = cl, cx_f, cy_f
                    ix, iy = int(best_x), int(best_y)
                    if visited[iy, ix] or focal_mask[iy, ix] < 0.25:
                        break
                    if best_l > min(dark_thresh * 1.35 + 12.0, seed_lum + 42.0):
                        break
                    if float(np.linalg.norm(ref_rgb[iy, ix] - seed_col)) > float(color_tol):
                        break
                    bucket.append((best_x, best_y))
                    px, py = best_x, best_y
                    tvx, tvy = float(tx_s[iy, ix]), float(ty_s[iy, ix])
                    if vx * tvx + vy * tvy < 0.0:
                        tvx, tvy = -tvx, -tvy
                    dx = 0.68 * vx + 0.32 * tvx
                    dy = 0.68 * vy + 0.32 * tvy
                    dn = math.hypot(dx, dy)
                    if dn > 1e-5:
                        vx, vy = dx / dn, dy / dn

            path = list(reversed(pts_bwd)) + pts_fwd
            arc_len = sum(
                math.hypot(path[i + 1][0] - path[i][0], path[i + 1][1] - path[i][1])
                for i in range(len(path) - 1)
            )
            if arc_len < float(min_len_px) or len(path) < 3:
                visited[max(0, sy - 2):min(h, sy + 3), max(0, sx - 2):min(w, sx + 3)] = True
                continue
            for px, py in path:
                ix, iy = int(px), int(py)
                visited[max(0, iy - 1):min(h, iy + 2), max(0, ix - 1):min(w, ix + 2)] = True

            cols = np.array([ref_rgb[int(py), int(px)] for px, py in path], dtype=np.float32)
            target_col = np.percentile(cols, 30 if chromatic_shadow else 20, axis=0)
            if chromatic_shadow and wet_knit_blend > 0.0:
                # Preserve warm/chromatic shadow harmony (avoid graphic black ink outlines on flowers/skin!)
                cur_cols = np.array([cur[int(py), int(px)] for px, py in path], dtype=np.float32)
                under_col = np.median(cur_cols, axis=0)
                # Deeper eye/pupil cores (lum < 32) stay crisp; mid-dark creases knit smoothly
                loc_l = float(0.299 * target_col[0] + 0.587 * target_col[1] + 0.114 * target_col[2])
                eff_blend = float(wet_knit_blend) * (0.45 if loc_l < 32.0 else 1.0)
                km_c = np.array(mix_oil_subtractive(target_col, under_col, eff_blend), dtype=np.float32)
                lin_c = (1.0 - eff_blend) * target_col + eff_blend * under_col
                target_col = 0.55 * km_c + 0.45 * lin_c
            hex_col = _rgb_to_hex(target_col)
            eff_dur = max(52.0, arc_len * 3.8)
            pose_path = _resample_path_xy(path, min_points=7)
            poses = tapered_stroke_poses(
                pose_path, duration_ms=eff_dur, p_peak=p_peak, p_end=0.14, taper_exp=1.25,
                ferrule_twist_deg=float(rng.uniform(-2.0, 2.0)),
            )
            eng.apply({"op": "wipe", "brush": brush})
            eng.apply({"op": "load", "brush": brush, "color": hex_col, "amount": amount, "coat_fraction": coat})
            eng.apply({"op": "stroke", "brush": brush, "points": poses})
            placed += 1
            if telemetry:
                telemetry.record_stroke(float(sx), float(sy), brush_width_px=brush_width_px)
            if on_stroke:
                on_stroke(placed)

    # Stage 2: Crisp eye/jewel catchlights on extreme isolated bright micro-peaks surrounded by dark iris/crevice
    if catchlight_max > 0:
        cur2 = _current_albedo(eng, w, h)
        perr2 = _perceptual_color_dist(cur2, ref_rgb)
        bright_peak = lum - local_mean_lum
        lum_p98 = float(np.percentile(lum[mask_bool], 98.0))
        cl_cand = mask_bool & (lum >= max(165.0, lum_p98)) & (bright_peak >= float(catchlight_contrast)) & (perr2 >= 18.0)
        cy, cx = np.where(cl_cand)
        if len(cx) > 0:
            c_scores = bright_peak[cy, cx] * perr2[cy, cx]
            c_order = np.argsort(c_scores)[::-1]
            cl_vis = np.zeros((h, w), dtype=bool)
            cl_placed = 0
            for idx in c_order:
                if cl_placed >= catchlight_max:
                    break
                sx, sy = int(cx[idx]), int(cy[idx])
                if cl_vis[sy, sx]:
                    continue
                cl_vis[max(0, sy - 10):min(h, sy + 11), max(0, sx - 10):min(w, sx + 11)] = True
                vx, vy = float(tx_s[sy, sx]), float(ty_s[sy, sx])
                nrm = math.hypot(vx, vy)
                if nrm < 1e-4:
                    vx, vy = 1.0, 0.0
                else:
                    vx, vy = vx / nrm, vy / nrm
                hl = 2.6
                path = [
                    (float(np.clip(sx - vx * hl, 1.0, w - 2.0)), float(np.clip(sy - vy * hl, 1.0, h - 2.0))),
                    (float(sx), float(sy)),
                    (float(np.clip(sx + vx * hl, 1.0, w - 2.0)), float(np.clip(sy + vy * hl, 1.0, h - 2.0))),
                ]
                hex_col = _rgb_to_hex(ref_rgb[sy, sx])
                poses = tapered_stroke_poses(_resample_path_xy(path, min_points=5), duration_ms=34.0, p_peak=0.46, p_end=0.08)
                eng.apply({"op": "wipe", "brush": brush})
                eng.apply({"op": "load", "brush": brush, "color": hex_col, "amount": 0.94, "coat_fraction": 0.04})
                eng.apply({"op": "stroke", "brush": brush, "points": poses})
                cl_placed += 1
                placed += 1
                if telemetry:
                    telemetry.record_stroke(float(sx), float(sy), brush_width_px=brush_width_px)
                if on_stroke:
                    on_stroke(placed)
    return placed


def impasto_crest_pass(
    eng,
    ref_rgb: np.ndarray,
    edge_map: np.ndarray,
    tx: np.ndarray,
    ty: np.ndarray,
    impasto_mask: np.ndarray,
    tool: str = "knife_detail",
    blade_width_px: float = 10.0,
    n_rounds: int = 2,
    strokes_per_round: int = 90,
    min_len_px: float = 11.0,
    max_len_px: float = 62.0,
    step_px: float = 2.2,
    color_tol: float = 48.0,
    min_depth_um: float = 195.0,
    amount: float = 0.96,
    p_peak: float = 0.58,
    p_end: float = 0.14,
    stack_passes: int = 2,
    stack_offset_px: float = 0.85,
    stack_p_peak_scale: float = 0.68,
    coherence: np.ndarray | None = None,
    rng_seed: int = 962,
    telemetry: ActTelemetryRecorder | None = None,
    on_stroke=None,
    exclude_mask: np.ndarray | None = None,
) -> int:
    """Sculptural fat-over-lean palette-knife impasto ribbon tracer (Iter 79).

    Traces unbroken high-luminance impasto crests along the smooth structure tensor with
    1-px normal luminance-crest snapping and feathered lift-off, reliably building proud
    fat-over-lean relief (fat_over_lean_ratio >= 1.35) without rice-grain knife dabs or
    bristle comb-teeth artifacts.

    Positive exclude_mask pixels keep the knife away from delicate areas.
    This controls placement, not subsequent wet paint flow.
    """
    h, w = ref_rgb.shape[:2]
    blocked = None
    if exclude_mask is not None:
        from scipy.ndimage import distance_transform_edt

        protected = np.asarray(exclude_mask) > 0
        if protected.shape != (h, w):
            raise ValueError("exclude_mask must match the reference height and width")
        if protected.any():
            spec = eng.config["tools"][tool]
            # Circumscribe the rotating blade and allow for cell sampling at its edge.
            radius = math.hypot(spec["width"], spec["depth"]) / 2 + 2
            blocked = distance_transform_edt(~protected) <= radius
            impasto_mask = np.where(blocked, 0, impasto_mask)

    def crosses_protected(path):
        # Check whole segments after smoothing and again after each crown offset.
        if blocked is None:
            return False
        for (x, y), (u, v) in zip(path, path[1:]):
            steps = max(1, math.ceil(math.hypot(u - x, v - y)))
            for i in range(steps + 1):
                px = min(w - 1, max(0, int(x + (u - x) * i / steps)))
                py = min(h - 1, max(0, int(y + (v - y) * i / steps)))
                if blocked[py, px]:
                    return True
        return False

    mask_bool = impasto_mask > 0.30
    if not mask_bool.any():
        return 0
    lum = (0.299 * ref_rgb[..., 0] + 0.587 * ref_rgb[..., 1] + 0.114 * ref_rgb[..., 2]).astype(np.float32)
    mask_lum_p45 = float(np.percentile(lum[mask_bool], 45))
    coh_map = coherence if coherence is not None else compute_structure_coherence(ref_rgb)
    _, tx_s, ty_s = compute_edge_and_tangents(ref_rgb, sigma_grad=1.8, sigma_tensor=5.0)
    rng = np.random.default_rng(rng_seed)
    max_steps_half = max(3, int(round((max_len_px * 0.5) / max(1.0, step_px))))
    placed = 0

    for _rnd in range(max(1, int(n_rounds))):
        cur = _current_albedo(eng, w, h)
        dep = _current_depth_um(eng, w, h)
        perr = _perceptual_color_dist(cur, ref_rgb)
        depth_def = np.clip((float(min_depth_um) - dep) / max(1.0, float(min_depth_um)), 0.0, 1.0)
        score_map = (depth_def * 1.45 + (perr / (float(np.percentile(perr[mask_bool], 90)) + 1e-4)) * 0.65) * impasto_mask
        cand = mask_bool & ((depth_def > 0.12) | (perr > 12.0))
        ys, xs = np.where(cand)
        if len(xs) == 0:
            break
        order = np.argsort(score_map[ys, xs])[::-1]
        visited = np.zeros((h, w), dtype=bool)
        rnd_placed = 0
        crown_queue: list[tuple[list[tuple[float, float]], np.ndarray, float]] = []

        for idx in order:
            if rnd_placed >= strokes_per_round:
                break
            sx, sy = int(xs[idx]), int(ys[idx])
            if visited[sy, sx]:
                continue
            seed_col = ref_rgb[sy, sx]
            pts_fwd: list[tuple[float, float]] = [(float(sx), float(sy))]
            pts_bwd: list[tuple[float, float]] = []

            for direction, bucket in ((1.0, pts_fwd), (-1.0, pts_bwd)):
                px, py = float(sx), float(sy)
                vx, vy = float(tx_s[sy, sx]) * direction, float(ty_s[sy, sx]) * direction
                nrm0 = math.hypot(vx, vy)
                if nrm0 < 1e-4:
                    vx, vy = direction, 0.0
                else:
                    vx, vy = vx / nrm0, vy / nrm0
                for _ in range(max_steps_half):
                    nx_f = px + vx * step_px
                    ny_f = py + vy * step_px
                    if not (2.0 <= nx_f < w - 2.0 and 2.0 <= ny_f < h - 2.0):
                        break
                    # Snap 1-px normal toward highest luminance crest inside impasto_mask
                    best_x, best_y, best_l = nx_f, ny_f, float(lum[int(ny_f), int(nx_f)])
                    perp_x, perp_y = -vy, vx
                    for off in (-1.0, 1.0):
                        cx_f = nx_f + perp_x * off
                        cy_f = ny_f + perp_y * off
                        if 2.0 <= cx_f < w - 2.0 and 2.0 <= cy_f < h - 2.0 and impasto_mask[int(cy_f), int(cx_f)] > 0.20:
                            cl = float(lum[int(cy_f), int(cx_f)])
                            if cl > best_l:
                                best_l, best_x, best_y = cl, cx_f, cy_f
                    ix, iy = int(best_x), int(best_y)
                    if impasto_mask[iy, ix] < 0.18:
                        break
                    if float(np.linalg.norm(ref_rgb[iy, ix] - seed_col)) > float(color_tol):
                        break
                    bucket.append((best_x, best_y))
                    px, py = best_x, best_y
                    tvx, tvy = float(tx_s[iy, ix]), float(ty_s[iy, ix])
                    if vx * tvx + vy * tvy < 0.0:
                        tvx, tvy = -tvx, -tvy
                    dx = 0.68 * vx + 0.32 * tvx
                    dy = 0.68 * vy + 0.32 * tvy
                    dn = math.hypot(dx, dy)
                    if dn > 1e-5:
                        vx, vy = dx / dn, dy / dn

            path = list(reversed(pts_bwd)) + pts_fwd
            arc_len = sum(
                math.hypot(path[i + 1][0] - path[i][0], path[i + 1][1] - path[i][1])
                for i in range(len(path) - 1)
            )
            if arc_len < float(min_len_px) or len(path) < 3:
                visited[max(0, sy - 3):min(h, sy + 4), max(0, sx - 3):min(w, sx + 4)] = True
                continue
            rad_v = max(2, int(round(blade_width_px * 0.28)))
            for px, py in path:
                ix, iy = int(px), int(py)
                visited[max(0, iy - rad_v):min(h, iy + rad_v + 1), max(0, ix - rad_v):min(w, ix + rad_v + 1)] = True

            cols = np.array([ref_rgb[int(py), int(px)] for px, py in path], dtype=np.float32)
            target_col = np.median(cols, axis=0)
            hex_col = _rgb_to_hex(target_col)
            eff_dur = max(62.0, arc_len * 3.5)
            smooth_path = _smooth_and_clamp_path(path, max_turn_rad=0.28, smooth_iters=2, min_chord_ratio=0.56)
            if smooth_path is None:
                continue
            pose_path = _resample_path_xy(smooth_path, min_points=7)
            if crosses_protected(pose_path):
                continue
            poses = tapered_stroke_poses(
                pose_path, duration_ms=eff_dur, p_peak=p_peak, p_end=max(0.15, p_end), taper_exp=1.30,
                ferrule_twist_deg=float(rng.uniform(-3.0, 3.0)),
            )
            eng.apply({"op": "wipe", "tool": tool, "fraction": 1.0})
            eng.apply({"op": "load", "tool": tool, "color": hex_col, "amount": amount})
            eng.apply({"op": "stroke", "tool": tool, "points": poses})
            rnd_placed += 1
            placed += 1
            crest_lum = float(0.299 * target_col[0] + 0.587 * target_col[1] + 0.114 * target_col[2])
            if int(stack_passes) >= 2 and crest_lum >= mask_lum_p45:
                crown_queue.append((pose_path, target_col, eff_dur))
            if telemetry:
                telemetry.record_stroke(float(sx), float(sy), brush_width_px=blade_width_px)
            if on_stroke:
                on_stroke(placed)

        # Iter 83: Two-phase tack-and-crown sculptural knife stacking
        if int(stack_passes) >= 2 and crown_queue:
            for sp in range(1, int(stack_passes)):
                if hasattr(eng, "fold_pass_into_exposed"):
                    eng.fold_pass_into_exposed()
                sign = 1.0 if (sp % 2 == 1) else -1.0
                off_px = float(stack_offset_px) * sign * (0.75 + 0.25 * sp)
                for pose_path, target_col, eff_dur in crown_queue:
                    shifted_xy: list[tuple[float, float]] = []
                    for pi, (x0, y0) in enumerate(pose_path):
                        if pi + 1 < len(pose_path):
                            txi = pose_path[pi + 1][0] - x0
                            tyi = pose_path[pi + 1][1] - y0
                        else:
                            txi = x0 - pose_path[pi - 1][0]
                            tyi = y0 - pose_path[pi - 1][1]
                        tn = math.hypot(txi, tyi) + 1e-6
                        nx_p, ny_p = -tyi / tn, txi / tn
                        sx_p = min(w - 2.0, max(2.0, x0 + nx_p * off_px))
                        sy_p = min(h - 2.0, max(2.0, y0 + ny_p * off_px))
                        shifted_xy.append((sx_p, sy_p))
                    if crosses_protected(shifted_xy):
                        continue
                    crown_col = np.clip(target_col * (1.0 + 0.025 * sp), 0.0, 255.0)
                    crown_hex = _rgb_to_hex(crown_col)
                    crown_poses = tapered_stroke_poses(
                        shifted_xy, duration_ms=eff_dur * 0.92,
                        p_peak=p_peak * (float(stack_p_peak_scale) ** sp),
                        p_end=max(0.14, p_end), taper_exp=1.35,
                        ferrule_twist_deg=float(rng.uniform(-2.5, 2.5)),
                    )
                    eng.apply({"op": "wipe", "tool": tool, "fraction": 1.0})
                    eng.apply({"op": "load", "tool": tool, "color": crown_hex, "amount": min(1.0, amount)})
                    eng.apply({"op": "stroke", "tool": tool, "points": crown_poses})
                    placed += 1
                    if on_stroke:
                        on_stroke(placed)
    return placed
