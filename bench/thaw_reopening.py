"""Test reopening two bristles after direct transfer pauses on the Thaw shoreline."""
from argparse import ArgumentParser
from hashlib import sha256
import ctypes as ct
import json
from pathlib import Path

import numpy as np
from PIL import Image

import thaw_shoreline as shore
from group_release_replay import profile
from lift_gesture_replay import receiver_actions
from material_grid import regrid
from relief_displacement import kernel
from terminal_lift import donor_balance, trace
from wet_tile import Engine, NATIVE_ID, ROOT
from thaw_shoreline_trace import project


# Reuse the established interruption, then allow exterior or both stores to print.
# The measured phase lengths are in bristle diameters, using each hair's travel.
ARMS = {
    "Stock": dict(pair=0, relief=0., stores=0),
    "Hold pair": dict(pair=2, relief=0., stores=0),
    "Return exterior": dict(pair=2, relief=0., stores=1),
    "Return both": dict(pair=2, relief=0., stores=3),
    "Faster exterior return": dict(pair=2, relief=0., stores=1, length=.5),
    "Relief hold": dict(pair=0, relief=16., stores=0),
    "Relief and return": dict(pair=0, relief=16., stores=3),
}
STORES = ("core", "exterior")
STAGES = ("held", "returned")

HAIR = """struct Hair {
    // Credits are allowances to debit the existing stock. They do not contain paint.
    std::array<double,2> resume_credit{};
    double distance_since_hold=0.;"""

ENGINE = """struct Engine {
    double *resume_plane=nullptr;
    int resume_x=0, resume_y=0, resume_w=0, resume_h=0;
    int resume_stores=0;
    double resume_clearance=1., resume_length=2.;
    std::array<double,2> resume_unavailable{};
    void record_resume(int x,int y,int channel,double volume,double donor) {
        if (x<resume_x || x>=resume_x+resume_w || y<resume_y || y>=resume_y+resume_h) return;
        double *site=resume_plane+8*(size_t(y-resume_y)*resume_w+x-resume_x);
        site[channel]+=volume;
        site[channel+2]+=donor;
    }"""

START_STAMP = """
        std::array<double,2> budget{};
        const bool timed_hold=trial_pair_mode && a.ordinal>=trial_hold_hair &&
                              a.ordinal<trial_hold_hair+2 && current_pose_ms>=trial_hold_from &&
                              current_pose_ms<trial_hold_until;
        const bool retracting=trial_group_knee_um>0 && a.trial_pair_open<1.f;
        if (resume_plane && resume_stores) {
            if (timed_hold || retracting)
                a.distance_since_hold=0.;
            else if (a.supported() && (a.resume_credit[0]>0. || a.resume_credit[1]>0.)) {
                // Clear the former contact before spending the credit. An
                // exponential offer weights each actual increment of travel.
                double diameter=2.*a.radius;
                double clearance=resume_clearance*diameter;
                double previous=std::max(0.,a.distance_since_hold-clearance);
                a.distance_since_hold+=travel;
                double advance=std::max(0.,a.distance_since_hold-clearance)-previous;
                double fraction=-std::expm1(-advance/(resume_length*diameter));
                std::array<double,2> available{a.tip.amount,a.skin.amount};
                for (size_t store=0;store<budget.size();++store) {
                    double eligible=std::min(a.resume_credit[store],available[store]);
                    resume_unavailable[store]+=a.resume_credit[store]-eligible;
                    a.resume_credit[store]=eligible;
                    budget[store]=eligible*fraction;
                }
            }
        }
"""

AFTER_HOLD = """
                if (resume_plane) {
                    float held_core=proposed_core-qt, held_skin=proposed_skin-qs;
                    if (held_core>0.) {
                        record_resume(ix,iy,0,held_core,double(held_core)*a.tip.color.tracer);
                        if (resume_stores&2) a.resume_credit[0]+=held_core;
                    }
                    if (held_skin>0.) {
                        record_resume(ix,iy,1,held_skin,double(held_skin)*a.skin.color.tracer);
                        if (resume_stores&1) a.resume_credit[1]+=held_skin;
                    }
                    if (demand>0.f && wanted>0.f && budget[0]+budget[1]>0.) {
                        // Use the ordinary direct acceptance footprint. Cap the
                        // extra request at that cell's normal combined demand
                        // and debit only the actual core and exterior stocks.
                        double footprint=demand/wanted;
                        std::array<double,2> request{
                            std::min(budget[0],offered[0]*footprint),
                            std::min(budget[1],offered[1]*footprint)};
                        double combined=request[0]+request[1];
                        double cap=combined>demand ? demand/combined : 1.;
                        float extra_core=float(std::min(request[0]*cap,
                                                         double(std::max(0.f,tip_left-qt))));
                        float extra_skin=float(std::min(request[1]*cap,
                                                         double(std::max(0.f,skin_left-qs))));
                        // Count exactly what increments the float parcels.
                        float final_core=qt+extra_core, final_skin=qs+extra_skin;
                        extra_core=final_core-qt;
                        extra_skin=final_skin-qs;
                        qt=final_core;
                        qs=final_skin;
                        a.resume_credit[0]=std::max(0.,a.resume_credit[0]-extra_core);
                        a.resume_credit[1]=std::max(0.,a.resume_credit[1]-extra_skin);
                        budget[0]=std::max(0.,budget[0]-extra_core);
                        budget[1]=std::max(0.,budget[1]-extra_skin);
                        if (extra_core>0.)
                            record_resume(ix,iy,4,extra_core,double(extra_core)*a.tip.color.tracer);
                        if (extra_skin>0.)
                            record_resume(ix,iy,5,extra_skin,double(extra_skin)*a.skin.color.tracer);
                    }
                }"""

