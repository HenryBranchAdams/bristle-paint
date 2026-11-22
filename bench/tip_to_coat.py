"""Test whether the inside of a contacting tip can replenish its thin exterior coat."""
import argparse
from contextlib import contextmanager
import ctypes as ct
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

import numpy as np

import backings
import contact_audit as audit
import coated_refill as trials
from engine import Engine
from flick_loading import stocks
from material_grid import regrid
from relief_displacement import kernel
from rework_trials import NATIVE_ID, ROOT, save
from selective_wipe import wipe_across
from shoreline_contact import read_study
from support_handoff import check_ledger
from track_takeover import travel

ARMS = (("Oil-fast", 0., 1., False), ("Coat refill", .5, 1., False),
        ("Rapid coat refill", .5, .25, False), ("Count sheltered coat", .5, 1., True))
HOOKS = [
    ("    bool audit_active=false;", """    bool audit_active=false;
    double coat_working_capacity=0., coat_recharge_ratio=1.;
    double core_to_coat=0., tagged_to_coat=0.;
    bool coat_count_pocket=false;
    void fill_contact_coat(Hair &hair,float force,float dt,float peel,const BrushFeed &feed) {
        if (coat_working_capacity<=0 || !hair.mechanical_contact || force<=0 || dt<=0)
            return;
        // Treat a fraction of the skin as reachable by the interior tip.
        // Let the tip feed it only while the outside is relatively depleted.
        const double reachable=coat_working_capacity*hair.skin_capacity;
        const double replenishable=std::max(0.,reachable-(coat_count_pocket ? hair.pocket.amount : 0.));
        if (hair.skin.amount>=replenishable ||
            hair.tip.amount*reachable<=hair.skin.amount*hair.tip_capacity)
            return;
        const double fraction=-std::expm1(-dt*std::sqrt(force)*(1.-peel)/
                                          (feed.recharge_seconds*coat_recharge_ratio));
        const double before=hair.skin.amount;
        if (coat_count_pocket) {
            const double outside=before+hair.pocket.amount;
            const double at_rest=(reachable*hair.tip.amount-hair.tip_capacity*outside)/(reachable+hair.tip_capacity);
            const float add=float(std::clamp(at_rest*fraction,0.,replenishable-before));
            hair.skin.add(hair.tip.remove(add),hair.tip.color);
        } else {
            BrushFeed::exchange(hair.tip,hair.skin,hair.tip_capacity,reachable,fraction);
        }
        const double sent=hair.skin.amount-before;
        core_to_coat+=sent;
        tagged_to_coat+=sent*hair.tip.color.tracer;
    }
"""),
    (audit.SUPPORTED_ANCHOR,
     "            fill_contact_coat(a,force,dt,contact_peel,b.feed);\n" + audit.SUPPORTED_ANCHOR),
]
ABI = """
extern "C" void bp_trial_contact_coat(Engine *e,double capacity,double recharge,bool count_pocket) {
    e->coat_working_capacity=capacity;
    e->coat_recharge_ratio=recharge;
    e->coat_count_pocket=count_pocket;
}
extern "C" void bp_trial_contact_coat_totals(Engine *e,double *out) {
    out[0]=e->core_to_coat;
    out[1]=e->tagged_to_coat;
    e->core_to_coat=e->tagged_to_coat=0.;
}
"""


@contextmanager
def instrument():
    with kernel(audit.ABI + ABI, [*audit.HOOKS, *HOOKS]) as lib:
        audit.bind(lib)
        lib.bp_trial_contact_coat.argtypes = [ct.c_void_p, ct.c_double, ct.c_double, ct.c_bool]
        lib.bp_trial_contact_coat.restype = None
        lib.bp_trial_contact_coat_totals.argtypes = [ct.c_void_p, ct.POINTER(ct.c_double)]
        lib.bp_trial_contact_coat_totals.restype = None
        yield


def setup(doc):
    trials.setup(doc)
    feed = doc["brush_feed"]
    if "by_brush" in feed:
        for profile in feed["by_brush"].values():
            profile["light_contact"] = "local"
    else:
        feed["light_contact"] = "local"


def arm(brush, step, capacity, recharge, count_pocket):
    brush.lib.bp_audit_contact_step(brush.handle, step)
    brush.lib.bp_trial_contact_coat(brush.handle, capacity, recharge, count_pocket)


def read_stroke(brush, action, crop, step, scale, tape, target=None):
    row, rgb = trials.measure(brush, action, crop, step, scale, tape, target)
    totals = (ct.c_double * 2)()
    brush.lib.bp_trial_contact_coat_totals(brush.handle, totals)
    row.update(core_to_coat=totals[0], tagged_to_coat=totals[1])
    return row, rgb


