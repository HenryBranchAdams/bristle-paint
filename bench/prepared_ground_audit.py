"""Reproduce the modeled prepared-ground comparison and trace saved peaks."""
import argparse
import base64
from copy import deepcopy
import gzip
import hashlib
import json
from pathlib import Path
import platform
import sys
from time import perf_counter

from prepared_ground import (
    Engine, GROUND, GESTURE, ROOT, RECT, START, TAIL, case_study, geometry,
    observe, prepare, regrid, response, save,
)
from engine import ENGINE_ID, NATIVE_ID, encode
from measurement import write_measurement
from paint import revision_id

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(ROOT / "outputs/paint-physics/bench"))
from ground_alignment import measure

CUTBANK = "outputs/paint-physics/evidence/cutbank-at-dusk/Cutbank-at-Dusk.json.gz"
TACK = "paintings/last-tack/revision-30/"
BANDS = [[.1, .2], [.2, .4], [.4, .8], [.8, 1.6], [1.6, 3.2], [3.2, 6.4]]
RAKE = dict(azimuth_deg=315, elevation_deg=18, ambient=.55)
QUANTILES = [0, 1, 5, 50, 95, 99, 99.9, 100]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read(path):
    data = path.read_bytes()
    return json.loads(gzip.decompress(data) if path.suffix == ".gz" else data)


def raster(doc):
    g = doc["canvas"]["ground_map"]
    return np.frombuffer(base64.b64decode(g["height_um_f32le"]), "<f4").reshape(g["height"], g["width"])


def smooth_arm(doc):
    arm = deepcopy(doc)
    g = arm["canvas"]["ground_map"]
    g.update(sample_id="Uniform zero-height control / prepared-ground audit v1",
             height_um_f32le=base64.b64encode(np.zeros_like(raster(doc)).tobytes()).decode())
    return arm


def asset(doc):
    g = doc["canvas"]["ground_map"]
    return dict(format="bristle-offline-ground-recipe/1", role="mechanical ground height",
                height_sha256=sha(raster(doc).tobytes()), config_sha256=sha(encode(g).encode()),
                canvas_xy=[doc["canvas"][k] for k in ("width", "height")],
                paper=doc["canvas"]["paper"], origin_mm=[0, 0],
                registration="top-left outer edge; x right, y down; cell centers; row-major float32 LE",
                parameters={k: v for k, v in g.items() if k != "height_um_f32le"},
                native_height="ground plus paint thickness relative to datum",
                appearance_detail=None)


def summary(values):
    return np.percentile(values, QUANTILES).tolist()


def slopes(field, pitch):
    dy, dx = np.gradient(field.astype(float), pitch)
    magnitude = np.hypot(dx, dy)
    return dict(absolute_x=summary(abs(dx)), absolute_y=summary(abs(dy)),
                magnitude=summary(magnitude), rms=float(np.sqrt(np.mean(magnitude**2))),
                fraction_gt_one=float(np.mean(magnitude > 1)))


def seam(field, column):
    delta = np.diff(field, axis=1)
    return dict(boundary_x=column, max_value_jump_um=float(np.abs(delta[:, column-1]).max()),
                mean_abs_second_difference_um=float(np.abs(delta[:, column]-delta[:, column-1]).mean()),
                interior_mean_abs_second_difference_um=float(np.abs(np.diff(delta, axis=1)).mean()),
                mirror_match=bool(np.array_equal(field[:, :column], field[:, column:][:, ::-1])))


def local_contrast(field):
    center = field[1:-1, 1:-1]
    neighbors = [field[y:y+center.shape[0], x:x+center.shape[1]]
                 for y in range(3) for x in range(3) if (x, y) != (1, 1)]
    return center - np.mean(neighbors, axis=0, dtype=float)


