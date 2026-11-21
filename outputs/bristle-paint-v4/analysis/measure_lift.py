"""Measure the visible striping from the saved crossing, ground and filmed reference."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

import numpy as np
from PIL import Image


ROOT = Path(__file__).resolve().parents[1]
LUMA = np.array([.2126, .7152, .0722])


def read_json(path):
    return json.loads(path.read_text())


def rgb(path):
    with Image.open(path) as image:
        return np.asarray(image.convert("RGB"), dtype=float)


def sample(image, x, y, origin):
    x, y = x - origin[0], y - origin[1]
    ix, iy = np.floor(x).astype(int), np.floor(y).astype(int)
    if ix.min() < 0 or iy.min() < 0 or ix.max()+1 >= image.shape[1] or iy.max()+1 >= image.shape[0]:
        raise ValueError("measurement fell outside its recorded image")
    fx, fy = (x - ix)[..., None], (y - iy)[..., None]
    top = (1-fx)*image[iy, ix] + fx*image[iy, ix+1]
    bottom = (1-fx)*image[iy+1, ix] + fx*image[iy+1, ix+1]
    return (1-fy)*top + fy*bottom


def band_readings(geometry, line, base, mark, before_origin, after_origin, affine, bounds):
    width = geometry["nominal_width_px"]
    left, end = geometry["yellow_far_edge_x"], geometry["lift_x"]
    step = width / 64
    x = np.arange(left + bounds[0]*(end-left), left + bounds[1]*(end-left), step)
    y = np.interp(x, line[:, 0], line[:, 1])[None, :] + np.arange(-12, 13)[:, None]*step
    x = np.broadcast_to(x, y.shape)
    mapped_x = affine[0,0]*x + affine[0,1]*y + affine[0,2]
    mapped_y = affine[1,0]*x + affine[1,1]*y + affine[1,2]
    ground = sample(base, mapped_x, mapped_y, before_origin)
    painted = sample(mark, x, y, after_origin)
    darkness = 1 - (painted @ LUMA)/(ground @ LUMA)
    step_change = np.abs(np.diff(darkness, axis=0))
    return {
        "fraction_after_yellow": list(bounds),
        "sample_grid_rows_columns": list(darkness.shape),
        "mean_adjacent_darkness_change_pp": round(float(step_change.mean())*100, 3),
        "median_darkness_pct": round(float(np.median(darkness))*100, 3),
        "below_10pct_darkness_pct": round(float(np.mean(darkness < .10))*100, 3),
        "median_rgb": np.round(np.median(painted, axis=(0, 1)), 2).tolist()
    }


def checked_sources(evidence):
    sources = read_json(evidence/"sources.json")
    for name, expected in sources["image_sha256"].items():
        if sha256((evidence/name).read_bytes()).hexdigest() != expected:
            raise ValueError(f"reference changed: {name}")
    for dataset in (sources, sources.get("quick_crossing")):
        if dataset and sha256((evidence/dataset["document"]).read_bytes()).hexdigest() != dataset["document_sha256"]:
            raise ValueError("the saved crossing input changed")
    return sources


def measure():
    evidence = ROOT/"evidence"
    sources = checked_sources(evidence)
    document_path = evidence/sources["document"]
    native_line = np.array([pose[1:3] for pose in read_json(document_path)["actions"][-1]["points"]])
    readings = {}
    for case in ("before", "after", "bizarro", "filmed_oil"):
        if case == "filmed_oil":
            geo = sources["references"]["filmed_oil"]
            line = np.array(geo["centerline_xy"])
            base, mark = (rgb(evidence/geo[k]["file"]) for k in ("before", "after"))
            origins = [geo[k]["source_crop_xyxy"][:2] for k in ("before", "after")]
            affine = np.array(geo["registration"]["affine"])
        else:
            geo, line = sources["gesture"], native_line
            ground = "bizarro-ground.png" if case == "bizarro" else "ground.png"
            name = "bizarro.png" if case == "bizarro" else f"{case}-canvas.png"
            base, mark = rgb(evidence/ground), rgb(evidence/name)
            origins = [(0,0), (0,0)]
            affine = np.eye(2, 3)
        readings[case] = {
            key: band_readings(geo, line, base, mark, *origins, affine, bounds)
            for key, bounds in (("late_sweep", (.66, .89)), ("near_end", (.88, .995)))
        }
    contact = {}
    for case in ("before", "after"):
        trace = read_json(evidence/f"tips-{case}.json")
        if trace["final_png_sha256"] != sources["image_sha256"][f"{case}-canvas.png"]:
            raise ValueError(f"instrumented {case} replay differs from the regular render")
        contact[case] = [{k: row[k] for k in ("sample_ms","pressure","touching","central_80_width_px")}
                         for row in trace["records"]]
    return {"transverse_sampling": "64 samples per projected brush width, along the image y axis",
            "appearance": readings, "native_contact": contact}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path)
    options = parser.parse_args()
    output = json.dumps(measure(), indent=2) + "\n"
    if options.report:
        options.report.write_text(output)
    else:
        print(output, end="")
