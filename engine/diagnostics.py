"""Measurements for controlled comparisons. None of these establishes artistic quality."""
from __future__ import annotations

from pathlib import Path

import numpy as np
from scipy.ndimage import gaussian_filter, sobel

from finite_film import depth_in_micrometres


def paint_depth_um(eng) -> np.ndarray:
    """Measure paint alone. The top surface also includes the texture of bare canvas."""
    scale = depth_in_micrometres(eng.config["canvas"].get("ground_map", {}),
                                 eng.config.get("charge_calibration", {}))
    amount = np.asarray(eng.surface("amount"), dtype=np.float32).reshape(eng.height, eng.width)
    return amount * scale


def _field(value: np.ndarray, shape: tuple[int, ...], name: str) -> np.ndarray:
    field = np.asarray(value, dtype=np.float32)
    if field.shape != shape or not field.size or not np.isfinite(field).all():
        raise ValueError(f"{name} needs finite samples of shape {shape}")
    return field


def _repeats(rows: np.ndarray, selected: np.ndarray) -> bool:
    # A lone edge is directional too. Look for at least three cycles in
    # the changes between adjacent rows, ignoring edges of the mask.
    delta = np.diff(rows, axis=0) * (selected[1:] & selected[:-1])
    profile = delta.mean(axis=1)
    power = abs(np.fft.rfft(profile * np.hanning(len(profile)))) ** 2
    return bool(power[3:].max(initial=0) > .25 * power.sum())


def check_scanline_periodicity(
    img_rgb: np.ndarray,
    mask: np.ndarray | None = None,
    ratio_threshold: float = 22.0,
) -> dict:
    """Detect periodic horizontal or vertical scanline / ladder-rung banding via 2D FFT."""
    h, w = img_rgb.shape[:2]
    arr = _field(img_rgb, (h, w, 3), "image")
    lum = 0.299 * arr[..., 0] + 0.587 * arr[..., 1] + 0.114 * arr[..., 2]
    selected = np.ones((h, w), bool) if mask is None else _field(mask, (h, w), "mask") > .35
    ys = np.flatnonzero(selected.any(axis=1))
    xs = np.flatnonzero(selected.any(axis=0))
    if selected.sum() < 64 or np.ptp(ys) < 31 or np.ptp(xs) < 31:
        return {"passed": None, "note": "insufficient area to measure repetition"}
    box = np.s_[ys[0]:ys[-1]+1, xs[0]:xs[-1]+1]
    selected = selected[box]
    patch = lum[box]
    ph, pw = patch.shape
    patch = np.where(selected, patch - patch[selected].mean(), 0.)
    wy = np.hanning(ph).astype(np.float32)
    wx = np.hanning(pw).astype(np.float32)
    win = patch * (wy[:, None] * wx[None, :])

    spec = np.abs(np.fft.fftshift(np.fft.fft2(win))) ** 2
    fy = np.fft.fftshift(np.fft.fftfreq(ph))
    fx = np.fft.fftshift(np.fft.fftfreq(pw))
    fyy, fxx = fy[:, None], fx[None, :]
    fr = np.hypot(fxx, fyy)

    band = (fr >= 0.025) & (fr <= 0.25)
    horiz_band = band & (np.abs(fxx) < 0.012) & (np.abs(fyy) >= 0.03)
    vert_band = band & (np.abs(fyy) < 0.012) & (np.abs(fxx) >= 0.03)
    diag_band = band & (np.abs(fxx) >= 0.025) & (np.abs(fyy) >= 0.025)

    diag_mean = float(spec[diag_band].mean()) + 1e-6
    horiz_ratio = float(spec[horiz_band].mean() / diag_mean) if horiz_band.any() else 1.0
    vert_ratio = float(spec[vert_band].mean() / diag_mean) if vert_band.any() else 1.0
    passed = not ((horiz_ratio >= ratio_threshold and _repeats(patch, selected))
                  or (vert_ratio >= ratio_threshold and _repeats(patch.T, selected.T)))
    return {
        "passed": passed,
        "horiz_ratio": round(horiz_ratio, 3),
        "vert_ratio": round(vert_ratio, 3),
        "threshold": ratio_threshold,
    }


