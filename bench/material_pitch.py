"""Separate material pitch, view size, and the cost of a complete wet crossing."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import platform
import resource
import subprocess
import sys
import tempfile
import time

from ferrule_prints import document
from rework_trials import ROOT, save
from material_grid import regrid
from measurement import region_mass
import engine
from engine import NATIVE_ID, reduce_view

OUT = ROOT / "outputs/paint-physics/evidence/material-pitch"


def peak_rss():
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / (1024**2 if sys.platform=="darwin" else 1024)


def crossing(scale, runtime):
    source, _ = document(1, "wet")
    source["wet_rework"]["pickup_layers"] = "workable"
    study = regrid(source, scale)
    runtime.binding()
    started = time.perf_counter()
    with runtime.Engine(study) as brush:
        setup_rss = peak_rss()
        steps = []
        for i, action in enumerate(study["actions"], 1):
            brush.apply(action)
            if action["op"] == "stroke":
                weight = brush.weigh()
                assert max(map(abs, weight["balance_error"].values())) < 1e-5
                steps.append(dict(revision=i, cumulative_seconds=time.perf_counter()-started, peak_rss_mib=peak_rss(), canvas_blue_mg=weight["on_canvas"]["donor_mg"],
                                  brush_blue_mg=weight["brushes"][action["brush"]]["donor_mg"]))
        solve_seconds = time.perf_counter() - started
        prints = [region_mass(brush, [x*scale, 0, 75*scale, 75*scale])["donor_mg"] for x in (100, 200)]
        ledger = brush.weigh()
        views = []
        pixels = brush.pixels()
        for divisor in (1, 2, 4, 8):
            if divisor > scale:
                continue
            began = time.perf_counter()
            reduced = reduce_view(pixels, divisor)
            views.append(dict(divisor=divisor, width=reduced[0], height=reduced[1],
                              rgb_sha256=hashlib.sha256(reduced[2]).hexdigest(),
                              resolve_seconds=time.perf_counter()-began))
        assert ledger == brush.weigh()
    return dict(kernel=runtime.NATIVE_ID, scale=scale, pitch_um=200/scale, solve_seconds=solve_seconds, peak_rss_mib=peak_rss(), setup_rss_mib=setup_rss,
                steps=steps, prints_mg=prints, ledger=ledger, views=views)


def compare_print_maps():
    import numpy as np
    from print_resolution import difference
    source, _ = document(1, "wet")
    source["wet_rework"]["pickup_layers"] = "workable"
    maps, rows = {}, []
    for scale in (1, 2, 4, 8):
        study = regrid(source,scale)
        with engine.Engine(study) as brush:
            for action in study["actions"]:
                brush.apply(action)
            ground = study["canvas"]["ground_map"]
            pitch = ground["mm_per_unit"]
            factor = ground["paint_unit_um"] * brush.charge["donor_density_mg_per_mm3"]
            for j, x in enumerate((100,200),1):
                rect = [x*scale,0,75*scale,75*scale]
                depth = np.asarray(brush.surface("tracer",rect),dtype=float)
                density = depth.reshape(75,scale,75,scale).mean(axis=(1,3))*factor
                np.testing.assert_allclose(density.sum()*pitch**2,region_mass(brush,rect)["donor_mg"]*1000,rtol=1e-12)
                maps[f"print{j}_{scale}x"] = density
                if scale>1:
                    rows.append(dict(coarse_scale=scale//2,fine_scale=scale,landing=j,
                                     **difference(maps[f"print{j}_{scale//2}x"],density,pitch)))
    OUT.mkdir(exist_ok=True,parents=True)
    np.savez_compressed(OUT/"prints-ug-mm2.npz",**maps)
    save(OUT/"print-shape.json",dict(kernel=NATIVE_ID,pitch_mm=pitch,rows=rows))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--one", type=int, choices=(1, 2, 4, 8))
    parser.add_argument("--print-maps", action="store_true", help="compare both donor maps on a common physical grid")
    parser.add_argument("--compare-parent", action="store_true", help="also time the preceding dense pressure solver")
    parser.add_argument("--previous", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.print_maps:
        compare_print_maps()
        return
    if args.one:
        runtime = engine
        if args.previous:
            spec = importlib.util.spec_from_file_location("previous_paint", args.previous)
            runtime = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(runtime)
        print(json.dumps(crossing(args.one, runtime)))
        return
    parent = "ea43ac7037294829d85de3d29cc5f5a32bd73895"
    rows, comparison = [], []
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        if args.compare_parent:
            paths = ["engine/engine.py", *subprocess.check_output(
                ["git","ls-tree","-r","--name-only",parent,"engine/src"],cwd=ROOT,text=True).splitlines()]
            for name in paths:
                dest = root/name
                dest.parent.mkdir(parents=True, exist_ok=True)
                content = subprocess.check_output(["git","show",f"{parent}:{name}"],cwd=ROOT)
                # The parent has the same physical unit conversion and a 4× scale guard.
                # Raise just the two guards to allow the same 25 µm comparison.
                if name == "engine/engine.py":
                    content = content.replace(b'"canvas.pixels_per_unit", 1, 4, True', b'"canvas.pixels_per_unit", 1, 8, True')
                if name == "engine/src/bristle.cpp":
                    content = content.replace(b'scale < 1 || scale > 4', b'scale < 1 || scale > 8')
                dest.write_bytes(content)
        for scale in (1, 2, 4, 8):
            command = [sys.executable, __file__, "--one", str(scale)]
            current = json.loads(subprocess.check_output(command,text=True))
            rows.append(current)
            if args.compare_parent:
                previous = json.loads(subprocess.check_output(command+["--previous",str(root/"engine/engine.py")],text=True))
                pixels_equal = [v["rgb_sha256"] for v in current["views"]]==[v["rgb_sha256"] for v in previous["views"]]
                ledger_equal = current["ledger"]==previous["ledger"] and current["prints_mg"]==previous["prints_mg"]
                assert pixels_equal and ledger_equal
                comparison.append(dict(scale=scale, previous_kernel=previous["kernel"],
                                       previous_seconds=previous["solve_seconds"], current_seconds=current["solve_seconds"],
                                       previous_mib=previous["peak_rss_mib"], current_mib=current["peak_rss_mib"],
                                       all_views_identical=pixels_equal, ledger_and_prints_identical=ledger_equal))
    save(OUT/"crossing.json", dict(kernel=NATIVE_ID, host=platform.platform(), rows=rows))
    if comparison:
        save(OUT/"pressure-cost.json", dict(kernel=NATIVE_ID, parent=parent, comparison=comparison))


if __name__ == "__main__":
    main()
