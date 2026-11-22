"""Test interval pressure geometry with the transfer schedule held fixed."""
import argparse
from contextlib import contextmanager
import ctypes as ct
from functools import partial
from hashlib import sha256
from pathlib import Path
import sys
from tempfile import TemporaryDirectory, TemporaryFile
from time import perf_counter

import numpy as np

import pair_sweep as pairs
import pressure_cadence as cadence
from relief_displacement import kernel
from restart import native_stream


MODES = ("Oil-fast", "Swept depth, end aperture", "Swept depth, averaged aperture", "Substepped pressure",
         "Swept depth, 25 um batches", "Swept depth, 50 um batches", "Split when film is shallow")
STEPS_UM = (12.5, 6.25)
LIVE_SAMPLES = ((4,1.), (4,.5), (8,1.))
LIVE_ARMS = (MODES[0], MODES[2], MODES[4])
HERE = Path(__file__).resolve().parent

ADVANCE = """
    bool project_interval(const std::vector<SqueezePatch::Tip> &from,
                          const std::vector<SqueezePatch::Tip> &to,
                          int steps,float t,float distance,float width,bool require_full_film=false) {
        SweptClosure::interpolate(from,to,1.,phase_solids);
        current_patch.raster(phase_solids,w,h,true);
        if (!phase_solids.empty()) {
            interval.calculate(from,to,previous_patch,current_patch,steps,w,h);
            if (require_full_film) {
                // A full film can furnish the whole closing volume on any
                // cell. At a wetting front, keep the smaller pressure batches.
                for (int y=interval.top;y<interval.bottom;++y) {
                    for (int x=interval.left;x<interval.right;++x) {
                        double closing=interval.depth(x,y);
                        if (closing>0 && mobile_depth(canvas[size_t(y)*w+x],t)<closing) return false;
                    }
                }
            }
            double radius=0.;
            for (const auto &tip:phase_solids) radius+=tip.r;
            interval_active=true;
            squeeze_by_pressure(radius/phase_solids.size(),t,distance,width);
            interval_active=false;
        }
        std::swap(previous_patch,current_patch);
        return true;
    }

    void interval_pressure(const std::vector<SqueezePatch::Tip> &resolved,
                           float t,float distance,float width) {
        if (previous_solids.size()!=resolved.size()) previous_solids.assign(resolved.size(),{});
        double span=0.;
        for (size_t i=0;i<resolved.size();++i) {
            const auto &a=previous_solids[i];
            const auto &b=resolved[i];
            span=std::max(span,SqueezePatch::change_span(a,b,squeeze_depth>0 ? squeeze_depth : .25));
            if (a.r>0 && b.r>0) span=std::max(span,std::abs(b.r-a.r));
        }
        int steps=std::max(1,int(std::ceil(span/interval_step_pixels)));
        if (interval_mode==3) {
            for (int i=1;i<=steps;++i) {
                SweptClosure::interpolate(previous_solids,resolved,double(i)/steps,phase_solids);
                squeeze(phase_solids,t,distance,width);
            }
        } else if (interval_mode>=4) {
            int pressure_groups=std::max(1,int(std::ceil(span/interval_pressure_pixels)));
            bool full=interval_mode==6 && pressure_groups>1
                      && project_interval(previous_solids,resolved,steps,t,distance,width,true);
            if (!full) {
                int geometry_steps=std::max(1,int(std::ceil(span/(pressure_groups*interval_step_pixels))));
                interval_from=previous_solids;
                interval_to.resize(resolved.size());
                for (int i=1;i<=pressure_groups;++i) {
                    for (size_t k=0;k<resolved.size();++k)
                        interval_to[k]=SqueezePatch::between(previous_solids[k],resolved[k],double(i)/pressure_groups);
                    project_interval(interval_from,interval_to,geometry_steps,t,distance,width);
                    interval_from.swap(interval_to);
                }
            }
        } else project_interval(previous_solids,resolved,steps,t,distance,width);
        previous_solids=resolved;
    }
"""

