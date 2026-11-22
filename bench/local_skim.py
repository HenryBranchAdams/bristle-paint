"""Test paint transfer based on the charge of adjacent bristles."""
import argparse
from contextlib import contextmanager
import ctypes as ct
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

import contact_audit as audit
import coated_refill as trials
from engine import Engine, HAIR_FIELDS, NATIVE_ID
from material_grid import regrid
from relief_displacement import kernel
from rework_trials import ROOT, save
from shoreline_contact import image, read_study
from support_handoff import check_ledger
from tip_affinity import sheet


ARMS = (("Oil-fast", 0), ("Local demand", 1), ("Local demand and footprint", 2))
PICKUP_ARM = ("Local print, separate pickup", 3)
WET_ARM = ("Local print on dry support", 4)
SOUND = ROOT / "outputs/paint-physics/evidence/coated-refill/The Last Light on the Sound.study.json.gz"
THAW = ROOT / "bench/fixtures/thaw-shoreline.json.gz"
ANCHOR = "        float splay = .56f + .51f * std::sqrt(pressure);"
DEMAND = "        float wanted = draw * (.40f + .49f * fullness) * release * (1.f - .92f * skim);"
WET_FACE = "                float wet_face = c.exposed.amount + (pickup_undercoat ? c.buried.amount : 0.f);"
TOOTH = "                float tooth_range = .21f - .09f * dry;"
HOOKS = [
    ("    bool audit_active=false;", """    bool audit_active=false;
    int trial_local_skim=0;
    std::array<double,5> trial_skim_stats={};
"""),
    (ANCHOR, """        if (trial_local_skim) sample_light_charge(b,pressure>0 ? ease((.59f-pressure)/.32f) : 0.f);
""" + ANCHOR),
    ("        float cap = a.tip_capacity;", """        float delivery_skim=trial_local_skim ? blend(light_contact_skims[a.ordinal],skim,peel) : skim;
        if (trial_local_skim) {
            double weight=double(travel)*contact*(1.f-peel);
            trial_skim_stats[0]+=weight;
            trial_skim_stats[1]+=weight*skim;
            trial_skim_stats[2]+=weight*delivery_skim;
            trial_skim_stats[3]+=weight*(delivery_skim<skim-.1f);
            trial_skim_stats[4]+=weight*(delivery_skim>skim+.1f);
        }
        const float tuft_skim=skim;
        if (trial_local_skim>=2) {
            pickup_skim=trial_local_skim==2 ? -1.f : tuft_skim;
            skim=delivery_skim;
        }
        float cap = a.tip_capacity;"""),
    (DEMAND, DEMAND.replace(" * skim)", " * delivery_skim)")),
    ("        float crown_contact = ease(skim * 1.25f);",
     "        float crown_contact = ease(delivery_skim * 1.25f);"),
    (WET_FACE, ""),
    (TOOTH, WET_FACE + """
                float cell_skim=trial_local_skim==4 ? blend(delivery_skim,tuft_skim,ease(wet_face/.45f)) : delivery_skim;
                float cell_wanted=cell_skim==delivery_skim ? wanted : wanted*(1.f-.92f*cell_skim)/(1.f-.92f*delivery_skim);
""" + TOOTH),
    ("contact_grain, .16f + .63f * tip_tooth, skim", "contact_grain, .16f + .63f * tip_tooth, cell_skim"),
    ("ease(wet_face / .45f) * (1.f - skim)", "ease(wet_face / .45f) * (1.f - cell_skim)"),
    ("contact_grain, 1.f, covered_flank * (1.f - skim)",
     "contact_grain, 1.f, covered_flank * (1.f - delivery_skim)"),
    ("float demand = wanted * shape * contact_grain", "float demand = cell_wanted * shape * contact_grain"),
    ("                if (skim > 0) {\n                    // At light pressure",
     "                if (cell_skim > 0) {\n                    // At light pressure"),
]
ABI = """
extern "C" void bp_trial_local_skim(Engine *e,int mode) {
    e->trial_local_skim=mode;
    e->trial_skim_stats.fill(0.);
}
extern "C" void bp_trial_skim_stats(Engine *e,double *out) {
    std::copy(e->trial_skim_stats.cbegin(),e->trial_skim_stats.cend(),out);
    e->trial_skim_stats.fill(0.);
}
"""


@contextmanager
def instrument():
    with kernel(audit.ABI + ABI, [*audit.HOOKS, *HOOKS]) as lib:
        audit.bind(lib)
        lib.bp_trial_local_skim.argtypes = [ct.c_void_p, ct.c_int]
        lib.bp_trial_local_skim.restype = None
        lib.bp_trial_skim_stats.argtypes = [ct.c_void_p, ct.POINTER(ct.c_double)]
        lib.bp_trial_skim_stats.restype = None
        yield


