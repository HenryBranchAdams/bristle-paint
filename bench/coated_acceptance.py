"""Separate direct acceptance, pickup and two subsequent prints on seeded oil films."""
import argparse
import ctypes as ct
import hashlib
from pathlib import Path

import numpy as np

from contact_delivery import gesture, start
from engine import HAIR_FIELDS, TRANSFER_KINDS
from flick_loading import stocks
from live_squeeze import EVENT
from painted_surfaces import ABI, HOOKS, bind
from relief_displacement import kernel
from second_pull import study
from wet_tile import Engine, NATIVE_ID, ROOT, save

OUTPUT = ROOT / "outputs/paint-physics/evidence/painted-surfaces/acceptance.json"
CASES = (
    ("set", False, True, True),
    ("set held", False, False, True),
    ("wet", True, True, True),
    ("wet held", True, False, True),
    ("wet without boost", True, True, False),
    ("wet held without boost", True, False, False),
)
PHASES = ("entry", "body", "lift")
PROBE = ("shape", "open_demand", "wet_boost_demand", "grain_demand", "potential_pickup",
         "from_tip", "tip_old", "from_skin", "skin_old")
HOOKS = [
    (HOOKS[0][0], HOOKS[0][1] + """
    bool test_allow_pickup = true, test_allow_wet_boost = true;
    float test_coat_multiplier = 1.f;
    double test_entry = 0, test_lift = 0;
    double test_exchange[3][9]{};
    size_t test_exchange_phase() const {
        return current_pose_ms <= test_entry ? 0 : current_pose_ms <= test_lift ? 1 : 2;
    }"""),
    HOOKS[1],
    ("                contact_grain = blend(contact_grain, 1.f, ease(wet_face / .45f) * (1.f - skim));",
     """                auto &exchange = test_exchange[test_exchange_phase()];
                const double open = double(wanted) * shape * (1.f - .97f * peel) * cell_area;
                exchange[0] += double(shape) * cell_area;
                exchange[1] += open;
                if (test_allow_wet_boost) {
                    float accepted = blend(contact_grain, 1.f, ease(wet_face / .45f) * (1.f - skim));
                    exchange[2] += (accepted - contact_grain) * open;
                    contact_grain = accepted;
                }"""),
    ("                float demand = wanted * shape * contact_grain * (1.f - .97f * peel) * cell_area;",
     """                float demand = wanted * shape * contact_grain * (1.f - .97f * peel) * cell_area;
                exchange[3] += demand;"""),
    ("                float take = std::min({room, available, entrained});",
     """                float take = std::min({room, available, entrained});
                exchange[4] += take;
                if (!test_allow_pickup) take = 0;"""),
    ("                float qs = std::min(skin_left, demand * coat_share);",
     """                coat_share *= 1.f - (1.f - test_coat_multiplier) * ease(wet_face / .45f);
                float qs = std::min(skin_left, demand * coat_share);"""),
    ("                qs *= 1.f - flank;",
     """                qs *= 1.f - flank;
                exchange[5] += qt;
                exchange[6] += double(qt) * a.tip.color.tracer;
                exchange[7] += qs;
                exchange[8] += double(qs) * a.skin.color.tracer;"""),
]
EXCHANGE_ABI = ABI + """
extern "C" void set_exchange_trial(Engine *e, int uptake, int boost, double entry, double lift, float multiplier) {
    e->test_allow_pickup = uptake != 0;
    e->test_allow_wet_boost = boost != 0;
    e->test_entry = entry;
    e->test_lift = lift;
    e->test_coat_multiplier = multiplier;
    for (auto &phase : e->test_exchange)
        for (double &value : phase)
            value = 0;
}
extern "C" void get_exchange_probe(const Engine *e, double *out) {
    for (const auto &phase : e->test_exchange)
        for (double value : phase)
            *out++ = value;
}
"""