def check_region_coverage(
    albedo_u8: np.ndarray,
    depth_um: np.ndarray,
    ref_rgb: np.ndarray,
    regions: dict[str, np.ndarray],
    max_bare_pct: float = 1.5,
    max_rmse: float = 30.0,
) -> dict:
    """Compare reference colors and report how much paint is below 1 and 18 µm."""
    h, w = albedo_u8.shape[:2]
    alb = _field(albedo_u8, (h, w, 3), "paint")
    ref = _field(ref_rgb, alb.shape, "reference")
    dep = _field(depth_um, (h, w), "depth")
    sq_err = np.mean((alb - ref) ** 2, axis=-1)

    report = {}
    warnings = [] if regions else ["no regions supplied"]
    for name, mask in regions.items():
        m = _field(mask, dep.shape, name) > 0.35
        n_pix = int(m.sum())
        if n_pix == 0:
            report[name] = {"pixels": 0, "passed": False}
            warnings.append(f"region '{name}' is empty")
            continue
        rmse = float(np.sqrt(sq_err[m].mean()))
        bare_pct = float(100.0 * np.mean(dep[m] < 1.0))
        thin_pct = float(100.0 * np.mean(dep[m] < 18.0))
        ok = (bare_pct <= max_bare_pct) and (rmse <= max_rmse)
        report[name] = {
            "pixels": n_pix,
            "rmse": round(rmse, 2),
            "bare_pct": round(bare_pct, 2),
            "thin_gap_pct": round(thin_pct, 2),
            "passed": ok,
        }
        if bare_pct > max_bare_pct:
            warnings.append(f"region '{name}' below 1 µm={bare_pct:.2f}% > {max_bare_pct:.2f}%")
        if rmse > max_rmse:
            warnings.append(f"region '{name}' color RMSE={rmse:.2f} > {max_rmse:.2f}")
    return {"passed": len(warnings) == 0, "regions": report, "warnings": warnings}


def check_sketch_legibility(
    sketch_rgb: np.ndarray,
    base_rgb: np.ndarray,
    min_changed_pct: float = 0.6,
    min_p95_delta: float = 20.0,
) -> dict:
    """Verify Act 1 underdrawing is clearly legible against the imprimatura panel."""
    diff = np.linalg.norm(
        np.asarray(sketch_rgb, dtype=np.float32) - np.asarray(base_rgb, dtype=np.float32),
        axis=-1,
    )
    changed_pct = float(100.0 * np.mean(diff > 14.0))
    nonzero = diff[diff > 6.0]
    p95_delta = float(np.percentile(nonzero, 95)) if len(nonzero) > 0 else 0.0
    passed = (changed_pct >= min_changed_pct) and (p95_delta >= min_p95_delta)
    return {
        "passed": passed,
        "changed_pct": round(changed_pct, 2),
        "p95_delta": round(p95_delta, 1),
    }


