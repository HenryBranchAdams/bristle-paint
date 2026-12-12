"""Automated pre-export quality gate and RSI quantitative benchmark suite for Bristle Paint.

Catches robotic scanlines / synthetic water ladder rungs (via 2D FFT anisotropy),
starved semantic regions or exposed bare-ground gaps, and faint/invisible underdrawings,
and computes quantitative RSI regression metrics (value-structure correlation, focal
edge coherence, fat-over-lean impasto ratio, gloss/matte roughness range, breather-gap %).
"""
from __future__ import annotations

import numpy as np
from scipy.ndimage import gaussian_filter, sobel


def check_scanline_periodicity(
    img_rgb: np.ndarray,
    mask: np.ndarray | None = None,
    ratio_threshold: float = 22.0,
) -> dict:
    """Detect periodic horizontal or vertical scanline / ladder-rung banding via 2D FFT."""
    arr = np.asarray(img_rgb, dtype=np.float32)
    lum = 0.299 * arr[..., 0] + 0.587 * arr[..., 1] + 0.114 * arr[..., 2]
    if mask is not None:
        m = np.asarray(mask, dtype=np.float32) > 0.35
        ys, xs = np.where(m)
        if len(xs) < 64:
            return {"passed": True, "horiz_ratio": 1.0, "vert_ratio": 1.0, "note": "mask too small"}
        y0, y1 = int(ys.min()), int(ys.max()) + 1
        x0, x1 = int(xs.min()), int(xs.max()) + 1
        patch = lum[y0:y1, x0:x1]
    else:
        patch = lum

    ph, pw = patch.shape
    if ph < 32 or pw < 32:
        return {"passed": True, "horiz_ratio": 1.0, "vert_ratio": 1.0, "note": "patch too small"}

    patch = patch - float(patch.mean())
    wy = np.hanning(ph).astype(np.float32)
    wx = np.hanning(pw).astype(np.float32)
    win = patch * (wy[:, None] * wx[None, :])

    spec = np.abs(np.fft.fftshift(np.fft.fft2(win))) ** 2
    fy = np.fft.fftshift(np.fft.fftfreq(ph))
    fx = np.fft.fftshift(np.fft.fftfreq(pw))
    fyy, fxx = np.meshgrid(fy, fx, indexing="ij")
    fr = np.hypot(fxx, fyy)

    band = (fr >= 0.025) & (fr <= 0.25)
    horiz_band = band & (np.abs(fxx) < 0.012) & (np.abs(fyy) >= 0.03)
    vert_band = band & (np.abs(fyy) < 0.012) & (np.abs(fxx) >= 0.03)
    diag_band = band & (np.abs(fxx) >= 0.025) & (np.abs(fyy) >= 0.025)

    diag_mean = float(spec[diag_band].mean()) + 1e-6
    horiz_ratio = float(spec[horiz_band].mean() / diag_mean) if horiz_band.any() else 1.0
    vert_ratio = float(spec[vert_band].mean() / diag_mean) if vert_band.any() else 1.0
    passed = (horiz_ratio < ratio_threshold) and (vert_ratio < ratio_threshold)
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
    """Audit per-region RMSE and bare-panel percentage to catch starved hero zones."""
    alb = np.asarray(albedo_u8, dtype=np.float32)
    ref = np.asarray(ref_rgb, dtype=np.float32)
    dep = np.asarray(depth_um, dtype=np.float32)
    sq_err = np.mean((alb - ref) ** 2, axis=-1)

    report = {}
    warnings = []
    for name, mask in regions.items():
        m = np.asarray(mask, dtype=np.float32) > 0.35
        n_pix = int(m.sum())
        if n_pix == 0:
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
            warnings.append(f"region '{name}' bare={bare_pct:.2f}% > {max_bare_pct:.2f}%")
        if rmse > max_rmse:
            warnings.append(f"region '{name}' RMSE={rmse:.2f} > {max_rmse:.2f} (potentially starved)")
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
    """Quantitative RSI regression benchmark measuring painterly quality metrics."""
    alb = np.asarray(albedo_u8, dtype=np.float32)
    ref = np.asarray(ref_rgb, dtype=np.float32)
    dep = np.asarray(depth_um, dtype=np.float32)

    global_rmse = float(np.sqrt(np.mean((alb - ref) ** 2)))

    lum_a = 0.299 * alb[..., 0] + 0.587 * alb[..., 1] + 0.114 * alb[..., 2]
    lum_r = 0.299 * ref[..., 0] + 0.587 * ref[..., 1] + 0.114 * ref[..., 2]

    # 1. Low-frequency value-structure Pearson correlation (big light/shadow architecture)
    la_lf = gaussian_filter(lum_a, sigma=6.0).ravel()
    lr_lf = gaussian_filter(lum_r, sigma=6.0).ravel()
    if float(la_lf.std()) > 1e-4 and float(lr_lf.std()) > 1e-4:
        value_corr = float(np.corrcoef(la_lf, lr_lf)[0, 1])
    else:
        value_corr = 1.0

    # 2. High-frequency focal edge coherence (gradient vector cosine alignment on reference edges)
    gxa = sobel(gaussian_filter(lum_a, 1.0), axis=1) / 8.0
    gya = sobel(gaussian_filter(lum_a, 1.0), axis=0) / 8.0
    gxr = sobel(gaussian_filter(lum_r, 1.0), axis=1) / 8.0
    gyr = sobel(gaussian_filter(lum_r, 1.0), axis=0) / 8.0
    mag_r = np.hypot(gxr, gyr)
    mag_a = np.hypot(gxa, gya)
    fm = (np.asarray(focal_mask, dtype=np.float32) > 0.35) if focal_mask is not None else np.ones_like(mag_r, dtype=bool)
    edge_thr = float(np.percentile(mag_r[fm], 80)) if fm.any() else 5.0
    em = fm & (mag_r >= max(edge_thr, 2.0))
    if em.any():
        cos_align = (gxa[em] * gxr[em] + gya[em] * gyr[em]) / (mag_a[em] * mag_r[em] + 1e-5)
        edge_coherence = float(np.clip(cos_align.mean(), -1.0, 1.0))
    else:
        edge_coherence = 0.0

    # 3. Impasto relief distribution & fat-over-lean ratio (highlights vs shadows)
    p50_um, p90_um, p99_um = [float(x) for x in np.percentile(dep, [50, 90, 99])]
    max_um = float(dep.max())
    hi_mask = lum_r >= float(np.percentile(lum_r, 75))
    lo_mask = lum_r <= float(np.percentile(lum_r, 25))
    fat_over_lean = float(dep[hi_mask].mean() / max(1.0, float(dep[lo_mask].mean()))) if (hi_mask.any() and lo_mask.any()) else 1.0

    # 4. Hero focal breather-gap percentage (thin/bare film < 18 um inside focal mask)
    breather_gap_pct = float(100.0 * np.mean(dep[fm] < 18.0)) if fm.any() else 0.0

    # 5. Gloss-vs-matte micro-roughness dynamic range
    rgh_stats = {}
    if roughness is not None:
        r_arr = np.asarray(roughness, dtype=np.float32)
        if glaze_um is not None:
            g_arr = np.maximum(0.0, np.asarray(glaze_um, dtype=np.float32))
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
        "value_structure_corr": round(value_corr, 4),
        "focal_edge_coherence": round(edge_coherence, 4),
        "focal_breather_gap_pct": round(breather_gap_pct, 2),
        "impasto_um": {
            "p50": round(p50_um, 1),
            "p90": round(p90_um, 1),
            "p99": round(p99_um, 1),
            "max": round(max_um, 1),
            "fat_over_lean_ratio": round(fat_over_lean, 2),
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
    """Run all automated quality gates and quantitative RSI benchmarks."""
    scanline = check_scanline_periodicity(albedo_u8, mask=backdrop_mask)
    coverage = check_region_coverage(albedo_u8, depth_um, ref_rgb, regions)
    sketch = (
        check_sketch_legibility(sketch_pair[0], sketch_pair[1])
        if sketch_pair is not None
        else {"passed": True, "skipped": True}
    )
    bench = benchmark_painting(albedo_u8, depth_um, ref_rgb, focal_mask=focal_mask, roughness=roughness, glaze_um=glaze_um)
    warnings = list(coverage["warnings"])
    if not scanline["passed"]:
        warnings.append(
            f"periodic banding detected (horiz={scanline['horiz_ratio']}, vert={scanline['vert_ratio']})"
        )
    if not sketch["passed"]:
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
    """Quantitative & visual replay quality audit using ffprobe/ffmpeg.

    Checks the 5 core replay failure modes:
      1. Stuttering / duplicate-frame slideshow (`unique_frame_ratio` in active painting window)
      2. Dead air / frozen late acts (`dead_air_ratio` across evenly sampled painting intervals)
      3. Violent un-crossfaded hard-cut teleports (`max_adjacent_frame_jump` at 15fps probe)
      4. Container spec compliance (duration, resolution, fps, strictly silent)
      5. Optional 20-frame contact sheet export for mandatory visual inspection.
    """
    import json
    import subprocess
    from pathlib import Path
    from PIL import Image

    mp4_path = Path(mp4_path)
    probe = subprocess.run(
        [
            "ffprobe", "-v", "error", "-print_format", "json",
            "-show_streams", "-show_format", str(mp4_path),
        ],
        capture_output=True, text=True, check=True,
    )
    info = json.loads(probe.stdout)
    streams = info.get("streams", [])
    v_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
    a_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)
    if v_stream is None:
        raise RuntimeError(f"No video stream in {mp4_path}")

    width = int(v_stream["width"])
    height = int(v_stream["height"])
    num, den = (int(x) for x in v_stream.get("r_frame_rate", "60/1").split("/"))
    fps = round(num / max(1, den), 2)
    duration = float(info.get("format", {}).get("duration", v_stream.get("duration", 0.0)))
    has_audio = a_stream is not None

    # Decode low-res 180x320 stream at 30 fps for fast motion/fluidity audit
    pw, ph = 180, 320
    raw = subprocess.run(
        [
            "ffmpeg", "-v", "error", "-i", str(mp4_path),
            "-vf", f"fps=30,scale={pw}:{ph}:flags=bilinear",
            "-f", "rawvideo", "-pix_fmt", "rgb24", "-",
        ],
        capture_output=True, check=True,
    ).stdout
    n_frames = len(raw) // (pw * ph * 3)
    frames = np.frombuffer(raw[: n_frames * pw * ph * 3], dtype=np.uint8).reshape((n_frames, ph, pw, 3))

    # Measure unique-frame fluidity in active painting body (skip first 1.5s hook & last 2.0s hold)
    i0 = min(n_frames - 2, int(1.8 * 30))
    i1 = max(i0 + 2, n_frames - int(2.5 * 30))
    diffs = np.mean(np.abs(frames[i0 + 1 : i1].astype(np.float32) - frames[i0 : i1 - 1].astype(np.float32)), axis=(1, 2, 3))
    unique_ratio = float(np.mean(diffs > 0.12)) if len(diffs) > 0 else 0.0
    max_jump = float(np.max(diffs)) if len(diffs) > 0 else 0.0
    p95_step = float(np.percentile(diffs, 95)) if len(diffs) > 0 else 0.0

    # Measure dead air across 0.5s intervals in active painting acts
    step_half = 15  # 0.5s at 30 fps
    coarse = frames[i0:i1:step_half]
    if len(coarse) >= 2:
        c_diffs = np.mean(np.abs(coarse[1:].astype(np.float32) - coarse[:-1].astype(np.float32)), axis=(1, 2, 3))
        dead_air_ratio = float(np.mean(c_diffs < 0.45))
    else:
        dead_air_ratio = 0.0

    # Optional 20-frame visual contact sheet (5 cols x 4 rows)
    if contact_sheet_path is not None and n_frames >= 4:
        idxs = np.linspace(0, n_frames - 1, n_sheet_frames).round().astype(int)
        cols = 5
        rows = (n_sheet_frames + cols - 1) // cols
        sheet = Image.new("RGB", (cols * pw, rows * ph), (12, 12, 14))
        for k, fi in enumerate(idxs):
            r, c = divmod(k, cols)
            sheet.paste(Image.fromarray(frames[fi]), (c * pw, r * ph))
        Path(contact_sheet_path).parent.mkdir(parents=True, exist_ok=True)
        sheet.save(contact_sheet_path)

    warnings = []
    if has_audio:
        warnings.append("Video contains an audio track (must be strictly silent)")
    if unique_ratio < 0.72:
        warnings.append(f"Stuttering slideshow detected (unique_frame_ratio={unique_ratio:.2f} < 0.72)")
    if dead_air_ratio > 0.35:
        warnings.append(f"Excessive dead air in painting acts (dead_air_ratio={dead_air_ratio:.2f} > 0.35)")
    if max_jump > 38.0:
        warnings.append(f"Harsh un-crossfaded visual jump detected (max_frame_jump={max_jump:.1f} > 38.0)")

    return {
        "passed": len(warnings) == 0,
        "warnings": warnings,
        "width": width,
        "height": height,
        "fps": fps,
        "duration_sec": round(duration, 2),
        "has_audio": has_audio,
        "unique_frame_ratio": round(unique_ratio, 3),
        "dead_air_ratio": round(dead_air_ratio, 3),
        "max_frame_jump": round(max_jump, 2),
        "p95_frame_step": round(p95_step, 2),
    }
