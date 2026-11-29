"""Follow only oil laid before a turn, across local re-entry and two clean prints."""
from contextlib import contextmanager
import ctypes as ct
import hashlib
import json
from pathlib import Path
import tempfile
from unittest.mock import patch

import numpy as np
from PIL import Image, ImageDraw

from return_contact import TURN, path, baseline, geometry, receiver_actions
from support_handoff import surface, check_ledger
from wet_tile import ROOT, Engine, NATIVE_ID, save
from live_squeeze import EVENT
import engine

OUT=ROOT/"outputs/paint-physics/evidence/local-return"
SOURCE=Path(__file__).with_suffix(".hpp").read_text()
HOOKS=(
    ("    std::vector<Cell> canvas;", "    std::vector<Cell> canvas;\n"+SOURCE),
    ("void expose(Cell &c, float t, float distance, float width, bool ordered_contact=false) {",
     "void expose(Cell &c, float t, float distance, float width, bool ordered_contact=false, bool revisited=false) {"),
    ("bool new_contact =\n", "bool new_contact = revisited ||\n"),
    ("        current_pose_ms = start_ms + p.ms;",
     "        current_pose_ms = start_ms + p.ms;\n        sample_clock.push_back(t*1000.);"),
    ("        auto drag_offset =",
     "        if (guard_parts & prior_foot) guard_feet(b,t,distance);\n        auto drag_offset ="),
    ("        if (swept_pressure && sweep_only_thin_film) {",
     "        if (guard_wet) guard_contacts(b,t,distance);\n        if (swept_pressure && sweep_only_thin_film) {"),
    ("                expose(c, t, distance, width);\n                float exposed_tooth",
     "                visit(c,t,distance,width,true);\n                expose(c, t, distance, width);\n                float exposed_tooth"),
    ("            Cell &c = canvas[pixel.index];\n            expose(c, t, distance, width);",
     "            Cell &c = canvas[pixel.index];\n            visit(c,t,distance,width,true);\n            expose(c, t, distance, width);"),
    ("                    expose(c, t, distance, width);\n                    // A lower patch",
     "                    visit(c,t,distance,width,true);\n                    expose(c, t, distance, width);\n                    // A lower patch"),
    ("                if (take > 0) {\n                    Color picked_color",
     "                probe_pickup(c,contact,room,pickup_shape,take);\n                if (take > 0) {\n                    Color picked_color"),
    # A displaced parcel arriving after a gap can include fresh oil. Treat its
    # arrival as an exchange before storing the parcel, to protect new material.
    ("        if (fresh) expose(c,t,distance,width,ordered_contact);","        if(count_arrival) visit(c,t,distance,width,true);\n        if (fresh && (!preserve_touch || c.contact!=stroke_number)) expose(c,t,distance,width,ordered_contact);")
)
REFINEMENT = (("sweep / .72", "sweep / .36"), ("travel / max_tip_step", "travel / (.5f * max_tip_step)"))
EXPORT="""
extern "C" void trial_return(Engine *e,int active,int guard,double gap) {
    e->reopen=active; e->guard_wet=guard; e->gap_ms=gap;
}
extern "C" void trial_guard_parts(Engine *e,int mask) { e->guard_parts=mask; }
extern "C" void trial_read_clearance(Engine *e,size_t *out) {
    std::copy(e->clearance.begin(),e->clearance.end(),out);
}
extern "C" void trial_guard_scale(Engine *e,float scale) { e->guard_scale=scale; }
extern "C" void trial_preserve_touch(Engine *e,int on) { e->preserve_touch=on; }
extern "C" void trial_arrivals(Engine *e,int count) { e->count_arrival=count; }
extern "C" void trial_read_access(Engine *e,double *out) {
    std::copy(e->visits.begin(),e->visits.end(),out);
    out[6]=e->promoted_volume;
}
extern "C" void trial_open_trail(Engine *e) {
    if(e->revisit.empty()) e->revisit.resize(e->canvas.size());
    for(size_t i=0;i<e->canvas.size();++i) {
        Cell &c=e->canvas[i];
        if(c.pass.amount<=0) continue;
        e->expose(c,e->last_sample_time,c.last_touch,e->brushes[0].width,false,true);
        e->revisit[i].promoted=true;
    }
}
extern "C" size_t trial_promotions(Engine *e) { return e->promotions; }
extern "C" double trial_tag_trail(Engine *e) {
    if(e->supplied_tracer!=0) return -1;
    double total=0;
    for(auto &c:e->canvas) {
        for(auto *p:{&c.pass,&c.exposed,&c.buried}) p->color.tracer=1;
        total+=(RidgeFlow::upper(c)+RidgeFlow::lower(c)+RidgeFlow::undercoat(c))*e->cell_area;
    }
    e->supplied_tracer=total;
    e->recording=true;
    return total;
}
"""


