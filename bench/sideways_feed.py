"""Test whether paint outside the loaded contact can feed a later pull."""

from argparse import ArgumentParser
from contextlib import contextmanager
import ctypes as ct
from hashlib import sha256
import json
from pathlib import Path

import numpy as np

import coated_refill as trials
import contact_audit as audit
from contact_delivery import extend_body, start
from engine import Engine, NATIVE_ID
from flick_loading import stocks
from normal_relaxation import measure
from oil_sheet_reference import color_chroma, sample_phase
from pressure_cadence import stock_revisions, wet_document
from relief_displacement import kernel
from rework_trials import ROOT, save
from second_pull import study
from shoreline_contact import crop_fields, image
from support_handoff import check_ledger
from thaw_shoreline import FIXTURES, read_study
from thick_track_sources import alignment
from tip_to_coat import setup
from track_continuity import measures, middle
from track_takeover import travel


ARMS = (("Oil-fast",0),("Linked tips",1),("All tips",2),("All bellies",3))
SECONDS = .04  # A fast plausibility bound, one quarter of the oil-fast axial relaxation.
PASSAGE = FIXTURES/"thaw-ii-shoreline.json.gz"
READOUT = ("contact_seconds","tip_supported","tip_connected_off_surface","tip_isolated_off_surface",
           "belly_supported","belly_connected_off_surface","belly_isolated_off_surface",
           "sideways_volume","toward_support","away_from_support","tagged_toward_support")
STAGE = "        if (swept_pressure) {\n            advance_swept_pressure(sweeps,stamp,t,distance,b.width);"
FUNCTIONS = """
    struct SidewaysExchange { Paint incoming; double outgoing=0.; };
    std::vector<SidewaysExchange> trial_sideways;
    std::array<double,11> trial_supply{};
    int trial_supply_route=0;
    double trial_supply_seconds=0;
    bool trial_supply_read=false;

    void note_connected_stock(const Brush &brush,double dt) {
        const auto &hairs=brush.hairs;
        trial_supply[0]+=dt;
        for (size_t first=0;first<hairs.size();) {
            size_t end=first+1;
            while (end<hairs.size() && hairs[end].bridged_left) ++end;
            bool has_contact=std::any_of(hairs.begin()+first,hairs.begin()+end,
                                         [](const Hair &h){return h.supported();});
            for (size_t i=first;i<end;++i) {
                const auto &hair=hairs[i];
                size_t bin=hair.supported() ? 1 : (has_contact ? 2 : 3);
                trial_supply[bin]+=dt*hair.tip.amount;
                trial_supply[bin+3]+=dt*hair.belly.amount;
            }
            first=end;
        }
    }
    void trial_share_stock(Brush &brush,double dt) {
        auto &hairs=brush.hairs;
        if (dt<=0 || !trial_supply_read || !brush.feed.active() ||
            std::none_of(hairs.begin(),hairs.end(),[](const Hair &h){return h.supported();})) return;
        note_connected_stock(brush,dt);
        if (trial_supply_route==0) return;

        Paint Hair::*store=trial_supply_route==3 ? &Hair::belly : &Hair::tip;
        float Hair::*capacity=trial_supply_route==3 ? &Hair::belly_capacity : &Hair::tip_capacity;
        // Use the starting stocks on both sides of every connection. Each hair
        // has at most two neighbors, each allowed at most half of equilibrium.
        const double fraction=-.5*std::expm1(-dt/trial_supply_seconds);
        trial_sideways.assign(hairs.size(),{});
        for (size_t j=1;j<hairs.size();++j) {
            const Hair &left=hairs[j-1], &right=hairs[j];
            if (trial_supply_route==1 && !right.bridged_left) continue;
            double cl=left.*capacity, cr=right.*capacity;
            double rate=((left.*store).amount*cr-(right.*store).amount*cl)/(cl+cr);
            size_t from=rate>0 ? j-1 : j, to=rate>0 ? j : j-1;
            const float q=float(fraction*std::abs(rate));
            if (q<=0) continue;
            const auto &paint=hairs[from].*store;
            trial_sideways[from].outgoing+=q;
            trial_sideways[to].incoming.add(q,paint.color);
            trial_supply[7]+=q;
            if (hairs[from].supported()==hairs[to].supported()) continue;
            if (hairs[to].supported()) {
                trial_supply[8]+=q;
                trial_supply[10]+=double(q)*paint.color.tracer;
            } else {
                trial_supply[9]+=q;
            }
        }
        for (size_t i=0;i<hairs.size();++i) {
            auto &stock=hairs[i].*store;
            stock.remove(float(trial_sideways[i].outgoing));
            const auto &added=trial_sideways[i].incoming;
            stock.add(added.amount,added.color);
        }
    }
"""
HOOKS = [("    bool audit_active=false;", "    bool audit_active=false;\n"+FUNCTIONS),
         (STAGE, "        trial_share_stock(b,dt);\n"+STAGE)]
