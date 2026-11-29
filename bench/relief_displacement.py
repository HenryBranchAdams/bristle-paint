"""Test relief-limited displacement on a step, a depleted brush and a wet crossing."""
import ctypes
from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
import tempfile
from unittest.mock import patch

import numpy as np
from PIL import Image,ImageDraw

from depletion_tracks import document
from live_squeeze import EVENT, run as crossing
from rework_trials import Engine, ROOT, save
import engine

OUT = ROOT/"outputs/paint-physics/evidence/relief-displacement"
BENCH = Path(__file__).resolve().parent


@contextmanager
def kernel(extra_source="", substitutions=(), *, header_overrides=None):
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder)
        source = engine.SOURCE.read_text()
        for before,after in substitutions:
            assert source.count(before)==1, before
            source=source.replace(before,after)
        source = source.replace("static constexpr bool limit_sliding_to_film=true;", "bool limit_sliding_to_film=!trial_flooded;")
        source = source.replace("bool gap_wet_film=true;", "bool gap_wet_film=trial_spread!=0;")
        source = source.replace("double film=std::min(1.,wet/excluded);",
                                "double film=trial_spread==2 ? 1. : std::min(1.,wet/excluded);")
        hook = '        field.solve();'
        assert source.count(hook) == 1
        source = source.replace(hook, hook+'''
        if (relief_trial && relief_trial!=4 && paint_unit_um>0) {
            route_over_relief(*this,field,batches,x0,y0,t,distance,width,relief_trial==5 ? 3 : relief_trial);
            return;
        }''')
        start = "        bool outlet=false,loaded=false;"
        wet = "            field.dry_edge[k]=wet<=0 && current_patch.at(x,y)==0;"
        assert source.count(start)==1 and source.count(wet)==1
        source = source.replace(start,start+'''
        double excluded_depth=0.;
        if (relief_trial>=4 && !current_patch.depth.empty())
            excluded_depth=*std::max_element(current_patch.depth.begin(),current_patch.depth.end());''')
        source = source.replace(wet,wet+'''
            if (relief_trial>=4 && current_patch.at(x,y)==0 && wet>0 && wet<excluded_depth) {
                double film=wet/excluded_depth;
                field.release[k]/=film*film*film;
            }''')
        include = '#include "pressure_rim.hpp"'
        assert source.count(include) == 1
        source = source.replace(include,include+'\n#include "relief_displacement.hpp"')
        trial = path/"bristle.cpp"
        trial.write_text('static bool trial_flooded=false;\nextern "C" void trial_flooded_disk(int on){trial_flooded=on!=0;}\n'
                         'static int trial_spread=1;\nextern "C" void trial_gap_open(int on){trial_spread=on;}\n'
                         'static int relief_trial=0;\nextern "C" void trial_route(int on){relief_trial=on;}\n'+
                         source+'\n'+(BENCH/"relief_coupon.cpp").read_text()+extra_source)
        overrides = header_overrides or {}
        source_dir = engine.SOURCE.parent
        for include_path in (*source_dir.glob("*.hpp"), *source_dir.glob("*.inc")):
            destination = path / include_path.name
            if include_path.name in overrides:
                destination.write_text(overrides[include_path.name])
            else:
                destination.symlink_to(include_path)
        (path/"relief_displacement.hpp").symlink_to(BENCH/"relief_displacement.hpp")
        with patch.object(engine,"SOURCE",trial),patch.object(engine,"ROOT",path),patch.object(engine,"_BINDING",None):
            engine.compile_native(path/"bin"/engine.native_name())
            lib=engine.binding()
            lib.trial_gap_open.argtypes=[ctypes.c_int]
            lib.trial_gap_open.restype=None
            lib.trial_route.argtypes=[ctypes.c_int]
            lib.trial_route.restype=None
            lib.trial_step.argtypes=[ctypes.c_int,ctypes.c_float,ctypes.c_float,ctypes.c_float,ctypes.c_int,ctypes.c_int,
                                     ctypes.POINTER(ctypes.c_double)]
            lib.trial_step.restype=None
            lib.trial_puddle.argtypes=[ctypes.c_int,ctypes.c_int,ctypes.POINTER(ctypes.c_double),ctypes.POINTER(ctypes.c_double)]
            lib.trial_puddle.restype=None
            yield lib


