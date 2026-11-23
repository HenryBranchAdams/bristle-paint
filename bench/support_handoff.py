"""Cross a deposited blue film with the ground under a clean flat, then print on smooth."""
import base64
import ctypes as ct
import hashlib
import json
from unittest.mock import patch as override

import numpy as np
from PIL import Image, ImageDraw

from brush_exchange import trial_library
from live_squeeze import EVENT
from oil_setup import run as operating_check
from prepared_ground import geometry
from rework_trials import Engine, NATIVE_ID, ROOT, save

OUT = ROOT / "outputs/paint-physics/evidence/support-handoff"
PATCH = [82, 75, 62, 90]
PRINTS = [252, 107, 348, 105]
SUPPORTS = ("smooth", "prepared")


def surface(brush, name, crop=None):
    _, _, width, height = brush.rectangle(crop)
    return np.asarray(brush.surface(name, crop)).reshape(height, width)


def digest(field):
    return hashlib.sha256(field.tobytes()).hexdigest()


def blue_source(doc, amount):
    load, stroke = doc["actions"][:2]
    with Engine(doc) as brush:
        brush.apply(dict(load, amount=amount))
        brush.apply(stroke)
        film = surface(brush, "mobile")
        total = surface(brush, "amount")
        assert np.all(film >= 0) and np.allclose(film, total, atol=2e-5)
        return film, dict(volume=float(film.sum(dtype=float)/brush.pixels_per_unit**2),
                          original_charge=brush.stats()["supplied"], field_sha256=digest(film))


def motion(slide, end_y):
    start = end_y-slide
    return dict(op="stroke", brush="flat", points=[
        [0, 112, start, 0, 0], [70, 112, start, .75, 0],
        [150, 112, end_y, .75, 0], [190, 112, end_y, 0, 0]])


def check_ledger(brush, brush_name="flat"):
    stats = brush.stats()
    blue = stats["tracer"]
    held = blue["on_brushes"][brush_name]
    on_canvas = float(surface(brush, "tracer").sum(dtype=float)/brush.pixels_per_unit**2)
    blue_error = blue["supplied"]-blue["wiped"]-on_canvas-sum(blue["on_brushes"].values())
    paint_error = abs(stats["balance_error"])
    assert paint_error < 3e-5*max(1,stats["supplied"]), (paint_error, stats["supplied"])
    assert abs(blue_error) < 3e-5*max(1,blue["supplied"]), (blue_error, blue["supplied"])
    return held, max(paint_error, abs(blue_error))


def pickup(lib, film, target, printer, slide, crowns, end_y=150, top_um=None, subdivide=False, fill=1., first_pressure=1.):
    assert film.dtype == np.float32 and film.flags.c_contiguous
    with Engine(target) as receiver, Engine(printer) as clean:
        assert lib.trial_seed_wet_blue(receiver.handle, film.ctypes.data_as(ct.POINTER(ct.c_float)),
                                       film.size, 0x22499b)
        if top_um is not None:
            assert lib.trial_level_undercoat(receiver.handle, top_um, fill)
            firm = top_um + (1-fill)*surface(receiver, "ground_um")
            np.testing.assert_allclose(surface(receiver, "firm_surface_um"), firm, atol=1e-4)
            expected = firm+target["canvas"]["ground_map"]["paint_unit_um"]*film
            np.testing.assert_allclose(surface(receiver, "free_surface_um"), expected, atol=1e-4)
        receiver.tracer_in_use = clean.tracer_in_use = True
        np.testing.assert_array_equal(film, surface(receiver, "tracer"))
        ground_hash = digest(surface(receiver, "ground_um"))
        gross = np.zeros_like(film, dtype=float)
        transfer_times = set()
        def record(data):
            events = np.frombuffer(data, dtype=EVENT)
            transfer_times.update(np.unique(events["ms"]))
            drawn = events[events["kind"] == 0]
            np.add.at(gross, (drawn["y"], drawn["x"]), drawn["donor"])

        relief = []
        patch = [PATCH[0], PATCH[1]+end_y-150, *PATCH[2:]]
        for stage in ("before", "after"):
            if stage == "after":
                stroke = motion(slide, end_y)
                if subdivide:
                    points = np.array(stroke["points"])
                    fractions = np.arange(11)/11
                    segments = [a + fractions[:,None]*(b-a) for a,b in zip(points,points[1:])]
                    stroke["points"] = np.vstack([*segments, points[-1]]).tolist()
                    # For this numerical refinement, send all equivalent linear
                    # poses to the native stepper. Normal journals simplify them.
                    with override("engine.redundant_pose", return_value=False):
                        receiver.apply(stroke, transfer_sink=record)
                else:
                    receiver.apply(stroke, transfer_sink=record)
            low, high = np.percentile(surface(receiver, "free_surface_um", patch), [5, 95])
            relief.append(float(high-low))
        state = receiver.stats()
        np.testing.assert_allclose(gross.sum(), state["tracer"]["last_picked_up"], rtol=2e-6, atol=1e-6)
        held, receiver_error = check_ledger(receiver)
        inventory = receiver.brush_inventory("flat")
        assert lib.trial_import_receiver(clean.handle, receiver.handle, clean.brushes["flat"])
        assert inventory == clean.brush_inventory("flat")
        assert clean.canvas_amount() == 0
        np.testing.assert_array_equal(receiver.hair_states("flat"), clean.hair_states("flat"))
        np.testing.assert_allclose(check_ledger(clean)[0], held)

        prints = []
        max_error = receiver_error
        for number, action in enumerate(printer["actions"][5:7]):
            if number == 0 and first_pressure != 1:
                poses = [[t,x,y,p*first_pressure,rotation] for t,x,y,p,rotation in action["points"]]
                action = dict(action, points=poses)
            initial = clean.canvas_amount()
            clean.apply(action)
            left, error = check_ledger(clean)
            max_error = max(error, max_error)
            prints.append(clean.canvas_amount()-initial)
        width, height, rgb = clean.pixels(PRINTS)
        tile = Image.frombytes("RGB", (width, height), rgb)
        return dict(held=held, end_y=end_y, stores={k:v["native_donor_volume"] for k,v in inventory["stores"].items()},
                    transfer_pose_times=len(transfer_times), total_pickup=float(gross.sum()), net_prints=prints, brush_after_prints=left,
                    free_span_um=relief, support_sha256=ground_hash, max_balance_error=max_error,
                    quartile_pickup=[float(gross[mask].sum()) for mask in crowns]), tile


