"""Calibrate on the unpaired RealBrush oil overlaps and register the separate paired scans."""
import argparse
import hashlib
import json
import sys
import zipfile
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent / "pickup-film/bench"))
import smudges

PROTOCOL_PATH = Path(__file__).with_name("loaded-crossings.json")
PROTOCOL = json.loads(PROTOCOL_PATH.read_text())
OUT = ROOT / "evidence/loaded-crossings"
FIT = OUT / "development-fit.json"
PAD = 24
FOLDER = PROTOCOL["archive_group"]
PIXEL_SCALE = PROTOCOL["material_units_per_archived_pixel"]
ACROSS = smudges.ACROSS
PULL_ACROSS = np.linspace(-2., 2., 161)


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def save(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, allow_nan=False) + "\n")


def archive():
    if sha(smudges.ARCHIVE) != PROTOCOL["archive_sha256"]:
        raise ValueError("unexpected RealBrush archive")
    return zipfile.ZipFile(smudges.ARCHIVE)


def stem(index):
    return FOLDER + f"overlap{index}"


def read(z, name, mode, size):
    im = smudges.read_image(z, name, mode)
    method = Image.Resampling.BOX if mode == "RGB" else Image.Resampling.NEAREST
    return np.asarray(im.resize(size, method))


def groups(z, name):
    sections = []
    expected = []
    for line in z.read(name).decode().splitlines():
        words = line.split()
        if not words:
            continue
        if words[0][0].isalpha():
            sections.append([])
            expected.append(int(words[2]) if words[0] == "spine" else 2)
        else:
            sections[-1].append(list(map(float, words)))
    if [len(section) for section in sections] != expected:
        raise ValueError(f"point count differs from the declared count in {name}")
    sections = [section for section in sections if section]
    if len(sections) != 2:
        raise ValueError(f"expected donor and receiver in {name}")
    return [np.asarray(s) for s in sections]


def geometry(points, width):
    keep = np.r_[True, np.linalg.norm(np.diff(points, axis=0), axis=1) > 1e-6]
    points = points[keep]
    length = np.r_[0, np.cumsum(np.linalg.norm(np.diff(points, axis=0), axis=1))]
    if len(points) < 2 or width <= 0:
        raise ValueError("invalid recorded stroke path")
    return points, length, width


def locations(geom, across):
    points, lengths, width = geom
    t = np.arange(0, lengths[-1], width / smudges.SAMPLES_PER_WIDTH)
    center = np.column_stack([np.interp(t, lengths, axis) for axis in points.T])
    dx, dy = np.gradient(center, axis=0).T
    normal = np.column_stack((-dy, dx)) / np.maximum(1e-9, np.hypot(dx, dy))[:, None]
    return t / width, center[:, None, :] + normal[:, None, :] * (across * width)[None, :, None]


def rgb_samples(rgb, xy):
    return np.stack([smudges.sample(rgb[..., k], xy) for k in range(3)], axis=-1)


class Pair:
    def __init__(self, z, index, source_widths):
        self.index = index
        self.name = stem(index)
        source = smudges.read_image(z, self.name + ".png", "RGB")
        self.size = tuple(round(n * PIXEL_SCALE) for n in source.size)
        self.photo = np.asarray(source.resize(self.size, Image.Resampling.BOX))
        self.back = read(z, self.name + "_backmask.png", "L", self.size) < 128
        self.front = read(z, self.name + "_frontmask.png", "L", self.size) < 128
        self.paper = np.median(self.photo[~(self.back | self.front)], axis=0)
        self.paths = []
        for coords, ends, width in zip(groups(z, self.name + ".path"), groups(z, self.name + ".ends"), source_widths):
            if np.linalg.norm(coords[0] - ends[1]) + np.linalg.norm(coords[-1] - ends[0]) < (
                    np.linalg.norm(coords[0] - ends[0]) + np.linalg.norm(coords[-1] - ends[1])):
                coords = coords[::-1]
            coords = np.vstack((ends[0], coords, ends[1])) * np.asarray(self.size)
            self.paths.append(geometry(coords, width * PIXEL_SCALE))
        t, self.wake_xy = locations(self.paths[1], ACROSS)
        donors = smudges.sample(self.back.astype(float), self.wake_xy) >= .5
        at_donor = np.flatnonzero(donors[:, abs(ACROSS) < .25].mean(axis=1) >= .1)
        if not at_donor.size:
            raise ValueError(f"centerline missed the donor on {index}")
        self.distance = t - t[at_donor[-1]]
        interior = smudges.sample(self.front.astype(float), self.wake_xy) > .99
        self.incoming = ((t[:, None] > .15) & (t[:, None] < t[at_donor[0]] - .10) &
                         (abs(ACROSS) < .25) & interior)
        self.pull_t, self.pull_xy = locations(self.paths[0], PULL_ACROSS)

    def colors(self, rgb, donor, red_fallback=None):
        donor_region = self.back & ~self.front
        blue = np.median(donor[donor_region], axis=0)
        red_samples = rgb_samples(rgb, self.wake_xy)[self.incoming]
        red_samples = red_samples[np.all(np.isfinite(red_samples), axis=1)]
        red = np.median(red_samples, axis=0) if len(red_samples) >= 12 else red_fallback
        return blue, red