ABI = """
extern "C" void bp_trial_interval(Engine *e,int mode,double step_pixels,double pressure_pixels) {
    e->interval_mode=mode;
    e->interval_step_pixels=step_pixels;
    e->interval_pressure_pixels=pressure_pixels;
}
extern "C" size_t bp_trial_solve_count(const Engine *e) { return e->interval_solves; }

static int pair_interval_mode=0;
static double pair_interval_step=.25;
extern "C" void bp_pair_interval(int mode,double step_pixels) {
    pair_interval_mode=mode;
    pair_interval_step=step_pixels;
}
"""


@contextmanager
def instrument():
    def endpoint_or_interval(axis):
        return f"(interval_active ? interval.{axis} : current_patch.{axis})"

    hooks = [
        ('#include "squeeze.hpp"', '#include "squeeze.hpp"\n'+(HERE/"swept_closure.hpp").read_text()),
        ("    double swept_pressure_px=0;", """    double swept_pressure_px=0;
    SweptClosure interval;
    double interval_step_pixels=.25;
    double interval_pressure_pixels=.5;
    std::vector<SqueezePatch::Tip> interval_from,interval_to;
    int interval_mode=0;
    bool interval_active=false;
    size_t interval_solves=0;"""),
        ("    void squeeze_by_pressure(double length,float t,float distance,float width) {",
         ADVANCE+"\n    void squeeze_by_pressure(double length,float t,float distance,float width) {"),
        ("        int x0=std::max(0,current_patch.left-margin), y0=std::max(0,current_patch.top-margin);",
         f"        int x0=std::max(0,{endpoint_or_interval('left')}-margin), "
         f"y0=std::max(0,{endpoint_or_interval('top')}-margin);"),
        ("        int nx=std::min(w,current_patch.right+margin)-x0, ny=std::min(h,current_patch.bottom+margin)-y0;",
         f"        int nx=std::min(w,{endpoint_or_interval('right')}+margin)-x0, "
         f"ny=std::min(h,{endpoint_or_interval('bottom')}+margin)-y0;"),
        ("            field.release[k]=current_patch.open_fraction(x,y)/(length*length);",
         """            bool averaged_aperture=interval_active && interval_mode!=1;
            double open=averaged_aperture ? interval.open(x,y) : current_patch.open_fraction(x,y);
            field.release[k]=open/(length*length);"""),
        ("            field.dry_edge[k]=wet<=0 && current_patch.at(x,y)==0;",
         """            field.dry_edge[k]=wet<=0 && current_patch.at(x,y)==0;
            if (averaged_aperture) field.dry_edge[k]=wet<=0 && open==1.;"""),
        ("            double closing=double(current_patch.at(x,y))-previous_patch.at(x,y);",
         """            double closing=interval_active ? interval.depth(x,y)
                           : double(current_patch.at(x,y))-previous_patch.at(x,y);"""),
        ("        auto &batches=displacement_parcels;\n        batches.clear();",
         "        ++interval_solves;\n        auto &batches=displacement_parcels;\n        batches.clear();"),
        ("        squeezed_volume=squeezed_donor=0;", "        squeezed_volume=squeezed_donor=0;\n        interval_solves=0;"),
        ("        if (swept_pressure) next_solids.assign(b.hairs.size(),{});",
         """        bool use_interval=interval_mode!=0 && !swept_pressure && squeeze_depth>0 && pressure_rim && gap_pixel_um==0;
        if (swept_pressure || use_interval) next_solids.assign(b.hairs.size(),{});"""),
        ("                    if (swept_pressure) next_solids[a.ordinal]=tip;",
         "                    if (swept_pressure || use_interval) next_solids[a.ordinal]=tip;"),
        ("        if (swept_pressure) {\n            advance_swept_pressure(sweeps,stamp,t,distance,b.width);",
         """        if (use_interval) {
            interval_pressure(next_solids,t,distance,b.width);
            for (const auto &s : sweeps) exchange(s);
        } else if (swept_pressure) {
            advance_swept_pressure(sweeps,stamp,t,distance,b.width);"""),
    ]
    pair_source = (HERE/"pair_sweep.cpp").read_text()
    pair_hooks = [
        ("    e.pressure_rim=true;",
        """    e.pressure_rim=true;
    bp_trial_interval(&e,pair_interval_mode,pair_interval_step,pair_interval_mode==5 ? 1. : .5);"""),
        ("    e.squeeze(pair_positions(geometry,0),0,0,16);",
        """    auto project=[&](const std::vector<SqueezePatch::Tip> &tips) {
        if (pair_interval_mode!=0) e.interval_pressure(tips,0,0,16);
        else e.squeeze(tips,0,0,16);
    };
    e.previous_solids=pair_positions(geometry,0);
    e.squeeze(e.previous_solids,0,0,16);"""),
        ("        e.squeeze(tips,0,0,16);\n        supply",
         "        double budget=e.trial_pressure_totals[0];\n        project(tips);\n        supply"),
        ("        history[(s-1)*4]=closing;", "        history[(s-1)*4]=e.trial_pressure_totals[0]-budget;"),
        ("    history[steps*4]=supplied;", "    history[steps*4]=supplied;\n    history[steps*4+1]=e.interval_solves;"),
    ]
    for anchor, replacement in pair_hooks:
        assert pair_source.count(anchor)==1, anchor
        pair_source = pair_source.replace(anchor, replacement)
    # Keep cadence's source accounting but leave all its interventions idle.
    with kernel(cadence.ABI+ABI+pair_source,[*hooks,*cadence.HOOKS]) as lib:
        for f,args,result in (
            (lib.bp_trial_interval,[ct.c_void_p,ct.c_int,ct.c_double,ct.c_double],None),
            (lib.bp_trial_solve_count,[ct.c_void_p],ct.c_size_t),
            (lib.cadence_totals,[ct.c_void_p,ct.POINTER(ct.c_double)],None),
            (lib.cadence_settings,[ct.c_void_p,ct.c_double,ct.c_int,ct.c_int,ct.c_double],None),
            (lib.bp_pair_interval,[ct.c_int,ct.c_double],None),
        ):
            f.argtypes=args
            f.restype=result
        yield lib


