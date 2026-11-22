"""Compare grain transfer on Counterweight's replayed underpaint."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import platform
import time

import numpy as np
from PIL import Image, ImageDraw

from counterweight import CROP, EVIDENCE, GESTURE_SHA, PASSAGE, ROI, document, peak_mib, write_report
from painted_surfaces import ABI, HOOKS, bind
from relief_displacement import kernel
from second_pull import image_at
import engine


def gradual_pulls(roi, brush):
    x, y, _, _ = roi
    for dy in (184, 128, 72):
        yield dict(op="stroke", brush=brush, points=[
            [0, x+87, y+dy, 0., 102, 0.],
            [85, x+107, y+dy, .56, 102, 0.],
            [750, x+267, y+dy-7, .56, 126, .15],
            [1040, x+337, y+dy-15, .56, 98, .15],
            [1270, x+389, y+dy-22, 0., 88, -.10],
        ])


def sha(data):
    return hashlib.sha256(data).hexdigest()


def surface(paint, name, roi):
    return np.asarray(paint.surface(name, roi)).reshape(roi[3], roi[2])


def observe(paint, action, roi):
    started = time.perf_counter()
    paint.apply(action)
    elapsed = time.perf_counter() - started
    stats = paint.stats()
    return dict(
        wall_s=elapsed, deposit=stats["last_stroke"]["deposited"],
        picked_up=stats["last_stroke"]["picked_up"],
        displaced=stats["last_stroke"]["displaced_volume"],
        lift=stats["last_stroke"]["lift_film_deposited"],
        held=stats["brushes"][action["brush"]]["load"],
        rgb=sha(image_at(paint, roi)),
    )


def arm(lib, paint, mode, scale, actions, roi, output, diagnostic_brush, *, observe_stroke=observe):
    lib.test_relative_tooth(paint.handle, scale)
    paint.apply(actions[PASSAGE[0]-1])
    rows = []
    if diagnostic_brush:
        brush = diagnostic_brush
        paint.apply(dict(op="wipe", brush=brush))
        paint.apply(dict(op="load", brush=brush, color="#315d97", amount=.76, tracer=1.))
        paint.apply(dict(op="wipe", brush=brush, range=[0., .58], feather=.08))
        paint.apply(dict(op="wipe", brush=brush, fraction=.28))
        initial_stock = paint.brush_inventory(brush)["stores"]
        unit_um = paint.config["canvas"]["ground_map"]["paint_unit_um"]
        for action in gradual_pulls(roi, brush):
            row = observe_stroke(paint, action, roi)
            row["stores"] = paint.brush_inventory(brush)["stores"]
            depth = surface(paint, "tracer", roi)*unit_um
            row["tagged_coverage_5um_px"] = int((depth >= 5.).sum())
            rows.append(row)
    else:
        initial_stock = None
        for revision, action in enumerate(actions[PASSAGE[0]:PASSAGE[1]], PASSAGE[0]+1):
            if action["op"] == "stroke":
                rows.append(dict(revision=revision, **observe(paint, action, roi)))
            else:
                paint.apply(action)
    stats = paint.stats()
    donor = stats.get("tracer")
    balance = {"paint": stats["balance_error"]}
    if donor is not None:
        balance["tagged_paint"] = (donor["supplied"] - donor["wiped"] -
                                   paint.lib.bp_canvas_donor(paint.handle) - sum(donor["on_brushes"].values()))
    if max(map(abs, balance.values())) > .01:
        raise AssertionError(f"paint balance drift in native volume: {balance}")
    rgb = image_at(paint, roi)
    run_type = "three-pulls" if diagnostic_brush else "passage"
    Image.fromarray(rgb).save(output / f"{run_type}-{mode}.png")
    fields = {name: sha(surface(paint, name, roi)) for name in
              ("amount", "mobile", "bound", "free_surface_um", "tracer")}
    return dict(strokes=rows, initial_stock=initial_stock, rgb=sha(rgb), fields=fields,
                native_volume_balance=balance)


def difference(left, right):
    delta = np.abs(left.astype(np.int16) - right)
    return dict(rgb_mae=float(delta.mean()), rgb_max=int(delta.max()),
                pixels_changed=int(np.any(delta != 0, axis=2).sum()),
                pixels_changed_by_5_or_more=int(np.any(delta >= 5, axis=2).sum()))


def paired_plate(output):
    width, height = ROI[2:]
    plate = Image.new("RGB", (width*2+18, (height+24)*2+10), "#eeeae3")
    draw = ImageDraw.Draw(plate)
    results = {}
    for row, run_type in enumerate(("passage", "three-pulls")):
        mode_images = []
        for col, (mode, label) in enumerate((("stock", "Current oil"), ("relative", "Local relief"))):
            with Image.open(output / f"{run_type}-{mode}.png") as image:
                x, y = col*(width+6)+6, row*(height+24)+5
                plate.paste(image, (x, y+16))
                draw.text((x, y), f"{'Closing glints' if row == 0 else 'Three pulls from one wiped load'} / {label}",
                          fill="#242227")
                mode_images.append(np.asarray(image))
        results[run_type] = difference(*mode_images)
    plate.save(output / "comparison.png")
    return results


def main(args):
    from os import fork, waitpid, _exit
    args.output.mkdir(parents=True, exist_ok=True)
    doc, actions, _, roi = document(args.archive, CROP)
    if args.brush not in doc["brushes"]:
        raise ValueError(f"Counterweight does not record a {args.brush} brush")
    canvas = doc["canvas"]
    pitch_mm = canvas["ground_map"]["mm_per_unit"] / canvas["pixels_per_unit"]
    brush_info = dict(name=args.brush, width_px=doc["brushes"][args.brush],
                      width_mm=doc["brushes"][args.brush]*pitch_mm)
    modes = {"stock": 0., "relative": args.relative_scale}
    with kernel(ABI, HOOKS) as lib, engine.Engine(doc) as paint:
        bind(lib)
        started = time.perf_counter()
        for index, action in enumerate(actions[:PASSAGE[0]-1], 1):
            paint.apply(action)
            if index % 50 == 0:
                print(f"Replayed {index} common actions", flush=True)
        prefix = dict(revision=PASSAGE[0]-1, seconds=time.perf_counter()-started,
                      peak_mib=peak_mib(), rgb=sha(image_at(paint, roi)),
                      fields={name: sha(surface(paint, name, roi)) for name in
                              ("amount", "mobile", "bound", "free_surface_um")})
        print(f"Common underpaint through {prefix['revision']}", flush=True)
        comparisons = {}
        for name, diagnostic_brush in (("passage", None), ("three-pulls", args.brush)):
            comparisons[name] = {}
            for mode, scale in modes.items():
                receipt = args.output / f"{name}-{mode}.json"
                pid = fork()
                if pid == 0:
                    try:
                        write_report(receipt, arm(lib, paint, mode, scale, actions, roi, args.output, diagnostic_brush))
                    except BaseException:
                        import traceback
                        traceback.print_exc()
                        _exit(1)
                    _exit(0)
                _, status = waitpid(pid, 0)
                if status:
                    raise RuntimeError(f"{name} {mode} branch failed ({status})")
                comparisons[name][mode] = json.loads(receipt.read_text())
                receipt.unlink()
                print(f"Finished {name} {mode}", flush=True)
    for name, metrics in paired_plate(args.output).items():
        comparisons[name]["image_difference"] = metrics
    write_report(args.output / "comparison.json", dict(
        gesture_sha256=GESTURE_SHA, native_id=engine.NATIVE_ID, platform=platform.platform(),
        crop=CROP, roi=ROI, prefix=prefix, modes=modes, diagnostic_brush=brush_info, comparisons=comparisons))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--output", type=Path, default=EVIDENCE / "tooth")
    parser.add_argument("--brush", default="flat3", help="archived brush for the three diagnostic pulls")
    parser.add_argument("--relative-scale", type=float, default=180., help="relief scale in micrometers")
    args = parser.parse_args()
    if not math.isfinite(args.relative_scale) or args.relative_scale <= 0:
        parser.error("the relief scale must be finite and positive")
    main(args)
