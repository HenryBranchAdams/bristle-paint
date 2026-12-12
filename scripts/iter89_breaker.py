"""The Last Sounding. A matched native oil study of a collapsing wave.

Run python scripts/iter89_breaker.py --width 540 (2160 for 4K).
The reference describes just the crest over the shared, hand-authored sea.
"""
import argparse
import hashlib
import json
from time import perf_counter

import numpy as np

from study import ROOT, albedo_rgb, panel, save_crop
from seascape import constant_foam, crest, crest_path, crest_reference, sea, save_painting
from planner import PlannerResolution
from diagnostics import check_scanline_periodicity


def paint(width, mode, out):
    height = width * 16 // 9
    res = PlannerResolution(width, height)
    scale = res.scale
    _, distance = crest_path(res)
    start = perf_counter()
    with panel(res) as eng:
        sea(eng, scale)
        before = albedo_rgb(eng)
        ref, mask = crest_reference(before, distance)
        t0 = perf_counter()
        count = crest(eng, res, ref, mask, traced=mode == "traced")
        elapsed = perf_counter() - t0
        rgb = albedo_rgb(eng)
        constant_foam(eng, scale)
        finished = albedo_rgb(eng)
        depth = np.asarray(eng.surface('free_surface_um'), dtype=np.float32).reshape(height, width)
    total = perf_counter() - start
    hero = save_painting(finished, depth, out)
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