def development():
    with archive() as z:
        listing = z.read(FOLDER + "oil1_smearing.smearList").decode().splitlines()
        ids = [int(Path(row.split()[0]).stem.removeprefix("overlap")) for row in listing[1:] if row.strip()]
        assert int(listing[0]) == len(set(ids)) == len(ids)
        reserved = [i for i in ids if stem(i) + "_before.png" in z.namelist()]
        dev = [i for i in ids if i not in reserved]
        assert dev == PROTOCOL["development"] and reserved == PROTOCOL["reserved"]
        widths, colors = [], []
        for i in dev:
            source_size = smudges.read_image(z, stem(i) + ".png", "RGB").size
            widths.append([smudges.path_geometry(r, source_size)[2] for r in smudges.read_ribs(z, stem(i))])
        chosen = np.median(widths, axis=0)
        for i in dev:
            p = Pair(z, i, chosen)
            blue, red = p.colors(p.photo, p.photo)
            colors.append([blue.tolist(), None if red is None else red.tolist()])
        palette = [np.rint(np.median([row[k] for row in colors if row[k] is not None], axis=0)).astype(int).tolist()
                   for k in range(2)]
    save(FIT, dict(protocol_sha256=sha(PROTOCOL_PATH), archive_sha256=PROTOCOL["archive_sha256"],
                   training_ids=dev, reserved_ids=reserved, source_widths=chosen.tolist(), palette_srgb=palette,
                   training_widths=widths, training_colors=colors))


def fitted():
    fit = json.loads(FIT.read_text())
    if fit["protocol_sha256"] != sha(PROTOCOL_PATH) or fit["training_ids"] != PROTOCOL["development"]:
        raise ValueError("fit belongs to different settings")
    return fit


def optical_blue(rgb, paper, red, blue):
    # Project away the paper-to-receiver color direction. Bare paper and any
    # point on that red dilution line read zero, while the donor reads one.
    red_axis = np.asarray(red) - paper
    blue_axis = np.asarray(blue) - paper
    perpendicular = blue_axis - red_axis * (blue_axis @ red_axis) / (red_axis @ red_axis)
    if np.linalg.norm(perpendicular) < 10:
        raise ValueError("colors cannot separate the donor in this view")
    return (rgb - paper) @ perpendicular / (perpendicular @ perpendicular)


def pull_contrast(rgb, paper, blue):
    strength = np.max(abs(blue - paper))
    if strength < 10:
        raise ValueError("donor contrast is too low")
    return np.max(abs(rgb - paper), axis=-1) / strength


def reference():
    fit = fitted()
    folder = OUT / "photographs"
    folder.mkdir(parents=True, exist_ok=True)
    with archive() as z:
        for i in fit["reserved_ids"]:
            p = Pair(z, i, fit["source_widths"])
            before = read(z, p.name + "_before.png", "RGB", p.size)
            blue, red = p.colors(p.photo, before, np.asarray(fit["palette_srgb"][1], float))
            signal = optical_blue(p.photo, p.paper, red, blue)
            before_paper = np.median(before[~(p.back | p.front)], axis=0)
            before_signal = pull_contrast(before, before_paper, blue)
            coords = p.wake_xy
            np.savez_compressed(folder / f"{i:02d}.npz",
                                wake=smudges.sample(signal, coords).astype("f4"),
                                before=smudges.sample(before_signal, coords).astype("f4"),
                                foundation=smudges.sample(p.back.astype(float), coords).astype("f4"),
                                incoming=p.incoming, distance=p.distance, pull_t=p.pull_t,
                                pull=smudges.sample(before_signal, p.pull_xy).astype("f4"))
            points, lengths, _ = p.paths[0]
            before_visible = before_signal >= PROTOCOL["visible_contrast_fraction"]
            outside_receiver = ~p.front
            shared_donor = (p.back & before_visible & outside_receiver).sum()
            either_donor = ((p.back | before_visible) & outside_receiver).sum()
            save(folder / f"{i:02d}.json", dict(
                id=i, source_size=p.size, paper=p.paper.tolist(), receiver=red.tolist(), donor=blue.tolist(),
                before_paper=before_paper.tolist(), before_mask_iou_outside_receiver=shared_donor / either_donor,
                straightness=lengths[-1] / max(1e-6, np.linalg.norm(points[-1] - points[0])),
                incoming_samples=int(p.incoming.sum())))
            if i in PROTOCOL["first_registration_examples"]:
                Image.fromarray(p.photo).save(folder / f"{i:02d}-crossing.png")
                Image.fromarray(before).save(folder / f"{i:02d}-donor.png")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=["fit", "reference"])
    if p.parse_args().action == "fit":
        development()
    else:
        reference()