def pair(lib,geometry,film,steps):
    fields=np.zeros((5,48,64))
    history=np.zeros(4*steps+2)
    lib.pair_sweep(pairs.GEOMETRIES.index(geometry),pairs.FILMS.index(film),steps,0,fields,history)
    initial,blue,final,final_blue,direct=fields
    net=final-initial-direct
    trace=history[:4*steps].reshape((-1,4))
    y,x=np.indices(final.shape)+.5
    front=x>=42+1.2+2.5
    sides=(abs(y-24)>=.9+2.5)&~front
    positive=np.maximum(0,net)
    assert max(abs(net.sum()),abs((final_blue-blue).sum()))<.001
    assert abs(history[-2]-direct.sum())<1e-8
    result=dict(closing=float(trace[:,0].sum()), gross_displacement=float(trace[:,2].sum()),
                gross_donor_displacement=float(trace[:,3].sum()), net_displacement=float(positive.sum()),
                front=float(positive[front].sum()), sides=float(positive[sides].sum()),
                pressure_only_one_um_area=float(((initial==0)&(direct==0)&(final>=.025)).sum()*.05**2),
                donor_net_displacement=float(np.maximum(0,final_blue-blue).sum()),
                solves=int(history[-1]), paint_error=float(net.sum()),tag_error=float((final_blue-blue).sum()))
    return result,fields,net


