"""Compare replenishment during steady and increasing firm contact."""
import argparse
from contextlib import contextmanager
import ctypes as ct
from functools import partial
from hashlib import sha256
from pathlib import Path

import numpy as np

import coated_refill as trials
import contact_audit as audit
from engine import NATIVE_ID
from material_grid import regrid
from normal_relaxation import measure as measure_stroke
from pressure_cadence import stock_revisions, wet_document
from relief_displacement import kernel
from rework_trials import ROOT, save
from shoreline_contact import read_study
from tip_to_coat import setup


ARMS = (
    ("Oil-fast", 0, 1.),
    ("Tip preference at all times", 0, 2.),
    ("Tip preference during firm contact", 1, 1.),
    ("Feed on increasing contact", 2, 1.),
)
PEAK_ARM = ("Feed above the previous contact peak", 3, 1.)
CONTACT_PEAKS = (ARMS[0], ARMS[-1], PEAK_ARM)
PREFERENCE_GAIN = 2.5
RESPONSE_FORCE = .20
CONTROL = "        if (b.feed.active() && b.feed.tip_affinity != 1.) {"
CONTACT = "            float bridge_reach = .15f * peel * (.55f + .45f * a.flex) / (1.f + a.u * a.u);"

ENGINE = """
    int pressed_feed_mode=0;
    double pressed_gain=0., pressed_response=1.;
    std::array<double,4> pressed_feed_totals{};

    void trial_advance_tip(Hair &hair,const BrushFeed &feed,double strength,double fraction) {
        BrushFeed biased=feed;
        biased.tip_affinity+=pressed_gain*strength;
        Paint belly=hair.belly, tip=hair.tip;
        biased.exchange_at_partial_fill(fraction,belly,tip,hair.belly_capacity,hair.tip_capacity);
        double change=double(tip.amount)-hair.tip.amount;
        if (pressed_feed_mode>=2 && change<=0.) return;
        pressed_feed_totals[0]+=std::max(0.,change);
        pressed_feed_totals[1]+=std::max(0.,-change);
        if (hair.pressed_body) pressed_feed_totals[2]+=std::max(0.,change);
        pressed_feed_totals[3]+=change*(change>=0. ? hair.belly.color.tracer : hair.tip.color.tracer);
        hair.tip=tip;
        hair.belly=belly;
    }

    void trial_press(Hair &hair,const BrushFeed &feed,float force,float distance,float width) {
        if (!pressed_feed_mode || !feed.active()) return;
        double previous=hair.down ?
            (pressed_feed_mode==3 ? hair.pressed_peak : hair.pressed_contact) : 0.;
        hair.pressed_contact=hair.mechanical_contact ? force : 0.;
        hair.pressed_peak=hair.pressed_contact>0. ? std::max(previous,double(hair.pressed_contact)) : 0.;
        hair.pressed_body=distance>width;
        // A rising firm contact can drive extra paint toward the tip.
        // During a hold or release, the ordinary internal relaxation still acts.
        // In the peak control only a new maximum during firm contact supplies
        // paint. Small repeated pressure cycles cannot spend the same change.
        if (pressed_feed_mode>=2 && hair.pressed_contact>previous) {
            double fraction=-std::expm1(-(hair.pressed_contact-previous)/pressed_response);
            trial_advance_tip(hair,feed,hair.pressed_contact,fraction);
        }
    }
"""
HOOKS = [
    ("struct Hair {", "struct Hair {\n    float pressed_contact=0.f;\n    double pressed_peak=0.;\n    bool pressed_body=false;"),
    ("    bool audit_active=false;", "    bool audit_active=false;\n"+ENGINE),
    (CONTACT, "            trial_press(a,b.feed,force,distance,b.width);\n"+CONTACT),
    (CONTROL, """        if (pressed_feed_mode==1 && b.feed.active()) {
            double fraction=b.feed.relaxation(now-b.feed_time);
            for (auto &a:b.hairs) {
                if (a.down && a.pressed_contact>0)
                    trial_advance_tip(a,b.feed,a.pressed_contact,fraction);
                else if (b.feed.tip_affinity!=1.)
                    b.feed.exchange_at_partial_fill(fraction,a.belly,a.tip,a.belly_capacity,a.tip_capacity);
                else
                    BrushFeed::exchange(a.belly,a.tip,a.belly_capacity,a.tip_capacity,fraction);
            }
        } else if (b.feed.active() && b.feed.tip_affinity != 1.) {"""),
]
ABI = """
extern "C" void bp_pressed_feed(Engine *e,int mode,double gain,double response) {
    e->pressed_feed_mode=mode;
    e->pressed_gain=gain;
    e->pressed_response=response;
}
extern "C" void bp_pressed_feed_totals(Engine *e,double *out) {
    std::copy(e->pressed_feed_totals.begin(),e->pressed_feed_totals.end(),out);
    e->pressed_feed_totals.fill(0.);
}
"""


