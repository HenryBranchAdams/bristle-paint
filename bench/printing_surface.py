"""Print the same wet brush onto matched smooth, prepared and overpainted panels."""
import ctypes as ct
import json

import numpy as np
from PIL import Image, ImageDraw

from coat_release import OUT, benchmark_kernel
from support_handoff import (Engine, NATIVE_ID, PRINTS, ROOT, bind_handoff, blue_source,
                             check_ledger, digest, geometry, motion, save, surface)

# A fixed window inside the first mark. Every panel shares its position.
BODY = [320, 143, 66, 30]


def render(brush, crop):
    width, height, rgb = brush.pixels(crop)
    return Image.frombytes("RGB", (width, height), rgb)


def measure(lib, source, doc, bed):
    with Engine(doc) as panel:
        assert lib.trial_import_receiver(panel.handle, source.handle, panel.brushes["flat"])
        np.testing.assert_array_equal(panel.hair_states("flat"), source.hair_states("flat"))
        panel.tracer_in_use = True
        if bed != "bare":
            lib.trial_red_drawdown(panel.handle, 8., bed == "set red")
        ground = surface(panel, "ground_um", BODY)
        start = surface(panel, "free_surface_um", BODY)
        np.testing.assert_allclose(start-ground, 0 if bed == "bare" else 8, atol=.0001)
        untouched = [15, 15, 12, 12]
        far_material = surface(panel, "amount", untouched)
        far_color = render(panel, untouched).tobytes()
        before = np.asarray(render(panel, BODY)).astype(float)
        initial, _ = check_ledger(panel)
        prior = initial
        prints = []
        for action in doc["actions"][5:7]:
            panel.apply(action)
            held, error = check_ledger(panel)
            stores = panel.brush_inventory("flat")["stores"].values()
            red_held = sum(v["native_volume"]-v["native_donor_volume"] for v in stores)
            if bed != "wet red":
                assert abs(red_held) < 2e-5
            prints.append(dict(net_blue=prior-held, blue_held=held, red_held=red_held, balance_error=error))
            prior = held
        # Only the imported brush contains blue at the start.
        np.testing.assert_array_equal(surface(panel, "amount", untouched), far_material)
        assert render(panel, untouched).tobytes() == far_color
        blue = surface(panel, "tracer", BODY)
        on_canvas = surface(panel, "tracer").sum(dtype=float)/panel.pixels_per_unit**2
        np.testing.assert_allclose(on_canvas, initial-held, atol=3e-5)
        free = surface(panel, "free_surface_um", BODY)
        total = surface(panel, "amount", BODY)
        after = np.asarray(render(panel, BODY)).astype(float)
        def span(field):
            low, high = np.percentile(field, [5,95])
            return float(high-low)
        unit_um = doc["canvas"]["ground_map"]["paint_unit_um"]
        result = dict(initial_blue=initial, prints=prints, body=BODY,
                      bare_fraction=float((total<=1e-8).mean()),
                      blue_coverage=float((blue>1e-8).mean()),
                      mean_blue_um=float(blue.mean(dtype=float)*unit_um),
                      mean_red_um=float((total-blue).mean(dtype=float)*unit_um),
                      free_relief_um=[span(start),span(free)],
                      mean_rgb_change=float(abs(after-before).mean()),
                      material_sha256=digest(blue), ground_sha256=digest(ground))
        return result, render(panel, PRINTS)


def main():
    doc = json.loads((ROOT/"studies/artist-oil.json").read_text())
    doc.pop("leveling")
    doc["open_seconds"] = 86400
    supports = {"smooth": geometry(doc, "smooth", large=True), "prepared": doc}
    beds = ("bare", "wet red", "set red")
    plate = Image.new("RGB", (2*(PRINTS[2]+12), 6*(PRINTS[3]+24)), "white")
    draw = ImageDraw.Draw(plate)
    rows = []
    with benchmark_kernel() as lib:
        bind_handoff(lib)
        lib.trial_red_drawdown.argtypes = [ct.c_void_p, ct.c_float, ct.c_bool]
        lib.trial_red_drawdown.restype = None
        for i, (label, charge) in enumerate((("loaded",.95),("light",.20))):
            film, _ = blue_source(doc, charge)
            with Engine(doc) as donor:
                assert lib.trial_seed_wet_blue(donor.handle,film.ctypes.data_as(ct.POINTER(ct.c_float)),
                                               film.size,0x22499b)
                donor.tracer_in_use = True
                donor.apply(motion(60,150))
                for j, bed in enumerate(beds):
                    for k, (name, target) in enumerate(supports.items()):
                        row, im = measure(lib, donor, target, bed)
                        rows.append(dict(donor=label, support=name, bed=bed, **row))
                        x, y = k*(im.width+12)+6, (3*i+j)*(im.height+24)
                        draw.text((x, y+3), f"{label.capitalize()} donor / {name} / {bed}", fill="black")
                        plate.paste(im,(x,y+20))
    OUT.mkdir(parents=True, exist_ok=True)
    plate.save(OUT/"Receiving-surfaces.png")
    save(OUT/"receiving-surfaces.json",dict(kernel=NATIVE_ID, undercoat_um=8, rows=rows))


if __name__ == "__main__":
    main()