def controls(lib):
    ptr=np.ctypeslib.ndpointer(np.float64,flags="C_CONTIGUOUS")
    lib.pair_sweep.argtypes=[ct.c_int]*4+[ptr,ptr]
    lib.pair_sweep.restype=None
    reports={}
    for mode,name in enumerate(MODES):
        lib.bp_pair_interval(mode,.125)
        one,one_fields,_=pair(lib,"single","wet",48)
        duplicate,duplicate_fields,_=pair(lib,"duplicate","wet",48)
        assert one==duplicate
        np.testing.assert_array_equal(one_fields,duplicate_fields)
        held,_,_=pair(lib,"hold","wet and fed",48)
        assert held["gross_displacement"]==held["closing"]==0.
        reports[name]=dict(coincident_tips=one==duplicate,held=held)
    rows=[]
    for film in pairs.FILMS:
        for steps in (12,24,96):
            lib.bp_pair_interval(3,.0625)
            reference,fields,net=pair(lib,"overlap",film,steps)
            row=dict(film=film,delivery_groups=steps,reference=reference,comparisons={})
            for mode,name in enumerate(MODES):
                for micrometres in ((12.5,) if mode==0 else STEPS_UM):
                    lib.bp_pair_interval(mode,micrometres/50.)
                    result,candidate,change=pair(lib,"overlap",film,steps)
                    np.testing.assert_array_equal(candidate[[0,1,4]],fields[[0,1,4]])
                    result["net_field_rms_um"]=float(np.sqrt(np.square(change-net).mean())*40.)
                    result["tag_field_rms_um"]=float(np.sqrt(np.square(candidate[3]-fields[3]).mean())*40.)
                    row["comparisons"][f"{name} / {micrometres:g} um"]=result
            rows.append(row)
    return dict(continuous_closing=pairs.continuum("overlap"),tape_equal=True,cases=rows,checks=reports)


def configure(brush, step, label, *, geometry_um):
    brush.lib.cadence_settings(brush.handle, step, 0, 0, 0.)
    ground = brush.config["canvas"]["ground_map"]
    pitch = 1000*ground["mm_per_unit"]/brush.pixels_per_unit
    mode = MODES.index(label)
    pressure_um = 50. if mode==5 else 25.
    brush.lib.bp_trial_interval(brush.handle, mode, geometry_um/pitch, pressure_um/pitch)


def read_stroke(brush, action):
    began = perf_counter()
    result, pressure, film = cadence.observe(brush, action)
    result.update(traced_action_seconds=perf_counter()-began,
                  pressure_solves=brush.lib.bp_trial_solve_count(brush.handle))
    return result, pressure, film


def painting(configure):
    doc = cadence.read_study(cadence.PAINTING)
    cadence.setup(doc)
    prefix = 143
    doc["actions"][116]["tracer"] = 1
    followers = doc["actions"][prefix:prefix+3]
    assert doc["actions"][140]["op"]=="load"
    assert all(a["op"]=="stroke" and a["brush"]=="small" for a in doc["actions"][141:prefix+3])
    with TemporaryFile() as cache, cadence.Engine(doc) as stock:
        for action in doc["actions"][:prefix]:
            stock.apply(action)
        parent = cadence.digest(stock, "small")
        native_stream(stock, cache, writing=True)

        def prepare(brush, _):
            cache.seek(0)
            native_stream(brush, cache, writing=False)
            brush.tracer_in_use = stock.tracer_in_use
            assert cadence.digest(brush, "small")==parent

        doc["actions"] = followers
        samples, views = cadence.compare(doc, 0, (510, 500, 137, 103), LIVE_SAMPLES[:2], LIVE_ARMS,
                                         prepare=prepare, configure=configure, read=read_stroke)
    return dict(initial_revision=prefix, source=cadence.PAINTING.name,
                fixture_sha256=sha256(cadence.PAINTING.read_bytes()).hexdigest(), samples=samples), views


