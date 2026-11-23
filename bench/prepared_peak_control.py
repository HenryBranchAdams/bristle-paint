"""Test localized reconstruction of extreme peaks in the archived cotton proxy."""
import argparse
import base64
from copy import deepcopy
import json
from pathlib import Path

import numpy as np
from PIL import Image

from depletion_delivery import cases
from depletion_pressure_order import oil_fast
from prepared_ground_audit import (
    CUTBANK, RAKE, ROOT, TACK, asset, crop_field, local_contrast, raster, read, save, sha, slopes,
)
from engine import Engine, NATIVE_ID
from material_grid import regrid
from successive_pull_pause import exact_public_render

THRESHOLD_UM = 250
FIELDS = ("ground_um", "amount", "free_surface_um", "tracer")
FILM_UM = (0, 1, 5)


def replace_peaks(field):
    """Use the original neighborhood for both detection and replacement."""
    h, w = field.shape
    padded = np.pad(field, 1, mode="symmetric")
    neighbors = [
        padded[y:y+h, x:x+w] for y in range(3) for x in range(3) if (x, y) != (1, 1)
    ]
    median = np.median(neighbors, axis=0)
    flag = field - median > THRESHOLD_UM
    return np.where(flag, median, field).astype("<f4"), flag


def repaired(study):
    doc = deepcopy(study)
    field, flag = replace_peaks(raster(doc))
    doc["canvas"]["ground_map"].update(
        sample_id="Prepared cotton Figure 5a proxy / isolated peak control 01",
        height_um_f32le=base64.b64encode(field.tobytes()).decode("ascii"),
    )
    return doc, flag


def peak_stats(values, site):
    y, x = site
    return dict(height_um=float(values[y, x]),
                prominence_um=float(local_contrast(values[y-1:y+2, x-1:x+2]).item()))


def sample(doc, first, crop, out, label, site=None):
    gross = []
    with Engine(doc) as engine:
        for revision, action in enumerate(doc["actions"]):
            engine.apply(action)
            if revision >= first and action["op"] == "stroke":
                last = engine.stats()["last_stroke"]
                gross.append({k: last[k] for k in ("deposited", "picked_up")})
        stats = engine.stats()
        assert abs(stats["balance_error"]) < 4e-6*max(1, stats["supplied"])
        shape = engine.height, engine.width
        fields = {k: np.asarray(engine.surface(k)).reshape(shape).copy() for k in FIELDS}
        tag = stats.get("tracer", {})
        tag_error = (tag.get("supplied", 0) - tag.get("wiped", 0)
                     - sum(tag.get("on_brushes", {}).values()) - sum(tag.get("on_tools", {}).values())
                     - fields["tracer"].sum(dtype=float)/engine.pixels_per_unit**2)
        assert abs(tag_error) < 4e-6*max(1, tag.get("supplied", 0))
        width, height, rgb = engine.pixels(crop)
        _, _, rake = engine.pixels(crop, light=RAKE)
        for metric, data in (("color", rgb), ("rake", rake)):
            Image.frombytes("RGB", (width, height), data).save(out / f"{label}-{metric}.png")
        thickness = crop_field(fields["amount"],crop)*engine.config["canvas"]["ground_map"]["paint_unit_um"]
        pitch = 1000*engine.config["canvas"]["ground_map"]["mm_per_unit"]/engine.pixels_per_unit
        result = dict(crop=crop, pitch_um=pitch, gross=gross, balance_error=stats["balance_error"],
                      tag_balance_error=float(tag_error), tag=tag,
                      mean_paint_um=float(thickness.mean()),
                      exact_bare=float((thickness == 0).mean()),
                      positive_through_1um=float(((thickness > 0) & (thickness <= 1)).mean()),
                      thick_fractions={str(t):float((thickness > t).mean()) for t in FILM_UM})
        if site:
            result["site"] = {k:peak_stats(fields[k],site) for k in ("ground_um", "free_surface_um")}
        return result, fields, sha(engine.pixels()[2])


def pair(doc, first, crop, out, label, site=None, grid=4):
    candidate, mask = repaired(doc)
    shape = raster(doc).shape
    if shape == (300,600) and np.array_equal(raster(doc)[:,:300], raster(doc)[:,300:][:,::-1]):
        assert np.array_equal(mask[:,:300],mask[:,300:][:,::-1])
    result = dict(replaced_source_cells=int(mask.sum()), arms={})
    for name, arm in (("stock",doc),("peak-control",candidate)):
        key = f"{label}-{name}"
        sampled = regrid(arm, grid)
        s = grid//4
        row, fields, rgb = sample(sampled,first,[v*s for v in crop],out,key,site)
        result["arms"][name] = row
        if name == "stock":
            baseline = fields
        else:
            result["changed_native_cells"] = {k:int(np.count_nonzero(v != baseline[k])) for k,v in fields.items()}
        if grid == 4 and site:
            path = out/f"{key}.json"
            save(path,sampled)
            row["public_rgb_sha256"] = exact_public_render(out,path,rgb)
    return result


def run(out):
    out.mkdir(parents=True, exist_ok=False)
    source = read(ROOT/"studies/prepared-oil-flat.json")
    control, mask = repaired(source)
    ground, fixed = raster(source), raster(control)
    assert np.array_equal(ground[~mask],fixed[~mask])
    report = dict(kernel=NATIVE_ID, peak_excess_um=THRESHOLD_UM, source=asset(source),
                  candidate=asset(control), sites=np.argwhere(mask).tolist(),
                  source_max_um=float(ground.max()), candidate_max_um=float(fixed.max()),
                  slope_stock=slopes(ground,50), slope_candidate=slopes(fixed,50), comparisons={})
    for name, path, revision, crop, site in (
        ("cutbank",CUTBANK,51,[59,91,57,57],(119,87)),
        ("last-tack",TACK+"study.json.gz",32,[300,100,98,98],(124,332)),
    ):
        painting = read(ROOT/path)
        np.testing.assert_array_equal(raster(painting),ground)
        painting["actions"] = painting["actions"][:revision]
        report["comparisons"][name] = pair(painting,revision,crop,out,name,site)
        print(name, flush=True)
    for name,doc,first,crops in cases():
        if name in ("prepared-light","prepared-loaded"):
            # Third pull crosses the audited peak's lane on fresh ground.
            for action, target_y in zip(doc["actions"][first:],(50,220,120),strict=True):
                action["points"] = [[t,x,target_y,*pose] for t,x,y,*pose in action["points"]]
            for grid in (4,8):
                key=f"{name}-{200//grid}um"
                report["comparisons"][key] = pair(doc,first,[76,96,132,48],out,key,grid=grid)
                print(key, flush=True)
        if name in ("wet", "set"):
            np.testing.assert_array_equal(raster(doc),ground)
            report["comparisons"][name] = pair(doc,first,crops[0],out,name)
            print(name,flush=True)
    save(out/"report.json",report)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("output", type=Path)
    p.add_argument("--starter", action="store_true", help="write a blank oil-fast study using this proxy")
    args = p.parse_args()
    if args.starter:
        study = oil_fast(read(ROOT / "studies/artist-flat.json"))
        study["actions"] = []
        study, _ = repaired(study)
        with args.output.open("x") as file:
            json.dump(study, file, separators=(",", ":"))
            file.write("\n")
    else:
        run(args.output)