ABI = """
extern "C" void bp_trial_sideways_feed(Engine *e,int route,double seconds) {
    e->trial_supply_read=true;
    e->trial_supply_route=route;
    e->trial_supply_seconds=seconds;
    e->trial_supply.fill(0.);
}
extern "C" void bp_trial_feed_totals(Engine *e,double *out) {
    std::copy(e->trial_supply.begin(),e->trial_supply.end(),out);
    e->trial_supply.fill(0.);
}
extern "C" int bp_tag_lifted_hairs(Engine *e,int tool,const uint8_t *selected,int count) {
    if (int(e->brushes[tool].hairs.size())!=count || !bp_begin_store_origin(e,tool,0,0)) return 0;
    e->supplied_tracer=0;
    for (auto &a:e->brushes[tool].hairs) {
        for (Paint *p:{&a.belly,&a.tip}) {
            p->color.tracer=selected[a.ordinal] ? 1.f : 0.f;
            e->supplied_tracer+=double(p->amount)*p->color.tracer;
        }
    }
    return 1;
}
"""


@contextmanager
def instrument():
    with kernel(audit.ABI+ABI,[*audit.HOOKS,*HOOKS]) as lib:
        audit.bind(lib)
        lib.bp_trial_sideways_feed.argtypes = (ct.c_void_p,ct.c_int,ct.c_double)
        lib.bp_trial_sideways_feed.restype = None
        lib.bp_trial_feed_totals.argtypes = (ct.c_void_p,ct.POINTER(ct.c_double))
        lib.bp_trial_feed_totals.restype = None
        lib.bp_tag_lifted_hairs.argtypes = (ct.c_void_p,ct.c_int,ct.POINTER(ct.c_uint8),ct.c_int)
        lib.bp_tag_lifted_hairs.restype = ct.c_int
        yield


def configure(brush, step, mode):
    brush.lib.bp_audit_contact_step(brush.handle,step)
    brush.lib.bp_trial_sideways_feed(brush.handle,mode,SECONDS)


def readout(brush):
    raw = (ct.c_double * len(READOUT))()
    brush.lib.bp_trial_feed_totals(brush.handle,raw)
    row = dict(zip(READOUT,raw))
    if raw[0]>0:
        for name in READOUT[1:7]:
            row[name] /= raw[0]
    return row


def late_chroma(before, after, action, width):
    span = tuple(round(action["points"][i][1]) for i in (0,-1))
    color = color_chroma(after,2)-color_chroma(before,2)
    color = color[:,span[0]:span[1]]
    ys,xs = alignment(np.maximum(color,0.),width)
    late,_ = sample_phase(color[ys,xs],span,"late")
    common = middle(late,width)
    return dict(central_band_chroma_span=float(np.quantile(common,.95)-np.quantile(common,.05)),
                top_quarter=measures(common>=np.quantile(common,.75)))


def read_stroke(brush, action, crop, step, scale, tape, target=None):
    initial = brush.canvas_amount()
    row,rgb = measure(brush,action,crop,step,scale,tape,target)
    row["sideways"] = readout(brush)
    row["net_paint"] = brush.canvas_amount()-initial
    row["gross_picked_up"] = brush.stats()["last_stroke"]["picked_up"]
    np.testing.assert_allclose(row["net_paint"],row["laid"]-row["gross_picked_up"],rtol=0,atol=.003)
    if target is not None:
        unit = brush.config["canvas"]["ground_map"]["paint_unit_um"]
        width = brush.config["brushes"][action["brush"]]
        thickness = crop_fields(brush,crop,("amount",))["amount"][target[:2]]*unit
        row["thick_tracks"] = measures(middle(thickness,width)>=5.)
    return row,rgb


def painted_passage(output):
    doc = read_study(PASSAGE)
    setup(doc)
    charge,first,last = 127,130,134
    doc["actions"] = doc["actions"][:last]
    assert doc["actions"][charge]["brush"]=="small" and doc["actions"][charge+1]["op"]=="wipe"
    assert all(a["op"]=="stroke" and a["brush"]=="small" for a in doc["actions"][charge+2:])
    doc["actions"][charge]["tracer"] = 1.
    crop = (572,356,97,56)
    results = {f"{step:g}":trials.compare(doc,first,crop,step,output/f"painted-{step:g}.png",ARMS,
                configure=configure,read_stroke=read_stroke,compare_pixels=True) for step in (1.,.5)}
    return dict(source_sha256=sha256(PASSAGE.read_bytes()).hexdigest(),load_action_index=charge,
                compared_action_indices=list(range(first,last)),crop=crop,results=results)


