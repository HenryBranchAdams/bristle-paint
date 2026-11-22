"""Run matched oil strokes over digitized solid surfaces using the public ground importer."""
import argparse
import csv
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import numpy as np
from PIL import Image, ImageDraw

from engine import Engine, NATIVE_ID
from group_release_replay import profile
from prepared_ground import case_study, geometry, run
from rework_trials import ROOT, save
from surface_texture import scan


RESEARCH = ROOT / "outputs/paint-physics"
GROUND_PACKER = ROOT / "outputs/flat-oil-ground/bench/pack_ground.py"
WIDTH, HEIGHT = 256, 112
CASES = ("loaded", "light", "wet", "set")
SAMPLES = (4, 8)


def ji_patches():
    path = RESEARCH / "sources/fgp1.png"
    with (RESEARCH / "evidence/ji-archive.csv").open(newline="") as stream:
        entry = next(row for row in csv.DictReader(stream) if row["file"] == path.name)
    codes = scan(path, entry["sha256"])
    h, w = codes.shape
    centers = [(x, y) for y in (h // 4, 3 * h // 4) for x in (w // 4, 3 * w // 4)]
    for i, (cx, cy) in enumerate(centers, 1):
        x, y = cx - WIDTH // 2, cy - HEIGHT // 2
        crop = codes[y:y + HEIGHT, x:x + WIDTH]
        heights = (crop.astype(float) * (500. / 65535.) - 200.).astype("<f4")
        identification = dict(source=entry["download"], scan_sha256=entry["sha256"], origin_xy_samples=[x, y],
                              clipped_fraction=float(((crop == 0) | (crop == 65535)).mean()),
                              basis="Published curvature-filtered relative relief of finished oil on canvas paper")
        yield f"Oil surface {i}", heights, (.05, .05), identification


def pack(starter_path, seed, patch, ident, pitch, folder):
    if patch.ndim != 2 or not np.issubdtype(patch.dtype, np.number) or np.iscomplexobj(patch):
        raise ValueError("supply a real two-dimensional height raster in micrometres")
    if not np.isfinite(patch).all():
        raise ValueError("use a fully measured rectangle")
    raster = folder / "height.npy"
    output = folder / "ground.json"
    np.save(raster, patch.astype("<f4"), allow_pickle=False)
    g = seed["canvas"]["ground_map"]
    datum = float(patch.mean(dtype=np.float64))
    subprocess.run([sys.executable, str(GROUND_PACKER), str(starter_path), str(raster), str(output), "--current",
                    "--sample-id", ident, "--pitch-mm", *map(str, pitch), "--datum-um", str(datum),
                    "--mm-per-unit", str(g["mm_per_unit"]), "--full-indent-um", str(g["full_indent_um"]),
                    "--paint-unit-um", str(g["paint_unit_um"])], cwd=ROOT, check=True)
    doc = json.loads(output.read_bytes())
    packed = doc["canvas"]["ground_map"]
    for key in ("contact_sampling", "tuft_surface", "tip_transfer", "surface_response"):
        assert packed.get(key) == g.get(key), key
    largest_import_delta = None
    if patch.shape == (HEIGHT, WIDTH):
        with Engine(doc) as brush:
            imported = np.asarray(brush.surface("ground_um")).reshape(HEIGHT, WIDTH)
        expected = (patch.astype("<f4").astype(float) - datum).astype("<f4")
        np.testing.assert_allclose(imported, expected, rtol=0, atol=2e-5)
        largest_import_delta = float(np.abs(imported - expected).max())
    return doc, dict(datum_um=datum, pitch_mm=pitch, shape=list(patch.shape),
                     packed_sha256=sha256(output.read_bytes()).hexdigest(), identical_cells_error_um=largest_import_delta)


def plate(all_panels, output):
    labels = ("Smooth", "Modeled primer", next(name for name in all_panels if name not in ("Smooth", "Modeled primer")))
    page = Image.new("RGB", (810, 746), "#f5f2ea")
    words = ImageDraw.Draw(page)
    for column, label in enumerate(labels):
        x = 9 + 267 * column
        for i, case in enumerate(CASES):
            y = 9 + 184 * i
            words.text((x, y), f"{label} / {case}", fill="#20201e")
            im = all_panels[label][case]
            page.paste(im, (x, y + 16))
            detail = im.crop((105, 42, 229, 66)).resize((248, 48), Image.Resampling.NEAREST)
            page.paste(detail, (x, y + 129))
    page.save(output)


def material_detail(path, doc, fields, backings):
    x, y, w, h = 44, 30, 200, 52
    region = np.s_[y:y + h, x:x + w]

    def read(pack, field):
        return np.load(BytesIO(pack.read(field + ".npy")), allow_pickle=False)[region]

    def gray(data, low, high):
        scale = np.clip((data - low) / (high - low), 0., 1.)
        return Image.fromarray(np.rint(scale * 255).astype(np.uint8)).convert("RGB")

    ground = read(fields, "ground_um")
    free = read(fields, "free_surface_um")
    thickness = read(fields, "amount") * doc["canvas"]["ground_map"]["paint_unit_um"]
    low = float(min(ground.min(), free.min()))
    high = max(low + 1., float(max(ground.max(), free.max())))
    ceiling = max(1., float(thickness.max()))
    rect = (x, y, w, h)
    with Engine(doc) as brush:
        for action in doc["actions"]:
            brush.apply(action)
        _, _, diffuse = brush.pixels(rect, albedo=True)
        light = dict(azimuth_deg=315., elevation_deg=28., ambient=.55)
        _, _, raking = brush.pixels(rect, light=light)
    panels = [
        ("Solid relief", gray(ground, low, high), f"{low:.0f} to {high:.0f} µm"),
        ("Wet surface relief", gray(free, low, high), f"{low:.0f} to {high:.0f} µm"),
        ("Deposited thickness", gray(thickness, 0., ceiling), f"0 to {ceiling:.0f} µm"),
        ("Diffuse color", Image.frombytes("RGB", (w, h), diffuse), ""),
        ("Side light", Image.frombytes("RGB", (w, h), raking), "28° elevation"),
        ("Backing contrast remaining", gray(read(backings, "backing_difference"), 0., 1.), "0 to 100%"),
    ]
    page = Image.new("RGB", (1230, 298), "#f5f2ea")
    words = ImageDraw.Draw(page)
    for i, (label, view, scale) in enumerate(panels):
        px, py = 10 + i % 3 * 408, 8 + i // 3 * 148
        words.text((px, py), label, fill="#20201e")
        page.paste(view.resize((2 * w, 2 * h), Image.Resampling.NEAREST), (px, py + 18))
        if scale:
            words.text((px, py + 124), scale, fill="#45413b")
    page.save(path)


def public_replay(doc, reference, out, scratch):
    study = scratch / "measured-overpaint.json"
    session = scratch / "measured-overpaint.sqlite"
    exported = scratch / "exported.json"
    image = scratch / "render.png"
    material = scratch / "material.zip"
    backings = scratch / "backings.zip"
    save(study, case_study(doc, "wet"))
    cli = [sys.executable, str(ROOT / "paint.py")]
    commands = (("serve", session, "--study", study), ("export", session, exported),
                ("render", exported, image), ("measure", exported, material), ("backings", exported, backings))
    for command in commands:
        subprocess.run([*cli, *map(str, command)], cwd=ROOT, input="", text=True, stdout=subprocess.DEVNULL, check=True)
    with Image.open(image) as frame:
        decoded = frame.convert("RGB").tobytes()
    assert decoded == reference.tobytes()
    with ZipFile(material) as fields, ZipFile(backings) as optical:
        receipt = {name: sha256(fields.read(name)).hexdigest() for name in fields.namelist() if name.endswith(".npy")}
        assert {"amount.npy", "occupied.npy", "ground_um.npy", "free_surface_um.npy"} <= receipt.keys()
        for field in ("amount.npy", "tracer.npy"):
            assert optical.read(field) == fields.read(field), field
        backing_sha = sha256(optical.read("backing_difference.npy")).hexdigest()
        material_detail(out / "Material-detail.png", json.loads(exported.read_bytes()), fields, optical)
    assert json.loads(study.read_bytes())["canvas"]["ground_map"] == json.loads(exported.read_bytes())["canvas"]["ground_map"]
    (out / "overpaint.study.json").write_bytes(exported.read_bytes())
    return dict(study_sha256=sha256(exported.read_bytes()).hexdigest(), rgb_sha256=sha256(decoded).hexdigest(),
                measurement_members=receipt, backing_difference_sha256=backing_sha)


def comparison(output, survey=None, pitch=(.05, .05)):
    source = json.loads((ROOT / "studies/artist-flat.json").read_bytes())
    profile(source)
    source["canvas"]["ground_map"]["surface_response"] = "local_relief"
    smooth, primer = (geometry(source, kind) for kind in ("smooth", "prepared"))
    samples = list(ji_patches()) if survey is None else [
        ("Provided mapped surface", np.load(survey, allow_pickle=False), pitch,
         dict(scan_sha256=sha256(survey.read_bytes()).hexdigest(), basis="Provided surface height raster"))]
    panes, readings = {}, []
    report = dict(kernel=NATIVE_ID, profiles_um=[50, 25], extent_mm=[12.8, 5.6], rows=readings)
    with TemporaryDirectory(dir=output) as folder:
        scratch = Path(folder)
        seed = scratch / "starter.json"
        save(seed, smooth)
        inputs = [("Smooth", smooth, dict(basis="Level numerical control")),
                  ("Modeled primer", primer, dict(basis="Prepared proxy over reconstructed cotton"))]
        for name, raster, source_pitch, origin in samples:
            packed, import_info = pack(seed, smooth, raster, name, source_pitch, scratch)
            inputs.append((name, packed, dict(**origin, **import_info)))
        for name, doc, provenance in inputs:
            panes[name] = {}
            record = dict(name=name, source=provenance, runs={})
            readings.append(record)
            for grid in SAMPLES:
                rows = {}
                for label in CASES:
                    row, im = run(doc, name, label, use_source_ground=True, grid=grid)
                    rows[label] = row
                    if grid == SAMPLES[0]:
                        panes[name][label] = im
                wet, fixed = (rows[s] for s in ("wet", "set"))
                # Settling can round the same film into different strata.
                np.testing.assert_allclose(wet["free_relief_before_um"], fixed["free_relief_before_um"],
                                           rtol=0, atol=.01, err_msg=f"change in starting relief for {name}")
                assert wet["stroke"]["picked_up"] > 0 and fixed["stroke"]["picked_up"] == 0
                record["runs"][str(200 // grid)] = rows
                print(name, 200 // grid, [round(rows[c]["mean_red_um"], 3) for c in CASES], flush=True)
        measured, doc, _ = inputs[2]
        report["public_replay"] = public_replay(doc, panes[measured]["wet"], output, scratch)
    plate(panes, output / "Measured-surfaces.png")
    save(output / "surfaces.json", report)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--scan", type=Path, help="Use a measured 12.8 × 5.6 mm height raster instead of the archived oil surface")
    parser.add_argument("--pitch-mm", type=float, nargs=2, default=(.05, .05))
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    comparison(args.output, args.scan, args.pitch_mm)
