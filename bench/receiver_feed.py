"""Separate pressure-assisted feed and the tip transfer cap on two clean receiver prints."""

import ctypes as ct
import hashlib
import json

import numpy as np
from PIL import Image, ImageDraw

from wet_tile import Engine, NATIVE_ID, ROOT, save
from engine import TRANSFER_KINDS
from lift_gesture_replay import receiver_actions
from live_squeeze import EVENT
from pressure_feed import ABI as FEED_ABI, HOOKS as FEED_HOOKS, OUT as FEED_EVIDENCE
from relief_displacement import kernel
from support_handoff import check_ledger


OUT = ROOT / "outputs/paint-physics/evidence/receiver-feed"
ROIS = ((285, 120, 160, 80), (435, 210, 165, 80))
PHASES = ("entry", "body", "final release")
DIRECT = ("interior paint", "exterior paint", "interior donor", "exterior donor")
INTERNAL = ("seep volume", "seep donor", "belly to tip donor", "tip to belly donor")

HOOKS = [
    ("    float compressible_charge=0.f, trial_tip_gain=1.f;", """    float compressible_charge=0.f, trial_tip_gain=1.f;
    double receiver_entry_end=0, receiver_release_start=0;
    std::array<std::array<double,4>,3> receiver_direct{};
    std::array<double,4> receiver_internal{};"""),
    ("                qs *= 1.f - flank;", """                qs *= 1.f - flank;
                if (trace) {
                    unsigned phase = trace->ms < receiver_entry_end ? 0 :
                                     trace->ms < receiver_release_start ? 1 : 2;
                    auto &sources=receiver_direct[phase];
                    sources[0]+=qt;
                    sources[1]+=qs;
                    sources[2]+=double(qt)*a.tip.color.tracer;
                    sources[3]+=double(qs)*a.skin.color.tracer;
                }"""),
    ("        a.tip.add(seep, a.skin.color);", """        if (trace) {
            receiver_internal[0]+=seep;
            receiver_internal[1]+=double(seep)*a.skin.color.tracer;
        }
        a.tip.add(seep, a.skin.color);"""),
    ("                BrushFeed::exchange(a.belly, a.tip, capacity, a.tip_capacity, fraction);",
     """                double prior=trace ? double(a.tip.amount)*a.tip.color.tracer : 0.;
                BrushFeed::exchange(a.belly, a.tip, capacity, a.tip_capacity, fraction);
                if (trace) {
                    double gained=double(a.tip.amount)*a.tip.color.tracer-prior;
                    receiver_internal[2]+=std::max(0.,gained);
                    receiver_internal[3]+=std::max(0.,-gained);
                }"""),
]

ABI = FEED_ABI + """
extern "C" void begin_receiver_sources(Engine *e, double entry_end, double release_start) {
    e->receiver_entry_end=entry_end;
    e->receiver_release_start=release_start;
    e->receiver_direct={};
    e->receiver_internal={};
}
extern "C" void read_receiver_sources(Engine *e,double *out) {
    for (const auto &phase : e->receiver_direct)
        for (double v : phase) *out++=v;
    for (double v : e->receiver_internal) *out++=v;
}
"""


def configure(lib):
    lib.set_trial_charge_compression.argtypes = [ct.c_void_p, ct.c_float, ct.c_float]
    lib.set_trial_charge_compression.restype = None
    lib.begin_receiver_sources.argtypes = [ct.c_void_p, ct.c_double, ct.c_double]
    lib.begin_receiver_sources.restype = None
    lib.read_receiver_sources.argtypes = [
        ct.c_void_p, np.ctypeslib.ndpointer(dtype=np.float64, flags="C_CONTIGUOUS")]
    lib.read_receiver_sources.restype = None


def digest(data):
    return hashlib.sha256(data).hexdigest()


def stores(brush):
    values = brush.brush_inventory("flat")["stores"]
    return (dict((name, item["native_volume"]) for name, item in values.items()),
            dict((name, item["native_donor_volume"]) for name, item in values.items()))


def field_summary(brush, bounds, total, donor):
    area = brush.pixels_per_unit ** 2
    amount = np.asarray(brush.surface("amount", bounds), dtype=np.float64)
    tag = np.asarray(brush.surface("tracer", bounds), dtype=np.float64)
    # The native display window can omit a small fringe. The accounting
    # assertions use the complete canvas and the uncropped transfer tape.
    expected = np.array([total.sum(), donor.sum()])
    recorded = [amount.sum() / area, tag.sum() / area]
    np.testing.assert_allclose(recorded, expected, atol=.002, rtol=.002)
    x, y, w, h = bounds
    rgb = Image.frombytes("RGB", (w, h), brush.pixels(bounds)[2])
    mass_x = tag.reshape(h, w).sum(axis=0)
    return dict(crop=list(bounds), amount=recorded[0], donor=recorded[1],
                fraction_in_crop=dict(zip(("paint", "donor"), (recorded / expected).tolist())),
                donor_centroid_x=float(np.average(x + np.arange(w) + .5, weights=mass_x)),
                rgb_sha256=digest(rgb.tobytes())), rgb