def arm(brush, step, mode):
    brush.lib.bp_audit_contact_step(brush.handle, step)
    if mode == PICKUP_ARM[1]:
        brush.lib.bp_set_local_light_contact(brush.handle, brush.brushes["flat"])
    else:
        brush.lib.bp_trial_local_skim(brush.handle, mode)


def measure(brush, action, crop, step, scale, tape, target=None):
    row, rgb = trials.measure(brush, action, crop, step, scale, tape, target)
    readings = (ct.c_double * 5)()
    brush.lib.bp_trial_skim_stats(brush.handle, readings)
    if readings[0]:
        fields = ("global_skim", "local_skim", "less_by_point_one", "more_by_point_one")
        row["contact_weighted_skim"] = {name:value/readings[0] for name,value in zip(fields,readings[1:])}
    return row, rgb


def painting(output, partial=False):
    source, prefix, tag, crop = (THAW, 22, 8, (20, 174, 830, 100)) if partial else (SOUND, 59, 53, (20, 144, 575, 48))
    study = read_study(source)
    trials.setup(study)
    study["actions"] = study["actions"][:prefix + 3]
    study["actions"][tag]["tracer"] = 1
    rows = {}
    for step in (1., .5):
        arms = (*ARMS, PICKUP_ARM) if partial else ARMS
        rows[f"{step:g}"] = trials.compare(study, prefix, crop, step, output / f"painting-{step:g}.png",
                                           arms, configure=arm, read_stroke=measure, compare_pixels=True)
    save(output / "painting.json", dict(kernel=NATIVE_ID, arms=arms, prefix=prefix,
                                         tagged_load_revision=tag+1, crop=crop, fixture=source.name,
                                         fixture_sha256=sha256(source.read_bytes()).hexdigest(), results=rows))


def mast(output):
    study = read_study(SOUND)
    trials.setup(study)
    prefix = 117
    study["actions"] = study["actions"][:prefix + 1]
    study["actions"][106]["tracer"] = 1
    crop = (249, 89, 100, 112)
    arms = (ARMS[0], PICKUP_ARM)
    rows = {}
    for step in (1., .5):
        rows[f"{step:g}"] = trials.compare(study, prefix, crop, step, output / f"mast-{step:g}.png",
                                           arms, configure=arm, read_stroke=measure, compare_pixels=True)
    save(output / "mast.json", dict(kernel=NATIVE_ID, arms=arms, prefix=prefix, tagged_load_revision=107,
                                     crop=crop, fixture=SOUND.name, fixture_sha256=sha256(SOUND.read_bytes()).hexdigest(),
                                     results=rows))


def wet_edge_document():
    study = read_study(ROOT / "studies/artist-flat.json")
    trials.setup(study)
    study["actions"] = study["actions"][:5] + trials.receiver_actions(study)
    study["actions"][3].update(amount=.43, range=[.67, 1.0])
    for action in study["actions"][4:]:
        peak = max(point[3] for point in action["points"])
        action["points"] = [[ms, x, y, p*.35/peak, angle, .72] for ms,x,y,p,angle in action["points"]]
    return study


