"""Check whether film transfer changes when only the normal-coordinate origin moves."""
import argparse
import ctypes as ct
import hashlib
import json
from pathlib import Path

import numpy as np

from lift_gesture_replay import receiver_actions
from live_squeeze import EVENT
from painted_surfaces import ABI as SEED_SOURCE
from prepared_ground import GESTURE, geometry
from relief_displacement import kernel
from second_pull import image_at
from support_handoff import check_ledger
from wet_tile import Engine, NATIVE_ID, ROOT, save
from engine import TRANSFER_KINDS
from wipe_delivery import frame


OUT = ROOT / "outputs/paint-physics/evidence/release-origin"
ROUTES = {"flank": 1, "sheet": 2, "foot": 4, "between": 8}
ALL_ROUTES = sum(ROUTES.values())
ORIGINAL, SUBTRACT_SHIFT, LOCAL_RELEASE, LOCAL_PINNING, SIGNED_BED, CONFIGURED = range(6)
HOOKS = [
    ("struct Tables {",
     "static double origin_shift=0.; static int origin_mask=0, origin_mode=0;\n"
     "static bool origin_bed=true;\nstruct Tables {"),
    ("height_row[x] = unit(float(.5 + firm_surface_um(cells[x], float(time)) / full_indent_um));",
     """height_row[x] = origin_mode == 4
                        ? float((firm_surface_um(cells[x], float(time)) - trial_bed_reference_um) / full_indent_um)
                        : unit(float(.5 + (firm_surface_um(cells[x], float(time)) -
                                          (origin_bed ? origin_shift : 0.)) / full_indent_um));"""),
    ("cell.ground_um / indentation",
     "(double(cell.ground_um)-(origin_bed ? origin_shift : 0.)) / indentation"),
    ("                a.nominal_approach = -gap;",
     "                gap += float(origin_shift / full_indent_um);\n                a.nominal_approach = -gap;"),
    ("            auto tooth = [&](int x) { return from_height ? height_row[x] : cells[x].tooth; };",
     """            auto tooth = [&](int x) {
                if (from_height) return height_row[x];
                if (origin_mode == 4 && full_indent_um > 0)
                    return float((double(cells[x].ground_um) - trial_bed_reference_um) / full_indent_um);
                return cells[x].tooth;
            };"""),
    ("        average_bed(1.f);\n    }\n    int add_brush",
     """        if (origin_mode == 4) {
            double total_height = 0;
            for (const Cell &cell : canvas) total_height += cell.ground_um;
            trial_bed_reference_um = total_height / canvas.size();
        }
        average_bed(1.f);
    }
    int add_brush"""),
    ("    int tip_relief_span = 0;",
     """    double trial_bed_reference_um = 0;
    float trial_release_tooth(const Cell &c, int route) const {
        if (!(origin_mask & route) || full_indent_um <= 0) return surface_tooth(c);
        if (origin_mode >= 2 && tip_relief_span > 0) return local_tip_tooth(c);
        return unit(float(.5 + (free_surface_um(c)-origin_shift) / full_indent_um));
    }
    int tip_relief_span = 0;"""),
    ("float gap = .018f + .075f * (1.f - exposed_tooth);",
     "float gap = .018f + .075f * (1.f - (relative_release ? exposed_tooth : trial_release_tooth(c, 1)));"),
    ("sheet *= .70f + .32f * exposed_tooth;",
     "sheet *= .70f + .32f * (relative_release ? exposed_tooth : trial_release_tooth(c, 2));"),
    ("float accessible = relative_release ? local_tip_tooth(c) : surface_tooth(c);\n                float head",
     "float accessible = relative_release ? local_tip_tooth(c) : trial_release_tooth(c, 4);\n                float head"),
    ("float pinning_tooth = relative_release ? local_tip_tooth(anchor) : unit(anchor.bed);",
     """float pinning_tooth = relative_release ? local_tip_tooth(anchor) : unit(anchor.bed);
            if (origin_mode >= 3 && tip_relief_span > 0) {
                pinning_tooth = local_tip_tooth(anchor);
            }"""),
    ("float accessible = relative_release ? local_tip_tooth(c) : surface_tooth(c);\n                    float q = volume",
     "float accessible = relative_release ? local_tip_tooth(c) : trial_release_tooth(c, 8);\n                    float q = volume"),
]
SEED = 'extern "C" bool seed_old_coat' + SEED_SOURCE.split('extern "C" bool seed_old_coat',1)[1]
ABI = """extern "C" void trial_release_origin(double shift, int mask, int mode, bool bed) {
    origin_shift=shift;
    origin_mask=mask;
    origin_mode=mode;
    origin_bed=bed;
}
""" + SEED


