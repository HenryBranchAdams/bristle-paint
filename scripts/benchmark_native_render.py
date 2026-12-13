"""Compare native render worker limits on the same blank canvas.

Run from the checkout: python3 scripts/benchmark_native_render.py 3840 2160.
The 4K run allocates a full simulation canvas (several GiB).
"""

import argparse
import ctypes as ct
import os
from pathlib import Path
from statistics import median
import sys
from time import perf_counter
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from bristle_paint.engine import Engine


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("width", type=int)
    parser.add_argument("height", type=int)
    args = parser.parse_args()
    w, h = args.width, args.height
    doc = {"format": "bristle-paint/2", "seed": 17,
           "canvas": {"width": w, "height": h, "pixels_per_unit": 1},
           "brushes": {"stamp": 20}}
    limits = ["1", "2", "4", "8"]
    with Engine(doc) as engine:
        lib, handle = engine.lib, engine.handle
        rgb = (ct.c_uint8 * (3 * w * h))()
        height = (ct.c_float * (w * h))()
        rect = (0, 0, w, h)
        passes = {
            "image": lambda: lib.bp_image(handle, rgb, *rect),
            "albedo": lambda: lib.bp_albedo(handle, rgb, *rect),
            "height": lambda: lib.bp_render_surface(handle, height, 40., .5),
            "diffuse": lambda: lib.bp_surface_light(handle, rgb, *rect, 200., 35., 27., .4),
        }
        for name, render in passes.items():
            timings = {limit: [] for limit in limits}
            for trial in range(9):
                start = trial % len(limits)
                for limit in limits[start:] + limits[:start]:
                    with patch.dict(os.environ, BRISTLE_RENDER_THREADS=limit):
                        t0 = perf_counter()
                        render()
                        elapsed = (perf_counter() - t0) * 1000
                    if trial:
                        timings[limit].append(elapsed)
            print(name, {n: round(median(times), 2) for n, times in timings.items()}, "ms", flush=True)


if __name__ == "__main__":
    main()