@contextmanager
def instrument():
    with kernel(audit.ABI + ABI, [*audit.HOOKS, *HOOKS]) as lib:
        audit.bind(lib)
        lib.bp_pressed_feed.argtypes = [ct.c_void_p, ct.c_int, ct.c_double, ct.c_double]
        lib.bp_pressed_feed.restype = None
        lib.bp_pressed_feed_totals.argtypes = [ct.c_void_p, ct.POINTER(ct.c_double)]
        lib.bp_pressed_feed_totals.restype = None
        yield


def configure(brush, step, mode, affinity):
    lib = brush.lib
    lib.bp_audit_contact_step(brush.handle, step)
    for tool in brush.brushes.values():
        lib.bp_set_tip_affinity(brush.handle, tool, affinity)
    lib.bp_pressed_feed(brush.handle, mode, PREFERENCE_GAIN, RESPONSE_FORCE)


def measure(brush, action, crop, step, scale, tape, target=None, *, verify_surface=False):
    row, rgb = measure_stroke(brush, action, crop, step, scale, tape, target)
    totals = (ct.c_double * 4)()
    brush.lib.bp_pressed_feed_totals(brush.handle, totals)
    row["contact_exchange"] = dict(zip(("to_tip", "to_belly", "to_tip_after_first_width", "net_donor_to_tip"), totals))
    if verify_surface:
        stats = brush.stats()
        canvas = float(np.asarray(brush.surface("amount")).sum(dtype=float) / brush.pixels_per_unit**2)
        held = sum(tool["load"] for tool in stats["brushes"].values())
        error = stats["supplied"] - stats["wiped"] - canvas - held
        assert abs(error) < 3e-5*max(1, stats["supplied"])
        row.update(measured_paint_error=error, supplied_paint=stats["supplied"],
                   supplied_donor=stats["tracer"]["supplied"])
    return row, rgb


def wet(output, samples, arms, *, set_donor=False):
    doc, prefix = wet_document(set_donor)
    cases = {}
    for grid, step in samples:
        crop = tuple(v * grid // 4 for v in (10, 21, 584, 260))
        cases[f"{grid}/{step:g}"] = trials.compare(
            regrid(doc, grid), prefix, crop, step, output / f"wet-{grid}-{step:g}.png", arms,
            configure=configure, read_stroke=measure, compare_pixels=True)
    if set_donor:
        assert all(row["picked"]==row["donor"]==0 for case in cases.values() for rows in case.values() for row in rows)
    return cases


def painting(output, arms):
    path = ROOT / "bench/fixtures/thaw-ii-shoreline.json.gz"
    doc = read_study(path)
    setup(doc)
    # Keep the original two marks after the top-up, then test the next three
    # strokes of the small flat in a separate section of the painting.
    prefix, crop = 137, (542, 380, 160, 82)
    doc["actions"] = doc["actions"][:prefix+3]
    load = doc["actions"][134]
    assert load["op"]=="load" and load["brush"]=="small" and load["amount"]==.25
    assert all(a["op"]=="stroke" and a["brush"]=="small" for a in doc["actions"][135:])
    load["tracer"] = 1.
    read = partial(measure, verify_surface=True)
    return dict(prefix=prefix, tagged_load_revision=135, crop=crop, fixture=path.name,
                fixture_sha256=sha256(path.read_bytes()).hexdigest(),
                results={f"{step:g}": trials.compare(doc, prefix, crop, step, output / f"painting-{step:g}.png",
                    arms, configure=configure, read_stroke=read, compare_pixels=True) for step in (1.,.5)})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=("clean", "wet", "set", "painting"))
    parser.add_argument("output", type=Path)
    parser.add_argument("--fine", action="store_true")
    parser.add_argument("--contact-peaks", action="store_true",
                        help="isolate the difference between repeated rises and a new contact peak")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    samples = trials.SAMPLES if args.fine else trials.SAMPLES[:1]
    arms = CONTACT_PEAKS if args.contact_peaks else ARMS
    if args.case=="wet":
        doc, prefix = wet_document()
        stock = stock_revisions(doc, prefix)
    with instrument():
        if args.case=="clean":
            wipes = ("Wipe left",) if args.contact_peaks else ("Wipe left", "Even", "Loaded")
            trials.clean(args.output, arms, samples, configure=configure, read_stroke=measure, prepare=setup,
                         refine_wipes=wipes)
            return
        if args.case=="painting" and not args.contact_peaks:
            arms = (*ARMS, PEAK_ARM)
        receipt = dict(kernel=NATIVE_ID, arms=arms, preference_gain=PREFERENCE_GAIN, response_force=RESPONSE_FORCE)
        if args.case=="painting":
            receipt.update(painting(args.output, arms))
        else:
            if args.case=="wet":
                assert stock_revisions(doc, prefix)==stock
                receipt["stock_crossing_revisions_exact"] = len(stock)
            receipt["results"] = wet(args.output, samples, arms, set_donor=args.case=="set")
        save(args.output / f"{args.case}.json", receipt)


if __name__=="__main__":
    main()