def receipts(brush, stroke, track_contact=True):
    chunks, supported = [], []
    entry, lift = stroke["points"][1][0], stroke["points"][-2][0]
    def observe(ms):
        if entry <= ms <= lift:
            state = np.asarray(brush.hair_states("flat")).reshape(-1, len(HAIR_FIELDS))
            supported.append(np.sum(np.isin(state[:, HAIR_FIELDS.index("contact")], (1, 3))))
    if track_contact:
        brush.apply(stroke, transfer_sink=lambda b: chunks.append(bytes(b)), observer=observe, interval_ms=5)
    else:
        brush.apply(stroke, transfer_sink=lambda b: chunks.append(bytes(b)))
    events = np.frombuffer(b"".join(chunks), EVENT)
    phase = np.searchsorted([entry, lift], events["ms"])
    trace = {}
    for i, name in enumerate(PHASES):
        subset = events[phase == i]
        route = {}
        for j, transport in enumerate(TRANSFER_KINDS):
            selected = subset[subset["kind"] == j]
            route[transport] = {
                "volume": float(selected["volume"].sum()),
                "prior_pigment": float(selected["donor"].sum()),
                "fresh_pigment": float((selected["volume"]-selected["donor"]).sum()),
            }
        trace[name] = route
    stats = brush.stats()
    deposit = sum(route[name]["volume"] for route in trace.values() for name in TRANSFER_KINDS[1:])
    np.testing.assert_allclose(deposit, stats["last_stroke"]["deposited"], atol=.002, rtol=0)
    totals = stats["tracer"]
    paper_donor = brush.lib.bp_canvas_donor(brush.handle)
    donor_error = totals["supplied"] - totals["wiped"] - paper_donor - sum(totals["on_brushes"].values())
    assert abs(donor_error) < .002
    assert abs(stats["balance_error"]) < .002
    result = dict(routes=trace, total=stats["last_stroke"], old=totals,
                  native_balance=stats["balance_error"], tracer_balance=donor_error,
                  inventory=brush.brush_inventory("flat")["stores"])
    if supported:
        result["supported"] = list(map(float, (min(supported), np.mean(supported), max(supported))))
    probe = np.zeros((3, len(PROBE)))
    brush.lib.get_exchange_probe(brush.handle, probe)
    result["contact_probe"] = {k:dict(zip(PROBE, row.tolist())) for k,row in zip(PHASES, probe)}
    return result


def compact(row):
    first = row.pop("first")
    prints = row.pop("prints")
    inventories = first["inventory"]
    return dict(**row, supported=first["supported"], body_probe=first["contact_probe"]["body"],
                body_tip=first["routes"]["body"]["tip"], body_flank=first["routes"]["body"]["flank"],
                landed=first["total"]["deposited"], lift_film=first["total"]["lift_film_deposited"],
                old_pickup=first["old"]["last_picked_up"], old_reprint=first["old"]["last_deposited"],
                fresh_depth_um=first["fresh_depth_um"],
                stock_after_lift={store: inv["native_volume"] for store, inv in inventories.items()},
                old_after_lift={store: inv["native_donor_volume"] for store, inv in inventories.items()},
                prints=[dict(deposit=entry["total"]["deposited"], old=entry["old"]["last_deposited"])
                        for entry in prints],
                max_native_balance=max(abs(x["native_balance"]) for x in (first, *prints)),
                max_tracer_balance=max(abs(x["tracer_balance"]) for x in (first, *prints)))


