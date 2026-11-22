"""Time the before-stroke relief snapshot on a full-size painting canvas."""

import argparse
from base64 import b64decode, b64encode
from hashlib import sha256
import json
from pathlib import Path
import platform
import resource
import subprocess
import sys
from time import perf_counter

import ctypes as ct
import numpy as np
from PIL import Image, ImageDraw

from coat_relief import FIXTURES, RAKING, read_study, setup
from engine import Engine, NATIVE_ID
from relief_displacement import kernel
from rework_trials import save


SOURCE = FIXTURES/"thaw-ii-shoreline.json.gz"
SIZE = 2400
START, END = 40, 61  # Zero-based actions, after the sky and shoreline underpaint.
CROP = (484,216,264,140)
MODES = ("oil-fast","tiled","whole canvas")
HOOKS = [
    ("struct Engine {", "struct Engine {\n    bool benchmark_full_receiving_snapshot=false;"),
    ("void begin_receiving_snapshot() {\n        if (ridge.enabled()) {",
     "void begin_receiving_snapshot() {\n        if (ridge.enabled() || benchmark_full_receiving_snapshot) {"),
]
ABI = """
extern "C" void bp_benchmark_fill_snapshot(Engine *e,int mode) {
    e->fill_relief = mode > 0;
    e->benchmark_full_receiving_snapshot = mode == 2;
}
extern "C" size_t bp_snapshot_storage(Engine *e) {
    return e->receiving_full_height.capacity()*sizeof(float) +
           e->receiving_tiles.capacity()*sizeof(size_t) +
           e->receiving_tile_heights.capacity()*sizeof(e->receiving_tile_heights[0]);
}
"""


def run(mode, output):
    name = MODES[mode]
    doc = read_study(SOURCE)
    setup(doc)
    canvas = doc["canvas"]
    ground = canvas["ground_map"]
    assert (canvas["width"],canvas["height"]) == (ground["width"],ground["height"])
    z = np.frombuffer(b64decode(ground["height_um_f32le"]),"<f4").reshape(ground["height"],ground["width"])
    padded = np.pad(z,((0,SIZE-z.shape[0]),(0,SIZE-z.shape[1])),mode="symmetric")
    ground.update(width=SIZE,height=SIZE,height_um_f32le=b64encode(padded.tobytes()).decode())
    canvas.update(width=SIZE,height=SIZE)
    del padded
    with kernel(ABI,HOOKS) as lib, Engine(doc) as brush:
        lib.bp_benchmark_fill_snapshot.argtypes = [ct.c_void_p,ct.c_int]
        lib.bp_benchmark_fill_snapshot.restype = None
        lib.bp_snapshot_storage.argtypes = [ct.c_void_p]
        lib.bp_snapshot_storage.restype = ct.c_size_t
        for action in doc["actions"][:START]:
            brush.apply(action)
        initial = brush.stats()
        lib.bp_benchmark_fill_snapshot(brush.handle,mode)
        started = perf_counter()
        for action in doc["actions"][START:END]:
            brush.apply(action)
        seconds = perf_counter()-started
        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/(1024**2 if sys.platform=="darwin" else 1024)
        stats = brush.stats()
        assert abs(stats["balance_error"]) < 3e-5*stats["supplied"]
        fields = {n:sha256(brush.surface(n)).hexdigest() for n in ("amount","free_surface_um")}
        _,_,rgb = brush.pixels()
        w,h,detail = brush.pixels(CROP,light=RAKING)
        Image.frombytes("RGB",(w,h),detail).save(output/f"{name}.png")
        return dict(mode=name,stroke_processing_seconds=seconds,peak_rss_mib=peak,
                    snapshot_capacity_bytes=lib.bp_snapshot_storage(brush.handle),rgb_sha256=sha256(rgb).hexdigest(),
                    paint_added=stats["on_paper"]-initial["on_paper"],fields=fields,
                    stats_sha256=sha256(json.dumps(stats,sort_keys=True).encode()).hexdigest(),
                    balance_error=stats["balance_error"])


def matched_detail(output):
    w,h = CROP[2:]
    plate = Image.new("RGB",(2*w+12,h+36),"#f2eee8")
    labels = ImageDraw.Draw(plate)
    with Image.open(output/"oil-fast.png") as first, Image.open(output/"tiled.png") as second:
        for x,label,panel in ((0,"Oil-fast",first),(w+12,"Relief fill",second)):
            labels.text((x+6,10),label,fill="#242421")
            plate.paste(panel,(x,36))
        delta = np.abs(np.asarray(first,dtype=np.int16)-np.asarray(second,dtype=np.int16))
    plate.save(output/"Painted-detail.png")
    return dict(maximum_delta=int(delta.max()),mean_absolute_channel_delta=float(delta.mean()),
                pixels_at_least_five=int((delta.max(axis=2)>=5).sum()),pixels=w*h)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    parser.add_argument("--repeats",type=int,default=2)
    parser.add_argument("--worker",type=int,choices=range(len(MODES)))
    args = parser.parse_args()
    args.output.mkdir(parents=True,exist_ok=True)
    if args.worker is not None:
        print(json.dumps(run(args.worker,args.output)))
        return
    if args.repeats < 1: parser.error("at least one repeat required")
    times = {name:[] for name in MODES}
    for i in range(args.repeats):
        order = range(len(MODES)) if i%2==0 else reversed(range(len(MODES)))
        for mode in order:
            result = subprocess.check_output([sys.executable,__file__,str(args.output),"--worker",str(mode)],text=True)
            row = json.loads(result)
            times[row["mode"]].append(row)
            print(row["mode"],round(row["stroke_processing_seconds"],3),round(row["peak_rss_mib"],1),flush=True)
        a,b = (times[name][-1] for name in MODES[1:])
        assert all(a[k]==b[k] for k in ("rgb_sha256","fields","stats_sha256"))
    for rows in times.values():
        assert len({row["rgb_sha256"] for row in rows})==1
    save(args.output/"workload.json",dict(kernel=NATIVE_ID,platform=platform.platform(),canvas=[SIZE,SIZE],
         source_sha256=sha256(SOURCE.read_bytes()).hexdigest(),active_actions=[START,END],stroke_count=15,
         crop=CROP,light=RAKING,detail_delta=matched_detail(args.output),exact_tiled_vs_whole_canvas=True,runs=times))


if __name__ == "__main__":
    main()