def digest(values):
    return hashlib.sha256(np.asarray(values).tobytes()).hexdigest()


def stripe(brush):
    # Exactly the same deposited thickness field in native units on every datum.
    field = np.zeros((brush.height, brush.width), dtype=np.float32)
    field[17:96, 82:148] = .46
    assert brush.lib.seed_old_coat(brush.handle, field, field.size, 1)
    brush.tracer_in_use = True
    return field


def run(starter, support, fixture, shift, mask, mode, hold_bed, pressure, *, surface_response=False):
    doc = geometry(starter, support, large=True)
    doc.pop("leveling", None)
    doc["wet_rework"].update(pressure_solver="fast")
    if not pressure:
        doc["wet_rework"].update(squeeze_depth=0.)
    ground = doc["canvas"]["ground_map"]
    ground["datum_um"] -= shift
    ground["tip_transfer"] = "local_relief"
    if surface_response:
        ground["surface_response"] = "local_relief"
    wet = fixture == "loaded wet crossing"
    load = dict(doc["actions"][3], amount=.2 if fixture=="light lift" else .86, tracer=0. if wet else 1.)
    rect = (0, 0, 270, 115)
    with Engine(doc) as brush:
        if wet:
            deposited = stripe(brush)
            assert abs(brush.canvas_amount()-deposited.sum(dtype=float)/brush.pixels_per_unit**2)<.001
        brush.apply(load)
        initial = frame(brush)[:, 6:].copy()
        blocks, observed = [], []
        def observe(ms):
            state = frame(brush)
            observed.append((ms,state[:,2:6].copy()))
        brush.apply(GESTURE, observer=observe, interval_ms=4, transfer_sink=lambda a:blocks.append(bytes(a)))
        stats = brush.stats()
        tape = np.frombuffer(b"".join(blocks), EVENT)
        predicted = stats["last_stroke"]["deposited"]
        np.testing.assert_allclose(tape["volume"][tape["kind"]>0].sum(),predicted,rtol=0,atol=.002)
        flat_depth = np.asarray(brush.surface("amount", rect)).copy()
        colors = image_at(brush,rect).copy()
        first = check_ledger(brush)[1]
        observations = np.stack([state for _,state in observed])
        holdings = frame(brush)[:, [6,8,10,12]].sum(axis=0,dtype=float).tolist()
        channels = np.bincount(tape["kind"], weights=tape["volume"], minlength=len(TRANSFER_KINDS))
        receipt = dict(
            support=support, fixture=fixture, shift_um=shift, corrected_mask=mask, correction=mode,
            compensated_bed=hold_bed, initial_stock_sha256=digest(initial), rgb_sha256=digest(colors),
            gross=predicted, at_lift=holdings, displaced=stats["last_stroke"]["displaced_volume"],
            by_route=dict(zip(TRANSFER_KINDS, channels.tolist())),
        )
        receivers = []
        for a in receiver_actions(doc):
            before = np.asarray(brush.surface("amount")).reshape(brush.height, brush.width)

            def clean(data):
                events = np.frombuffer(data, EVENT)
                assert not before[events["y"], events["x"]].any(), "print landed on existing paint"

            brush.apply(a, transfer_sink=clean)
            now=brush.stats()
            delta=now["tracer"]
            receivers.append(dict(deposited=now["last_stroke"]["deposited"],
                                  tagged=delta["last_deposited"],pickup=delta["last_picked_up"],
                                  balance=check_ledger(brush)[1]))
        ledger = max(first, *(item.pop("balance") for item in receivers))
        return dict(**receipt, receivers=receivers, largest_ledger_error=ledger), flat_depth, colors, observations


def arms(fixture, pressure):
    yield 0, 0, ORIGINAL, not pressure
    if pressure:
        for mode in (LOCAL_PINNING, SIGNED_BED):
            for shift in (0, 125, -125, 500, -500):
                yield shift, ALL_ROUTES, mode, False
        for shift in (0, 125, -125, 500, -500):
            yield shift, 0, CONFIGURED, False
        return

    for shift in (125, -125):
        yield shift, 0, ORIGINAL, True
        yield shift, ALL_ROUTES, SUBTRACT_SHIFT, True
        if fixture == "loaded wet crossing":
            for mask in ROUTES.values():
                yield shift, mask, SUBTRACT_SHIFT, True
    for mode, held in ((LOCAL_RELEASE, True), (LOCAL_RELEASE, False), (LOCAL_PINNING, False)):
        for shift in (0, 125, -125):
            yield shift, ALL_ROUTES, mode, held
    for shift in (0, 125, -125, 500, -500):
        yield shift, 0, CONFIGURED, False