def bind_handoff(lib):
    lib.trial_seed_wet_blue.argtypes = [ct.c_void_p, ct.POINTER(ct.c_float), ct.c_size_t, ct.c_uint32]
    lib.trial_seed_wet_blue.restype = ct.c_int
    lib.trial_import_receiver.argtypes = [ct.c_void_p, ct.c_void_p, ct.c_int]
    lib.trial_import_receiver.restype = ct.c_int
    lib.trial_level_undercoat.argtypes = [ct.c_void_p, ct.c_double, ct.c_double]
    lib.trial_level_undercoat.restype = ct.c_int


def with_firm_bed(doc):
    ground = dict(doc["canvas"]["ground_map"], tuft_surface="firm_at_touchdown")
    return dict(doc, canvas=dict(doc["canvas"], ground_map=ground))


def equal_volume_presses(lib, light_films, docs, crowns, target_volume):
    # Freeze the original response and put equal total blue into the two
    # light donor maps. Test the sign of each effect at other locations.
    at_positions = []

    for donor, original in light_films.items():
        film = original*np.float32(target_volume/(original.sum(dtype=float)/16))
        np.testing.assert_allclose(film.sum(dtype=float)/16, target_volume, rtol=1e-7)
        for support in SUPPORTS:
            for end_y in (126, 142, 150, 158, 174):
                row, _ = pickup(lib, film, docs[support], docs["smooth"], 0, crowns, end_y)
                at_positions.append(dict(donor=donor, receiver=support, end_y=end_y,
                                         held=row["held"], prints=row["net_prints"],
                                         quartile_pickup=row["quartile_pickup"]))
    return at_positions


def level_set_pairs(lib, film, docs, ground, crowns):
    master = docs["prepared"]
    # A separate known-height sinusoidal support gives a level undercoat
    # well within the normal indentation range. The artist proxy stays intact.
    yy, xx = np.indices(ground.shape)
    wave = 22*np.sin(2*np.pi*xx/39) + 18*np.cos(2*np.pi*yy/25)
    wave_map = dict(master["canvas"]["ground_map"], sample_id="analytic crossed waves",
                    height_um_f32le=base64.b64encode(wave.astype("<f4").tobytes()).decode())
    wave_doc = dict(master,canvas=dict(master["canvas"],ground_map=wave_map))
    coat_rows = []
    for label, top_um, rough in (("prepared", float(np.ceil(ground.max())+10), master),
                                 ("waves", 60., wave_doc)):
        for support, doc in (("smooth", docs["smooth"]), (label, rough)):
            for update in (False, True):
                for slide, subdivide in ((0,False), (60,False), (60,True)):
                    target = with_firm_bed(doc) if update else doc
                    row, _ = pickup(lib, film, target, docs["smooth"],
                                    slide, crowns, top_um=top_um, subdivide=subdivide)
                    row.update(receiver=support, pair=label, top_um=top_um, slide_px=slide,
                               update_cached_bed=update, subdivide=subdivide)
                    coat_rows.append(row)
    for row in coat_rows:
        if row["receiver"] == "smooth" or not row["update_cached_bed"]:
            continue
        control = next(r for r in coat_rows if r["receiver"] == "smooth" and r["pair"] == row["pair"]
                       and r["slide_px"] == row["slide_px"] and r["subdivide"] == row["subdivide"] and r["update_cached_bed"])
        np.testing.assert_allclose([row["held"], *row["net_prints"]],
                                   [control["held"], *control["net_prints"]], atol=3e-5,rtol=2e-6)
    for row in coat_rows:
        if row["subdivide"]:
            standard = next(r for r in coat_rows if not r["subdivide"] and r["slide_px"] == row["slide_px"]
                            and r["receiver"] == row["receiver"] and r["pair"] == row["pair"]
                            and r["update_cached_bed"] == row["update_cached_bed"])
            assert row["transfer_pose_times"] > standard["transfer_pose_times"]
    partial = []
    for fill in (0., .25, .5, .75, 1.):
        for rule in ("starter", "firm"):
            doc = with_firm_bed(wave_doc) if rule == "firm" else wave_doc
            row, _ = pickup(lib, film, doc, docs["smooth"], 60, crowns, top_um=60., fill=fill)
            partial.append(dict(fill=fill, rule=rule, held=row["held"], prints=row["net_prints"],
                                free_span_um=row["free_span_um"]))
    return coat_rows, partial