def benchmark_painting(
    albedo_u8: np.ndarray,
    depth_um: np.ndarray,
    ref_rgb: np.ndarray,
    focal_mask: np.ndarray | None = None,
    roughness: np.ndarray | None = None,
    glaze_um: np.ndarray | None = None,
) -> dict:
    """Compare color, structure and paint thickness to a particular reference."""
    h, w = albedo_u8.shape[:2]
    alb = _field(albedo_u8, (h, w, 3), "paint")
    ref = _field(ref_rgb, alb.shape, "reference")
    dep = _field(depth_um, (h, w), "depth")

    global_rmse = float(np.sqrt(np.mean((alb - ref) ** 2)))

    lum_a = 0.299 * alb[..., 0] + 0.587 * alb[..., 1] + 0.114 * alb[..., 2]
    lum_r = 0.299 * ref[..., 0] + 0.587 * ref[..., 1] + 0.114 * ref[..., 2]

    # 1. Low-frequency value-structure Pearson correlation (big light/shadow architecture)
    la_lf = gaussian_filter(lum_a, sigma=6.0).ravel()
    lr_lf = gaussian_filter(lum_r, sigma=6.0).ravel()
    value_corr = None
    if float(la_lf.std()) > 1e-4 and float(lr_lf.std()) > 1e-4:
        value_corr = round(float(np.corrcoef(la_lf, lr_lf)[0, 1]), 4)

    # 2. High-frequency focal edge coherence (gradient vector cosine alignment on reference edges)
    def gradients(lum: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        smooth = gaussian_filter(lum, 1.0)
        return sobel(smooth, axis=1) / 8.0, sobel(smooth, axis=0) / 8.0

    gxa, gya = gradients(lum_a)
    gxr, gyr = gradients(lum_r)
    mag_r = np.hypot(gxr, gyr)
    mag_a = np.hypot(gxa, gya)
    fm = (_field(focal_mask, dep.shape, "focal mask") > 0.35) if focal_mask is not None else np.ones_like(mag_r, dtype=bool)
    if not fm.any():
        raise ValueError("focal mask is empty")
    edge_thr = float(np.percentile(mag_r[fm], 80))
    em = fm & (mag_r >= max(edge_thr, 2.0))
    if em.any():
        cos_align = (gxa[em] * gxr[em] + gya[em] * gyr[em]) / (mag_a[em] * mag_r[em] + 1e-5)
        edge_coherence = round(float(np.clip(cos_align.mean(), -1.0, 1.0)), 4)
    else:
        edge_coherence = None

    # Compare film thickness in light and dark regions. This cannot measure oil content.
    p50_um, p90_um, p99_um = [float(x) for x in np.percentile(dep, [50, 90, 99])]
    max_um = float(np.max(dep))
    dark, light = np.percentile(lum_r, [25, 75])
    shadow_depth = float(dep[lum_r <= dark].mean())
    depth_ratio = None
    if light > dark and shadow_depth > 0:
        depth_ratio = round(float(dep[lum_r >= light].mean()) / shadow_depth, 2)
    breather_gap_pct = float(100.0 * np.mean(dep[fm] < 18.0))

    # 5. Gloss-vs-matte micro-roughness dynamic range
    rgh_stats = {}
    if roughness is not None:
        r_arr = _field(roughness, dep.shape, "roughness")
        if glaze_um is not None:
            g_arr = np.maximum(0.0, _field(glaze_um, dep.shape, "glaze"))
            g_blend = 1.0 - np.exp(-g_arr / 18.0)
            r_arr = np.clip(r_arr * (1.0 - g_blend) + 0.05 * g_blend, 0.05, 0.55)
        p10_r, p50_r, p90_r = [float(x) for x in np.percentile(r_arr, [10, 50, 90])]
        rgh_stats = {
            "p10": round(p10_r, 3),
            "p50": round(p50_r, 3),
            "p90": round(p90_r, 3),
            "dynamic_range": round(p90_r - p10_r, 3),
        }

    return {
        "global_rmse": round(global_rmse, 2),
        "value_structure_corr": value_corr,
        "focal_edge_coherence": edge_coherence,
        "focal_breather_gap_pct": round(breather_gap_pct, 2),
        "impasto_um": {
            "p50": round(p50_um, 1),
            "p90": round(p90_um, 1),
            "p99": round(p99_um, 1),
            "max": round(max_um, 1),
            "highlight_to_shadow_depth_ratio": depth_ratio,
        },
        "roughness": rgh_stats,
    }


def audit_painting(
    albedo_u8: np.ndarray,
    depth_um: np.ndarray,
    ref_rgb: np.ndarray,
    regions: dict[str, np.ndarray],
    backdrop_mask: np.ndarray | None = None,
    sketch_pair: tuple[np.ndarray, np.ndarray] | None = None,
    focal_mask: np.ndarray | None = None,
    roughness: np.ndarray | None = None,
    glaze_um: np.ndarray | None = None,
) -> dict:
    """Check a reference-matching study for coverage, contrast and repetition."""
    scanline = check_scanline_periodicity(albedo_u8, mask=backdrop_mask)
    coverage = check_region_coverage(albedo_u8, depth_um, ref_rgb, regions)
    sketch = (
        check_sketch_legibility(sketch_pair[0], sketch_pair[1])
        if sketch_pair is not None
        else {"passed": None, "skipped": True}
    )
    bench = benchmark_painting(albedo_u8, depth_um, ref_rgb, focal_mask=focal_mask, roughness=roughness, glaze_um=glaze_um)
    warnings = list(coverage["warnings"])
    if scanline["passed"] is None:
        warnings.append(scanline["note"])
    elif not scanline["passed"]:
        warnings.append(
            f"periodic banding detected (horiz={scanline['horiz_ratio']}, vert={scanline['vert_ratio']})"
        )
    if sketch["passed"] is False:
        warnings.append(
            f"Act 1 sketch too faint (changed={sketch.get('changed_pct')}%, p95_delta={sketch.get('p95_delta')})"
        )
    return {
        "passed": len(warnings) == 0,
        "warnings": warnings,
        "scanline": scanline,
        "coverage": coverage,
        "sketch": sketch,
        "benchmark": bench,
    }


def audit_replay_video(
    mp4_path: str | Path,
    contact_sheet_path: str | Path | None = None,
    n_sheet_frames: int = 20,
) -> dict:
    """Check motion throughout a decoded clip. Sound and framing are creative choices."""
    import json
    import subprocess
    from fractions import Fraction
    from PIL import Image

    if contact_sheet_path is not None and n_sheet_frames < 1:
        raise ValueError("a contact sheet needs at least one frame")
    probe = subprocess.check_output([
        "ffprobe", "-v", "error", "-of", "json", "-show_streams", "-show_format", str(mp4_path),
    ])
    info = json.loads(probe)
    streams = info.get("streams", [])
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    if video is None:
        raise ValueError(f"No video stream in {mp4_path}")
    width, height = int(video["width"]), int(video["height"])
    rate = video.get("avg_frame_rate")
    fps = float(Fraction(rate if rate and rate != "0/0" else video["r_frame_rate"]))
    duration = float(video.get("duration", info.get("format", {}).get("duration", 0)))
    scale = min(1., 320 / max(width, height))
    w, h = max(1, round(width * scale)), max(1, round(height * scale))
    sheet = None
    if contact_sheet_path is not None:
        count = max(1, int(video.get("nb_frames", round(fps * duration))))
        samples = min(count, n_sheet_frames)
        positions = np.linspace(0, count - 1, samples).round().astype(int)
        cols = min(5, samples)
        sheet = Image.new("RGB", (cols * w, ((samples + cols - 1) // cols) * h))
        cell = 0

    # Preserve the encoded cadence. Resampling to 30 fps manufactures duplicates
    # for slow clips and hides dropped frames in fast ones.
    cmd = ["ffmpeg", "-v", "error", "-i", str(mp4_path), "-map", "0:v:0",
           "-vf", f"scale={w}:{h}:flags=bilinear", "-fps_mode", "passthrough",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    previous = anchor = None
    half_second = max(1, round(fps / 2))
    # A few bristles can move clearly while the canvas-wide mean barely changes.
    # Count a local signal only when several pixels move beyond codec noise.
    def change(a: np.ndarray, b: np.ndarray) -> tuple[float, bool]:
        delta = np.abs(a - b)
        return float(delta.mean()), bool(np.count_nonzero(delta > 12) >= 12)

    steps, coarse = [], []
    n = 0
    with subprocess.Popen(cmd, stdout=subprocess.PIPE) as proc:
        assert proc.stdout is not None
        while raw := proc.stdout.read(h * w * 3):
            frame = np.frombuffer(raw, np.uint8).astype(np.int16)
            if previous is not None:
                steps.append(change(frame, previous))
            if n % half_second == 0:
                if anchor is not None:
                    coarse.append(change(frame, anchor))
                anchor = frame
            if sheet is not None and cell < len(positions) and n == positions[cell]:
                row, col = divmod(cell, cols)
                sheet.paste(Image.frombytes("RGB", (w, h), raw), (col * w, row * h))
                cell += 1
            previous = frame
            n += 1
    if proc.returncode:
        raise subprocess.CalledProcessError(proc.returncode, cmd)
    if n == 0:
        raise ValueError("no video frames decoded")
    if sheet is not None and contact_sheet_path is not None:
        Path(contact_sheet_path).parent.mkdir(parents=True, exist_ok=True)
        sheet.save(contact_sheet_path)

    diffs = [mean for mean, _ in steps]
    unique_ratio = sum(mean > .12 or local for mean, local in steps) / max(1, len(steps))
    dead_air_ratio = sum(mean < .45 and not local for mean, local in coarse) / max(1, len(coarse))
    max_jump = max(diffs, default=0.)
    warnings = []
    if unique_ratio < .72:
        warnings.append(f"Only {unique_ratio:.0%} of adjacent frames visibly change")
    if dead_air_ratio > .35:
        warnings.append(f"Little change across {dead_air_ratio:.0%} of half-second intervals")
    if max_jump > 38:
        warnings.append(f"Large change between adjacent frames ({max_jump:.1f} out of 255)")
    return {
        "passed": not warnings, "warnings": warnings,
        "width": width, "height": height, "fps": round(fps, 2), "frames_checked": n,
        "duration_sec": round(duration, 2),
        "has_audio": any(s.get("codec_type") == "audio" for s in streams),
        "unique_frame_ratio": round(unique_ratio, 3),
        "dead_air_ratio": round(dead_air_ratio, 3),
        "max_frame_jump": round(max_jump, 2),
        "p95_frame_step": round(float(np.percentile(diffs, 95)), 2) if diffs else 0.,
    }