def wet_edge(output, samples):
    study = wet_edge_document()
    results = {}
    arms = (*ARMS, PICKUP_ARM, WET_ARM)
    for grid, step in samples:
        crop = tuple(v*grid//4 for v in (7, 12, 590, 275))
        rows = trials.compare(regrid(study, grid), 4, crop, step, output / f"wet-{grid}-{step:g}.png",
                              arms, configure=arm, read_stroke=measure, compare_pixels=True)
        results[f"{grid}/{step:g}"] = rows
    save(output / "wet-edge.json", dict(kernel=NATIVE_ID, arms=arms, results=results))


def wet_relief(output, samples):
    from crossing_relief import compare, freeze

    study = wet_edge_document()
    ground = study["canvas"]["ground_map"]
    rows = {}
    for grid, step in samples:
        doc = regrid(study, grid)
        factor = grid // 4
        pitch = ground["mm_per_unit"] / grid
        bands = {name:[v*factor*pitch for v in region] for name,region in
                 {"front":(115,77,20,51),"left":(100,65,15,14),"right":(100,128,15,15)}.items()}
        crop = [v*factor for v in (70,50,90,104)]
        spec = dict(stroke_ms=170., maximum_offset_ms=6., bands_xywh_mm=bands)
        result = {}
        for label, mode in (ARMS[0],PICKUP_ARM):
            with Engine(doc) as brush, TemporaryDirectory(dir=output) as scratch:
                for action in doc["actions"][:4]:
                    brush.apply(action)
                arm(brush,step,mode)
                trace = Path(scratch) / "wet-relief.npz"
                captured = freeze(brush,doc["actions"][4],crop,pitch,ground["paint_unit_um"],spec,trace)
                check_ledger(brush)
                with np.load(trace,allow_pickle=False) as fields:
                    result[label] = compare(captured,fields,None,None)
        rows[f"{grid}/{step:g}"] = result
    save(output / "wet-relief.json", dict(kernel=NATIVE_ID, results=rows))


def edge_control(output, samples):
    # The positive edge makes the mark. Extra charge is confined to the
    # opposite side with the same paint trace tracking the active edge.
    rows = {}
    arms = (*ARMS, PICKUP_ARM)
    for support in ("prepared", "smooth"):
        base, _ = trials.study(.86, support)
        trials.setup(base)
        for grid, step in samples:
            doc = regrid(base, grid)
            factor = grid // 4
            crop = (0, 0, 300*factor, 100*factor)
            load = dict(doc["actions"][0], amount=.38, range=[.70, .96])
            far_load = dict(load, amount=.95, range=[0., .22], tip_fraction=0.,
                            coat_fraction=0., tracer=0., color="#ab4f2b")
            action = doc["actions"][1]
            gesture = dict(action, points=[
                [ms, x, y, p*.20/.58, twist, .85] for ms,x,y,p,twist in action["points"]
            ])
            results, panels = {}, []
            for label, mode in arms:
                frames, readings = [], []
                for added in (False, True):
                    with Engine(doc) as brush:
                        brush.apply(load)
                        if added:
                            brush.apply(far_load)
                        arm(brush, step, mode)
                        hair_at_start = np.asarray(brush.hair_states("flat")).reshape(-1,len(HAIR_FIELDS))
                        across = hair_at_start[:, HAIR_FIELDS.index("root_across")]
                        opposite = across <= -.56
                        held = brush.stats()["brushes"]["flat"]["load"]
                        contact, events, _ = audit.collect(brush, gesture, crop, step)
                        active = contact[contact["supported"]>0]
                        far_contact = opposite[active["hair"].astype(int)]
                        tip = events[events["kind"]==1]
                        by_hair = np.unique(np.column_stack((tip["y"],tip["x"],tip["first_hair"])),axis=0)
                        _, tip_counts = np.unique(by_hair[:,:2],axis=0,return_counts=True)
                        tagged, error = check_ledger(brush)
                        stats = brush.stats()
                        frames.append(image(brush, crop).copy())
                        readings.append(dict(incoming=held, opposite_contacts=int(far_contact.sum()),
                            laid=stats["last_stroke"]["deposited"], active_donor=stats["tracer"]["last_deposited"],
                            tagged_on_brush=tagged, balance_error=error,
                            sites_printed_by_multiple_tips=int(np.count_nonzero(tip_counts>1)),
                            opposite_events=int(np.count_nonzero(opposite[events["first_hair"]])),
                            rgb_sha256=sha256(frames[-1]).hexdigest()))
                panels.append((label, frames))
                results[label] = readings
            rows[f"{support}/{grid}/{step:g}"] = results
            if (grid, step) == samples[0]:
                sheet(output / f"{support}-opposite-edge.png", panels)
    save(output / "edge.json", dict(kernel=NATIVE_ID, gesture=gesture, arms=arms, results=rows))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("trial", choices=("clean", "wet", "painting", "partial-painting", "mast", "edge", "wet-edge", "wet-relief"))
    p.add_argument("output", type=Path)
    p.add_argument("--fine", action="store_true")
    args = p.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    samples = trials.SAMPLES if args.fine else trials.SAMPLES[:1]
    with instrument():
        if args.trial.endswith("painting"):
            painting(args.output, args.trial == "partial-painting")
        elif args.trial == "edge":
            edge_control(args.output, samples)
        elif args.trial == "mast":
            mast(args.output)
        elif args.trial == "wet-edge":
            wet_edge(args.output, samples)
        elif args.trial == "wet-relief":
            wet_relief(args.output, samples)
        elif args.trial == "clean":
            trials.clean(args.output, (ARMS[0],PICKUP_ARM), samples, configure=arm, read_stroke=measure,
                         refine_wipes=("Even","Wipe left"))
        else:
            trials.wet(args.output, (ARMS[0],PICKUP_ARM), samples, configure=arm, read_stroke=measure)


if __name__ == "__main__":
    main()