def main():
    master = json.loads((ROOT/"studies/artist-oil.json").read_text())
    master.pop("leveling")
    master["open_seconds"] = 86400
    docs = {"smooth":geometry(master, "smooth", large=True), "prepared":master}
    with Engine(master) as brush:
        ground = surface(brush, "ground_um")
    # Label source positions by the corresponding prepared-map height on both grounds.
    low, high = np.percentile(ground, [25, 75])
    crowns = [ground <= low, ground >= high]
    sources, rows, tiles = {}, [], {}
    light_films = {}
    with trial_library() as lib:
        bind_handoff(lib)
        for load, amount in (("loaded", .95), ("light", .20)):
            for donor in SUPPORTS:
                film, info = blue_source(docs[donor], amount)
                sources[f"{load}/{donor}"] = info
                if load == "light":
                    light_films[donor] = film
                for rule in ("starter", "swept"):
                    options = {} if rule == "starter" else dict(
                        footprint="swept_cell_integral", wet_exchange="integrated_coated_contact")
                    for support in SUPPORTS:
                        for slide in (0, 60):
                            row, tile = pickup(lib, film, dict(docs[support], **options),
                                               dict(docs["smooth"], **options), slide, crowns)
                            row.update(donor=donor, receiver=support, load=load, rule=rule, slide_px=slide)
                            rows.append(row)
                            if rule == "starter" and slide:
                                tiles[load,donor,support] = tile
        blank, _ = pickup(lib, np.zeros_like(film), master, docs["smooth"], 60, crowns)
        assert blank["held"] == 0 and blank["net_prints"] == [0, 0]
        target_volume = sources["light/smooth"]["volume"]
        at_positions = equal_volume_presses(lib, light_films, docs, crowns, target_volume)
        coat_rows, partial = level_set_pairs(lib, light_films["prepared"], docs, ground, crowns)
    assert len({r["support_sha256"] for r in rows}) == 2
    save(OUT/"exchange.json", dict(kernel=NATIVE_ID, starter_sha256=hashlib.sha256(
        (ROOT/"studies/artist-oil.json").read_bytes()).hexdigest(), sources=sources, rows=rows,
        level_set_control=coat_rows, partial_set_control=partial,
        equal_volume_light_presses=at_positions, matched_light_volume=target_volume,
        blank=blank, relief_patch_xywh=PATCH, height_quartiles_um=[float(low),float(high)]))
    print_sheet(tiles)
    artist_sequences()


def print_sheet(tiles):
    plate = Image.new("RGB", (730, 4*144+30), "white")
    label = ImageDraw.Draw(plate)
    for j,support in enumerate(SUPPORTS):
        label.text((9+j*360, 8), f"Pickup on {support} ground", fill="black")
    for i,(load,donor) in enumerate((load,donor) for load in ("loaded","light") for donor in SUPPORTS):
        for j,support in enumerate(SUPPORTS):
            x, y = 9+j*360, 30+144*i
            label.text((x,y), f"{load.capitalize()} donor painted on {donor}", fill="black")
            plate.paste(tiles[load,donor,support], (x,y+20))
    plate.save(OUT/"Clean-prints.png")


def artist_sequences():
    starter = json.loads((ROOT/"studies/artist-oil.json").read_text())
    # Preserve the original 13-open-time residual in this historical study.
    starter["wet_rework"].pop("drying_clock", None)
    sequences = {}
    for state in ("wet", "aged_13", "set_26"):
        doc = dict(starter, actions=list(starter["actions"]))
        if state != "wet":
            doc["actions"].insert(3, dict(op="wait",seconds=(13 if state == "aged_13" else 26)*doc["open_seconds"]))
        sequences[state] = {rule:operating_check("artist", arm) for rule,arm in
                            (("starter",doc), ("firm",with_firm_bed(doc)))}
        arms = sequences[state]
        assert arms["starter"]["strokes"][0] == arms["firm"]["strokes"][0]
    save(OUT/"artist.json", dict(kernel=NATIVE_ID, states=sequences))


if __name__ == "__main__":
    main()