def sites(ground, free, thickness, source, crop, fixed):
    x, y, w, h = crop
    roi = free[y:y+h, x:x+w]
    contrast = local_contrast(roi)
    high_y, high_x = np.unravel_index(np.argmax(roi), roi.shape)
    sharp_y, sharp_x = np.unravel_index(np.argmax(contrast), contrast.shape)
    selections = dict(tallest=(x+high_x, y+high_y), sharpest=(x+sharp_x+1, y+sharp_y+1), **fixed)
    result = {}
    for name, (xx, yy) in selections.items():
        row = dict(x=int(xx), y=int(yy), source_x=int(min(xx, 599-xx)), source_y=int(yy))
        for key, field in (("ground", ground), ("free", free), ("paint", thickness)):
            row[key+"_um"] = float(field[yy, xx])
            if 0 < yy < field.shape[0]-1 and 0 < xx < field.shape[1]-1:
                stencil = field[yy-1:yy+2, xx-1:xx+2]
                row[key+"_3x3_um"] = stencil.tolist()
                row[key+"_local_um"] = float(local_contrast(stencil)[0, 0])
        for key, field in source.items():
            sx = row["source_x"]
            if 0 < yy < field.shape[0]-1 and 0 < sx < field.shape[1]-1:
                stencil = field[yy-1:yy+2, sx-1:sx+2]
                row[key+"_local_um"] = float(local_contrast(stencil)[0, 0])
                row[key+"_3x3_um"] = (stencil if xx == sx else stencil[:, ::-1]).tolist()
            row[key+"_um"] = float(field[yy, sx])
        result[name] = row
    return result


def crop_field(field, rect):
    x, y, w, h = rect
    return field[y:y+h, x:x+w]


def material_stats(ground, free, thickness, backing, rect, pitch):
    g, z, t, b = (crop_field(field, rect) for field in (ground, free, thickness, backing))
    visible = b > .05
    painted = t > 0
    opaque = painted & ~visible
    rho = (float(np.corrcoef(g[opaque], z[opaque])[0, 1])
           if opaque.sum() > 1 and g[opaque].std() > 0 and z[opaque].std() > 0 else None)
    return dict(rect=rect, cells=g.size, bare_fraction=float((~painted).mean()),
                positive_at_most_1_um_fraction=float((painted & (t <= 1)).mean()),
                mean_paint_um=float(t.mean()), ground_um=summary(g), free_um=summary(z),
                paint_um=summary(t), backing_fraction_mean=float(b.mean()),
                obscured_painted_fraction=float(opaque.mean()), obscured_ground_free_r=rho,
                bands=measure(g, z, np.ones_like(g, dtype=bool), [pitch/1000]*2,
                              dict(crop_xywh_px=[0, 0, g.shape[1], g.shape[0]], bands_mm=BANDS)))


def views(path, neutral, rake, rect, backing):
    x, y, w, h = rect
    images = []
    for name, data in (("Neutral (unlit)", neutral), ("18-degree rake", rake)):
        img = Image.fromarray(data)
        detail = img.crop((x, y, x+w, y+h))
        images.append((name, img, detail, detail.resize((2*w, 2*h), Image.Resampling.NEAREST)))
    backing_img = Image.fromarray(np.uint8(np.clip(backing, 0, 1)*255))
    detail = backing_img.crop((x, y, x+w, y+h))
    images.append(("Backing contrast (black = hidden)", backing_img, detail,
                   detail.resize((2*w, 2*h), Image.Resampling.NEAREST)))
    width = neutral.shape[1]+3*w+28
    row_h = max(neutral.shape[0], 2*h)+24
    panel = Image.new("RGB", (width, 3*row_h), "white")
    draw = ImageDraw.Draw(panel)
    for i, (name, full, detail, enlarged) in enumerate(images):
        top = i*row_h
        draw.text((4, top+3), name+" / overview", fill="black")
        draw.text((full.width+12, top+3), "1:1", fill="black")
        draw.text((full.width+w+20, top+3), "2x", fill="black")
        panel.paste(full, (4, top+20))
        panel.paste(detail, (full.width+12, top+20))
        panel.paste(enlarged, (full.width+w+20, top+20))
    panel.save(path)


