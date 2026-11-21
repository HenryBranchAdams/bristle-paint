"""Show registered lifts and two neutral backings at the same positions on the same stroke."""
import io
import json
from statistics import mean
from zipfile import ZipFile

from PIL import Image, ImageDraw

from sheet import BASE, ROOT, font


OUT = ROOT / "evidence/optical-lift"
PAPER, INK, MUTED, RULE = "#f6f4ee", "#232722", "#545c54", "#c8ccc2"


def marked(mark):
    paths = (BASE / f"photographs/{mark}-crossing.png",
             ROOT / f"evidence/contact/2x/{mark}-crossing.png",
             OUT / f"{mark}-fitted-film.png")
    return [Image.open(p).convert("RGB") for p in paths]


def main():
    image = Image.new("RGB", (988, 1154), PAPER)
    d = ImageDraw.Draw(image)
    xs = [32, 350, 668]
    width = 288
    def label(x, y, s, size, bold=False, ink=MUTED):
        d.text((x, y), s, fill=ink, font=font(size, bold))
    def panel(im, x, y):
        d.rectangle((x-1, y-1, x+im.width, y+im.height), outline=RULE)
        image.paste(im, (x, y))
    label(32, 14, "Where the paint runs thin", 39, True, INK)
    label(34, 73, "A red flat crosses wet blue. Each column follows the same recorded path.", 19)
    d.line((32, 116, 955, 116), fill=RULE)
    for x, title in zip(xs, ("Scanned oil", "Current engine", "Optical trial")):
        label(x, 129, title, 24, True, INK)

    study14 = marked(14)
    # Keep the complete reference frame, including the end of the red pull.
    for x, im in zip(xs, study14):
        normal = im.resize((214, 294), Image.Resampling.LANCZOS)
        panel(normal, x + (width-normal.width)//2, 175)

    receipts = json.loads((OUT / "blue-fit-held-2x.json").read_text())["rows"]
    crops = {14:(19, 248, 91, 273), 27:(128, 421, 200, 446)}
    for mark, top, views, title in ((14, 480, study14, "Lift detail from the stroke above"),
                                    (27, 630, marked(27), "Lift detail from a longer pull")):
        label(32, top, title, 20, True, INK)
        label(790, top+2, f"RealBrush study {mark}", 16)
        record = next(r for r in receipts if r["mark"] == mark)
        for x, im, mode in zip(xs, views, ("scan", "native", "film")):
            box = im.crop(crops[mark]).resize((width, 100), Image.Resampling.NEAREST)
            panel(box, x, top+32)
            # End statistics use the registered set of stations documented in the study.
            if mark == 27:
                label(x, top+132, f"{record[mode]['end_faint']:.0%} of end samples pale", 16)

    d.line((32, 797, 955, 797), fill=RULE)
    label(32, 804, "Same simulated deposit on two backings", 21, True, INK)
    with ZipFile(OUT / "crossing-14-backings.zip") as bundle:
        for x, name in zip(xs, ("dark", "light")):
            with Image.open(io.BytesIO(bundle.read(f"{name}-coated.png"))) as im:
                # The archived sensor covers the whole registered photo at twice its pixel density.
                zoom = im.crop(tuple(v*2 for v in crops[14])).resize((220, 76), Image.Resampling.NEAREST)
            panel(zoom, x, 849)
            label(x+228, 871, name.capitalize(), 17)
    label(xs[-1], 850, "In the pale ends, 97% of the", 17, False, INK)
    label(xs[-1], 873, "backing contrast shows through.", 17, False, INK)
    label(xs[-1], 900, "Average over 13 simulated lifts.", 15)

    d.line((32, 945, 955, 945), fill=RULE)
    label(32, 952, "Pale samples along the red pull", 22, True, INK)
    keys = (("scan", "Scanned oil", "#414741"), ("native", "Current engine", "#a8492e"),
            ("film", "Optical trial", "#75548e"))
    for x, (_, name, color) in zip((509, 647, 814), keys):
        d.rectangle((x, 964, x+10, 974), fill=color)
        label(x+16, 955, name, 16)
    bottom = 1097
    for tick in (0, .25, .5):
        y = bottom-round(187*tick)
        label(32, y-11, f"{tick:.0%}", 15)
        d.line((80, y, 954, y), fill=RULE)
    for i, center in enumerate((150, 327, 504, 681, 858)):
        sample = [r["along_path"][i] for r in receipts if r["along_path"][i]["samples"]]
        assert len(sample) == 13
        for j, (key, _, color) in enumerate(keys):
            height = round(187*mean(s[key] for s in sample))
            if height:
                x = center + 23*(j-1)-9
                d.rectangle((x, bottom-height, x+18, bottom-1), fill=color)
        lo, hi = sample[0]["path_fraction"]
        d.text((center, 1101), f"{100*lo:.0f}–{100*hi:.0f}%", font=font(16), fill=MUTED, anchor="mt")
    label(32, 1127, "Distance along the recorded path. Each of the 13 marks contributes equally.", 15)
    image.save(ROOT / "Lift-and-backing.png", optimize=True)


if __name__ == "__main__":
    main()