@contextmanager
def kernel(extra_source, substitutions):
    """Build the release with only the requested bench hooks."""
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        source = engine.SOURCE.read_text()
        for before, after in substitutions:
            assert source.count(before) == 1, before
            source = source.replace(before, after)
        trial = root / "bristle.cpp"
        trial.write_text(source + "\n" + extra_source)
        for dependency in engine.SOURCE.parent.iterdir():
            if dependency.suffix in (".hpp", ".inc"):
                (root / dependency.name).symlink_to(dependency)
        with patch.object(engine, "SOURCE", trial), patch.object(engine, "ROOT", root), patch.object(engine, "_BINDING", None):
            engine.compile_native(root / "bin" / engine.native_name())
            yield engine.binding()


def run(lib,doc,leg,mode,active=False,guard=True,gap=60,open_ms=None,
        count_arrival=True,preserve_touch=False,guard_scale=1):
    _,_,stroke=path(leg,mode=="lift",straight=mode=="straight")
    with Engine(doc) as b:
        for action,span in zip((doc["actions"][0],doc["actions"][3]),([0,.5],[.5,1])):
            b.apply(dict(action,amount=.72,range=span,tracer=0))
        lib.trial_guard_scale(b.handle,guard_scale)
        lib.trial_arrivals(b.handle,count_arrival)
        clocks=[]
        opened=[]
        def at_turn(ms):
            if ms==TURN:
                image=b.pixels()[2]
                amount=b.surface("amount")
                state=hashlib.sha256(image)
                state.update(amount)
                state.update(b.hair_states("flat"))
                prefix=state.hexdigest()
                # No movement, material addition or change to the visible color.
                initial=lib.trial_tag_trail(b.handle)
                b.tracer_in_use=True
                assert initial>0 and check_ledger(b)[0]==0
                assert b.pixels()[2]==image and b.surface("amount")==amount
                lib.trial_preserve_touch(b.handle,preserve_touch)
                lib.trial_return(b.handle,active,guard,gap)
                clocks.append((initial,prefix))
            if ms==open_ms:
                lib.trial_open_trail(b.handle)
                opened.append(ms)
        lib.trial_return(b.handle,0,guard,gap)
        blocks=[]
        b.apply(stroke,observer=at_turn,interval_ms=.1,transfer_sink=blocks.append)
        tagged,prefix=clocks.pop()
        assert not clocks and opened==([] if open_ms is None else [open_ms])
        held,error=check_ledger(b)
        events=np.frombuffer(b"".join(blocks),dtype=EVENT)
        picks=events[(events["ms"]>TURN)&(events["kind"]==0)]
        moves=lib.trial_promotions(b.handle)
        stages=(ct.c_double*10)()
        lib.trial_read_access(b.handle,stages)
        rgb=b.pixels()[2]
        donor=surface(b,"tracer")
        prints=[]
        for dest in receiver_actions(doc):
            before=surface(b,"amount")
            def clean(data):
                e=np.frombuffer(data,dtype=EVENT)
                assert not before[e["y"],e["x"]].any()
            b.apply(dest,transfer_sink=clean)
            remain,err=check_ledger(b)
            stats=b.stats()["tracer"]
            prints.append(stats["last_deposited"]-stats["last_picked_up"])
            assert abs(held-remain-sum(prints))<.001
            error=max(error,err)
        row=dict(leg_px=leg,mode=mode,enabled=active,guard=guard,gap_ms=gap,tagged=tagged,prefix=prefix,
                 promotions=moves,gross=float(picks["volume"].sum()),recovered=float(picks["donor"].sum()),
                 promoted_volume=stages[6],visits=dict(zip(("all","undercoat","reachable","footprint","room","picked"),map(int,stages[:6]))),
                 held=held,prints=prints,ledger_error=error,rgb=hashlib.sha256(rgb).hexdigest())
        printed=[surface(b,"tracer",rect) for rect in ([284,114,160,94],[432,199,160,94])]
        return row,(np.frombuffer(rgb,np.uint8).reshape(b.height,b.width,3).copy(),donor,printed)