def compare(support, thickness_um, pressure):
    doc,_ = study(.86, support)
    doc.pop("leveling")
    for name in ("squeeze_depth", "squeeze_routing", "swept_pressure_um", "min_conducting_film_um"):
        doc["wet_rework"].pop(name, None)
    load = dict(doc["actions"][0], tracer=0)
    stroke = gesture(doc["actions"][1], pressure)
    points = stroke["points"]
    with Engine(doc) as brush:
        brush.apply(dict(load, amount=.36 if pressure>.3 else .20))
        target = stocks(brush).sum()
    results = []
    arms = [(*entry, 1.) for entry in CASES]
    if support == "prepared" and thickness_um == 20.:
        arms.append(("wet reduced skin", True, True, True, .35))
    for case, wet, uptake, boost, multiplier in arms:
        with Engine(doc) as brush:
            lib = brush.lib
            unit_um = brush.config["canvas"]["ground_map"]["paint_unit_um"]
            field = np.zeros((brush.height, brush.width), dtype=np.float32)
            field[:100,:] = thickness_um / unit_um
            assert lib.seed_old_coat(brush.handle, field, field.size, wet)
            brush.tracer_in_use = True
            tool = brush.brushes["flat"]
            initial = hashlib.sha256(brush.surface("free_surface_um")).hexdigest()
            start(brush, load, "Wipe left", target)
            lib.test_head_shift(brush.handle, tool, thickness_um)
            lib.set_exchange_trial(brush.handle, uptake, boost, points[1][0], points[-2][0], multiplier)
            first = receipts(brush, stroke)
            tag = first["old"]
            coating = np.asarray(brush.surface("amount", (0,0,brush.width,100)),np.float32)
            donor = np.asarray(brush.surface("tracer", (0,0,brush.width,100)),np.float32)
            fresh = (coating - donor) * unit_um
            first["fresh_depth_um"] = dict(maximum=float(fresh.max()), mean=float(fresh.mean()),
                                           covered_5um=int((fresh >= 5).sum()))
            lib.test_head_shift(brush.handle, tool, 0.)
            prints = []
            for receiver in doc["actions"][2:4]:
                command = gesture(receiver,pressure)
                lib.set_exchange_trial(brush.handle, True, True, command["points"][1][0], command["points"][-2][0], 1.)
                prints.append(receipts(brush, command, False))
            result = dict(support=support, thickness_um=thickness_um, pressure=pressure, case=case,
                          wet=wet, uptake=uptake, boost=boost, skin_multiplier=multiplier,
                          before_free_surface=initial,
                          first=first, prints=prints)
            results.append(result)
            tip = first["routes"]["body"]["tip"]
            print(f"{support} {thickness_um}µm {pressure:.2f} {case:23s} body new {tip['fresh_pigment']:6.2f} "
                  f"pickup {tag['last_picked_up']:6.2f} "
                  f"shape {first['contact_probe']['body']['shape']:6.2f} "
                  f"prints {prints[0]['old']['last_deposited']:6.2f} {prints[1]['old']['last_deposited']:6.2f}",
                  flush=True)
    assert all(row["before_free_surface"] == results[0]["before_free_surface"] for row in results)
    return [compact(row) for row in results]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    with kernel(EXCHANGE_ABI, HOOKS) as lib:
        bind(lib)
        lib.set_exchange_trial.argtypes = [ct.c_void_p, ct.c_int, ct.c_int, ct.c_double, ct.c_double, ct.c_float]
        lib.set_exchange_trial.restype = None
        lib.get_exchange_probe.argtypes = [ct.c_void_p, np.ctypeslib.ndpointer(np.float64, flags="C_CONTIGUOUS")]
        lib.get_exchange_probe.restype = None
        rows = []
        for support, thickness, pressure in (
            ("smooth", 6., .58), ("smooth", 20., .58), ("prepared", 20., .58), ("prepared", 20., .20),
        ):
            rows.extend(compare(support, thickness, pressure))
        save(args.output, dict(kernel=NATIVE_ID, brush_width_mm=3, material_pitch_um=50,
                              travel_brush_widths=4, pressure_displacement=False, resting_flow=False,
                              notes="Fresh and old are the native volumes of untagged and tagged paint. "
                                    "The shape probe sums the integrated tip footprint at each tap before the grain term. "
                                    "The pickup and wet-face interventions apply on the first pass. "
                                    "The two clean receivers use the stock transfer rule.",
                              rows=rows))