def collect(lib, doc, support, fixture, pressure):
    depth_um = doc["canvas"]["ground_map"]["paint_unit_um"]
    references = {}
    rows = []
    for shift, mask, mode, hold_bed in arms(fixture, pressure):
        configured = mode == CONFIGURED
        lib.trial_release_origin(shift, mask, ORIGINAL if configured else mode, hold_bed)
        record, amount, rgb, positions = run(doc, support, fixture, shift, mask, mode, hold_bed, pressure,
                                             surface_response=configured)
        source = (ORIGINAL if mode == SUBTRACT_SHIFT else mode, hold_bed)
        if shift == 0:
            references[source] = record, amount, rgb, positions
        original, prior, render, poses = references[source]
        difference = np.abs(rgb.astype(np.int16) - render)
        record["relative_to_zero"] = dict(
            max_depth_um=float(np.abs(amount.astype(float) - prior).max() * depth_um),
            pixels_changed=int(np.count_nonzero(difference.max(axis=2))),
            max_rgb=int(difference.max()),
            contacts_changed=int(np.count_nonzero(positions[:, :, 2] != poses[:, :, 2])),
            max_tip_shift_px=float(np.abs(positions[:, :, :2] - poses[:, :, :2]).max()),
        )
        assert record["initial_stock_sha256"] == original["initial_stock_sha256"]
        if shift != 0 and ((mode == SUBTRACT_SHIFT and mask == ALL_ROUTES) or
                           (mode == LOCAL_RELEASE and hold_bed) or mode in (SIGNED_BED, CONFIGURED)):
            delta = record["relative_to_zero"]
            assert delta["max_rgb"] <= 1 and delta["max_depth_um"] < .001, (fixture, shift, mode, delta)
            assert delta["max_tip_shift_px"] < .0001 and delta["contacts_changed"] == 0, (fixture, shift, mode, delta)
        rows.append(record)
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUT, help="write the two JSON receipts to this directory")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    doc = json.loads((ROOT / "studies/artist-flat.json").read_text())
    exchange, pressure = [], []
    with kernel(ABI, HOOKS) as lib:
        lib.trial_release_origin.argtypes = [ct.c_double, ct.c_int, ct.c_int, ct.c_bool]
        lib.trial_release_origin.restype = None
        grid = np.ctypeslib.ndpointer(np.float32, flags="C_CONTIGUOUS")
        lib.seed_old_coat.argtypes = [ct.c_void_p, grid, ct.c_size_t, ct.c_int]
        lib.seed_old_coat.restype = ct.c_bool
        for support in ("smooth", "prepared"):
            for fixture in ("light lift", "loaded lift", "loaded wet crossing"):
                exchange.extend(collect(lib, doc, support, fixture, False))
            pressure.extend(collect(lib, doc, support, "loaded wet crossing", True))
    clamp = [r for r in pressure if r["support"] == "prepared" and abs(r["shift_um"]) == 500
             and r["correction"] == LOCAL_PINNING]
    assert len(clamp) == 2 and max(r["relative_to_zero"]["max_rgb"] for r in clamp) > 10, clamp
    metadata = dict(
        native=NATIVE_ID, route_mask=ROUTES, at_lift_order=["tip", "belly", "skin", "pocket"],
        corrections={
            ORIGINAL: "Current oil transfer and bed",
            SUBTRACT_SHIFT: "Subtract the known translation at the selected transfer reads for diagnosis",
            LOCAL_RELEASE: "Use the current tip relief term in the four release routes",
            LOCAL_PINNING: "Also use local relief at the pinned foot's attachment",
            SIGNED_BED: "Also average signed, unclipped height for the broad tuft-drag grade",
            CONFIGURED: "Save local_relief as the surface_response in the real study configuration",
        },
        method="Translate the mapped support and bristle approach along the normal to keep physical clearance "
               "fixed. A compensated bed removes the known shift from the original bed reads to isolate transfer. "
               "A signed bed solves the clamp issue without supplying the translation. It uses an unclipped "
               "average of surface height around the fixed input-ground mean, in place of the clipped bed values. "
               "The tuft keeps its broad spatial grade. Local transfer and pinning use the current four nearby "
               "samples and the coat-depth response. Direct tip transfer is local in every arm. Resting flow is disabled. "
               "Differences are measured against the zero shift for each correction and bed combination. "
               "Translation subtraction shares the original zero case. Volumes use native ledger units.",
    )
    for name, active, rows in (("exchange", False, exchange), ("pressure", True, pressure)):
        save(args.output / f"{name}.json", dict(**metadata, pressure_displacement=active, rows=rows))
    print(f"Verified {len(exchange)} exchange trials and {len(pressure)} active-pressure trials on {NATIVE_ID}.")


if __name__=="__main__":
    main()
