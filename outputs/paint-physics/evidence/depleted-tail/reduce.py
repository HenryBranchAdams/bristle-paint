"""Reduce this diagnostic’s existing public capture and measurement exports."""

import argparse
import gzip
import json
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

import numpy as np
from PIL import Image
from test_relief_replay import fields

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("directory", type=Path)
d = parser.parse_args().directory


def digest(data):
    return sha256(data).hexdigest()


def read(file):
    return json.loads((d / file).read_text())
manifest = read("capture/manifest.json")
vx, vy, vw, vh = manifest["view_xywh"]
halo_x, halo_y = manifest["capture_xywh"][:2]
cx, cy = halo_x + vx, halo_y + vy
width, height = manifest["canvas_wh"]
decoded = {}
with (d / "capture/fields.bin").open("rb") as stream:
    for rev in (0, 2, 4):
        frame = next(f for f in reversed(manifest["frames"]) if f["revision"] == rev)
        rgb, surface = fields(stream, manifest, frame)
        assert digest(rgb) == frame["albedo_sha256"]
        assert digest(surface) == frame["surface_sha256"]
        view = np.s_[vy:vy+vh, vx:vx+vw]
        decoded[rev] = (np.frombuffer(rgb, "u1").reshape(height, width, 3)[view],
                        np.frombuffer(surface, "<f4").reshape(height, width)[view])
        Image.fromarray(decoded[rev][0]).save(d / f"native-{rev}.png")

def measure(name):
    with ZipFile(d / f"{name}.zip") as z:
        arrays = {key: np.load(BytesIO(z.read(key + ".npy")), allow_pickle=False)
                  for key in ("amount", "occupied", "tracer", "ground_um", "free_surface_um")}
        return arrays, json.loads(z.read("metadata.json"))

blank, blank_meta = measure("bare")
before_third, _ = measure("before-third")
assert not blank["amount"].any()
assert np.array_equal(blank["free_surface_um"][cy:cy+vh, cx:cx+vw], decoded[0][1])
roi = read("roi.json")
results = {}
for name, rev, region, before in (
    ("first", 2, "first_pull_xywh", blank),
    ("tail", 4, "tail_xywh", before_third),
):
    data, meta = measure("first" if rev == 2 else "final")
    assert np.array_equal(data["ground_um"], blank["ground_um"])
    assert np.array_equal(data["free_surface_um"][cy:cy+vh, cx:cx+vw], decoded[rev][1])
    x, y, w, h = roi[region]
    rect = np.s_[y:y+h, x:x+w]
    color_rect = np.s_[y-cy:y-cy+h, x-cx:x-cx+w]
    amount = data["amount"][rect].astype("f8")
    assert not before["amount"][rect].any()
    thickness = amount * meta["ground_map"]["paint_unit_um"]
    surface = (data["free_surface_um"][rect].astype("f8") - data["ground_um"][rect])
    assert np.allclose(surface, thickness, rtol=0, atol=1e-4)
    assert np.array_equal(data["occupied"][rect], amount > 0)
    delta = decoded[rev][0][color_rect].astype("i2") - decoded[0][0][color_rect]
    max_delta = np.abs(delta).max(axis=2)
    masks = [amount == 0, (thickness > 0) & (thickness < 1), thickness >= 1]
    assert np.all(np.sum(masks, axis=0) == 1)
    native_volume = float((amount - before["amount"][rect]).sum() * meta["cell_area_material_units2"])
    tag_volume = float(data["tracer"][rect].astype("f8").sum() * meta["cell_area_material_units2"])
    pitch_x, pitch_y = meta["ground_map"]["pitch_mm"]
    bins = {}
    for label, mask in zip(("bare", "positive_below_1um", "at_least_1um"), masks, strict=True):
        n = int(mask.sum())
        bins[label] = dict(sites=n, fraction=n / amount.size,
                           mean_rgb_delta=delta[mask].mean(axis=0).tolist() if n else None,
                           same_rgb_sites=int(np.count_nonzero(mask & (max_delta == 0))),
                           median_max_channel_delta=float(np.median(max_delta[mask])) if n else None)
    colors = np.array([[238, 233, 220], [120, 174, 192], [34, 66, 111]], dtype="u1")
    classes = masks[1].astype("u1") + masks[2].astype("u1") * 2
    Image.fromarray(colors[classes]).resize((w*4, h*4), Image.Resampling.NEAREST).save(d / f"{name}-coverage.png")
    # Linear 0–3 µm scale, with thickness above 3 µm clipped in this image only.
    ramp = np.minimum(thickness / 3, 1)[..., None]
    depth_rgb = np.rint(colors[0] + (colors[2].astype(float) - colors[0]) * ramp).astype("u1")
    Image.fromarray(depth_rgb).resize((w*4, h*4), Image.Resampling.NEAREST).save(d / f"{name}-thickness.png")
    results[name] = dict(revision=rev, revision_id=meta["revision_id"], roi=roi[region], bins=bins,
                         net_retained_native_volume=native_volume, net_retained_mm3=float(thickness.sum())*pitch_x*pitch_y/1000,
                         tagged_retained_native_volume=tag_volume,
                         mean_thickness_um=float(thickness.mean()), max_thickness_um=float(thickness.max()),
                         bare_columns=int((amount == 0).all(axis=0).sum()),
                         max_thickness_by_column_um=thickness.max(axis=0).tolist(),
                         max_surface_vs_amount_error_um=float(np.abs(surface-thickness).max()),
                         brush_inventory=read(f"{'first' if rev==2 else 'final'}-stock.json"))
    top = 0 if rev == 2 else 200
    Image.fromarray(decoded[rev][0]).crop((0, top-cy, vw, top-cy+100)).resize(
        (464,400), Image.Resampling.NEAREST).save(d / f"native-detail-{rev}.png")