def measure(brush, action, index, compression, gain):
    before, donor_before = stores(brush)
    blocks = []
    entry, release = action["points"][1][0], action["points"][-2][0]
    brush.lib.begin_receiver_sources(brush.handle, entry, release)
    if index:
        rect = ROIS[index - 1]
        assert not any(brush.surface("amount", rect))
    brush.apply(action, transfer_sink=lambda block: blocks.append(bytes(block)))
    tape = np.frombuffer(b"".join(blocks), EVENT)
    repaint = np.bincount(tape["kind"], weights=tape["volume"], minlength=len(TRANSFER_KINDS))
    dyed = np.bincount(tape["kind"], weights=tape["donor"], minlength=len(TRANSFER_KINDS))
    stats = brush.stats()
    tracer = stats["tracer"]
    _, balance = check_ledger(brush)
    after, donor_after = stores(brush)
    gross = stats["last_stroke"]["deposited"]
    np.testing.assert_allclose([repaint[1:].sum(), dyed[0], dyed[1:].sum()],
                               [gross, tracer["last_picked_up"], tracer["last_deposited"]], atol=.001, rtol=0.)
    np.testing.assert_allclose(sum(donor_before.values()) + dyed[0] - dyed[1:].sum(),
                               sum(donor_after.values()), atol=.001, rtol=0.)
    np.testing.assert_allclose(sum(before.values()) + repaint[0] - repaint[1:].sum(),
                               sum(after.values()), atol=.001, rtol=0.)
    raw = np.empty(16)
    brush.lib.read_receiver_sources(brush.handle, raw)
    phase = raw[:12].reshape(3, 4)
    np.testing.assert_allclose([phase[:, :2].sum(), phase[:, 2:].sum()],
                               [repaint[1], dyed[1]], atol=1e-8, rtol=0.)
    result = dict(stroke=index, compression=compression, tip_gain=gain, firm_only=False,
                  gross=gross, displaced=stats["last_stroke"]["displaced_volume"], balance=balance,
                  donor_picked=tracer["last_picked_up"], donor_printed=tracer["last_deposited"],
                  donor_before=donor_before, donor_after=donor_after,
                  paint_before=before, paint_after=after,
                  donor_by_route=dict(zip(TRANSFER_KINDS, dyed.tolist())),
                  paint_by_route=dict(zip(TRANSFER_KINDS, repaint.tolist())),
                  direct_contact_donor=dict(firm=float(tape["donor"][(tape["kind"] == 1) &
                                                                     (tape["contact"] == 1)].sum())),
                  phase_knots_ms=[entry, release],
                  direct_by_store=dict(zip(PHASES, (dict(zip(DIRECT, row)) for row in phase.tolist()))),
                  internal=dict(zip(INTERNAL, raw[12:].tolist())))
    if not index:
        return result, None
    result["field"], image = field_summary(brush, rect, repaint[1:], dyed[1:])
    return result, image


def make_plate(images):
    selected = ("stock", "lower tip cap only")
    details = ((38, 18, 118, 58), (33, 18, 113, 58))
    plate = Image.new("RGB", (336, 342), "#faf8f4")
    draw = ImageDraw.Draw(plate)
    for j, name in enumerate(selected):
        x = 8 + j * 164
        draw.text((x, 4), name.capitalize(), fill="black")
        for index, (image, detail) in enumerate(zip(images[name], details)):
            y = 20 + index * 160
            plate.paste(image, (x, y))
            crop = image.crop(detail).resize((144, 72), Image.Resampling.NEAREST)
            plate.paste(crop, (x, y + 82))
    plate.save(OUT / "Receiver-details.png")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    source = FEED_EVIDENCE / "firm-only.json"
    earlier = json.loads(source.read_text())
    assert earlier["kernel"] == NATIVE_ID
    doc = json.loads((ROOT / "studies/artist-flat.json").read_text())
    expected_stock = earlier["crossing"][:3]
    expected_both = earlier["staged_crossing"]["stock_cross_trial_prints"]
    low_gain = expected_both[1]["tip_gain"]
    arms = (("stock", 0., 1.), ("compression only", .75, 1.),
            ("lower tip cap only", 0., low_gain), ("both", .75, low_gain))
    results, pictures = [], {}
    with kernel(ABI, [*FEED_HOOKS, *HOOKS]) as lib:
        configure(lib)
        checkpoint = None
        for name, compression, gain in arms:
            with Engine(doc) as brush:
                for action in doc["actions"][:4]:
                    brush.apply(action)
                row, _ = measure(brush, doc["actions"][4], 0, 0., 1.)
                state = [digest(brush.hair_states("flat")),
                         *(digest(brush.surface(key)) for key in ("amount", "mobile", "tracer")),
                         digest(brush.pixels()[2])]
                if checkpoint is None:
                    checkpoint = state
                assert state == checkpoint
                lib.set_trial_charge_compression(brush.handle, compression, gain)
                records, images = [row], []
                for index, action in enumerate(receiver_actions(doc), 1):
                    record, image = measure(brush, action, index, compression, gain)
                    records.append(record)
                    images.append(image)
                check = {"stock": expected_stock, "both": expected_both}.get(name, expected_stock[:1])
                for target, observed in zip(check, records):
                    assert all(observed[k] == v for k, v in target.items()), (name, target, observed)
                results.append(dict(case=name, compression=compression, tip_gain=gain, strokes=records))
                pictures[name] = images
    save(OUT / "comparison.json", dict(kernel=NATIVE_ID, underlying="studies/artist-flat.json",
         checked_staged_receipt_sha256=digest(source.read_bytes()),
         shared_start=dict(zip(("hair states", "amount", "mobile", "tracer", "RGB"), checkpoint)),
         runs=results))
    make_plate(pictures)


if __name__ == "__main__":
    main()