def capture(doc, out, label, regions, detail, *, provenance=None, audit=None, visual=True):
    timings = {}
    actions = doc["actions"]
    started = perf_counter()
    with Engine(doc) as engine:
        chain = revision_id(ENGINE_ID, encode(engine.config))
        incoming_load = None
        for index, action in enumerate(actions):
            if index == len(actions)-1 and action.get("op") == "stroke":
                incoming_load = engine.stats()["brushes"][action["brush"]]["load"]
            engine.apply(action)
            chain = revision_id(chain, encode(action))
        timings["replay_s"] = perf_counter()-started
        shape = engine.height, engine.width
        start = perf_counter()
        ground, free, amount, tracer = (
            np.asarray(engine.surface(name), dtype="<f4").reshape(shape)
            for name in ("ground_um", "free_surface_um", "amount", "tracer")
        )
        thickness = amount.astype(float)*engine.config["canvas"]["ground_map"]["paint_unit_um"]
        assert np.allclose(free, ground.astype(float)+thickness, rtol=0, atol=.00013)
        neutral = engine.pixels(albedo=True)[2]
        timings["fields_and_unlit_s"] = perf_counter()-start
        start = perf_counter()
        rake = engine.illuminate(neutral, RAKE)
        timings["native_rake_s"] = perf_counter()-start
        stats = engine.stats()
        assert abs(stats["balance_error"]) < 4e-6*max(1, stats["supplied"])
        donor = stats.get("tracer", {})
        donor_error = (donor.get("supplied", 0)-donor.get("wiped", 0)
                       -sum(donor.get("on_brushes", {}).values())
                       -sum(donor.get("on_tools", {}).values())
                       -tracer.sum(dtype=float)/engine.pixels_per_unit**2)
        assert abs(donor_error) < 4e-6*max(1, donor.get("supplied", 0))
        pitch = 1000*engine.config["canvas"]["ground_map"]["mm_per_unit"]/engine.pixels_per_unit
        if provenance is not None:
            write_measurement(out/(label+".zip"), engine, len(actions), chain)
    start = perf_counter()
    # Force explicit albedo in the optical pair, even on old studies.
    optical_doc = dict(doc, canvas=dict(doc["canvas"], light=RAKE))
    pair = observe(optical_doc)
    backing = np.asarray(response(pair)[1], dtype="<f4").reshape(shape)
    np.testing.assert_array_equal(np.asarray(pair["amount"]).reshape(shape), amount)
    timings["two_backing_replays_s"] = perf_counter()-start
    if visual:
        views(out/(label+".png"), np.frombuffer(neutral, "u1").reshape(*shape, 3),
              np.frombuffer(rake, "u1").reshape(*shape, 3), detail, backing)
        np.savez_compressed(out/(label+"-registered.npz"), ground_um=ground,
                            free_um=free, amount=amount, tracer=tracer,
                            thickness_um=thickness.astype("<f4"), backing_fraction=backing)
    result = dict(asset=asset(doc), revision=len(actions), replay_digest=chain,
                  albedo_sha256=sha(neutral), native_free_sha256=sha(free.tobytes()),
                  native_ground_sha256=sha(ground.tobytes()),
                  amount_sha256=sha(amount.tobytes()), backing_state_sha256=pair["state"],
                  pitch_um=pitch, cells=ground.size, raw_rgb8_plus_float32_bytes=7*ground.size,
                  four_native_float32_planes_bytes=16*ground.size, timings=timings,
                  last_stroke=stats.get("last_stroke"), incoming_brush_load=incoming_load,
                  balance_error=stats["balance_error"],
                  tag_balance_error=float(donor_error), source=provenance,
                  regions={k: material_stats(ground, free, thickness, backing, v, pitch)
                           for k, v in regions.items()})
    if not visual:
        region = crop_field(thickness, detail)
        h, w = region.shape
        cells = region.reshape(h//2, 2, w//2, 2)
        low = cells.min(axis=(1, 3))
        high = cells.max(axis=(1, 3))
        mean = cells.mean(axis=(1, 3))
        result["nested_detector_control"] = dict(
            coarse_pitch_um=2*pitch, fine_pitch_um=pitch, crop=detail,
            fine_fraction_at_most_1_um=float((region <= 1).mean()),
            coarse_mean_fraction_at_most_1_um=float((mean <= 1).mean()),
            coarse_cells_straddling_1_um_fraction=float(((low <= 1) & (high > 1)).mean()))
    if audit is not None:
        source, rect, known = audit
        result["peaks"] = sites(ground, free, thickness, source, rect, known)
        result["whole_canvas_slopes"] = dict(ground=slopes(ground, pitch), free=slopes(free, pitch))
        result["whole_canvas_bands"] = material_stats(
            ground, free, thickness, backing, [0, 0, shape[1], shape[0]], pitch)["bands"]
    return result


def coupons(out, source):
    rows = {}
    for grid in (4, 8):
        scale = grid//4
        for support in ("smooth", "prepared"):
            base = geometry(source, "prepared", large=True)
            if support == "smooth":
                base = smooth_arm(base)
            for condition in ("bare", "thin", "depleted", "loaded", "wet", "set"):
                doc = case_study(base, "light" if condition in ("thin", "depleted") else condition)
                if condition == "bare":
                    doc["actions"] = []
                if condition == "depleted":
                    charge, target = doc["actions"]
                    prior = [dict(GESTURE, points=[[t, x, y+offset, *rest]
                             for t, x, y, *rest in GESTURE["points"]]) for offset in (94, 188)]
                    doc["actions"] = [charge, *prior, target]
                rects = {name: [v*scale for v in rect] for name, rect in
                         (("body", RECT), ("tail", TAIL))}
                label = f"coupon-{support}-{condition}-{grid}x"
                rows[label] = capture(regrid(doc, grid), out, label, rects,
                                      [v*scale for v in [44, 30, 200, 52]], visual=grid == 4)
            wet, fixed = (rows[f"coupon-{support}-{condition}-{grid}x"] for condition in ("wet", "set"))
            assert wet["last_stroke"]["picked_up"] > 0 and fixed["last_stroke"]["picked_up"] == 0
            assert (rows[f"coupon-{support}-depleted-{grid}x"]["incoming_brush_load"]
                    < rows[f"coupon-{support}-thin-{grid}x"]["incoming_brush_load"])
    return rows


def main(out):
    out.mkdir(parents=True, exist_ok=False)
    starter = ROOT/"studies/prepared-oil-flat.json"
    prepared = read(starter)
    with np.load(GROUND) as archive:
        source = {k: archive[k] for k in ("plain", "plain_relief_um")}
    raw = source["plain_relief_um"].astype(float)
    source["prepared_reconstructed"] = prepare(raw)
    target = raster(prepared)
    reconstructed = np.pad(source["prepared_reconstructed"], ((0, 0), (0, 300)), mode="symmetric")
    np.testing.assert_array_equal(target, reconstructed.astype("<f4"))
    receipt = dict(format="bristle-prepared-ground-audit/1", review="unreviewed",
                   engine=ENGINE_ID, kernel=NATIVE_ID, machine=platform.platform(),
                   numpy=np.__version__, quantile_percent=QUANTILES,
                   recipe=dict(source=str(GROUND.relative_to(ROOT)), source_sha256=sha(GROUND.read_bytes()),
                               primary="Figure 5a, Matusiak and Kosiuk 2025, doi:10.3390/ma18153636, CC BY 4.0",
                               reconstruction=dict(crop_native_mm=[15, 15], pitch_um=50,
                               waviness_half_amplitude_mm=1.4, primer_sigma_mm=.20, minimum_coat_um=12,
                               nominal_coat_mean_um=55, tooth_sigma_mm=.05, tooth_rms_um=3,
                               tooth_seed=1911, final_minimum_coat_um=1, mean_center=True,
                               extension="reflect x across outer edge at 15 mm; duplicate edge sample"),
                               starter=dict(path=str(starter.relative_to(ROOT)),
                                            sha256=sha(starter.read_bytes())),
                               prepared_reference=asset(prepared),
                               source_stages={k: dict(height_um=summary(v), slopes=slopes(v, 50))
                                              for k, v in source.items()}),
                   light=RAKE, ground_seam=seam(target, 300),
                   result={}, coupon={})
    for name, relpath, checkpoints, rect, known in (
        ("cutbank", CUTBANK, (51,), [125, 160, 128, 70], {"reported": (87, 119)}),
        ("last-tack", TACK+"study.json.gz", (32, 61), [300, 100, 98, 98], {"reported": (332, 124)}),
    ):
        path = ROOT/relpath
        study = read(path)
        np.testing.assert_array_equal(raster(study), target)
        for rev in checkpoints:
            doc = dict(study, actions=study["actions"][:rev])
            for support, arm in (("prepared", doc), ("smooth", smooth_arm(doc))):
                label = f"{name}-{rev}-{support}"
                peak_rect = rect if rev == 32 else [0, 0, 600, 300]
                receipt["result"][label] = capture(
                    arm, out, label, {"passage": rect}, rect,
                    provenance=dict(path=relpath, sha256=sha(path.read_bytes()), arm=support),
                    audit=(source if support == "prepared" else {}, peak_rect, known))
        save(out/"audit.json", receipt)
    receipt["coupon"] = coupons(out, read(START))
    save(out/"audit.json", receipt)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    main(parser.parse_args().output)