ABI = r"""
extern "C" void thaw_resume_begin(Engine *e, int tool, int stores, double clearance, double length,
                                 int x,int y,int w,int h,double *plane) {
    e->resume_stores=stores;
    e->resume_clearance=clearance;
    e->resume_length=length;
    e->resume_x=x; e->resume_y=y; e->resume_w=w; e->resume_h=h;
    e->resume_plane=plane;
    e->resume_unavailable={};
    for (Hair &a : e->brushes[tool].hairs) {
        a.resume_credit={};
        a.distance_since_hold=0.;
    }
}
extern "C" void thaw_resume_finish(Engine *e,int tool,double *out) {
    e->resume_plane=nullptr;
    for (size_t store=0;store<2;++store) {
        out[store]=e->resume_unavailable[store];
        out[2+store]=0.;
        for (const Hair &a : e->brushes[tool].hairs) out[2+store]+=a.resume_credit[store];
    }
}
"""


def hooks():
    for anchor, replacement in shore.HOOKS:
        if anchor == "struct Engine {":
            replacement = replacement.replace(anchor, ENGINE, 1)
        if anchor == shore.TRANSFER:
            proposal = "\n                const float proposed_core=qt, proposed_skin=qs;"
            replacement = replacement.replace(anchor, anchor+proposal, 1) + AFTER_HOLD
        yield anchor, replacement
    yield "struct Hair {", HAIR
    stamp = "        double moving_deposit=0;"
    yield stamp, START_STAMP+"        const auto offered=budget;\n"+stamp


def bind(lib):
    shore.bind(lib)
    plane = np.ctypeslib.ndpointer(dtype=np.float64, flags="C_CONTIGUOUS")
    lib.thaw_resume_begin.argtypes = [ct.c_void_p, ct.c_int, ct.c_int, ct.c_double, ct.c_double,
                                      *[ct.c_int]*4, plane]
    lib.thaw_resume_begin.restype = None
    lib.thaw_resume_finish.argtypes = [ct.c_void_p, ct.c_int, plane]
    lib.thaw_resume_finish.restype = None


def quantiles(field, weight):
    selected = weight > 0
    if not np.any(selected):
        return []
    field, weight = field[selected], weight[selected]
    order = np.argsort(field)
    positions = np.cumsum(weight[order])
    return np.interp(positions[-1]*np.array([.10,.50,.90]), positions, field[order]).tolist()


def readout(action, lane, deposits, balance, stores):
    fraction, _, side, length = project(action["points"])
    if lane:
        x, y = (np.array(lane["lane_sites_xy"])-shore.CROP[:2]).T
        finish = lane["arc"][1]
    else:
        x, y = [], []
        finish = 0.
    report = {}
    for i, store in enumerate(STORES):
        row = {}
        for j, stage in enumerate(STAGES):
            volume = deposits[4*j+i]
            tagged = deposits[4*j+i+2]
            # The row layout at each recorded cell is core, exterior, their
            # tagged portions, then the same fields for later delivery.
            assert np.all(tagged <= volume+1e-12)
            row[stage] = dict(volume=float(volume.sum()), blue=float(tagged.sum()),
                              arc_mm_p10_p50_p90=quantiles(fraction*length*.05,volume),
                              lateral_mm_p10_p50_p90=quantiles(side*.05,volume),
                              after_window_volume=float(volume[fraction>finish].sum()),
                              within_lane_volume=float(volume[y,x].sum()) if len(x) else 0.)
        if stores & (2 if i == 0 else 1):
            row.update(unavailable=float(balance[i]), unused=float(balance[2+i]))
            np.testing.assert_allclose(row["held"]["volume"],
                                       row["returned"]["volume"]+row["unavailable"]+row["unused"],
                                       rtol=0, atol=2e-5)
        else:
            assert row["returned"]["volume"] == 0.
        report[store] = row
    return report


def observed(brush, lib, tool, settings, crop, make_mark):
    x, y, w, h = crop
    plane = np.zeros((h, w, 8), dtype=np.float64)
    balance = np.zeros(4, dtype=np.float64)
    lib.thaw_resume_begin(brush.handle, tool, settings["stores"], 1., settings.get("length", 2.),
                          x, y, w, h, plane)
    try:
        result = make_mark()
    finally:
        lib.thaw_resume_finish(brush.handle, tool, balance)
    return result, np.moveaxis(plane, -1, 0), balance


