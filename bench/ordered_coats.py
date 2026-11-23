"""Compare wet-coat optics on the same native Counterweight passage."""
import argparse
from hashlib import sha256
from pathlib import Path
from time import perf_counter, process_time

from PIL import Image

from counterweight import document, peak_mib, write_report
from engine import Engine, NATIVE_ID


CROP = (475, 370, 1440, 1440)
FIELDS = ("amount", "tracer", "bound", "buried", "mobile", "free_surface_um", "firm_surface_um")


def render(paint, path, crop=None):
    width, height, rgb = paint.pixels(crop, albedo=True)
    Image.frombytes("RGB", (width, height), rgb).save(path)
    return sha256(rgb).hexdigest()


def run(archive, output, ordered):
    output.mkdir(parents=True, exist_ok=False)
    spec, actions, _, roi = document(archive, CROP)
    spec["canvas"]["ground_map"].update(tip_transfer="local_relief", surface_response="local_relief")
    spec["brush_feed"]["light_contact"] = "local"
    spec["wet_rework"]["pressure_solver"] = "fast"
    if ordered:
        spec["wet_rework"]["buried_optics"] = "ordered"
    report = dict(kernel=NATIVE_ID, source_crop=CROP, inspection_crop=roi, ordered=ordered, actions=len(actions))
    path = output / "receipt.json"
    with Engine(spec) as paint:
        wall, cpu = perf_counter(), process_time()
        for revision, action in enumerate(actions, 1):
            paint.apply(action)
            if revision % 40 == 0 or revision == len(actions):
                report.update(revision=revision, painting_wall_seconds=perf_counter()-wall,
                              painting_cpu_seconds=process_time()-cpu, painting_peak_mib=peak_mib())
                write_report(path, report)
                print(revision, round(report["painting_cpu_seconds"], 2), round(report["painting_peak_mib"]), flush=True)
        report["stats"] = paint.stats()
        report["material_sha256"] = {key: sha256(paint.surface(key)).hexdigest() for key in FIELDS}
        report["whole_albedo_sha256"] = render(paint, output / "whole.png")
        report["detail_albedo_sha256"] = render(paint, output / "native.png", roi)
        write_report(path, report)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--ordered", action="store_true")
    args = parser.parse_args()
    run(args.archive, args.output, args.ordered)
