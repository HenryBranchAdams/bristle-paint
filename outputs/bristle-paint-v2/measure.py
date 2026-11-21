"""Recompute appearance measurements from the lossless comparison images with NumPy and Pillow."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent
EVIDENCE = ROOT / "evidence"
# Approximate middle of the painted envelope, selected on the original 1280 x 720 frame.
FILM_PATH = [(396,270), (432,253), (463,235), (494,215), (524,199),
             (558,183), (591,172), (623,165), (652,160)]


def read_rgb(path):
    with Image.open(path) as im:
        return np.asarray(im.convert("RGB"), dtype=float)


def smooth(image, sigma):
    radius = int(np.ceil(3 * sigma))
    offsets = np.arange(-radius, radius + 1)
    weights = np.exp(-offsets**2 / (2 * sigma**2))
    weights /= weights.sum()

    def convolve(line):
        return np.convolve(np.pad(line, radius, mode="reflect"), weights, mode="valid")

    for axis in (0, 1):
        image = np.apply_along_axis(convolve, axis, image)
    return image


def bilinear(image, y, x):
    y0, x0 = np.floor(y).astype(int), np.floor(x).astype(int)
    ax, ay = x - x0, y - y0
    top = (1-ax)*image[y0,x0] + ax*image[y0,x0+1]
    bottom = (1-ax)*image[y0+1,x0] + ax*image[y0+1,x0+1]
    return (1-ay)*top + ay*bottom


def angles(image, line, width, stripe_edge, crop_origin, sigma):
    # Work at 64 samples per projected brush width. Keep a margin for filtering.
    xs = np.arange(-44, 45)
    ys = np.arange(-25, 26)[:, None]
    x = stripe_edge + xs * width / 64
    y = np.interp(x, line[:,0], line[:,1]) + ys * width / 64
    x = np.broadcast_to(x - crop_origin[0], y.shape)
    chroma = bilinear(image[...,1] - image[...,2], y - crop_origin[1], x)
    gy, gx = np.gradient(smooth(chroma, sigma))
    xx, xy, yy = (smooth(product, 2*sigma) for product in (gx*gx, gx*gy, gy*gy))
    energy = xx + yy
    coherence = np.hypot(xx-yy, 2*xy) / np.maximum(energy, 1e-12)
    angle = np.degrees(.5*np.arctan2(-2*xy, yy-xx))
    interior = (np.abs(ys) <= 19) & (np.abs(xs) <= 32)
    keep = interior & (coherence > .55) & (energy > np.percentile(energy[interior], 35))
    deviations = []
    for column in range(len(xs)):
        local = angle[keep[:, column], column]
        if len(local) >= 4:
            difference = (local - np.median(local) + 90) % 180 - 90
            deviations.extend(np.abs(difference))
    return {**{key: round(float(v), 2) for key, v in
               zip(("median", "p75", "p90"), np.percentile(deviations, (50, 75, 90)))},
            "sample_count": len(deviations)}


def rub(image, row_range, stain, background, origin=(0, 0)):
    luma = image @ [.2126, .7152, .0722]
    left, top = origin
    adjacent = [x-left for start, end in background for x in range(start, end)]
    contrast = []
    for y in range(*row_range):
        row = luma[y-top]
        dark = np.median(np.sort(row[stain[0]-left:stain[1]-left])[:3])
        contrast.append(1 - dark / np.median(row[adjacent]))
    return dict(median=round(float(np.median(contrast)), 4),
                p90=round(float(sorted(contrast)[round(.90*len(contrast))-1]), 4), rows=len(contrast))


def current_image(study_name, support):
    from engine import Engine
    document = json.loads((ROOT/"studies"/(study_name+".json")).read_text())
    document["canvas"]["support"] = support
    with Engine(document) as engine:
        for action in document["actions"]:
            engine.apply(action)
        w, h, raw = engine.pixels()
    return np.frombuffer(raw, dtype=np.uint8).reshape(h, w, 3).astype(float)


def native_or_saved(tag, name, live):
    if live and tag in ("after", "canvas"):
        return current_image(name, "paper" if tag == "after" else "primed_canvas")
    return read_rgb(EVIDENCE/tag/(name+".png"))


def measure(live=False):
    sources = json.loads((ROOT / "comparison-inputs.json").read_text())["film"]
    study = json.loads((ROOT / "studies/wet-crossing.json").read_text())
    line = np.array([row[1:3] for row in study["actions"][-1]["points"]])
    angles_by_source, dry = {}, {}
    for tag in ("before", "after", "canvas", "filmed"):
        if tag == "filmed":
            image = read_rgb(EVIDENCE / "film/wet-oil.png")
            args = (np.array(FILM_PATH), 140, 521, sources["wet-oil"]["crop_xyxy"][:2])
        else:
            image = native_or_saved(tag, "wet-crossing", live)
            args = (line, 65, 270, (0, 0))
        angles_by_source[tag] = {str(s): angles(image, *args, s) for s in (.8, 1., 1.25, 1.5)}
    for tag in ("before", "after", "canvas", "bizarro"):
        dry[tag] = rub(native_or_saved(tag, "wiped-brush", live), (59,115),
                       (416,443), ((393,409),(449,462)))
    dry["filmed"] = rub(read_rgb(EVIDENCE/"film/dry-oil.png"), (152,203), (276,316),
                        ((255,270),(318,334)), sources["dry-oil"]["crop_xyxy"][:2])
    return dict(wet_angle_deviation_degrees=angles_by_source, wiped_stroke_local_darkness=dry)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path)
    parser.add_argument("--live", action="store_true", help="paint the candidate images with the current kernel")
    options = parser.parse_args()
    result = measure(live=options.live)
    native = json.loads((ROOT/"checks.json").read_text())["marks"]["wiped_target"]["adjacent_paper_contrast"]
    observed = result["wiped_stroke_local_darkness"]["after"]
    if not options.live:
        assert all(native[key] == observed[key] for key in native), "dry image and engine readings differ"
    dry = result["wiped_stroke_local_darkness"]
    assert abs(observed["p90"]-dry["filmed"]["p90"]) < abs(dry["before"]["p90"]-dry["filmed"]["p90"])
    for scale in ("0.8", "1.0", "1.25", "1.5"):
        data = result["wet_angle_deviation_degrees"]
        target = data["filmed"][scale]["median"]
        for tag in ("after", "canvas"):
            assert abs(data[tag][scale]["median"]-target) < abs(data["before"][scale]["median"]-target), \
                "filament directions moved farther from the filmed mark"
    raw = json.dumps(result, indent=2) + "\n"
    if options.report:
        options.report.write_text(raw)
    print(raw, end="")
