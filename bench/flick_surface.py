"""Compare the same flick on smooth and prepared ground, including a wet or set crossing."""
import base64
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


def compare(starter, support, case, *, stroke=None, receivers=False, height_bands=False, map_offset=(0, 0),
            crop=CROP, patches=PATCHES, paint_color=None, thickness_thresholds_um=()):
    doc = geometry(starter, support, large=True)
    if map_offset != (0, 0):
        # Preserve the patch's symmetric boundary extension after translating
        # the specimen under a fixed handle path. Offsets are in map samples.
        dx, dy = map_offset
        ground = doc["canvas"]["ground_map"]
        h, w = ground["height"], ground["width"]
        original = np.frombuffer(base64.b64decode(ground["height_um_f32le"]), dtype="<f4").reshape(h, w)
        moved = np.pad(original, ((0, dy), (0, dx)), mode="symmetric")[dy:dy+h, dx:dx+w]
        ground["height_um_f32le"] = base64.b64encode(moved.tobytes()).decode()
        ground["sample_id"] += f" / source offset ({dx}, {dy}) samples"
    doc["brushes"]["flat"] = 50
    # Keep the same donor relief for the wet and set comparison.
    del doc["leveling"]
    blue, _, wipe, red = doc["actions"][:4]
    prepare = [blue, DONOR, wipe] if case in ("wet", "set") else []
    if case == "set":
        prepare.append({"op": "wait", "seconds": 13 * doc["open_seconds"]})
    charge = dict(red, amount=.2 if case == "light" else .86)
    if paint_color is not None:
        charge["color"] = paint_color
    stroke = stroke or gesture(doc, False)
    doc["actions"] = [*prepare, charge, stroke]
    with Engine(doc) as brush:
        for action in [*prepare, charge]:
            brush.apply(action)
        start = brush.stats()["brushes"]["flat"]["load"]
        def plane(name):
            return np.array(brush.surface(name, crop)).reshape(crop[3], crop[2])
        before = plane("free_surface_um")
        ground = plane("ground_um")
        direct = np.zeros(before.shape)
        def record(chunk):
            e = np.frombuffer(chunk, dtype=EVENT)
            deposits = e[e["kind"] != 0]
            np.add.at(direct, (deposits["y"]-crop[1], deposits["x"]-crop[0]), deposits["volume"])
        brush.apply(stroke, transfer_crop=crop, transfer_sink=record)
        end = brush.stats()
        film = plane("amount")
        donor = plane("tracer")
        after = plane("free_surface_um")
        rgb = Image.frombytes("RGB", crop[2:], brush.pixels(crop)[2])
        tracer = end.get("tracer")
        blue_held = tracer["on_brushes"]["flat"] if tracer else 0.
        supplied = tracer["supplied"] - tracer["wiped"] if tracer else 0.
        tag_error = supplied - blue_held - brush.lib.bp_canvas_donor(brush.handle)
        assert max(abs(end["balance_error"]), abs(tag_error)) < .003
        continuations = []
        if receivers:
            from lift_gesture_replay import receiver_actions
            held = blue_held
            for next_stroke in receiver_actions(starter):
                bed = np.asarray(brush.surface("amount")).reshape(brush.height, brush.width)
                def clean(block):
                    events = np.frombuffer(block, dtype=EVENT)
                    assert not bed[events["y"], events["x"]].any()
                brush.apply(next_stroke, transfer_sink=clean)
                state = brush.stats()
                tracker = state.get("tracer")
                assert tracker or not prepare
                tag = tracker["on_brushes"]["flat"] if tracker else 0.
                received = tracker["last_deposited"] - tracker["last_picked_up"] if tracker else 0.
                available = tracker["supplied"] - tracker["wiped"] if tracker else 0.
                error = available - tag - brush.lib.bp_canvas_donor(brush.handle)
                assert max(abs(held-tag-received), abs(error), abs(state["balance_error"])) < .003
                continuations.append(dict(net=state["last_stroke"]["deposited"]-state["last_stroke"]["picked_up"],
                                          donor=received, remaining=state["brushes"]["flat"]["load"]))
                held = tag
    pair = observe(doc, crop=crop)
    assert np.array_equal(film.ravel(), pair["amount"])
    backing = np.array(response(pair)[1]).reshape(film.shape)
    regions = {}
    for name, (x, y, w, h) in patches.items():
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
        if thickness_thresholds_um:
            thickness=film[k]*doc["canvas"]["ground_map"]["paint_unit_um"]
            regions[name]["fraction_below_um"]={str(t):float((thickness<t).mean()) for t in thickness_thresholds_um}
            regions[name]["exactly_empty"]=float((thickness==0).mean())
        if height_bands:
            # Classify the same registered sites by the bare ground, even
            # after the original tooth has been covered by a second color.
            z = ground[k]
            low, high = np.percentile(z, [25, 75])
            groups = {"level": np.ones_like(z, dtype=bool)} if low == high else {
                "valley": z <= low, "crown": z >= high}
            unit = doc["canvas"]["ground_map"]["paint_unit_um"]
            regions[name]["ground_quartiles"] = {
                band: dict(sites=int(mask.sum()), bare=float((film[k][mask] <= 1e-8).mean()),
                           contacted_by_deposit=float((direct[k][mask] > 0).mean()),
                           incoming_red_um=float((film[k]-donor[k])[mask].mean()*unit),
                           backing_contrast=float(backing[k][mask].mean()),
                           surface_change_um=float((after[k]-before[k])[mask].mean()))
                for band, mask in groups.items()}

    continuation = dict(clean_prints=continuations, initial_surface_um=before) if receivers else {}
    return dict(**continuation, support=support, sample=doc["canvas"]["ground_map"]["sample_id"], case=case,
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