def step_test(lib):
    rows=[]
    for scale in (1,2,4):
        for rise,depth,prewet in ((0,.1,0),(-.5,.1,0),(.5,.1,0),(.5,1.,0),(.5,4.,0),
                                  (.5,.1,1e-9),(.5,.1,.01),(.5,.1,.5)):
            pair=[]
            for enabled in (0,1,2,3,4,5):
                lib.trial_route(enabled)
                out=(ctypes.c_double*5)()
                lib.trial_step(scale,rise,depth,prewet,0,1,out)
                result=list(out)
                lib.trial_step(scale,rise,depth,prewet,1,1,out)
                np.testing.assert_array_equal(result,list(out))
                assert max(abs(v) for v in result[1:4])<2e-5
                pair.append(result[0])
                rows.append(dict(scale=scale,step_depth=rise,film_depth=depth,receiving_film=prewet,relief=enabled,
                                 beyond=result[0],mass_error=result[1],donor_error=result[2],
                                 repeat_pose_increment=result[3],withdrawn=result[4]))
            if rise<=0:
                np.testing.assert_allclose(pair[0],pair[1:4],atol=2e-6,rtol=0)
                np.testing.assert_allclose(pair[4],pair[5],atol=2e-6,rtol=0)
    # A vanishing red prefilm changes only the pressure boundary on this test.
    # The stock rule jumps as the film tends to zero. The screened rule approaches its dry limit.
    for scale in (1,2,4):
        for mode in (0,4,5):
            pair=[r["beyond"] for r in rows if r["scale"]==scale and r["relief"]==mode and
                  r["step_depth"]==.5 and r["film_depth"]==.1 and r["receiving_film"] in (0,1e-9)]
            if mode==0:
                assert abs(pair[1]-pair[0])>.25
            else:
                np.testing.assert_allclose(pair[0],pair[1],atol=2e-6,rtol=0)
    return rows


def approach_steps(lib):
    rows=[]
    for scale in (1,2,4):
        for mode in (0,3,4,5):
            lib.trial_route(mode)
            for count in (1,4,16,64):
                out=(ctypes.c_double*5)()
                lib.trial_step(scale,.5,.1,0,0,count,out)
                assert max(abs(v) for v in out[1:4])<2e-5
                rows.append(dict(scale=scale,mode=mode,substeps=count,beyond=out[0],withdrawn=out[4]))
    return rows


def puddle_test(lib):
    rows=[]
    for scale in (1,2,4):
        for mode in (0,4,5):
            lib.trial_route(mode)
            for count in (1,8,32):
                out=(ctypes.c_double*8)()
                lib.trial_puddle(scale,count,out,None)
                assert max(abs(v) for v in out[6:])<2e-5
                rows.append(dict(scale=scale,mode=mode,substeps=count,volume=out[0],
                                 expected_front_radius=out[1],radius_99=out[2],beyond_front_fraction=out[3],
                                 outside_plate_fraction=out[4],overfull_fraction=out[5],
                                 volume_error=out[6],donor_error=out[7]))
    return rows