def labeled_third(support):
    doc,_ = study(.86,support)
    setup(doc)
    seed = doc["actions"][0]
    strokes = [travel(motion,.20,"straight",1) for motion in doc["actions"][1:4]]
    with Engine(doc) as brush:
        brush.apply(dict(seed,amount=.20))
        target = stocks(brush).sum()
    with Engine(doc) as brush:
        start(brush,seed,"Even",target)
        brush.apply(strokes[0])
        contact,_,_ = audit.collect(brush,strokes[1],(0,100,300,100))
        width = brush.config["brushes"]["flat"]/brush.pixels_per_unit
        in_body = (contact["distance"]>width) & (contact["pressure"]>=.18)
        idx = contact["hair"][in_body].astype(int)
        visits = np.bincount(idx)
        hits = np.bincount(idx,weights=contact["supported"][in_body])
        selected = hits < .1*visits
        assert selected.any() and not selected.all()
    output = {}
    for label,mode in ARMS:
        for tagged in (False,True):
            with Engine(doc) as brush:
                start(brush,seed,"Even",target)
                for stroke in strokes[:2]: brush.apply(stroke)
                configure(brush,1.,mode)
                if tagged:
                    mask = (ct.c_uint8*len(selected))(*selected.astype(np.uint8))
                    assert brush.lib.bp_tag_lifted_hairs(brush.handle,brush.brushes["flat"],mask,len(mask))
                    brush.tracer_in_use = True
                brush.apply(strokes[-1])
                _,error = check_ledger(brush)
                state = (sha256(brush.pixels()[2]).hexdigest(),sha256(brush.surface("amount")).hexdigest())
                if not tagged:
                    untagged_state = state
                    continue
                assert state==untagged_state
                stats = brush.stats()
                output[label] = dict(routed=readout(brush),deposit=stats["last_stroke"]["deposited"],
                    originally_uncontacted_paint=stats["tracer"]["supplied"],
                    off_contact_source_deposited=float(np.asarray(brush.surface("tracer")).sum(dtype=float)
                                                      /brush.pixels_per_unit**2),ledger_error=error)
    return dict(rarely_supported_hairs=np.flatnonzero(selected).tolist(),results=output)


def long_replay(output):
    doc,_ = study(.86,"prepared")
    setup(doc)
    width = extend_body(doc)
    charge = doc["actions"][0]
    results = {}
    for name,amount,peak,gesture in (("Even",.20,.20,"straight"),
                                    ("Wipe left",.36,.58,"alternating angle")):
        with Engine(doc) as brush:
            brush.apply(dict(charge,amount=amount))
            target = stocks(brush).sum()
        passes = [travel(a,peak,gesture,1) for a in doc["actions"][1:4]]
        for step in (1.,.5):
            rows,panels = {},[]
            for label,mode in ARMS:
                with Engine(doc) as brush:
                    start(brush,charge,name,target)
                    configure(brush,step,mode)
                    readings,frames = [],[]
                    scales = [] if mode==0 else [r["scale"] for r in rows[ARMS[0][0]]]
                    for index,stroke in enumerate(passes):
                        crop = (0,100*index,width,100)
                        before = image(brush,crop)
                        scale = None if mode==0 else scales[index]
                        row,rgb = read_stroke(brush,stroke,crop,step,scale,None)
                        row["late_chroma"] = late_chroma(before,rgb,stroke,doc["brushes"]["flat"])
                        readings.append(row)
                        frames.append(rgb)
                rows[label] = readings
                panels.append((label, frames))
                print(name,step,label,[round(r["laid"],3) for r in readings],flush=True)
            results[f"{name}/{step:g}"] = rows
            if step==1.:
                trials.sheet(output/f"long-{name}.png",panels)
    reference = ROOT/"outputs/paint-physics/evidence/track-continuity/continuity.json"
    records = json.loads(reference.read_text())
    return dict(results=results, reference_sha256=records["physical_sheet_sha256"],
                photographed_appearance=records["photographed"])


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("case",choices=("clean","wet","painting","origin","long"))
    parser.add_argument("output",type=Path)
    parser.add_argument("--fine",action="store_true")
    args = parser.parse_args()
    args.output.mkdir(parents=True,exist_ok=True)
    if args.case=="wet":
        doc,prefix = wet_document()
        ordinary = stock_revisions(doc,prefix)
    with instrument():
        samples = trials.SAMPLES if args.fine else trials.SAMPLES[:1]
        if args.case=="clean":
            trials.clean(args.output,ARMS,samples,configure=configure,read_stroke=read_stroke,prepare=setup,
                         refine_wipes=("Wipe left","Even"))
            return
        if args.case=="wet":
            assert stock_revisions(doc,prefix)==ordinary
            result = dict(exact_unobserved_revisions=len(ordinary),results=trials.wet(
                args.output,ARMS,samples,configure=configure,read_stroke=read_stroke,prepare=setup))
        elif args.case=="painting":
            result = painted_passage(args.output)
        elif args.case=="long":
            result = long_replay(args.output)
        else:
            result = {support:labeled_third(support) for support in ("prepared","smooth")}
        save(args.output/f"{args.case}.json",dict(kernel=NATIVE_ID,arms=ARMS,seconds=SECONDS,**result))


if __name__=="__main__":
    main()
