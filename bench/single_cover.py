"""Trace blue mass through one red overpaint on a prescribed wet drawdown."""
import ctypes as ct

from brush_exchange import EVENT, trial_library
from ferrule_prints import document
from rework_trials import Engine, ROOT, save
from measurement import region_mass
import numpy as np

OUT = ROOT / "outputs/paint-physics/evidence/single-cover"


def trial(lib, scale, thickness_um, layer, workable, period=0, clean=False):
    doc, _ = document(scale, "wet")
    if workable:
        doc["wet_rework"]["pickup_layers"] = "workable"
    red, stroke = doc["actions"][3:5]
    with Engine(doc) as brush:
        depth = thickness_um / doc["canvas"]["ground_map"]["paint_unit_um"]
        assert lib.trial_blue_stripe(brush.handle, depth, ("surface", "undercoat", "set", "split").index(layer), period)
        if not clean:
            brush.apply(red)
        mg = brush.volume_unit_mm3 * brush.charge["donor_density_mg_per_mm3"]
        shape = (brush.height, brush.width)
        def donor_map():
            return np.asarray(brush.surface("tracer"), dtype=float).reshape(shape) * mg / scale**2

        before = donor_map()
        gross = np.zeros(shape)
        returned = np.zeros(shape)
        def collect(buffer):
            events = np.frombuffer(buffer, dtype=EVENT)
            pickup = events["kind"] == 0
            for mask, target in ((pickup, gross), (~pickup, returned)):
                np.add.at(target, (events["y"][mask], events["x"][mask]), events["donor"][mask] * mg)

        brush.apply(stroke, transfer_sink=collect)
        remaining = donor_map()
        net = gross - returned
        local_error = float(np.max(np.abs(before - remaining - net)))
        assert local_error < 2e-8
        ledger = brush.weigh()
        held = ledger["brushes"]["flat"]["donor_mg"]
        assert abs(held - net.sum()) < 1e-5
        brush.apply(dict(op="wipe", brush="flat"))
        wiped = brush.weigh()
        assert max(map(abs, wiped["balance_error"].values())) < 1e-5
        assert abs(wiped["wiped"]["donor_mg"] - held) < 1e-7
        if layer == "set":
            assert held == gross.sum() == 0
        def coarsen(field):
            return field.reshape(brush.height//scale, scale, brush.width//scale, scale).sum(axis=(1, 3))
        return dict(scale=scale, thickness_um=thickness_um, layer=layer, workable=workable,
                    initial_donor_mg=before.sum(), gross_pickup_mg=gross.sum(),
                    returned_mg=returned.sum(), brush_donor_mg=held,
                    remaining_donor_mg=remaining.sum(), max_cell_error_mg=local_error), coarsen(net)


def public_crossings():
    rows = []
    for scale, case in ((1, "wet"), (2, "wet"), (4, "wet"), (2, "absent"), (2, "set"), (2, "wiped")):
        for workable in (False, True):
            doc, _ = document(scale, case)
            if workable:
                doc["wet_rework"]["pickup_layers"] = "workable"
            with Engine(doc) as brush:
                history = []
                for number, action in enumerate(doc["actions"], 1):
                    brush.apply(action)
                    if action["op"] == "stroke":
                        history.append(dict(action=number, donor_mg_on_canvas=brush.weigh()["on_canvas"]["donor_mg"]))
                prints = [region_mass(brush, [x*scale, 0, 75*scale, 75*scale])["donor_mg"] for x in (100, 200)]
                ledger = brush.weigh()
                assert max(map(abs, ledger["balance_error"].values())) < 1e-5
                if case == "wet":
                    assert min(prints) > 0
                else:
                    assert prints == [0, 0]
                rows.append(dict(scale=scale, case=case, workable=workable, history=history,
                                 prints_mg=prints, ledger=ledger))
    save(OUT / "crossings.json", dict(rows=rows))


def painted_cover(lib):
    """Separate a change of receiver grid from a change of the blue or red bed."""
    importer = lib.trial_import_bed
    importer.argtypes = [ct.c_void_p, ct.c_void_p]
    importer.restype = ct.c_int
    rows = []
    for start in (3, 6):
        for bed_scale in (1, 2, 4):
            doc, _ = document(bed_scale, "wet")
            doc["wet_rework"]["pickup_layers"] = "workable"
            with Engine(doc) as bed:
                for action in doc["actions"][:start]:
                    bed.apply(action)
                for scale in (1, 2, 4):
                    if scale < bed_scale:
                        continue
                    target, _ = document(scale, "wet")
                    target["wet_rework"]["pickup_layers"] = "workable"
                    with Engine(target) as brush:
                        assert importer(brush.handle, bed.handle)
                        before = region_mass(brush, None)["donor_mg"]
                        assert abs(before - bed.weigh()["on_canvas"]["donor_mg"]) < 1e-6
                        for action in target["actions"][start:start+2]:
                            brush.apply(action)
                        ledger = brush.weigh()
                        removed = ledger["brushes"]["flat"]["donor_mg"]
                        after = ledger["on_canvas"]["donor_mg"]
                        assert abs(before - after - removed) < 1e-5
                        rows.append(dict(cover=1 if start==3 else 2, bed_scale=bed_scale,
                                         brush_scale=scale, before_mg=before, remaining_mg=after,
                                         removed_mg=removed))
    save(OUT / "painted-covers.json", dict(rows=rows))


def main():
    rows, maps, comparisons = [], {}, []
    controls, control_maps = [], {}
    with trial_library() as lib:
        lib.trial_blue_stripe.argtypes = [ct.c_void_p, ct.c_double, ct.c_int, ct.c_int]
        lib.trial_blue_stripe.restype = ct.c_int
        for um in (4, 16, 48):
            for scale in (1, 2, 4):
                for layer, workable in (("surface", True), ("undercoat", True), ("undercoat", False),
                                        ("surface", False), ("set", True), ("split", True)):
                    row, field = trial(lib, scale, um, layer, workable)
                    maps[um, scale, layer, workable] = field
                    rows.append(row)
                face = maps[um, scale, "surface", True]
                lower = maps[um, scale, "undercoat", True]
                comparisons.append(dict(thickness_um=um, scale=scale,
                                        storage_difference_mg=float(np.abs(face-lower).sum()),
                                        split_difference_mg=float(np.abs(face-maps[um, scale, "split", True]).sum())))
        for scale in (1, 2, 4):
            for period in (1, 4):
                row, field = trial(lib, scale, 16, "surface", True, period=period)
                control_maps[f"period{period}_x{scale}"] = field
                controls.append(dict(row, period_mm=period*.2))
            for workable in (False, True):
                row, field = trial(lib, scale, 16, "undercoat", workable, clean=True)
                controls.append(dict(row, empty_brush=True))
                control_maps[f"empty_x{scale}_{workable}"] = field
                if workable:
                    exposed, reference = trial(lib, scale, 16, "surface", True, clean=True)
                    assert exposed["brush_donor_mg"] > 0
                    np.testing.assert_array_equal(field, reference)
                else:
                    assert row["brush_donor_mg"] == 0
        assert max(c["storage_difference_mg"] for c in comparisons) < 1e-9
        assert max(c["split_difference_mg"] for c in comparisons) < 1e-6
        painted_cover(lib)
    for um in (4, 16, 48):
        reference = maps[um, 4, "surface", True]
        for row in rows:
            if row["thickness_um"] == um:
                field = maps[um, row["scale"], row["layer"], row["workable"]]
                row["l1_vs_fine_surface_mg"] = float(np.abs(reference-field).sum())
    import engine
    save(OUT / "exchange.json", dict(kernel=engine.NATIVE_ID, trials=rows, comparisons=comparisons, controls=controls))
    # Only the overlap between the drawdown and the stroke carries large flux.
    np.savez_compressed(OUT / "net-pickup-mg.npz", **{
        f"um{um}_x{scale}_{layer}_{'workable' if mode else 'previous'}": field
        for (um, scale, layer, mode), field in maps.items()
    }, **control_maps)


if __name__ == "__main__":
    main()
    public_crossings()
