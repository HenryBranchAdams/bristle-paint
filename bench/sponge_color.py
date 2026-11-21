"""Use the oil-on-sponge specimens only to check color inference in sparse paint."""
import argparse
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile

import numpy as np
from PIL import Image, ImageDraw

from ferrule_turn import source_image
from terminal_turn import registered_end
from prepared_ground import prepare
from track_ground import GROUND, OLD, fit, gesture, on_ground, prepare_mark, rgb_samples, smudges
from rework_trials import Engine, ROOT, save

OUT = ROOT / "outputs/paint-physics/evidence/contact-sampling"


def main(archive):
    OUT.mkdir(parents=True, exist_ok=True)
    protocol = json.loads(OLD.read_text())
    group = protocol["group"] = "Dataset/shape/oil3/oil3"
    calibration = json.loads((OUT.parent/"loaded-body/sparse-color.json").read_text())
    pitch = protocol["scale"] * protocol["native_units_per_source_pixel"]
    with ZipFile(archive) as z, np.load(GROUND) as ground:
        assert "10 oil with spunge (oil3)" in z.read("Dataset/Readme.txt").decode()
        sheet = np.asarray(smudges.read_image(z, group+".png", "RGB"), dtype=float)
        params = fit(z, protocol, sheet)
        assert params["pigment"] == calibration["stock_pigment"]
        base, center, length, q, samples, low = prepare_mark(z, protocol, params, 4, sheet)
        scan = source_image(z, group, 4)
        _, _, _, t = registered_end(z, group, 4, sheet, scan, center, length, params)
        doc = on_ground(gesture(base, 1., 2), prepare(ground["plain_relief_um"].astype(float)), "cotton")
    doc.update(format="bristle-paint/2", optical_depth_scale=2.)
    paper = np.array(params["paper"])
    ref = rgb_samples(np.asarray(scan, dtype=float), samples@t[:2]+t[-1])
    inside = np.isfinite(ref).all(axis=2) & ((q >= .25) & (q <= .75))[:, None]
    change = (paper-ref).max(axis=2)
    selections = {"body": inside, "pale": inside & (change < 26), "strong": inside & (change > 80)}
    receipt = {}
    frames = [scan]
    material = None
    for label, color in (("spine", params["pigment"]), ("colored patches", calibration["dark_patch_rgb"])):
        doc["actions"][0]["color"] = "#" + bytes(color).hex()
        with Engine(doc) as brush:
            for action in doc["actions"]:
                brush.apply(action)
            w, h, raw = brush.pixels()
            frame = Image.frombytes("RGB", (w, h), raw)
            pred = rgb_samples(np.asarray(frame, dtype=float), (samples-low)*pitch)
            digest = hashlib.sha256()
            for field in ("amount", "tracer", "mobile", "bound", "bound_tracer"):
                digest.update(brush.surface(field))
            stats = brush.stats()
            state = (digest.hexdigest(), stats["on_paper"], stats["brushes"]["flat"]["load"])
            if material is not None:
                assert material == state
            material = state
            assert abs(stats["balance_error"]) < 4e-6*stats["supplied"]
        inv = np.linalg.inv(np.vstack([t.T, [0,0,1]]))[:2]
        inv[:, 2] -= low
        frames.append(frame.transform(scan.size, Image.Transform.AFFINE, (inv*pitch).ravel(),
                                      Image.Resampling.BILINEAR, fillcolor=tuple(params["paper"])))
        receipt[label] = dict(rgb=color, material=digest.hexdigest(), canvas_volume=state[1], brush_volume=state[2],
                              errors={name:float(abs(pred-ref)[mask].mean()) for name, mask in selections.items()})
    plate = Image.new("RGB", (3*242, 325), "white")
    draw = ImageDraw.Draw(plate)
    mid = np.rint(center[len(center)//2]@t[:2]+t[-1]).astype(int)
    for j, (frame, label) in enumerate(zip(frames, ("Physical oil / sponge", "Flat / spine estimate", "Flat / colored patches"))):
        x = j*242+5
        draw.text((x,7), label, fill="black")
        thumb = frame.copy()
        thumb.thumbnail((232,155))
        plate.paste(thumb, (x,28))
        plate.paste(frame.crop((mid[0]-114,mid[1]-70,mid[0]+114,mid[1]+70)), (x,179))
    plate.save(OUT/"Sponge-color.png")
    save(OUT/"sponge-color.json", dict(source="Dataset/Readme.txt and "+group+"_stroke04.png", development=[0,1,2,3],
         evaluated=4, sample_counts={name:int(mask.sum()) for name,mask in selections.items()}, results=receipt))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    main(parser.parse_args().archive)
