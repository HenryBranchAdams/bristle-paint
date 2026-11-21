"""Cross the same four receiving surfaces with two rules for tuft recovery."""
import hashlib

import numpy as np
from PIL import Image, ImageDraw

from flick_surface import DONOR, PATCHES, compare, geometry
from lift_gesture_replay import receiver_actions
from live_squeeze import EVENT
from support_handoff import Engine, check_ledger, surface
from press_impression import action
from sliding_release import release_law
from wet_tile import NATIVE_ID, OUT, baseline, save


def cross_fixed_donor(doc, stroke, support, prepare_widths, cross_widths, select):
    setup = geometry(doc, support, large=True)
    setup.pop("leveling")
    setup["brushes"]["flat"] = 50
    blue, _, wipe, red = setup["actions"][:4]
    with Engine(setup) as brush:
        select(prepare_widths, 1)
        for event in (blue, DONOR, wipe, dict(red, amount=.86)):
            brush.apply(event)
        donor_sha = hashlib.sha256(surface(brush, "tracer").tobytes()).hexdigest()
        select(cross_widths, 1)
        chunks = []
        brush.apply(stroke, transfer_sink=lambda block: chunks.append(bytes(block)))
        events = np.frombuffer(b"".join(chunks), dtype=EVENT)
        picked = events[(events["kind"] == 0) & (events["donor"] > 0)]
        gross = np.zeros((brush.height, brush.width))
        np.add.at(gross, (picked["y"], picked["x"]), picked["donor"])
        cuts = [0, 430, 463, 496, 529, 562]
        phases = np.histogram(picked["ms"], bins=cuts, weights=picked["donor"])[0]
        returned = events["donor"][events["kind"] != 0].sum()
        at_lift, err = check_ledger(brush)
        np.testing.assert_allclose(phases.sum()-returned, at_lift, atol=2e-5)
        select(0, 1)
        held = at_lift
        prints = []
        for landing in receiver_actions(doc):
            brush.apply(landing)
            after, e = check_ledger(brush)
            prints.append(held-after)
            held, err = after, max(err, e)
        return dict(support=support, prepare_widths=prepare_widths, cross_widths=cross_widths,
                    donor_sha256=donor_sha, held=at_lift, prints=prints, max_balance_error=err,
                    pickup_interval_edges_ms=cuts, gross_blue_per_interval=phases.tolist(),
                    picked_sites=int(np.count_nonzero(gross)), repainted_blue=float(returned)), gross


def main():
    doc = baseline()
    stroke = action("filmed", "moving")
    cases = ("loaded", "light", "wet", "set")
    labels = ("Loaded", "Light", "Loaded over wet blue", "Loaded over set blue")
    plate = Image.new("RGB", (895, 845), "#f8f6ef")
    pen = ImageDraw.Draw(plate)
    pen.text((12, 6), "Same flat, charge and gesture within each column. Inset shows the crossing at native sampling, enlarged 2x.", fill="black")
    for j, label in enumerate(labels):
        pen.text((85 + 201*j, 26), label, fill="black")
    rows = []
    with release_law() as select:
        for i, (widths, support) in enumerate((w, s) for w in (0, 1) for s in ("smooth", "prepared")):
            select(widths, 1)
            y = 46 + 199*i
            pen.multiline_text((6, y+64), support+"\n"+("starter" if not widths else "trial"), fill="black", spacing=4)
            initial = {}
            for j, case in enumerate(cases):
                row, swatch = compare(doc, support, case, stroke=stroke, receivers=True, height_bands=True)
                initial[case] = row.pop("initial_surface_um")
                for landing in row["clean_prints"]:
                    if case in ("wet", "set"):
                        assert (landing["donor"] > 0) == (case == "wet")
                rows.append(dict(distance_widths=widths, **row))
                x = 85 + j*201
                plate.paste(swatch, (x, y))
                a, b, w, h = PATCHES["crossing"]
                inset = swatch.crop((a,b,a+w,b+h)).resize((2*w,2*h), Image.Resampling.NEAREST)
                plate.paste(inset, (x,y+162))
            np.testing.assert_allclose(initial["wet"], initial["set"], rtol=0, atol=.001)
        trials = [cross_fixed_donor(doc, stroke, support, put, take, select)
                   for support in ("smooth", "prepared") for put in (0,1) for take in (0,1)]
        crossed = [row for row, _ in trials]
        for (a, base_map), (b, trial_map) in zip(trials[::2], trials[1::2]):
            assert a["donor_sha256"] == b["donor_sha256"]
            b["gross_at_sites_without_starter_pickup"] = float(trial_map[base_map == 0].sum())
            b["sites_without_starter_pickup"] = int(np.count_nonzero((trial_map > 0) & (base_map == 0)))
        for row in crossed:
            if row["prepare_widths"] == row["cross_widths"]:
                full = next(r for r in rows if r["case"] == "wet" and r["support"] == row["support"]
                            and r["distance_widths"] == row["cross_widths"])
                np.testing.assert_allclose(row["held"], full["donor_held"], atol=1e-6)
    for case in cases:
        assert len({row["load"] for row in rows if row["case"] == case}) == 1
    save(OUT/"support.json", dict(kernel=NATIVE_ID, stroke=stroke, patches_xywh=PATCHES, rows=rows, fixed_donor=crossed))
    plate.save(OUT/"Four-surfaces.png")


if __name__ == "__main__":
    main()
