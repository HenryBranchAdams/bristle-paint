"""The Last Sounding. A matched native oil study of a collapsing wave.

Run python scripts/iter89_breaker.py --width 540 (2160 for 4K).
The reference describes just the crest over the shared, hand-authored sea.
"""
import argparse
import hashlib
import json
from pathlib import Path
from time import perf_counter

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import distance_transform_edt

from iter88_glass_arc_fusion_study import (
    Engine, GGXPanelRelighter, PlannerResolution, ROOT, connected_ribbon_fill_pass,
    make_document, rgb_from_engine, save_crop,
)
from diagnostics import check_scanline_periodicity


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
    for i in range(210):
        u = rand(.18, 1.04)
        offset = rand(-72, 44)
        path = [lip(t) for t in np.linspace(u-.17, u+.05, 18)]
        drag([(x+offset*.26, y+offset) for x, y in path],
             rng.choice(['258589', '5fb4a3', 'afd4ba', '116073', '102f3d']),
             rand(2, 26), 50, rand(.22, .76))
    for i in range(480):
        x, y = rand(-50, 600), rand(610, 1000)
        y -= 62*np.sin(x/81 + y/65)
        length = rand(14, 138)
        drag([(x-length, y+rand(-6, 26)), (x, y), (x+length, y-rand(2, 49))],
             rng.choice(['0a1929', '102937', '17384c', '2b5963', '45878b', '679f99']),
             rand(3, 44), 52, rand(.35, .95))
    for i in range(180):
        x = rand(-60, 540)
        y = 752 - x*.22 + 21*np.sin(x*.026) + rng.normal(0, 22)
        drag([(x-46, y+20), (x, y), (x+rand(9, 91), y-rand(2, 17))],
             rng.choice(['95baba', 'cce0d3', 'f4d9ab', '499094']), rand(1, 12), 83, .84)
    for i in range(275):
        u = rand(.02, .88)
        inset = rand(.44, .93)
        x, y = lip(np.linspace(u, u+.11, 12))
        points = np.column_stack((260+(x-260)*inset, 546+(y-546)*inset))
        drag(points, rng.choice(['103444', '0a2637', '166064', '267274']),
             rand(4, 32), 52, rand(.2, .62))
    for i in range(110):
        x, y = lip(rand(.37, .82))
        drag([(x+14, y+21), (x-9, y-rand(2, 42)), (x-rand(24, 120), y-rand(18, 88))],
             rng.choice(['f9d9a8', 'd4e5da', '92c5be']), rand(1, 9), 75, .7)


def foam(eng, scale):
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
        color = rng.choice(['#4e9293', '#80b9ae', '#bddecb', '#fff1c8', '#ffe7ba'])
        eng.broad_wash_stroke(np.asarray(points)*scale, color,
                              width_px=scale*rng.uniform(2, 15), depth_um=115,
                              opacity=.81, bristle_rib_strength=.16, seed=i)


def paint(width, mode, out):
    height = width * 16 // 9
    res = PlannerResolution(width, height)
    scale = res.scale
    path = np.column_stack(lip(np.linspace(0, 1, 500))) * scale
    line = Image.new('L', (width, height))
    ImageDraw.Draw(line).line(list(map(tuple, path)), fill=1, width=1)
    distance = distance_transform_edt(np.asarray(line) == 0) / scale
    mask = distance < 19
    start = perf_counter()
    with Engine(make_document(width, height, res)) as eng:
        sea(eng, scale)
        before = rgb_from_engine(eng, width, height)
        ref = before.astype(np.float32)
        ref[mask] = np.array([225, 234, 207]) - distance[mask, None] * [5, 3, 2]
        t0 = perf_counter()
        count = connected_ribbon_fill_pass(
            eng, ref, 'chisel_8', mask, brush_width_px=res.px(8), step_px=res.px(2),
            min_len_px=res.px(28), min_elongation=1.15, edge_clearance=.50, lane_spacing=.35,
            trace_curve=(mode == 'traced'),
        )
        elapsed = perf_counter() - t0
        rgb = rgb_from_engine(eng, width, height)
        foam(eng, scale)
        finished = rgb_from_engine(eng, width, height)
        depth = np.asarray(eng.surface('free_surface_um'), dtype=np.float32).reshape(height, width)
    total = perf_counter() - start
    out.mkdir(parents=True, exist_ok=True)
    hero = GGXPanelRelighter(finished, depth, 170).render(132, 31)
    Image.fromarray(hero).save(out / 'painting.png')
    Image.fromarray(hero).resize((540, 960), Image.Resampling.LANCZOS).save(out / 'preview.png')
    save_crop(hero, out / 'curl.png', (.24, .43, .52, .58))
    save_crop(hero, out / 'sky.png', (.05, .14, .33, .27))
    core = distance < 4
    result = dict(mode=mode, width=width, operations=count, paint_seconds=total,
                  crest_seconds=elapsed, rmse=float(np.sqrt(np.mean((rgb[mask]-ref[mask])**2))),
                  bright_core_pct=100*float(np.mean(rgb[core].mean(axis=1) > 145)),
                  changed_outside=int(np.any(rgb[~mask] != before[~mask], axis=1).sum()),
                  max_outside=int(np.abs(rgb[~mask].astype(int)-before[~mask]).max()),
                  finished_rmse=float(np.sqrt(np.mean((finished[mask]-ref[mask])**2))),
                  scanline=check_scanline_periodicity(finished),
                  sha256=hashlib.sha256(hero.tobytes()).hexdigest())
    print(json.dumps(result), flush=True)
    (out / 'metrics.json').write_text(json.dumps(result, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--width', type=int, default=540)
    parser.add_argument('--mode', choices=['baseline', 'traced', 'both'], default='both')
    args = parser.parse_args()
    for mode in (['baseline', 'traced'] if args.mode == 'both' else [args.mode]):
        paint(args.width, mode, ROOT / 'work' / f'iter89-{args.width}' / mode)
