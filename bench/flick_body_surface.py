"""Replay the contact-clock flick onto smooth and prepared ground, wet blue and set blue."""
import json

import numpy as np
from PIL import Image, ImageDraw

from flick_surface import PATCHES, compare
from press_impression import ROOT, action, save
from engine import NATIVE_ID

OUT = ROOT / "outputs/paint-physics/evidence/flick-body"


def main():
    starter = json.loads((ROOT/"studies/contact-clock-flat.json").read_text())
    rows = []
    max_initial_height_delta_um = {}
    plate = Image.new("RGB", (4*207, 2*224), "#f6f3ec")
    pen = ImageDraw.Draw(plate)
    for j, support in enumerate(("smooth", "prepared")):
        cases = {}
        start_heights = {}
        for i, case in enumerate(("light", "loaded", "wet", "set")):
            row, image = compare(starter, support, case, stroke=action("filmed", "moving"), receivers=True)
            start_heights[case] = row.pop("initial_surface_um")
            cases[case] = row
            rows.append(row)
            x, y = i*207+3, j*224+3
            pen.text((x,y), f"{support} / {case}", fill="black")
            plate.paste(image,(x,y+16))
            x0,y0,w,h = PATCHES["crossing"]
            patch = image.crop((x0,y0,x0+w,y0+h)).resize((w*3,h*3), Image.Resampling.NEAREST)
            plate.paste(patch,(x,y+177))
        delta = float(np.max(np.abs(start_heights["wet"] - start_heights["set"])))
        max_initial_height_delta_um[support] = delta
        assert delta < .001, (support, delta)
        for patch in PATCHES:
            assert abs(cases["wet"]["patches"][patch]["relief_before_um"] -
                       cases["set"]["patches"][patch]["relief_before_um"]) < .001
        for fresh, aged in zip(cases["wet"]["clean_prints"], cases["set"]["clean_prints"]):
            assert fresh["donor"] > 0 and aged["donor"] == 0
    for a,b in zip(rows[:4],rows[4:]):
        assert a["case"] == b["case"] and a["load"] == b["load"]
    save(OUT/"support.json", dict(kernel=NATIVE_ID, patches=PATCHES, max_initial_height_delta_um=max_initial_height_delta_um, rows=rows))
    plate.save(OUT/"Surfaces.png")


if __name__ == "__main__":
    main()
