"""Trade contact flow against recovery of the paint already in the tip."""
import argparse
from contextlib import contextmanager
import ctypes as ct
from hashlib import sha256
from pathlib import Path

import coated_refill as trials
import contact_audit as audit
from normal_relaxation import measure as measure_stroke
from relief_displacement import kernel
from rework_trials import ROOT, save
from shoreline_contact import read_study


ARMS = (
    ("Oil-fast", 0., 0., 1.),
    ("Stronger delivery", .01, .02, 1.65),
    ("Pause below 84%", .84, .93, 1.65),
    ("Pause below 90%", .90, .97, 1.65),
)
AT_SWEEP = "            Sweep sweep{&a,old_x,old_y,travel,fed_travel,std::sqrt(transfer_force),contact_peel,dir_x,dir_y,hops};"
HOOKS = [
    ("struct Hair {", """struct Hair {
    bool trial_tip_open=true;
    float trial_tip_conductance=1.f;"""),
    ("    bool audit_active=false;", """    bool audit_active=false;
    float trial_tip_close=0.f,trial_tip_reopen=0.f,trial_tip_open_gain=1.f;
    std::array<double,8> trial_tip_stats{};
    void trial_tip_update(Hair &hair,float travel) {
        if (!trial_tip_close || !contact_feed.active() || travel<=.0001f) return;
        float stock=hair.tip.amount+hair.belly.amount;
        float at_rest=stock*hair.tip_capacity/(hair.tip_capacity+hair.belly_capacity);
        float fullness=stock/(hair.tip_capacity+hair.belly_capacity);
        float relative=at_rest>0 ? hair.tip.amount/at_rest : 1.f;
        float outside=(hair.skin.amount+hair.pocket.amount)/hair.skin_capacity;
        float dry=(1.f-ease(outside/.18f))*(1.f-ease((fullness-.4f)/.25f));
        bool was=hair.trial_tip_open;
        hair.trial_tip_open=dry<=0 || relative>=(was?trial_tip_close:trial_tip_reopen);
        float gain=hair.trial_tip_open ? trial_tip_open_gain : .10f;
        hair.trial_tip_conductance=blend(1.f,gain,dry);
        trial_tip_stats[0]+=travel;
        trial_tip_stats[1]+=travel*dry;
        trial_tip_stats[2]+=travel*relative*dry;
        trial_tip_stats[3]+=travel*fullness*dry;
        if (dry>0) {
            if (was && !hair.trial_tip_open) ++trial_tip_stats[4];
            if (!was && hair.trial_tip_open) ++trial_tip_stats[5];
            if (!hair.trial_tip_open) trial_tip_stats[6]+=travel*dry;
        }
        trial_tip_stats[7]+=travel*outside;
    }"""),
    (AT_SWEEP, "            trial_tip_update(a,travel);\n" + AT_SWEEP),
    ("            tip_share = std::min(1.f, tip_budget / wanted);",
     """            if (trial_tip_close && a.trial_tip_conductance!=1.f) {
                // Only the internal tip outlet changes. The outside coat,
                // pickup and the moving lift film keep their own allowances.
                float body=1.f-peel;
                tip_budget=float(BrushFeed::swept_volume(a.tip.amount,
                    travel*contact*blend(1.f,a.trial_tip_conductance,body),width*contact_feed.wet_length_widths));
            }
            tip_share = std::min(1.f, tip_budget / wanted);"""),
]
ABI = """
extern "C" void bp_trial_tip_drawdown(Engine *e,float close,float reopen,float gain) {
    e->trial_tip_close=close;
    e->trial_tip_reopen=reopen;
    e->trial_tip_open_gain=gain;
}
extern "C" void bp_trial_tip_sample(Engine *e,double *out) {
    std::copy(e->trial_tip_stats.begin(),e->trial_tip_stats.end(),out);
    e->trial_tip_stats.fill(0.);
}
"""


@contextmanager
def instrument():
    with kernel(audit.ABI + ABI, [*audit.HOOKS, *HOOKS]) as lib:
        audit.bind(lib)
        lib.bp_trial_tip_drawdown.argtypes = [ct.c_void_p, ct.c_float, ct.c_float, ct.c_float]
        lib.bp_trial_tip_drawdown.restype = None
        lib.bp_trial_tip_sample.argtypes = [ct.c_void_p, ct.POINTER(ct.c_double)]
        lib.bp_trial_tip_sample.restype = None
        yield lib


def arm(brush, step, lower, upper, gain):
    brush.lib.bp_audit_contact_step(brush.handle, step)
    brush.lib.bp_trial_tip_drawdown(brush.handle, lower, upper, gain)


def measure(brush, action, crop, step, scale, tape, target=None):
    row, rgb = measure_stroke(brush, action, crop, step, scale, tape, target)
    values = (ct.c_double * 8)()
    brush.lib.bp_trial_tip_sample(brush.handle, values)
    row["tip_drawdown"] = dict(zip(("travel", "weighted_travel", "relative_integral", "fullness_integral",
                                    "closed", "reopened", "weighted_closed_travel", "coat_integral"), values))
    return row, rgb


def passage(output, wipe):
    path = ROOT / "outputs/paint-physics/evidence/coated-refill/The Last Light on the Sound.study.json.gz"
    prefix, crop = 99, (240, 190, 360, 110)
    doc = read_study(path)
    trials.setup(doc)
    doc["actions"] = doc["actions"][:prefix + 3]
    # Label the blue-gray charge already present in the saved painting.
    # The tag follows paint quantity while its optical pigment is unchanged.
    doc["actions"][96]["tracer"] = 1.
    if wipe:
        doc["actions"].insert(prefix, dict(op="wipe", brush="flat", fraction=.55))
        prefix += 1
    results = {}
    for step in (1., .5):
        results[f"{step:g}"] = trials.compare(doc, prefix, crop, step, output / f"painting-{step:g}.png", ARMS,
                                               configure=arm, read_stroke=measure)
        save(output / "painting.json", dict(kernel=trials.NATIVE_ID, arms=ARMS, fixture=path.name,
                                            fixture_sha256=sha256(path.read_bytes()).hexdigest(),
                                            prefix=prefix, tagged_load_revision=97, wipe_fraction=.55 if wipe else 0.,
                                            crop=crop, results=results))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("part", choices=("clean", "wet", "painting"))
    p.add_argument("output", type=Path)
    p.add_argument("--fine", action="store_true")
    p.add_argument("--wipe-passage", action="store_true")
    a = p.parse_args()
    if a.wipe_passage and a.part != "painting":
        p.error("--wipe-passage applies to the painting comparison")
    a.output.mkdir(parents=True, exist_ok=True)
    samples = trials.SAMPLES if a.fine else trials.SAMPLES[:1]
    with instrument():
        if a.part == "clean":
            trials.clean(a.output, ARMS, samples, configure=arm, read_stroke=measure)
        elif a.part == "wet":
            trials.wet(a.output, ARMS, samples, configure=arm, read_stroke=measure)
        else:
            passage(a.output, a.wipe_passage)