def bind(lib):
    lib.trial_guard_scale.argtypes=[ct.c_void_p,ct.c_float];lib.trial_guard_scale.restype=None
    lib.trial_preserve_touch.argtypes=[ct.c_void_p,ct.c_int];lib.trial_preserve_touch.restype=None
    lib.trial_arrivals.argtypes=[ct.c_void_p,ct.c_int];lib.trial_arrivals.restype=None
    lib.trial_open_trail.argtypes=[ct.c_void_p];lib.trial_open_trail.restype=None
    lib.trial_read_access.argtypes=[ct.c_void_p,ct.POINTER(ct.c_double)];lib.trial_read_access.restype=None
    lib.trial_return.argtypes=[ct.c_void_p,ct.c_int,ct.c_int,ct.c_double]
    lib.trial_return.restype=None
    lib.trial_promotions.argtypes=[ct.c_void_p];lib.trial_promotions.restype=ct.c_size_t
    lib.trial_tag_trail.argtypes=[ct.c_void_p];lib.trial_tag_trail.restype=ct.c_double


def experiments(leg,mode):
    yield "starter",{}
    yield "contact and arrival",dict(active=True)
    if leg==20 and mode!="lift":
        yield "exchange only",dict(active=True,guard=False)
        yield "short gap",dict(active=True,gap=10)
    if mode=="reverse" and leg==20:
        yield "open at turn",dict(open_ms=TURN)
        yield "open at departure",dict(open_ms=TURN+36)
    yield "brush contact only",dict(active=True,count_arrival=False)
    if mode=="reverse" and leg==20:
        yield "exchange footprints",dict(active=True,count_arrival=False,guard=False)
        yield "10 ms contact",dict(active=True,count_arrival=False,gap=10)
    yield "keep last touch",dict(preserve_touch=True)
    if leg==20:
        yield "two radii",dict(active=True,count_arrival=False,gap=-1,guard_scale=2)


def main():
    rows=[]
    pictures={}
    previous=json.loads((OUT.parent/"return-contact/lift-off.json").read_text())
    for fine in (False,True):
        steps = REFINEMENT if fine else ()
        with kernel(EXPORT,HOOKS+steps) as lib:
            bind(lib)
            for support in ("smooth","prepared"):
                doc=geometry(baseline(),support,True)
                doc.pop("leveling")
                doc["wet_rework"]["contact_boundary"]="lift_off"
                for leg,mode in ((20,"reverse"),(20,"straight"),(20,"lift"),(100,"reverse")):
                    for name,options in experiments(leg,mode):
                        row,(image,donor,prints)=run(lib,doc,leg,mode,**options)
                        if name=="starter":
                            original=image
                            original_donor=donor
                            prefix=row["prefix"]
                            if previous["kernel"]==NATIVE_ID and not fine and mode in ("reverse","lift"):
                                old_case="continuous" if mode=="reverse" else "one stroke"
                                old=next(r for r in previous["rows"] if (r["case"],r["leg_px"],r["support"])==
                                         (old_case,leg,support))
                                assert abs(old["gross_return"]-row["gross"])<1e-6
                        if mode=="straight" and leg==20:
                            assert row["recovered"]==0 and row["prints"]==[0,0]
                        if name=="brush contact only" and mode=="reverse":
                            assert row["held"]>sum(row["prints"])>0 and min(row["prints"])>0
                        assert row["prefix"]==prefix
                        delta=np.abs(image.astype(float)-original)
                        rows.append(dict(support=support,refined=fine,rule=name,**row,
                            different_pixels=int((delta.max(axis=2)>0).sum()),
                            donor_l1=float(np.abs(donor-original_donor).sum(dtype=float))))
                        if not fine and support=="prepared" and mode=="reverse":
                            pictures[leg,name]=Image.fromarray(image).crop((32,44,192,148)),prints
    save(OUT/"returns.json",dict(kernel=NATIVE_ID,rows=rows))
    names=("starter","contact and arrival","brush contact only")
    scale=max(float(m.max()) for name in names for m in pictures[20,name][1])
    plate=Image.new("RGB",(3*166,514),"#f9f6f1")
    pen=ImageDraw.Draw(plate)
    for j,name in enumerate(names):
        x=j*166+2
        pen.text((x,2),name,fill="black")
        for i,leg in enumerate((20,100)):
            pen.text((x,22+i*122),f"{leg*.05:g} mm return",fill="black")
            plate.paste(pictures[leg,name][0],(x,37+i*122))
        for i,m in enumerate(pictures[20,name][1]):
            pen.text((x,269+109*i),f"1 mm / print {i+1}",fill="black")
            plate.paste(Image.fromarray(np.rint(255*m/scale).astype(np.uint8)),(x,283+109*i))
    pen.text((2,495),f"Recovered trail oil on clean prints. Black = 0, white = {scale:.3f} native depth.",fill="black")
    plate.save(OUT/"Prepared-returns.png")


if __name__=="__main__":
    main()
