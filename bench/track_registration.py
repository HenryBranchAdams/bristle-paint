"""Verify the oil-sheet transects against the authors' extracted strokes and replay their full frames."""
import argparse
import io
import subprocess
import sys
import tempfile
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from matplotlib import font_manager
from track_ground import OUT, MARKS, GROUND, OLD, ROOT, experiment, fit, gesture, on_ground, prepare_mark, rgb_samples, save, smudges, tracks, transects
from track_color import compare, midtones
from thick_oil_pulls import ribs


def body_color(image, pigment):
    rgb = np.asarray(image)
    blue = rgb[...,2][rgb[...,0]<128]
    return dict(red_below_128_pixels=int(len(blue)), blue_p05_p50_p95=np.percentile(blue,[5,50,95]).tolist(),
                blue_below_endpoint_minus_32=float((blue.astype(float)<pigment[2]-32).mean()))


def main(archive):
    p = json.loads(OLD.read_text())
    smudges.ARCHIVE = archive
    with np.load(GROUND) as f:
        relief = f["plain_relief_um"]
    plate = Image.new("RGB",(842,449),"#faf9f5")
    draw = ImageDraw.Draw(plate)
    font = lambda n: ImageFont.truetype(font_manager.findfont("DejaVu Sans"),n)
    draw.text((14,8),"Whole stroke 06",font=font(24),fill="#192f34")
    for x,label in ((14,"Extracted oil scan"),(428,"Simulated flat on cotton")):
        draw.text((x,51),label,font=font(17),fill="#243b40")
    rows = []
    with experiment.archive() as z:
        sheet = np.asarray(smudges.read_image(z,p["group"]+".png","RGB"),dtype=float)
        params = fit(z,p,sheet)
        for mark in MARKS:
            crop = Image.open(io.BytesIO(z.read(f'{p["group"]}_stroke{mark:02}.png'))).convert("RGB")
            points = ribs(z,p["group"],mark)
            src = points[:,:3].reshape(-1,2)*[sheet.shape[1],sheet.shape[0]]
            dest = points[:,3:].reshape(-1,2)*crop.size
            def homogeneous(x):
                return np.concatenate((x,np.ones((*x.shape[:-1],1))),axis=-1)
            affine = np.linalg.lstsq(homogeneous(src),dest,rcond=None)[0]
            rms = np.sqrt(np.mean(np.sum((homogeneous(src)@affine-dest)**2,axis=1)))
            doc,center,lengths,_,_,low = prepare_mark(z,p,params,mark,sheet)
            xy = transects(center,lengths,params["width_px"])
            master = rgb_samples(sheet,xy)
            # Some of the fixed transverse margin lies beyond the author's crop.
            # Preserve this as white and report how much of the comparison uses it.
            coords = homogeneous(xy)@affine
            extracted = rgb_samples(np.asarray(crop,dtype=float),coords)
            outside = ~np.isfinite(extracted[...,0])
            extracted[outside] = params["paper"]
            rows.append(dict(mark=mark,extracted_body=body_color(crop,params["pigment"]),fit_rms_crop_px=float(rms),outside_fraction=float(outside.mean()),
                             sheet_to_crop_matrix=affine.tolist(),
                             mean_abs_rgb=np.abs(master-extracted).mean(axis=(0,1)).tolist(),
                             median_color_match=compare(midtones(master),midtones(extracted)),
                             scan=tracks(extracted,params)))
            if mark==6:
                trial = on_ground(gesture(doc,1,2),relief,"cotton")
                packed = OUT/"cotton-lift.json"
                assert trial == json.loads(packed.read_text())
                reports = {}
                with tempfile.TemporaryDirectory() as tmp:
                    for name in ("native","fitted"):
                        output = Path(tmp)/(name+".png")
                        command = [sys.executable, str(ROOT/"paint.py"), "render", str(packed), str(output)]
                        if name == "fitted":
                            command.extend(["--film-palette", str(OUT/"blue-film.json")])
                        result = json.loads(subprocess.check_output(command))
                        assert Path(result.pop("image")) == output.resolve()
                        reports[name] = result
                    with Image.open(output) as image:
                        fitted_image = image.convert("RGB")
                assert reports["native"]["image_sha256"] != reports["fitted"]["image_sha256"]
                material = {k:v for k,v in reports["native"].items() if k not in ("image_sha256","film_palette_sha256")}
                assert all(reports["fitted"][k]==v for k,v in material.items())
                save(OUT/"cli-replay.json",dict(mark=mark,reports=reports))
                # Invert the author's sheet-to-crop mapping into PIL's
                # output-to-input transform. RGB interpolation is display-only.
                back = np.linalg.inv(np.c_[affine,[0,0,1]])[:,:2]
                back[-1] -= low
                transform = (back*p["native_units_per_source_pixel"]*p["scale"]).T.ravel()
                sim = fitted_image.transform(crop.size,Image.Transform.AFFINE,
                        transform.tolist(),Image.Resampling.BILINEAR,fillcolor="white")
                rows[-1]["simulated_body"] = body_color(sim,params["pigment"])
                plate.paste(crop,(14,87))
                plate.paste(sim,(428,87))
    save(OUT/"registration.json",dict(rows=rows))
    plate.save(OUT/"Whole-stroke-06.png")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive",type=Path)
    main(parser.parse_args().archive)