def trial(brush, lib, actions, settings, scales, step):
    arm=brush.brushes["middle"]
    lib.thaw_receiving_trial(brush.handle,0.,False,step,settings["relief"])
    rows, images = [], []
    for n, action in enumerate(actions):
        lane=shore.REFERENCE["windows"].get(str(shore.PREFIX+n+1))
        if lane and settings["pair"]:
            lib.thaw_receiving_pair(brush.handle,settings["pair"],lane["hair_pair"][0],*lane["ms"])
        else:
            lib.thaw_receiving_pair(brush.handle,0,0,0.,0.)
        (row, image), deposits, balance = observed(brush, lib, arm, settings, shore.CROP,
                                                  lambda: shore.measure_stroke(brush, action, lane, scales[n]))
        scales[n] = row["scores"]["scale"]
        row["reopening"] = readout(action, lane, deposits, balance, settings["stores"])
        rows.append(row)
        images.append(image)
    return rows, images


def controls(lib, output):
    # Keep donor laydown fixed for the crossing, and separately let each
    # candidate act on a loaded first draw on the same bare prepared ground.
    base = shore.read_study(ROOT/"studies/artist-flat.json")
    base.pop("leveling")
    profile(base)
    base["actions"] = base["actions"][:5] + receiver_actions(base)
    modes = ("Stock", "Relief hold", "Relief and return")
    output.mkdir(parents=True, exist_ok=True)
    tests = {}
    for name, pitch, step in (("50um", 4, 1.), ("half-movement", 4, .5), ("25um", 8, 1.)):
        document = regrid(base, pitch)
        actions = document["actions"]
        tests[name] = {}
        for case, prefix_count in (("loaded", 1), ("wet-stripe", 4)):
            trials = {}
            source = None
            for mode in modes:
                settings = ARMS[mode]
                with Engine(document) as brush:
                    for action in actions[:prefix_count]:
                        brush.apply(action)
                    fingerprint = [sha256(value).hexdigest() for value in (
                        brush.pixels()[2], brush.surface("amount"), brush.surface("tracer"), brush.hair_states("flat"))]
                    if source is None:
                        source = fingerprint
                    assert fingerprint == source
                    lib.thaw_receiving_trial(brush.handle, 0., False, step, settings["relief"])
                    rect = (0, 0, brush.width, brush.height)
                    index = brush.brushes["flat"]
                    rows = []
                    measure = actions[1:2] if case == "loaded" else actions[4:7]
                    for n, action in enumerate(measure):
                        before = np.asarray(brush.surface("amount")).reshape(brush.height, brush.width)
                        events, recovered, balance = observed(brush, lib, index, settings, rect,
                                                              lambda: trace(brush, action, None))
                        stats = brush.stats()
                        if n and case == "wet-stripe":
                            assert not before[events["y"],events["x"]].any(), "receiver started with paint"
                        error = donor_balance(brush)
                        assert max(abs(error), abs(stats["balance_error"])) < .003
                        np.testing.assert_allclose(events["volume"][events["kind"] > 0].sum(),
                                                   stats["last_stroke"]["deposited"], atol=.002, rtol=0)
                        summary = recovered.sum(axis=(1,2))
                        if settings["stores"]:
                            np.testing.assert_allclose(summary[:2], summary[4:6]+balance[:2]+balance[2:],
                                                       atol=2e-5, rtol=0)
                        now = np.asarray(brush.surface("amount")).reshape(brush.height, brush.width)
                        rows.append(dict(stroke=stats["last_stroke"], tracer=stats["tracer"], paint_error=stats["balance_error"],
                                         donor_error=error, extra_tip=summary[4], extra_exterior=summary[5],
                                         extra_tagged=summary[6]+summary[7], brief=brush.brush_inventory("flat")["stores"],
                                         newly_at_least_5um=int(((now-before)*40>=5).sum()),
                                         rgb_sha256=sha256(brush.pixels()[2]).hexdigest()))
                    trials[mode] = rows
                    print(name, case, mode, [(r["stroke"]["deposited"],r["tracer"]["last_deposited"]) for r in rows],
                          flush=True)
                    if name == "50um":
                        width, height, rgb = brush.pixels()
                        Image.frombytes("RGB",(width,height),rgb).save(output/f"{case}-{mode}.png")
            tests[name][case] = dict(common_state=source, arms=trials)
    result = dict(kernel=NATIVE_ID, physical_steps=("50um", "half-movement", "25um"), results=tests)
    (output/"controls.json").write_text(json.dumps(result,indent=2)+"\n")


if __name__ == "__main__":
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--controls",action="store_true",help="run independent loaded and wet-stripe controls")
    parser.add_argument("--arms",nargs="+",choices=ARMS,default=tuple(ARMS))
    args=parser.parse_args()
    selected={name:ARMS[name] for name in dict.fromkeys(["Stock",*args.arms])}
    with kernel(shore.ABI+ABI,hooks()) as lib:
        bind(lib)
        if args.controls:
            controls(lib,args.output)
        else:
            shore.replay(shore.FIXTURES/"thaw-shoreline.json.gz",args.output,selected,(1.,.5),lib,trial)