def fourth_pull(lib,load,mode,split=False,scale=4,aligned=False):
    doc=document(load)
    if scale!=4:
        canvas=doc["canvas"]
        for key in ("width","height"):
            canvas[key]=canvas[key]*scale//4
        canvas["pixels_per_unit"]=scale
        doc["brushes"]["flat"]*=scale/4
        for action in doc["actions"][1:]:
            for pt in action["points"]:
                pt[1]*=scale/4
                pt[2]*=scale/4
    result={}
    with Engine(doc) as brush:
        lib.trial_route(0)
        for action in doc["actions"][:-1]:
            brush.apply(action)
        result["incoming"]=brush.brush_inventory("flat")
        lib.trial_route({"still":0,"stock":0,"relief":1,"front":2,"coated":3,"film":4,"both":5,**dict.fromkeys(engine.GAP_ROUTING,0)}[mode])
        if mode in engine.GAP_ROUTING:
            brush.lib.bp_sliding_contact(brush.handle,engine.GAP_ROUTING[mode])
            brush.lib.bp_gap_pitch(brush.handle,200/scale)
            brush.config["wet_rework"]["squeeze_routing"]=mode
        if mode=="still":
            brush.config["wet_rework"]["squeeze_depth"]=0
        action=doc["actions"][-1]
        if split:
            points=action["points"]
            action["points"]=[row for a,b in zip(points,points[1:]) for row in
                              (a,[(x+y)/2 for x,y in zip(a,b)])]+[points[-1]]
        crop=[v*scale//4 for v in (324 if aligned else 325,332,160,36)]
        w,h=crop[2:]
        blank=np.frombuffer(brush.pixels(crop)[2],np.uint8).astype(float).reshape(h,w,3)
        assert not any(brush.surface("amount",crop))
        direct=np.zeros((h,w))
        def trace(buffer):
            ev=np.frombuffer(buffer,dtype=EVENT)
            np.add.at(direct,(ev["y"]-crop[1],ev["x"]-crop[0]),ev["volume"]*np.where(ev["kind"]==0,-scale*scale,scale*scale))
        brush.apply(action,transfer_sink=trace,transfer_crop=crop)
        stats=brush.stats()
        rgb=np.frombuffer(brush.pixels(crop)[2],np.uint8).reshape(h,w,3)
        depth=np.asarray(brush.surface("amount",crop)).reshape(h,w)
        tag=np.asarray(brush.surface("tracer",crop)).reshape(h,w)
        np.testing.assert_allclose(tag,depth,rtol=1e-5,atol=1e-7)
        assert abs(stats["balance_error"])<4e-6*stats["supplied"]
        bare=depth<=1e-8
        missed=direct<=1e-8
        if mode=="still":
            np.testing.assert_allclose(direct,depth,rtol=2e-5,atol=2e-6)
        faint=np.max(abs(rgb-blank),axis=2)<.15*np.max(abs(np.array([186,73,38])-blank),axis=2)
        unit_um=doc["canvas"]["ground_map"]["paint_unit_um"]
        missed_depth=depth[missed]*unit_um
        result["skipped_depth_um"]={str(p):(float(np.percentile(missed_depth,p)) if missed_depth.size else None) for p in (5,50,90,99)}
        result["skipped_sites_above_um"]={str(v):int((missed_depth>v).sum()) for v in (.01,.1,1,2)}
        result.update(bare_sites=int(bare.sum()),skipped_sites=int(missed.sum()),cells=w*h,
                      skipped_still_bare=int((bare&missed).sum()),faint_sites=int(faint.sum()),
                      mean_depth=float(depth.mean()),stroke=stats["last_stroke"],balance=stats["balance_error"],
                      final_digest=hashlib.sha256(brush.pixels()[2]).hexdigest(),
                      depth_digest=hashlib.sha256(brush.surface("amount").tobytes()).hexdigest())
        return result,(rgb,bare)


def plate(views):
    sheet=Image.new("RGB",(845,750),"white")
    pen=ImageDraw.Draw(sheet)
    pen.text((12,8),"Fourth pull from a quarter load, 8 x 1.8 mm crop",fill="black")
    for i,(name,(rgb,bare)) in enumerate(views.items()):
        top=33+i*101
        pen.text((12,top),name,fill="black")
        pen.text((415,top),f"Exposed ground: {bare.sum()} of {bare.size} native cells",fill="black")
        mask=np.where(bare[:,:,None],np.array([38,53,69]),np.array([243,241,232])).astype(np.uint8)
        for left,data in ((12,rgb),(415,mask)):
            # Integer isotropic enlargement keeps each source cell square.
            sheet.paste(Image.fromarray(data).resize((320,72),Image.Resampling.NEAREST),(left,top+16))
    sheet.save(OUT/"Fourth-pull.png")


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    report=dict(kernel=engine.NATIVE_ID, routing_modes={"0":"stock","1":"full relief","2":"dry front only","3":"receiving film eases the rise","4":"thin-film pressure","5":"thin-film pressure and eased rise"})
    with kernel() as lib:
        report["steps"]=step_test(lib)
        save(OUT/"normal-approach.json",approach_steps(lib))
        save(OUT/"finite-puddle.json",puddle_test(lib))
        pulls={}
        views={}
        for load in ("stock","quarter load"):
            pulls[load]={}
            for mode in ("still","stock","relief","front","coated","film","both"):
                row,view=fourth_pull(lib,load,mode)
                pulls[load][mode]=row
                if load=="quarter load":
                    views[{"still":"No brush displacement","stock":"Current pressure routing",
                           "relief":"Limit uphill transport everywhere", "front":"Limit uphill transport onto bare ground", "coated":"Reduce the barrier by the receiving film depth",
                           "film":"Limit pressure travel in thin open film","both":"Film-sensitive pressure and receiving-depth barrier"}[mode]]=view
            for mode in ("relief","front","coated","film","both"):
                split,_=fourth_pull(lib,load,mode,True)
                assert split==pulls[load][mode]
            assert len({json.dumps(r["incoming"],sort_keys=True) for r in pulls[load].values()})==1
        report["fourth_pull"]=pulls
        pitch_trials=[]
        for scale in (1,2,4):
            for mode in ("stock","still","coated","both"):
                row,_=fourth_pull(lib,"quarter load",mode,scale=scale,aligned=True)
                pitch_trials.append(dict(scale=scale,mode=mode,**row))
        report["same_physical_crop"]=pitch_trials
        plate(views)
        runs=[]
        for scale in (1,2,4):
            for enabled in (0,1,2,3,4,5):
                lib.trial_route(enabled)
                row=crossing(scale,"deep",.25,margins=True,routing="pressure",print_gap=25)
                runs.append(dict(scale=scale,relief=enabled,**row))
            assert len({r["source_sha256"] for r in runs[-6:]})==1
        report["wet_crossings"]=runs
        save(OUT/"trials.json",report)


if __name__=="__main__":
    main()