def painting(output):
    source = ROOT / "bench/fixtures/thaw-ii-shoreline.json.gz"
    doc = read_study(source)
    setup(doc)
    # Take three later pulls from the existing charge on the lower water.
    prefix = 93
    doc["actions"] = doc["actions"][:prefix + 3]
    doc["actions"][82]["tracer"] = 1
    crop = (0, 515, 385, 145)
    result = {}
    for step in (1., .5):
        result[f"{step:g}"] = trials.compare(doc, prefix, crop, step, output / f"painting-{step:g}.png",
            ARMS, configure=arm, read_stroke=read_stroke, compare_pixels=True)
    save(output / "painting.json", dict(kernel=NATIVE_ID, fixture=source.name, prefix=prefix,
                                         tagged_load_revision=83, crop=crop,
                                         fixture_sha256=sha256(source.read_bytes()).hexdigest(), results=result))


def backing_test(output):
    results = {}
    for support in ("prepared","smooth"):
        original, _ = trials.study(.86,support)
        setup(original)
        for grid in (4,8):
            doc = regrid(original,grid)
            for wipe, pressure, path, charge in (("Even", .20, "straight", .20),
                                                 ("Wipe left", .58, "alternating angle", .36)):
                load = doc["actions"][0]
                with Engine(doc) as brush:
                    brush.apply(dict(load,amount=charge))
                    target = stocks(brush).sum()
                with Engine(doc) as brush:
                    brush.apply(load)
                    wipes = wipe_across(brush,wipe,target)
                pulls = [travel(action,pressure,path,1) for action in doc["actions"][1:4]]
                study = dict(doc,actions=[load,*wipes,*pulls])
                readings = {}
                for name, *parameters in ARMS:
                    def configured(config):
                        brush = Engine(config)
                        arm(brush,1.,*parameters)
                        return brush

                    crop = [v*grid//4 for v in (76,240,132,21)]
                    with patch.object(backings,"Engine",configured):
                        paired = backings.observe(study,crop=crop)
                    _, difference = backings.response(paired)
                    depth = np.asarray(paired["amount"])*doc["canvas"]["ground_map"]["paint_unit_um"]
                    visibility = np.asarray(difference)
                    readings[name] = dict(state_sha256=paired["state"], mean_um=float(depth.mean()),
                        ground_gap_fraction=float((depth==0).mean()),
                        thin_film_fraction=float(((depth>0)&(depth<=1)).mean()),
                        average_backing_contrast=float(visibility.mean()),
                        coated_sites_with_ninety_percent_backing=float(((depth>0)&(visibility>=.90)).mean()))
                results[f"{support}/{grid}/{wipe}"] = readings
    save(output/"backings.json",dict(kernel=NATIVE_ID,results=results))


def switched_wet(output, samples):
    doc = read_study(ROOT/"studies/artist-flat.json")
    setup(doc)
    doc["actions"] = doc["actions"][:5] + trials.receiver_actions(doc)
    ordinary, filled = ARMS[0][1:],ARMS[-1][1:]
    cases = (("Oil-fast", ordinary, ordinary), ("Refill throughout", filled, filled),
             ("Crossing only", filled, ordinary), ("Prints only", ordinary, filled))
    results = {}
    for grid, step in samples:
        study = regrid(doc,grid)
        readings = {}
        for label, crossing, prints in cases:
            with Engine(study) as brush:
                for action in study["actions"][:4]:
                    brush.apply(action)
                series = []
                for i, action in enumerate(study["actions"][4:]):
                    arm(brush,step,*(crossing if i==0 else prints))
                    brush.apply(action)
                    held, balance = check_ledger(brush)
                    stats = brush.stats()
                    stores = brush.brush_inventory("flat")["stores"]
                    series.append(dict(deposited=stats["last_stroke"]["deposited"],
                        pickup_donor=stats["tracer"]["last_picked_up"], printed_donor=stats["tracer"]["last_deposited"],
                        displaced=stats["last_stroke"]["displaced_volume"], held_donor=held,
                        brush_stores=stores, balance=balance))
                readings[label] = series
        results[f"{grid}/{step:g}"] = readings
    save(output/"switched-wet.json",dict(kernel=NATIVE_ID,results=results))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trial", choices=("clean", "wet", "painting", "backings", "switched-wet"))
    parser.add_argument("output", type=Path)
    parser.add_argument("--fine", action="store_true")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    samples = trials.SAMPLES if args.fine else trials.SAMPLES[:1]
    with instrument():
        if args.trial == "painting":
            painting(args.output)
        elif args.trial == "backings":
            backing_test(args.output)
        elif args.trial == "switched-wet":
            switched_wet(args.output,samples)
        elif args.trial == "clean":
            trials.clean(args.output, ARMS, samples, configure=arm, read_stroke=read_stroke,
                         refine_wipes=("Even","Wipe left"), prepare=setup)
        else:
            trials.wet(args.output, ARMS, samples, configure=arm, read_stroke=read_stroke, prepare=setup)


if __name__ == "__main__":
    main()
