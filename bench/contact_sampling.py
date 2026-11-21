"""Distinguish a loaded flat's numerical contact spacing from physical track structure."""
import argparse
import copy
import ctypes
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile

import numpy as np
from PIL import Image, ImageDraw

from loaded_body import regions
from lift_inputs import rgb_samples
from oil_setup import run as artist_sequence
from prepared_ground import prepare
from ground_coupon import GROUND, on_ground
from rework_trials import Engine, NATIVE_ID, ROOT, save
from relief_displacement import kernel

OUT = ROOT / "outputs/paint-physics/evidence/contact-sampling"
BASE = ROOT / "outputs/paint-physics/evidence/pressure-rim/native-crossing-14.json"
# The native kernel measures both distances in base material units.
ARMS = {
    "original": (.72, .78, 1.),
    "half load": (.72, .78, .5),
    "fine tip": (.72, .195, 1.),
    "fine pose": (.18, .78, 1.),
    "fine both": (.18, .195, 1.),
}


def transect_grid(mask, direction):
    """A one-source-pixel grid aligned to the red pull, clipped to its entry mask."""
    along = np.asarray(direction, dtype=float)
    along /= np.linalg.norm(along)
    across = np.array([-along[1], along[0]])
    points = np.argwhere(mask)[:, ::-1]
    start, stop = np.percentile(points @ along, (0, 100))
    left, right = np.percentile(points @ across, (0, 100))
    xy = (np.arange(np.ceil(start), np.floor(stop)+1)[:, None, None]*along
          + np.arange(np.ceil(left), np.floor(right)+1)[None, :, None]*across)
    x, y = np.rint(xy).astype(int).transpose(2, 0, 1)
    inside = (x >= 0) & (x < mask.shape[1]) & (y >= 0) & (y < mask.shape[0])
    inside[inside] &= mask[y[inside], x[inside]]
    return xy, inside


def sections(selected, valid):
    # Include runs cut by a mask boundary. The same ROI is used for all arms.
    def lengths(mask):
        edges = np.diff(np.pad(mask.astype(int), ((0, 0), (1, 1))), axis=1)
        starts = np.argwhere(edges == 1)
        ends = np.argwhere(edges == -1)
        assert np.array_equal(starts[:, 0], ends[:, 0])
        return ends[:, 1] - starts[:, 1]
    result = {"fraction": float(selected[valid].mean())}
    for label, mask in (("along", (selected & valid).T), ("across", selected & valid)):
        runs = lengths(mask)
        result[label] = dict(runs=len(runs), mean_px=float(runs.mean()) if runs.size else None,
                             p90_px=float(np.percentile(runs, 90)) if runs.size else None)
    return result


def signature(rgb, valid):
    contrast = (255.-rgb).max(axis=2)
    result = {name: sections(select, valid) for name, select in
              (("pale", contrast < 26), ("strong", contrast > 80), ("dark_red", rgb[..., 0] < 180))}
    for lag in (1, 3, 7):
        common = valid[:-lag] & valid[lag:]
        result[f"along_rgb_change_{lag}px"] = float(abs(rgb[lag:] - rgb[:-lag])[common].mean())
    return result


def main(archive):
    from matched_receiver import Pair, experiment, smudges
    OUT.mkdir(parents=True, exist_ok=True)
    base = json.loads(BASE.read_text())
    with np.load(GROUND) as ground:
        relief = prepare(ground["plain_relief_um"])
    doc = on_ground(base, relief, "cotton")
    doc["canvas"]["ground_map"]["sample_id"] = "Artist starter prepared profile, local crop"
    doc["format"] = "bristle-paint/2"
    doc["optical_depth_scale"] = 2.
    with ZipFile(archive) as z:
        pair = Pair(z, 14, experiment.fitted()["source_widths"])
        scan = smudges.read_image(z, pair.name+".png", "RGB")
        front, back = [np.array(smudges.read_image(z, pair.name+s, "L")) < 128
                       for s in ("_frontmask.png", "_backmask.png")]
        source_sha = hashlib.sha256(z.read(pair.name+".png")).hexdigest()
    crop, masks = regions(doc, scan, front, back)
    path = np.array(doc["actions"][-1]["points"])
    direction = (path[-1, 1:3] - path[0, 1:3])*np.array(scan.size)/crop[2:]
    xy, valid = transect_grid(masks["entry"], direction)
    reference = rgb_samples(np.asarray(scan, dtype=float), xy)
    assert np.isfinite(reference[valid]).all()
    rows = {"oil scan": signature(reference, valid)}
    views = [("Oil scan", scan)]
    starter = json.loads((ROOT/"studies/artist-oil.json").read_text())
    artist = {}
    substitutions = [("struct Tables {", "static double pose_step=.72; static float tip_step=.78f;\nstruct Tables {"),
                     ("ceil(sweep / .72)", "ceil(sweep / pose_step)"),
                     ("ceil(travel / .78f)", "ceil(travel / tip_step)")]
    with kernel('extern "C" void set_sampling(double pose,float tip){pose_step=pose;tip_step=tip;}', substitutions) as lib:
        lib.set_sampling.argtypes = [ctypes.c_double, ctypes.c_float]
        lib.set_sampling.restype = None
        for label, (pose, tip, load) in ARMS.items():
            lib.set_sampling(pose, tip)
            study = copy.deepcopy(doc)
            study["actions"][2]["amount"] *= load
            with Engine(study) as brush:
                for action in study["actions"]:
                    brush.apply(action)
                w, h, raw = brush.pixels(crop)
                im = Image.frombytes("RGB", (w,h), raw).resize(scan.size, Image.Resampling.BOX)
                pred = rgb_samples(np.asarray(im, dtype=float), xy)
                stats = brush.stats()
                assert abs(stats["balance_error"]) < 4e-6 * stats["supplied"]
                depth = np.asarray(brush.surface("amount", crop)).reshape(h,w)
                # Sample the material cell containing each registered source pixel center.
                ix, iy = np.floor((xy+.5)*[w/scan.width, h/scan.height]).astype(int).transpose(2,0,1)
                local = depth[iy[valid], ix[valid]]
                rows[label] = dict(texture=signature(pred, valid), rgb_mae=float(abs(pred-reference)[valid].mean()),
                                   bare=float((local <= 1e-8).mean()), film_um=float(local.mean()*40),
                                   stats=stats)
            views.append((label.capitalize(), im))
            if load == 1.:
                artist[label] = artist_sequence(label, starter)
    assert artist["original"] == artist_sequence("public engine", starter)
    save(OUT/"trial.json", dict(kernel=NATIVE_ID, source=pair.name+".png", sha256=source_sha,
        driver=str(BASE.relative_to(ROOT)), study_format=doc["format"], marks=rows, artist=artist,
        arms=ARMS, crop_xywh=crop, source_size=scan.size, registered_sites=int(valid.sum())))
    plate = Image.new("RGB", (len(views)*186, 478), "white")
    draw = ImageDraw.Draw(plate)
    for i, (label, frame) in enumerate(views):
        x = i*186
        draw.text((x+5, 5), label, fill="black")
        thumb = frame.copy()
        thumb.thumbnail((180, 245))
        plate.paste(thumb, (x+3, 24))
        draw.text((x+5, 275), "Entry / source pixels", fill="black")
        plate.paste(frame.crop((448,170,628,333)), (x+3, 294))
    plate.save(OUT/"Sampling.png")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    main(parser.parse_args().archive)
