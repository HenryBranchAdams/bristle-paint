"""Replay the delayed fourth lift on smooth and prepared coupons at the same charge."""
import json

import numpy as np
from PIL import Image, ImageDraw

from flick_surface import compare
from pressed_flank import OUT, REGISTERED, path, setup
from wet_tile import NATIVE_ID, save

# Fixed image coordinates, chosen from the registered fourth gesture before
# comparing the coupons. Include the donor (y=91) and the narrowing release.
PATCHES = {"body": (118, 48, 26, 16), "crossing": (86, 83, 32, 17),
           "tail": (61, 119, 36, 22), "ending": (46, 145, 36, 22)}
CROP = (0, 0, 182, 200)


def main(*, wet_tip_shape=None, bundle_contact=None, output=OUT):
    mark = json.loads((REGISTERED / "comparison.json").read_text())["marks"][3]
    starter = setup(mark["paper"])
    if wet_tip_shape is not None:
        starter["wet_tip_shape"] = wet_tip_shape
    if bundle_contact is not None:
        starter["bundle_contact"] = bundle_contact
    stroke, _, _ = path(starter, mark, "late")
    cases = ("loaded", "light", "wet", "set")
    sheet = Image.new("RGB", (4 * 192, 2 * 267), "#faf8f4")
    draw = ImageDraw.Draw(sheet)
    rows = []
    for i, support in enumerate(("smooth", "prepared")):
        for j, case in enumerate(cases):
            row, image = compare(starter, support, case, stroke=stroke, receivers=True,
                                 height_bands=True, crop=CROP, patches=PATCHES, paint_color="#dfc2b3")
            initial = row.pop("initial_surface_um")
            if case == "wet":
                wet_height = initial
                assert row["donor_held"] > 0 and all(p["donor"] > 0 for p in row["clean_prints"])
            if case == "set":
                np.testing.assert_allclose(initial, wet_height, atol=.001, rtol=0)
                assert row["donor_held"] == 0 and all(p["donor"] == 0 for p in row["clean_prints"])
            rows.append(row)
            x, y = j * 192 + 3, i * 267 + 3
            draw.text((x, y), f"{support} / {case}", fill="black")
            sheet.paste(image, (x, y + 16))
            left, top, w, h = PATCHES["ending"]
            detail = image.crop((left, top, left+w, top+h))
            sheet.paste(detail.resize((2*w, 2*h), Image.Resampling.NEAREST), (x, y + 217))
    for a, b in zip(rows[:4], rows[4:]):
        assert a["load"] == b["load"] and a["case"] == b["case"]
    report=dict(kernel=NATIVE_ID, patches_xywh=PATCHES, rows=rows)
    if wet_tip_shape is not None:
        report["wet_tip_shape"]=wet_tip_shape
    if bundle_contact is not None:
        report["bundle_contact"] = bundle_contact
    save(output / "coupon-lift.json", report)
    sheet.save(output / "Coupon-lift.png")


if __name__ == "__main__":
    main()