def timed_relief(configure):
    sys.path.insert(0,str(cadence.ROOT/"outputs/paint-physics/bench"))
    from crossing_relief import compare as compare_relief, freeze

    doc, prefix = cadence.wet_document()
    time_ms = doc["actions"][prefix]["points"][2][0]
    # Fixed windows outside the stock tuft at this registered pose. Coordinates
    # are in 50 um cells and the same physical regions serve every candidate.
    def physical(dimensions):
        return [n*.05 for n in dimensions]

    base_crop = (85,49,44,105)
    spec = dict(crop_xywh_mm=physical(base_crop), stroke_ms=time_ms, maximum_offset_ms=1e-6,
                bands_xywh_mm={"front":physical((107,70,20,63)),
                               "left":physical((87,49,19,20)), "right":physical((87,133,19,20))})
    reports={}
    with TemporaryDirectory() as directory:
        sample_file=Path(directory)/"relief.npz"
        for grid, step in LIVE_SAMPLES:
            run=cadence.regrid(doc,grid)
            rows={}
            for label in (MODES[0],MODES[2],MODES[4],MODES[6]):
                with cadence.Engine(run) as brush:
                    for action in run["actions"][:prefix]: brush.apply(action)
                    configure(brush,step,label)
                    g=brush.config["canvas"]["ground_map"]
                    pitch=g["mm_per_unit"]/brush.pixels_per_unit
                    crop=tuple(n*grid//4 for n in base_crop)
                    recorded=freeze(brush,run["actions"][prefix],crop,pitch,g["paint_unit_um"],spec,sample_file)
                    assert abs(recorded["model_stroke_ms"]-time_ms)<=spec["maximum_offset_ms"]
                    with np.load(sample_file,allow_pickle=False) as fields:
                        rows[label]=compare_relief(recorded,fields,None,None)
            reports[f"{grid}/{step:g}"]=rows
    return dict(input=spec,samples=reports)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case",choices=("controls", "clean", "wet", "set", "painting", "relief"))
    parser.add_argument("output",type=Path)
    parser.add_argument("--geometry-um",type=float,choices=STEPS_UM,default=12.5)
    parser.add_argument("--batch-cost-check",action="store_true",
                        help="compare adaptive batching on clean pulls or wet crossings")
    args=parser.parse_args()
    if args.batch_cost_check and args.case not in ("clean", "wet"):
        parser.error("--batch-cost-check requires clean or wet")
    args.output.mkdir(parents=True,exist_ok=True)
    if args.case=="wet":
        doc, prefix = cadence.wet_document()
        ordinary = cadence.stock_revisions(doc, prefix)
    receipt = dict(kernel=cadence.NATIVE_ID)
    apply_geometry = partial(configure, geometry_um=args.geometry_um)
    cases = {}
    with instrument() as lib:
        if args.case=="controls":
            receipt.update(controls(lib))
        elif args.case=="relief":
            receipt.update(timed_relief(apply_geometry))
        elif args.case=="clean":
            arms = (MODES[0], MODES[6]) if args.batch_cost_check else LIVE_ARMS
            cases = cadence.clean(arms, LIVE_SAMPLES, configure=apply_geometry, read=read_stroke)
        elif args.case=="painting":
            cases = {"painting": painting(apply_geometry)}
        else:
            samples = LIVE_SAMPLES[:1] if args.case=="set" else LIVE_SAMPLES
            arms = (MODES[0], *MODES[4:]) if args.batch_cost_check else LIVE_ARMS
            cases = {args.case: cadence.wet(arms, samples, args.case=="set", configure=apply_geometry, read=read_stroke)}
            if args.case=="wet":
                assert cadence.stock_revisions(doc, prefix, traced=True)==ordinary
                receipt["stock_crossing_revisions_exact"] = len(ordinary)
    if cases:
        for name, (report, views) in cases.items():
            cadence.panel(args.output/(name.replace(", ", "-")+".png"), views)
        receipt["cases"] = {name:example[0] for name,example in cases.items()}
    if args.case!="controls":
        receipt["geometric_spacing_um"] = args.geometry_um
    cadence.save(args.output/(args.case+".json"), receipt)


if __name__=="__main__":
    main()
