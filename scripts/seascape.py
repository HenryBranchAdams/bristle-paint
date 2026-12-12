"""Shared motifs and matched comparisons for the breaker and lighthouse studies."""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
from time import perf_counter

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import distance_transform_edt, gaussian_filter1d

from study import albedo_rgb, panel, save_crop
from diagnostics import check_scanline_periodicity
from engine import Engine
from oil_optics import GGXPanelRelighter
from planner import (
    PlannerResolution, atmospheric_crossgrain_pass, connected_ribbon_fill_pass,
    polygonal_oil_plane_pass, tapered_stroke_poses,
)


def breaking_water_pass(
    eng, center_xy, width_px, reflected_colors, *,
    water_color="#194456", foam_color="#b5dbcb", rng_seed=96,
    on_stroke=None, impact_left=False, reflection_slope=None,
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

    def record(label):
        nonlocal count
        count += 1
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
                ripples.append((left, right, y, bottom, color, seed, reflection_slope))
                continue
            path = center + width_px * np.array([
                (left, y), (right, y), (right + lean, bottom),
                (left + lean, bottom + .012),
            ])
            if eng.polygonal_oil_plane(
                path, color, depth_um=23 * (1 - .84*y), opacity=.58 * (1 - y),
                edge_feather_px=max(.5, width_px * .045), seed=seed,
            ):
                record("reflection")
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
            record(label)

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
    for left, right, top, bottom, color, seed, current in ripples:
        local = np.random.default_rng(seed)
        # Long pulled points follow the current. Shorter return strokes
        # leave wedges of the underlying water visible between them.
        for j in range(3):
            mid = (left + right)/2 + local.uniform(-.38, .38)*(right-left)
            span = min(.4, right-left)*local.uniform(.32, .92)
            thickness = (bottom-top)*local.uniform(.22, .67)
            slope = current + local.uniform(-.16, .16)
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
                record("reflection")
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
        if on_segment:
            on_segment(width, angle, generation)
    return placed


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
        idx = min(sample_count - 1, int(round(float(position) * (sample_count - 1))))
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
        if on_stroke:
            on_stroke(placed)
    return placed


FOAM_COLORS = ("#4e9293", "#80b9ae", "#bddecb", "#fff1c8", "#ffe7ba")
ROOTS = (((118., 18.), (193., 342.)), ((302., -22.), (281., 381.)), ((492., 44.), (408., 437.)))


def lip(t):
    angle = -1.22 + 4.98 * t
    radius = 212 - 152 * t
    return 245 + radius * np.cos(angle), 506 - radius * np.sin(angle)


def sea(eng, scale):
    rng = np.random.default_rng(890)
    rand = rng.uniform

    def drag(points, color, width, depth=32, opacity=.87):
        eng.broad_wash_stroke(np.asarray(points) * scale, '#' + color,
                              width_px=max(1, width * scale), depth_um=depth,
                              opacity=opacity, bristle_rib_strength=.24,
                              seed=int(rng.integers(1000000)))

    # Broken banks of storm cloud, ochre light under the squall.
    for y, color in zip(range(-20, 481, 50), (
        '10182b', '14243a', '213349', '344858', '576774', '87847d',
        'd39c69', 'f7be78', 'd78250', '4d5160', '273844',
    )):
        drag([(-310, y+42), (180, y-9), (810, y+8)], color, 240)
    for _ in range(165):
        x, y = rand(-100, 620), rand(-30, 333)
        length = rand(30, 300)
        drag([(x-length, y+34), (x, y), (x+length, y+rand(-14, 10))],
             rng.choice(['202a3b', '263345', '5e646b', 'aaa199'] if y < 230
                        else ['ffce86', 'be8263', '414358']), rand(6, 100), 35, rand(.14, .58))
    for y in range(420, 1100, 40):
        drag([(-250, y+68), (260, y), (800, y-38)], '0b2937', 220)
    # Follow the water up the back, turn under the lip, lose light in the barrel.
    for i in range(145):
        u = i / 144
        x, y = lip(.22 + .40*u)
        drag([(640, 690-190*u), (480-85*u, 540-74*u), (x+58, y+22), (x-90, y-39)],
             rng.choice(['0a3944', '105561', '246d71', '408780']), rand(15, 90), 42, .42)
    for _ in range(210):
        u = rand(.18, 1.04)
        offset = rand(-72, 44)
        path = [lip(t) for t in np.linspace(u-.17, u+.05, 18)]
        drag([(x+offset*.26, y+offset) for x, y in path],
             rng.choice(['258589', '5fb4a3', 'afd4ba', '116073', '102f3d']),
             rand(2, 26), 50, rand(.22, .76))
    for _ in range(480):
        x, y = rand(-50, 600), rand(610, 1000)
        y -= 62*np.sin(x/81 + y/65)
        length = rand(14, 138)
        drag([(x-length, y+rand(-6, 26)), (x, y), (x+length, y-rand(2, 49))],
             rng.choice(['0a1929', '102937', '17384c', '2b5963', '45878b', '679f99']),
             rand(3, 44), 52, rand(.35, .95))
    for _ in range(180):
        x = rand(-60, 540)
        y = 752 - x*.22 + 21*np.sin(x*.026) + rng.normal(0, 22)
        drag([(x-46, y+20), (x, y), (x+rand(9, 91), y-rand(2, 17))],
             rng.choice(['95baba', 'cce0d3', 'f4d9ab', '499094']), rand(1, 12), 83, .84)
    for _ in range(275):
        u = rand(.02, .88)
        inset = rand(.44, .93)
        x, y = lip(np.linspace(u, u+.11, 12))
        points = np.column_stack((260+(x-260)*inset, 546+(y-546)*inset))
        drag(points, rng.choice(['103444', '0a2637', '166064', '267274']),
             rand(4, 32), 52, rand(.2, .62))
    for _ in range(110):
        x, y = lip(rand(.37, .82))
        drag([(x+14, y+21), (x-9, y-rand(2, 42)), (x-rand(24, 120), y-rand(18, 88))],
             rng.choice(['f9d9a8', 'd4e5da', '92c5be']), rand(1, 9), 75, .7)


def constant_foam(eng, scale) -> int:
    rng = np.random.default_rng(891)
    for i in range(540):
        t = rng.uniform(.01, 1)
        x, y = lip(t)
        a = -1.22 + 4.98*t
        normal = np.array([np.cos(a), -np.sin(a)])
        tangent = np.array([normal[1], -normal[0]])
        origin = np.array([x, y]) + normal*rng.normal(0, 13)
        size = rng.uniform(4, 23)
        points = [origin - tangent*size, origin + normal*rng.uniform(-5, 8),
                  origin + tangent*size + [-size*.4, size*(2*t-1)]]
        color = rng.choice(FOAM_COLORS)
        eng.broad_wash_stroke(np.asarray(points)*scale, color,
                              width_px=scale*rng.uniform(2, 15), depth_um=115,
                              opacity=.81, bristle_rib_strength=.16, seed=i)
    return 540


def sky(eng: Engine, res: PlannerResolution) -> int:
    mask = np.zeros((res.height, res.width), dtype=np.float32)
    margin = res.step(24)
    mask[margin:res.step(405), margin:-margin] = 1
    return atmospheric_crossgrain_pass(
        eng, albedo_rgb(eng), mask, n_strokes=72, base_width_px=res.px(34),
        length_range=(res.px(78), res.px(178)), cross_angle_deg=(9, 29),
        depth_um=24, opacity=.14, mop_strength=.25, rng_seed=911,
    )


def crest_path(res: PlannerResolution) -> tuple[np.ndarray, np.ndarray]:
    path = np.column_stack(lip(np.linspace(0, 1, 500))) * res.scale
    line = Image.new("L", (res.width, res.height))
    ImageDraw.Draw(line).line(list(map(tuple, path)), fill=1, width=1)
    return path, distance_transform_edt(np.asarray(line) == 0) / res.scale


def crest_reference(before: np.ndarray, distance: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    mask = distance < 19
    ref = before.astype(np.float32)
    ref[mask] = np.array([225, 234, 207]) - distance[mask, None] * [5, 3, 2]
    return ref, mask


def crest(eng: Engine, res: PlannerResolution, ref: np.ndarray, mask: np.ndarray,
          *, traced: bool = True) -> int:
    return connected_ribbon_fill_pass(
        eng, ref, "chisel_8", mask, brush_width_px=res.px(8), step_px=res.px(2),
        min_len_px=res.px(28), min_elongation=1.15, edge_clearance=.50,
        lane_spacing=.35, trace_curve=traced,
    )


def tapered_foam(eng: Engine, res: PlannerResolution, path: np.ndarray) -> int:
    return curvature_tapered_foam_pass(
        eng, path, FOAM_COLORS, n_strokes=540, width_px=res.px(9),
        length_px=res.px(22), depth_um=115, opacity=.81, tip_fraction=.20,
        curvature_gain=.62, normal_jitter_px=res.px(13), rng_seed=891,
    )


def breaker(eng: Engine, res: PlannerResolution) -> None:
    sea(eng, res.scale)
    sky(eng, res)
    path, distance = crest_path(res)
    crest(eng, res, *crest_reference(albedo_rgb(eng), distance))
    tapered_foam(eng, res, path)


def lightning(eng: Engine, res: PlannerResolution, on_segment=None) -> None:
    for index, (start, end) in enumerate(ROOTS):
        pressure_branching_lightning_pass(
            eng, np.asarray(start) * res.scale, np.asarray(end) * res.scale,
            trunk_width_px=res.px(5.2), generations=4, width_decay=.55,
            branch_probability=.76, rng_seed=922 + index, on_segment=on_segment,
        )


def save_painting(rgb: np.ndarray, depth: np.ndarray, out: Path) -> np.ndarray:
    hero = GGXPanelRelighter(rgb, depth, 170).render(132, 31)
    out.mkdir(parents=True, exist_ok=True)
    image = Image.fromarray(hero)
    image.save(out / "painting.png")
    image.resize((540, 960), Image.Resampling.LANCZOS).save(out / "preview.png")
    return hero


BEACON = (
        ([(444, 859), (432, 675), (428, 566)], "#07141d", 98, 82, .98),
        ([(420, 845), (420, 687), (426, 570)], "#18333d", 38, 64, .88),
        ([(466, 835), (449, 688), (438, 570)], "#020b13", 31, 74, .96),
        ([(391, 577), (430, 557), (469, 579)], "#13232b", 24, 90, .97),
        ([(404, 558), (431, 548), (457, 559)], "#f5bf58", 19, 112, .92),
        ([(432, 553), (350, 521), (252, 493)], "#f7d581", 19, 44, .18),
        ([(432, 554), (349, 524), (255, 500)], "#fff1ae", 6, 78, .44),
    )


def add_beacon(eng, scale):
    strokes = 0
    for seed, (points, color, width, depth, opacity) in enumerate(BEACON):
        strokes += int(eng.broad_wash_stroke(
            np.asarray(points) * scale, color, width_px=width * scale,
            depth_um=depth, opacity=opacity, bristle_rib_strength=.02,
            seed=9200 + seed,
        ) > 0)
    return strokes


def add_beacon_and_lightning(eng, scale: float) -> int:
    """Paint the same storm-battered beacon and three strikes in both arms."""
    strokes = 0

    def wash(points, color, width, depth, opacity=0.90, rib=0.08, seed=0):
        nonlocal strokes
        strokes += int(eng.broad_wash_stroke(
            np.asarray(points) * scale, color, width_px=max(1.0, width * scale),
            depth_um=depth, opacity=opacity, bristle_rib_strength=rib,
            seed=9110 + seed,
        ) > 0)

    for i, (points, color, width, depth, opacity) in enumerate(BEACON):
        rib = .08 if i < 5 else (.02 if i == 5 else 0.)
        wash(points, color, width, depth, opacity, rib, i + 1)

    rng = np.random.default_rng(911)
    for strike, ((x0, y0), (x1, y1)) in enumerate(ROOTS):
        knots = [np.array([x0, y0])]
        for step in range(1, 9):
            t = step / 8.0
            point = np.array([x0 + (x1 - x0) * t, y0 + (y1 - y0) * t])
            point += [rng.normal(0.0, 13.0), rng.normal(0.0, 4.0)]
            knots.append(point)
        wash(knots, "#d5e5ff", 5.2, 108, 0.92, 0.00, 20 + strike)
        wash(knots, "#fff4c9", 1.7, 142, 0.99, 0.00, 30 + strike)
        for branch in range(5):
            start_i = int(rng.integers(2, 7))
            start = knots[start_i]
            side = -1.0 if branch % 2 else 1.0
            end = start + [side * rng.uniform(20.0, 66.0), rng.uniform(25.0, 72.0)]
            mid = 0.5 * (start + end) + [rng.normal(0.0, 8.0), rng.normal(0.0, 4.0)]
            wash([start, mid, end], "#bfd3f2", rng.uniform(0.8, 2.2), 92,
                 rng.uniform(0.58, 0.86), 0.00, 100 + strike * 10 + branch)
    return strokes


def beacon_metrics(rgb: np.ndarray, scale: float) -> dict:
    def luma(box):
        x0, y0, x1, y1 = (int(round(value * scale)) for value in box)
        crop = rgb[y0:y1, x0:x1].astype(np.float32)
        return float((crop @ np.array([.299, .587, .114], dtype=np.float32)).mean())

    lantern = luma((398, 505, 468, 580))
    tower = luma((397, 620, 475, 805))
    light_plane = luma((397, 625, 430, 805))
    shadow_plane = luma((440, 625, 473, 805))
    return {
        "lantern_luma": lantern,
        "tower_luma": tower,
        "lantern_tower_contrast": lantern - tower,
        "tower_plane_separation": abs(light_plane - shadow_plane),
    }


def paint_storm(width: int, mode: str, out: Path, *, crisp_masonry: bool = False,
          polygonal_facets: bool = False, breaking_water: bool = False,
          reflection_slope: float | None = None,
          iteration: int = 93, title: str = "The Watchtower in the Undertow") -> dict:
    height = width * 16 // 9
    res = PlannerResolution(width, height)
    scale = res.scale
    plane_labels = []
    started = perf_counter()

    with panel(res) as eng:
        breaker(eng, res)
        if mode == "soft":
            add_beacon(eng, scale)
        else:
            architectural_beacon_pass(
                eng, np.array((444.0, 859.0)) * scale,
                np.array((432.0, 580.0)) * scale,
                base_width_px=res.px(98.0), top_width_px=res.px(55.0),
                beam_end_xy=np.array((252.0, 500.0)) * scale,
                crisp_masonry=crisp_masonry, polygonal_facets=polygonal_facets,
                rng_seed=930, on_plane=plane_labels.append,
            )
        lightning(eng, res)
        if breaking_water:
            breaking_water_pass(eng, np.array((444., 859.)) * scale, res.px(108.),
                                ("#31515a", "#17313a", "#06131b"),
                                reflection_slope=reflection_slope)
        rgb = albedo_rgb(eng)
        depth = np.asarray(eng.surface("free_surface_um"), np.float32).reshape(height, width)

    hero = save_painting(rgb, depth, out)
    save_crop(hero, out / "beacon.png", (.62, .48, .96, .94))
    result = {
        "iteration": iteration, "title": title, "mode": mode,
        "crisp_masonry": crisp_masonry,
        "polygonal_facets": polygonal_facets,
        "resolution": [width, height], "paint_seconds": perf_counter() - started,
        "architectural_planes": len(plane_labels), **beacon_metrics(hero, scale),
        "scanline": check_scanline_periodicity(hero),
        "sha256": hashlib.sha256(hero.tobytes()).hexdigest(),
    }
    (out / "metrics.json").write_text(json.dumps(result, indent=2))
    print(json.dumps(result), flush=True)
    return result
