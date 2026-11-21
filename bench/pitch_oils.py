"""Compare material refinement with three real thick-oil endings at source-pixel spacing."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from matplotlib import font_manager

from material_pitch import OUT, save
from ferrule_turn import ribs, source_image
from track_ground import GROUND, OLD, Engine, experiment, fit, gesture, on_ground, prepare_mark, rgb_samples, smudges, transects
from material_grid import regrid
from film_view import FilmView
from engine import NATIVE_ID, reduce_view


def main(archive):
    protocol = json.loads(OLD.read_text())
    smudges.ARCHIVE = archive
    with np.load(GROUND) as maps:
        relief = maps["plain_relief_um"]
    plate = Image.new("RGB", (886, 472), "#ffffff")
    draw = ImageDraw.Draw(plate)
    font = lambda n: ImageFont.truetype(font_manager.findfont("DejaVu Sans"), n)
    draw.text((16, 8), "Oil at the end of a flat-brush pull", font=font(21), fill="#14272b")
    for i, title in enumerate(("Oil scan", "1× material", "4× material", "8× material", "8× at 1× view", "8× fitted blue")):
        draw.text((48+138*i, 41), title, font=font(14), fill="#14272b")
    rows = []
    with experiment.archive() as z:
        group = protocol["group"]
        sheet = np.asarray(smudges.read_image(z, group+".png", "RGB"), dtype=float)
        params = fit(z, protocol, sheet)
        paper = np.array(params["paper"])
        contrast_range = np.max(abs(paper - params["pigment"]))
        for j, mark in enumerate((4, 9, 14)):
            base, center, lengths, _, _, low = prepare_mark(z, dict(protocol, scale=1), params, mark, sheet)
            doc = on_ground(gesture(base, 1, 2), relief, "cotton")
            xy = transects(center, lengths, params["width_px"])
            scan = source_image(z, group, mark)
            points = ribs(z, group, mark)
            src = points[:, :3].reshape(-1, 2) * [sheet.shape[1], sheet.shape[0]]
            dst = points[:, 3:].reshape(-1, 2) * scan.size
            transform = np.linalg.lstsq(np.c_[src, np.ones(len(src))], dst, rcond=None)[0]
            mapped = xy @ transform[:2] + transform[-1]
            valid = (mapped[..., 0]>=0)&(mapped[..., 0]<scan.width-1)&(mapped[..., 1]>=0)&(mapped[..., 1]<scan.height-1)
            observed = rgb_samples(np.asarray(scan,dtype=float), mapped)
            valid &= np.isfinite(observed).all(axis=-1)
            measured = observed[valid]
            target = np.max(abs(measured - paper), axis=-1) / contrast_range
            assert len(target)>0, (mark, mapped.min(axis=(0,1)), mapped.max(axis=(0,1)), scan.size)
            # Keep the native extracted scan pixels in the plate. Project each
            # simulated view onto this same source box for direct comparison.
            end = center[-1] @ transform[:2] + transform[-1]
            left, top = np.floor(end - 60).astype(int)
            patch = Image.new("RGB", (120, 120), tuple(params["paper"]))
            patch.paste(scan, (-left, -top))
            y = 66+132*j
            draw.text((7, y+48), f"{mark:02}", font=font(15), fill="#14272b")
            plate.paste(patch, (48, y))
            inverse = np.linalg.inv(np.vstack([transform.T, [0,0,1]]))
            unit = protocol["native_units_per_source_pixel"]
            for col, (scale, divisor, fitted) in enumerate(((1,1,False),(4,1,False),(8,1,False),
                                                            (8,8,False),(8,1,True)), 1):
                if divisor == 1 and not fitted:
                    study = regrid(doc, scale)
                    with Engine(study) as brush:
                        if scale==8:
                            projection = FilmView(brush, OUT.parent/"track-ground/blue-film.json", study["actions"])
                        for action in study["actions"]:
                            brush.apply(action)
                        pixels = brush.pixels()
                        if scale==8:
                            fitted_pixels = projection.pixels()
                w, h, raw = reduce_view(fitted_pixels if fitted else pixels, divisor)
                rgb = np.frombuffer(raw, np.uint8).reshape(h, w, 3)
                pitch = unit*scale/divisor
                samples = rgb_samples(rgb.astype(float), (xy-low)*pitch)[valid]
                predicted = np.max(abs(samples-paper), axis=-1)/contrast_range
                assert np.isfinite(predicted).all()
                translate = inverse[:2, :2] @ [left, top] + inverse[:2, 2] - low
                matrix = pitch * np.column_stack([inverse[:2,:2], translate])
                pix = Image.fromarray(rgb).transform((120,120), Image.Transform.AFFINE, matrix.ravel(),
                          resample=Image.Resampling.BILINEAR, fillcolor=tuple(params["paper"]))
                plate.paste(pix,(48+col*138, y))
                rows.append(dict(mark=mark, material_scale=scale, view_divisor=divisor, fitted_optics=fitted,
                                 valid_native_samples=len(target), total_stations=valid.size,
                                 observed_pale=float((target<.12).mean()), replay_pale=float((predicted<.12).mean()),
                                 observed_dark=float((target>.65).mean()), replay_dark=float((predicted>.65).mean()),
                                 contrast_mae=float(np.abs(target-predicted).mean())))
    OUT.mkdir(exist_ok=True, parents=True)
    plate.save(OUT/"Oil-endings.png")
    save(OUT/"oil-endings.json", dict(kernel=NATIVE_ID, archive_sha256=experiment.sha(archive),
                                      ground_sha256=hashlib.sha256(GROUND.read_bytes()).hexdigest(), rows=rows))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    main(parser.parse_args().archive)
