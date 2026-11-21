"""Compare the same flick on smooth and prepared ground, including a wet or set crossing."""
import json

import numpy as np
from PIL import Image, ImageDraw

from flick_loading import OUT, ROOT, Engine, geometry, gesture, save
from backings import observe, response
from engine import NATIVE_ID
from live_squeeze import EVENT

CROP = (0, 0, 200, 160)
PATCHES = {"body": (115, 42, 18, 18), "crossing": (96, 85, 28, 15),
           "tail": (71, 113, 36, 20)}
DONOR = {"op": "stroke", "brush": "flat", "points": [
    [0, 35, 91, .45, 90], [50, 50, 91, .78, 90],
    [290, 165, 91, .78, 90], [360, 188, 91, 0, 90]]}


def compare(starter, support, case):
    doc = geometry(starter, support, large=True)
    doc["brushes"]["flat"] = 50
    # Keep the same donor relief for the wet and set comparison.
    del doc["leveling"]
    blue, _, wipe, red = doc["actions"][:4]
    prepare = [blue, DONOR, wipe] if case in ("wet", "set") else []
    if case == "set":
        prepare.append({"op": "wait", "seconds": 13 * doc["open_seconds"]})
    charge = dict(red, amount=.2 if case == "light" else .86)
    stroke = gesture(doc, False)
    doc["actions"] = [*prepare, charge, stroke]
    with Engine(doc) as brush:
        for action in [*prepare, charge]:
            brush.apply(action)
        start = brush.stats()["brushes"]["flat"]["load"]
        def plane(name):
            return np.array(brush.surface(name, CROP)).reshape(160, 200)
        before = plane("free_surface_um")
        ground = plane("ground_um")
        direct = np.zeros(before.shape)
        def record(chunk):
            e = np.frombuffer(chunk, dtype=EVENT)
            deposits = e[e["kind"] != 0]
            np.add.at(direct, (deposits["y"], deposits["x"]), deposits["volume"])
        brush.apply(stroke, transfer_crop=CROP, transfer_sink=record)
        end = brush.stats()
        film = plane("amount")
        donor = plane("tracer")
        after = plane("free_surface_um")
        rgb = Image.frombytes("RGB", CROP[2:], brush.pixels(CROP)[2])
        tracer = end.get("tracer")
        blue_held = tracer["on_brushes"]["flat"] if tracer else 0.
        supplied = tracer["supplied"] - tracer["wiped"] if tracer else 0.
        tag_error = supplied - blue_held - brush.lib.bp_canvas_donor(brush.handle)
        assert max(abs(end["balance_error"]), abs(tag_error)) < .003
    pair = observe(doc, crop=CROP)
    assert np.array_equal(film.ravel(), pair["amount"])
    backing = np.array(response(pair)[1]).reshape(film.shape)
    regions = {}
    for name, (x, y, w, h) in PATCHES.items():
        k = np.s_[y:y+h, x:x+w]
        obscured = (film[k] > 1e-8) & (backing[k] <= .05)
        z, free = ground[k][obscured], after[k][obscured]
        corr = float(np.corrcoef(z, free)[0, 1]) if len(z)>1 and z.std()>1e-6 and free.std()>1e-6 else None
        regions[name] = dict(bare=float((film[k] <= 1e-8).mean()), direct_deposit=float((direct[k]>0).mean()),
            obscuring=float(obscured.mean()), backing_visible=float(backing[k].mean()),
            mean_red_um=float((film[k] - donor[k]).mean()*doc["canvas"]["ground_map"]["paint_unit_um"]),
            relief_before_um=float(np.ptp(np.percentile(before[k], [5, 95]))),
            relief_after_um=float(np.ptp(np.percentile(after[k], [5, 95]))),
            ground_correlation_at_obscuring_sites=corr)
    return dict(support=support, sample=doc["canvas"]["ground_map"]["sample_id"], case=case,
                load=start, remaining=end["brushes"]["flat"]["load"], donor_held=blue_held,
                exchange=end["last_stroke"], mass_error=end["balance_error"], tag_error=tag_error,
                material=pair["state"], patches=regions), rgb


def main():
    starter = json.loads((ROOT/"studies/artist-oil.json").read_text())
    sheet = Image.new("RGB", (4*205, 2*218), "#f8f6f0")
    draw = ImageDraw.Draw(sheet)
    rows = []
    for i, support in enumerate(("smooth", "prepared")):
        faces = {}
        for j, case in enumerate(("loaded", "light", "wet", "set")):
            item, image = compare(starter, support, case)
            rows.append(item)
            faces[case] = item
            x, y = 4+j*205, 3+i*218
            draw.text((x, y), f"{support} / {case}", fill="black")
            sheet.paste(image, (x, y+16))
            sheet.paste(image.crop((71, 113, 107, 133)).resize((72, 40), Image.Resampling.NEAREST), (x, y+177))
        assert faces["wet"]["donor_held"] > 0 and faces["set"]["donor_held"] == 0
        for name in PATCHES:
            assert abs(faces["wet"]["patches"][name]["relief_before_um"]
                       - faces["set"]["patches"][name]["relief_before_um"]) < .001
    for a, b in zip(rows[:4], rows[4:]):
        assert a["case"] == b["case"] and a["load"] == b["load"]
    save(OUT/"flick-surfaces.json", dict(kernel=NATIVE_ID, patches_xywh=PATCHES, donor=DONOR, rows=rows))
    sheet.save(OUT/"Flick-surfaces.png")


if __name__ == "__main__":
    main()
