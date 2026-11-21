"""Replay the registered ground comparisons with the artist flat's resting flow enabled."""
import json

from PIL import Image, ImageDraw
from leveling_age import NATIVE_ID, OUT, ROOT, save
from prepared_ground import GESTURE, run


def main():
    doc = json.loads((ROOT/"studies/artist-oil.json").read_text())
    doc["wet_rework"]["drying_clock"] = "deposition"
    rows = []
    sheet = Image.new("RGB", (542, 760), "white")
    text = ImageDraw.Draw(sheet)
    for j, ground in enumerate(("smooth","prepared")):
        x = j*270+8
        for i, case in enumerate(("loaded","light","wet","set")):
            row, mark = run(doc, ground, case, resting_flow=True)
            rows.append(row)
            y = 6+i*188
            text.text((x,y), f"{ground}  /  {case}", fill="black")
            sheet.paste(mark,(x,y+16))
            crop = mark.crop((68,43,188,66))
            sheet.paste(crop.resize((240,46),Image.Resampling.NEAREST),(x,y+132))
        loaded, light, wet, aged = rows[-4:]
        assert wet["stroke"]["picked_up"] > 0 and aged["stroke"]["picked_up"] == 0
        assert loaded["mean_red_um"] > light["mean_red_um"]
    save(OUT/"coupons.json", dict(kernel=NATIVE_ID, gesture=GESTURE, rows=rows,
         leveling=doc["leveling"], open_seconds=doc["open_seconds"], wet_rework=doc["wet_rework"],
         optical_depth_scale=doc["optical_depth_scale"]))
    sheet.save(OUT/"Coupons.png")


if __name__ == "__main__":
    main()
