"""Does an existing, optically faint tail conduct appreciable paint on a later pass?"""
import ctypes as ct
import hashlib
import json

import numpy as np

from flick_surface import PATCHES
from lift_gesture_replay import receiver_actions
from relief_displacement import kernel
from support_handoff import check_ledger, surface
from wet_tile import Engine, NATIVE_ID, ROOT, save
from wetting_front import config

OUT = ROOT / "outputs/paint-physics/evidence/trace-return"
ABI = """
extern "C" int mark_traces(Engine *e,int x0,int y0,int nx,int ny,double um,int block){
    e->old_trace.assign(e->canvas.size(),-1);
    e->stop_trace=block;
    int n=0;
    for(int y=y0;y<y0+ny;++y) for(int x=x0;x<x0+nx;++x){
        size_t i=size_t(y)*e->w+x;
        float wet=e->mobile_depth(e->canvas[i],float(e->time));
        if(wet>0 && wet*e->paint_unit_um<=um){
            e->old_trace[i]=std::nextafter(wet,std::numeric_limits<float>::infinity());
            ++n;
        }
    }
    return n;
}
extern "C" double through_traces(Engine *e){return e->trace_flux;}
"""
FIELD = "field.dry_edge[k]=wet<=0 && current_patch.at(x,y)==0;"
SEND = "batches[j].older.add_fraction(batches[i].older,share);"
SWAPS = [
    ("struct Engine {", """struct Engine {
    std::vector<float> old_trace;
    std::vector<unsigned char> mask_now;
    bool stop_trace=false;
    double trace_flux=0;"""),
    ("bool outlet=false,loaded=false;", """bool outlet=false,loaded=false;
        mask_now.assign(nx*ny,0);"""),
    (FIELD, FIELD+"""
            if (!old_trace.empty() && current_patch.at(x,y)==0 &&
                wet>0 && wet<=old_trace[size_t(y)*w+x]) {
                mask_now[k]=1;
                if (stop_trace) field.dry_edge[k]=true;
            }"""),
    (SEND, """if (mask_now[i])
                trace_flux+=cell_area*share*(batches[i].older.amount+batches[i].fresh.amount);
            """+SEND)
]


def replay(lib, doc, starter, center, step_um, cut, rule):
    x,y,w,h = PATCHES["tail"]
    with Engine(doc) as brush:
        load, stroke = doc["actions"]
        brush.apply(dict(load,color="#234ca4",tracer=1))
        brush.apply(stroke)
        before = surface(brush,"mobile",(x,y,w,h))
        unit = doc["canvas"]["ground_map"]["paint_unit_um"]
        selected = (before>0)&(before.astype(float)*unit<=cut)
        prefix = hashlib.sha256(surface(brush,"amount").tobytes()+bytes(brush.pixels()[2])).hexdigest()
        count = lib.mark_traces(brush.handle,x,y,w,h,cut,int(rule=="old traces"))
        assert count==int(selected.sum())
        brush.lib.bp_swept_pressure(brush.handle,step_um/50)
        if rule=="all exterior":
            brush.lib.bp_min_conducting_film(brush.handle,cut)
        brush.apply(starter["actions"][2])
        brush.apply(dict(starter["actions"][3],amount=.65,tracer=0))
        brush.apply(dict(op="stroke",brush="flat",points=[
            [0,40,center,.15,90],[75,65,center,.65,90],
            [230,125,center,.65,90],[320,154,center,0,90]]))
        held,error = check_ledger(brush)
        state=brush.stats()
        height=surface(brush,"amount")
        pigment=surface(brush,"tracer")
        rgb=np.frombuffer(brush.pixels()[2],np.uint8).reshape(brush.height,brush.width,3)
        flux=lib.through_traces(brush.handle)
        prints=[]
        for a in receiver_actions(starter):
            brush.apply(a)
            tag=brush.stats()["tracer"]
            assert tag["last_picked_up"]==0
            prints.append(tag["last_deposited"])
            error=max(error,check_ledger(brush)[1])
        return (dict(center=center,step_um=step_um,cut_um=cut,rule=rule,sites=count,
                     prior_trace_volume=float(before[selected].sum(dtype=float))/brush.pixels_per_unit**2,
                     donor_prefix=prefix,gross_relay_through_unreplenished_traces=flux,
                     picked=state["last_stroke"]["picked_up"],donor_picked=state["tracer"]["last_picked_up"],
                     deposited=state["last_stroke"]["deposited"],displaced=state["last_stroke"]["displaced_volume"],
                     donor_on_brush=held,prints=prints,max_balance_error=error),
                height,pigment,rgb,brush.pixels_per_unit)


def main():
    starter=json.loads((ROOT/"studies/artist-flat.json").read_text())
    doc=config(starter,"prepared",.2,True)
    rows=[]
    with kernel(ABI,SWAPS) as lib:
        lib.mark_traces.argtypes=[ct.c_void_p,*[ct.c_int]*4,ct.c_double,ct.c_int]
        lib.mark_traces.restype=ct.c_int
        lib.through_traces.argtypes=[ct.c_void_p]
        lib.through_traces.restype=ct.c_double
        for center in (122,145):
            for step in (12.5,25,50):
                for cut in (.001,.01,.1):
                    base_row,base,blue,im,pitch=replay(lib,doc,starter,center,step,cut,"conduct")
                    rows.append(base_row)
                    for rule in ("old traces","all exterior"):
                        row,h,tag,rgb,_=replay(lib,doc,starter,center,step,cut,rule)
                        assert row["donor_prefix"]==base_row["donor_prefix"]
                        if rule=="old traces":
                            assert row["gross_relay_through_unreplenished_traces"]==0
                        delta=np.abs(rgb.astype(int)-im)
                        row.update(volume_l1=float(np.abs(h-base).sum(dtype=float))/pitch**2,
                                   donor_l1=float(np.abs(tag-blue).sum(dtype=float))/pitch**2,
                                   changed_pixels=int(np.any(delta,axis=2).sum()),max_rgb=int(delta.max()),
                                   pixels_over_2=int(np.any(delta>2,axis=2).sum()))
                        rows.append(row)
    assert len({r["donor_prefix"] for r in rows})==1
    OUT.mkdir(parents=True,exist_ok=True)
    save(OUT/"results.json",dict(kernel=NATIVE_ID,cell_um=50,first_pressure_step_um=25,
                                patch=PATCHES["tail"],units="native volume unless specified",rows=rows))


if __name__=="__main__":
    main()
