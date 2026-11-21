"""Evaluate the blue-fitted optical proof on unchanged straight donors and loaded red crossings."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image

from crossings import OLD, OUT, PROTOCOL, arrays, clean_window, engine
from fit_lift_film import camera, native
from hiding_power import slab
from lift_photometry import DEST, DESIGN, LINEAR, archive, fitted, make_original, normalize, save, smudges
from loaded_reference import ACROSS, Pair, locations, optical_blue, read, rgb_samples


def project(palette, bare, shade, size, layers):
    paints = [palette["paints"][name] for name in palette["native_pair"]]
    kd, k = (np.array(p["absorption"]) for p in paints)
    sd, s = (np.array(p["scattering"]) for p in paints)
    rgb = LINEAR[bare].reshape(-1, 3)
    offsets = np.asarray(layers["layer_offsets"], dtype=int)
    amount, donor = (np.asarray(layers[key]) for key in ("layer_amount", "layer_donor"))
    count = np.diff(offsets)
    active = np.flatnonzero(count)
    for n in range(count.max(initial=0)):
        active = active[count[active] > n]
        indices = offsets[active] + n
        fraction = np.minimum(1., donor[indices] / amount[indices])[:, None]
        rgb[active] = slab(amount[indices, None], k + (kd - k) * fraction, s + (sd - s) * fraction, rgb[active])
    return camera(rgb.reshape(bare.shape), shade, size)


def analyze(pair, fit, scale, palette):
    i = pair.index
    doc = dict(make_original(pair.size, pair.paths, fit, scale), wet_exchange="film_split")
    _, bare, shade, baseline, layers = native(doc, pair.size, scale)
    proof = project(palette, bare, shade, pair.size, layers)
    if i in (14, 27) and scale == 2:
        Image.fromarray(proof).save(DEST / f"{i}-fitted-film.png")
        assert np.array_equal(baseline, np.asarray(Image.open(OUT / f"contact/2x/{i}-crossing.png")))
    real = arrays(OLD / f"photographs/{i:02d}.npz")
    standard = arrays(OUT / f"contact/{scale}x/{i:02d}.npz")
    scan_receipt = json.loads((OLD / f"photographs/{i:02d}.json").read_text())
    receipt = json.loads((OUT / f"contact/{scale}x/{i:02d}.json").read_text())
    t, xy = locations(pair.paths[1], ACROSS)
    progress = t * pair.paths[1][2] / pair.paths[1][1][-1]
    clean = (real["foundation"] < .01) & (real["before"] < .04) & (standard["prior"] == 0)
    clean &= abs(ACROSS) < .30
    signals, ends, colors = {}, {}, {}
    for key, img, ref in (("scan", pair.photo, scan_receipt), ("native", baseline, receipt), ("film", proof, receipt)):
        paper, red, blue = (np.array(ref[name], float) for name in ("paper", "receiver", "donor"))
        strength = min(np.max(abs(red - paper)), np.max(abs(blue - paper)))
        optical = normalize(rgb_samples(img.astype(float), xy), paper, strength)
        clean &= np.isfinite(optical)
        ends[key] = optical
        colors[key] = rgb_samples(img.astype(float), xy)
        signals[key] = smudges.sample(optical_blue(img.astype(float), paper, red, blue), xy)
    end = clean & ((progress >= .91) & (progress < 1))[:, None]
    row = dict(mark=i, end_samples=int(end.sum()), along_path=[])
    for lo, hi in zip((0., .25, .50, .75, .91), (.25, .50, .75, .91, 1.)):
        window = clean & ((progress >= lo) & (progress < hi))[:, None]
        segment = dict(path_fraction=[lo, hi], samples=int(window.sum()))
        for name, strength in ends.items():
            segment[name] = float((strength[window] < DESIGN["gap_cutoff"]).mean()) if window.any() else None
        row["along_path"].append(segment)
    for key in ends:
        row[key] = dict(end_faint=float((ends[key][end] < DESIGN["gap_cutoff"]).mean()),
                        end_mean_rgb=colors[key][end].mean(axis=0).tolist())
    for key in ("native", "film"):
        row[key]["end_rgb_mae_codes"] = float(abs(colors[key][end] - colors["scan"][end]).mean())
        row[key]["end_gap_disagreement"] = float(np.mean((ends[key][end] < DESIGN["gap_cutoff"])
                                                        != (ends["scan"][end] < DESIGN["gap_cutoff"])))
    for name, lo, hi in (("near", .125, 1.), ("far", 1., 2.)):
        region, _ = clean_window(real, {"existing":standard}, lo, hi, .04)
        target = np.clip(signals["scan"][region], 0, 1)
        for key in signals:
            signal = np.clip(signals[key][region], 0, 1)
            row[key][name + "_blue"] = float(signal.mean())
            row[key][name + "_blue_pixel_error"] = float(abs(signal - target).mean())
    # Independently photographed donor with no red brush. The fitted material must also work here.
    blue = LINEAR[fit["palette_srgb"][0]]
    donor_depth, donor_bare, donor_shade, donor_native, _ = native(doc, pair.size, scale, donor_only=True)
    paint = palette["paints"]["donor"]
    assert np.allclose(blue, LINEAR[list(bytes.fromhex(paint["load_color"][1:]))])
    donor_proof = camera(slab(donor_depth[..., None], np.array(paint["absorption"]),
                              np.array(paint["scattering"]), LINEAR[donor_bare]), donor_shade, pair.size)
    if i == 14 and scale == 2:
        Image.fromarray(donor_proof).save(DEST / "14-fitted-donor.png")
    return row, (donor_native, donor_proof)


def run(scale, raw):
    if raw:
        smudges.ARCHIVE = raw
    fit = fitted()
    path = DEST / "blue-fit-palette.json"
    palette = json.loads(path.read_text())
    ids = PROTOCOL["ids"] if scale == 2 else PROTOCOL["additional_4x_ids"]
    rows = []
    with archive() as source:
        for i in ids:
            p = Pair(source, i, fit["source_widths"])
            row, donors = analyze(p, fit, scale, palette)
            before = read(source, p.name + "_before.png", "RGB", p.size)
            _, xy = locations(p.paths[0], np.linspace(-.65, .65, 51))
            target = smudges.sample(before[:, :, 0].astype(float), xy)
            for name, rgb in zip(("native", "film"), donors):
                row[name]["isolated_donor_red_channel_error"] = float(np.nanmean(abs(smudges.sample(rgb[:, :, 0].astype(float), xy) - target)))
            rows.append(row)
    summary = {k:{m:np.mean([r[k][m] for r in rows], axis=0).tolist() for m in rows[0][k]}
               for k in ("scan", "native", "film")}
    save(DEST / f"blue-fit-held-{scale}x.json", dict(kernel=engine.NATIVE_ID, scale=scale, marks=ids,
         calibration_sha256=hashlib.sha256(path.read_bytes()).hexdigest(), training_ids=fit["training_ids"],
         projection="Native bare ground and relief light in both arms. Same native amounts, ordered layers and RGB endpoints. The two-flux mixture mixes K and S by local deposited donor volume.",
         reference_colors="Existing native reference chips for both simulated readings. Independent photographic reference chips for the scan.",
         equal_mark_means=summary, rows=rows))
    print(scale, len(rows), [(k, round(summary[k]["end_faint"], 4), round(summary[k]["far_blue"], 4)) for k in summary], flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("scale", type=int, choices=(1, 2, 4))
    p.add_argument("--archive", type=Path)
    a = p.parse_args()
    run(a.scale, a.archive)