tail_receipt, flat_receipt = (read("tail-" + kind + ".json") for kind in ("relief","flat"))
exclude = {"flat", "image"}
assert {k:v for k,v in tail_receipt.items() if k not in exclude} == {k:v for k,v in flat_receipt.items() if k not in exclude}
assert tail_receipt["flat"] is False and flat_receipt["flat"] is True
lit, flat = [np.asarray(Image.open(d / ("tail-" + kind + ".png")).convert("RGB"), dtype="i2")
             for kind in ("relief","flat")]
change = np.abs(lit - flat).max(axis=2)
sample = int(tail_receipt["sample"])
assert manifest["frames"][sample]["revision"] == 4
first_receipt = read("first-relief.json")
assert first_receipt["revision"] == 2 and first_receipt["flat"] is False
tail_receipt.pop("image")
first_receipt.pop("image")
paths = ["study.json", "study.sqlite", "roi.json", "capture/manifest.json", "capture/fields.bin",
         "native-detail-2.png", "native-detail-4.png", "first-coverage.png", "tail-coverage.png",
         "first-thickness.png", "tail-thickness.png", "first-relief.png", "tail-relief.png", "tail-flat.png",
         "bare.zip", "first.zip", "before-third.zip", "final.zip"]
study = read("study.json")
archive = Path(__file__).resolve().parents[1] / "successive-pull-pause/report.json.gz"
with gzip.open(archive) as source:
    archived = json.load(source)
historic = archived["cases"]["prepared-light"]["50um"]["waits"]["0ms"]
with Image.open(d / "full.png") as full:
    decoded_full_rgb = digest(full.convert("RGB").tobytes())
assert decoded_full_rgb == historic["public_rgb"]
assert all((d/"capture"/name).read_bytes() == (d/"journal-capture"/name).read_bytes()
           for name in ("fields.bin", "manifest.json"))
summary = dict(format="bristle-depleted-tail-diagnostic/1", base="3a8664a29d49fcae901246f49a8c5a65eb13ddd1",
               sha256={name: digest((d / name).read_bytes()) for name in paths},
               actions_sha256=digest(json.dumps(study["actions"], separators=(",", ":")).encode()),
               ground_height_bytes_sha256=digest(blank["ground_um"].tobytes()),
               capture_manifest_and_fields_match_journal=True,
               archived_kernel=archived["kernel"],
               full_appearance_decoded_rgb_sha256=decoded_full_rgb,
               engine=blank_meta["engine"], kernel=blank_meta["kernel"],
               roi_basis=roi["basis"], checkpoints=results,
               relit=dict(tail=tail_receipt, first=first_receipt, camera_tilt_degrees=0,
                          changed_pixels=int((change>0).sum()), pixels_changed_at_least_3=int((change>=3).sum()),
                          mean_max_rgb_code_delta=float(change.mean()), peak_channel_delta=int(change.max())))
(d / "receipt.json").write_text(json.dumps(summary, indent=2) + "\n")
for name, row in results.items():
    print(name, {k:v for k,v in row.items() if k not in {"brush_inventory","max_thickness_by_column_um"}})
print({k:v for k,v in summary["relit"].items() if k not in {"tail","first"}})
