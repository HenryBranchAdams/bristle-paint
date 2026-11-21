"""Compare visible breaks in real paint with gaps in a published view of the same scanned linen marks."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

import numpy as np
from PIL import Image

from linen_paths import profiles, real_results


def normalized_shape(picture, cutoff):
    rgb = np.asarray(picture, dtype=float)
    color = rgb[:, :, 0] - rgb[:, :, 2]
    mask = color > max(15, cutoff * np.percentile(color, 95))
    y, x = np.where(mask)
    # Trim isolated compression specks, then use the same view of the lines and both arches.
    box = (int(np.quantile(x, .0005)), int(np.quantile(y, .0005)),
           int(np.quantile(x, .9995)) + 1, int(np.quantile(y, .9995)) + 1)
    silhouette = Image.fromarray(mask.astype("uint8") * 255).crop(box)
    return np.asarray(silhouette.resize((140, 70), Image.Resampling.BOX)) > 127


def photo_bands(image, top, split_at, bottom_at):
    rgb = np.asarray(image, dtype=float)
    y, x = np.indices(rgb.shape[:2])
    color = (rgb[:, :, 0] - rgb[:, :, 2]) / 255.
    split = split_at(x)
    return dict(upper_linen=profiles(color, (y >= top) & (y < split)),
                lower_linen=profiles(color, (y >= split) & (y < bottom_at(x))))


def match_sample(pdf, folder):
    prefix = folder / "sheets"
    subprocess.run(["pdfimages", "-j", "-f", "2", "-l", "2", str(pdf), str(prefix)], check=True)
    sheets = [("1a", "001", "e2bd78c10961dfb2ddaa80d333ebf45d015909cbead1b702b60191a419489e9f", (0,147,297,444)),
              ("1b", "002", "2df065653cb23ce640c668357f58a2f42a3eeaf8393de8579489fbf775b7b6d9", (0,150,300,450))]
    views = {}
    for name, idx, digest, rows in sheets:
        source = prefix.with_name("sheets-" + idx + ".jpg")
        assert hashlib.sha256(source.read_bytes()).hexdigest() == digest
        with Image.open(source) as sheet:
            for row in range(3):
                for col in range(2):
                    region = (round(col * sheet.width / 2) + 2, rows[row] + 3,
                              round((col + 1) * sheet.width / 2) - 2, rows[row+1] - 2)
                    views[f"{name}_row{row+1}_column{col+1}"] = sheet.crop(region).convert("RGB")
    scores = {}
    with Image.open(folder / "figure-003.jpg") as ref:
        for threshold in (.20, .45, .65):
            target = normalized_shape(ref, threshold)
            result = {}
            for key, view in views.items():
                other = normalized_shape(view, threshold)
                result[key] = float(2 * (target & other).sum() / (target.sum() + other.sum()))
            scores[str(threshold)] = dict(sorted(result.items(), key=lambda item: item[1], reverse=True))
        # At half-size the early streak widths in the detailed figure match the smaller sheet.
        half = ref.resize((round(ref.width / 2), round(ref.height / 2)), Image.Resampling.BOX)
        fy, fx = half.height / ref.height, half.width / ref.width
        reduced = photo_bands(half, 9 * fy, lambda x: (81 - .020 * x / fx) * fy, lambda x: 143 * fy)
    sheet = photo_bands(views["1a_row3_column1"], 5, lambda x:39-.017*x, lambda x:66-.015*x)
    return scores, dict(figure_1a_small_panel=sheet, figure_12a_area_reduced=reduced)


def scan_series(pdf):
    # real_results checks the exact PDF and the identity of the embedded photograph.
    photographed = real_results(pdf)
    expected = "951ab9fed3b7aade6164287ad9b9ed0cbc93eea705715b0fda092e6d521263c4"
    with tempfile.TemporaryDirectory() as folder:
        prefix = Path(folder) / "figure"
        subprocess.run(["pdfimages", "-j", "-f", "6", "-l", "6", str(pdf), str(prefix)], check=True)
        picture = prefix.with_name("figure-005.jpg")
        if hashlib.sha256(picture.read_bytes()).hexdigest() != expected:
            raise ValueError("Unexpected embedded paint-only rendering")
        rgb = np.asarray(Image.open(picture).convert("RGB"), dtype=float)
        identity, scale_check = match_sample(pdf, Path(folder))
    red_excess = rgb[:, :, 0] - np.maximum(rgb[:, :, 1], rgb[:, :, 2])
    y, x = np.indices(red_excess.shape)
    boundary = 74 - .011 * x
    bands = dict(upper_linen=(y >= 3) & (y < boundary),
                 lower_linen=(y >= boundary) & (y < 140 - .011 * x))
    scan = {}
    for name, region in bands.items():
        scan[name] = {}
        for threshold in (20, 40, 70, 90):
            projected_paint = (red_excess > threshold).astype(float)
            result = profiles(projected_paint, region)
            # A categorical mask has the same gap fractions at any cutoff strictly between zero and one.
            fractions = result.pop("gap_fraction_in_central_60pct")
            assert fractions["0.15"] == fractions["0.35"] == fractions["0.65"]
            result["gap_fraction"] = fractions["0.35"]
            scan[name][str(threshold)] = result
    return dict(source="Werner et al. 2025, Figure 12a and 12c", scan_image_sha256=expected,
                coordinate="Left to right, deciles of each visible mark and central 60% of its early width",
                scan_measure="Fraction outside the red mesh footprint in the published projected view",
                photo_measure="Fraction below each cutoff relative to the early paint contrast",
                photograph=photographed, projected_scan=scan, sheet_panel_dice_scores=identity,
                same_mark_photographic_scale_check=scale_check)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(scan_series(args.pdf), indent=2, allow_nan=False) + "\n")
