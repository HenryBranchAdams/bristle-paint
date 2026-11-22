"""Separate paint buildup, local contact, and grain acceptance on prepared ground."""
import argparse
from copy import deepcopy
import ctypes as ct
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from coat_pulses import FINE
from contact_delivery import extend_body, gesture, start
from engine import TRANSFER_KINDS
from flick_loading import stocks
from lift_gesture_replay import receiver_actions
from live_squeeze import EVENT
from oil_sheet_reference import sample_phase
from relief_displacement import kernel
from second_pull import image_at, study
from thick_track_sources import alignment, shape
from track_takeover import travel
from wet_tile import Engine, NATIVE_ID, ROOT, save
from wipe_delivery import frame

OUT = ROOT / "outputs/paint-physics/evidence/painted-surfaces"
SURFACES=("bare", "thin wet", "thin set", "built conforming", "built filled")
RULES=(("stock",0.),("relative 500",500.),("relative 180",180.))

HOOKS=[
    ("struct Engine {", "struct Engine {\n    double relative_tooth_scale=0;\n    std::vector<float> frozen_tooth;"),
    ("    float surface_tooth(const Cell &c) const {", """    float surface_tooth(const Cell &c) const {
        if (!frozen_tooth.empty()) return frozen_tooth[&c-canvas.data()];
        if (relative_tooth_scale>0 && full_indent_um>0) {
            size_t i=size_t(&c-canvas.data());
            int x=int(i%w), y=int(i/w);
            int span=std::max(1,pixels_per_unit/2);
            int xstep=std::min({span,x,w-1-x}), ystep=std::min({span,y,h-1-y});
            const double base=free_surface_um(c);
            // Symmetric reads subtract a local reference plane. Ground and
            // paint elevations still enter the contact solver independently.
            double neighbors=free_surface_um(canvas[i-xstep])+free_surface_um(canvas[i+xstep])+
                             free_surface_um(canvas[i-size_t(ystep)*w])+free_surface_um(canvas[i+size_t(ystep)*w]);
            return unit(float(.5 + (base-neighbors*.25)/relative_tooth_scale));
        }"""),
]
ABI=r"""
extern "C" void test_relative_tooth(Engine *e,double scale) {
    e->relative_tooth_scale=std::abs(scale);
    if (scale<0) {
        std::vector<float> plane;
        plane.reserve(e->canvas.size());
        for (const auto &cell:e->canvas) plane.push_back(e->surface_tooth(cell));
        e->frozen_tooth=std::move(plane);
    }
}
extern "C" void test_head_shift(Engine *e,int tool,double height) {
    for (auto &hair:e->brushes[tool].hairs)
        hair.recess=hair.reach+float(height/e->full_indent_um);
}
extern "C" bool seed_old_coat(Engine *e,const float *depth,size_t n,int wet) {
    if (n!=e->canvas.size() || e->supplied || e->stroke_number) return false;
    Color tint=pigment(rgb(0x9b674c));
    tint.tracer=1.f;
    double volume=0;
    for (size_t i=0;i<n;++i) {
        Cell &cell=e->canvas[i];
        float q=depth[i];
        if (q<=0) continue;
        if (wet) cell.exposed.add(q,tint);
        else {
            cell.bound=cell.bound_tracer=q;
            cell.base=optics.coat(cell.base,tint,q,0.,e->optical_depth_scale);
        }
        volume+=double(q)*e->cell_area;
    }
    e->supplied=e->supplied_tracer=e->paper_paint=volume;
    return true;
}
"""


def setup(support):
    doc,_=study(.86,support)
    doc.pop("leveling")
    load=dict(doc["actions"][0],tracer=0.)
    next_strokes=[gesture(a,.58) for a in deepcopy(doc["actions"][2:4])]
    extend_body(doc)
    original=doc["actions"][1]
    path=travel(original,.58,"alternating angle",1)
    width=doc["brushes"]["flat"]
    span=[round(path["points"][i][1]) for i in (0,-1)]
    rect=(0,0,span[1]+26,100)
    with Engine(doc) as brush:
        brush.apply(dict(load,amount=.36))
        target=stocks(brush).sum()
    return doc,load,path,next_strokes,width,span,rect,target


def coat(brush,case,rows):
    ground=np.asarray(brush.surface("ground_um")).reshape(brush.height,brush.width)
    field=np.zeros_like(ground)
    if case=="bare":
        height=0.
    elif case.startswith("thin"):
        height=6.
        field[:rows]=height
    elif case=="built conforming":
        height=80.
        field[:rows]=height
    else:
        height=80.
        # Fill to a plane with the same total dose as the conforming coat.
        # Peaks above the plane stay exposed. The real map has tall outliers.
        exposed=ground[:rows]
        low, high=float(exposed.min()), float(exposed.max())+height
        for _ in range(30):
            level=.5*(low+high)
            mean=np.maximum(0.,level-exposed).mean(dtype=float)
            if mean<height:
                low=level
            else:
                high=level
        field[:rows]=np.maximum(0.,high-exposed)
        assert abs(field[:rows].mean(dtype=float)-height)<.001
    assert field.min()>=0
    unit_um=brush.config["canvas"]["ground_map"]["paint_unit_um"]
    return np.ascontiguousarray(field/unit_um,dtype=np.float32),height


def act(brush,command,crop):
    source=[]
    observed=[]
    def track(ms):
        local=frame(brush)
        observed.append((ms,int(np.isin(local[:,4],(1,3)).sum())))
    brush.apply(command,observer=track,interval_ms=5,transfer_sink=lambda b: source.append(bytes(b)))
    trace=np.frombuffer(b"".join(source),EVENT)
    stats=brush.stats()
    out=trace["kind"]>0
    np.testing.assert_allclose([trace["volume"][out].sum(),trace["donor"][out].sum(),trace["donor"][~out].sum()],
                               [stats["last_stroke"]["deposited"],stats["tracer"]["last_deposited"],
                                stats["tracer"]["last_picked_up"]],rtol=0,atol=.002)
    tag=stats["tracer"]
    stored=float(np.asarray(brush.surface("tracer")).sum(dtype=float)/brush.pixels_per_unit**2)
    donor_error=tag["supplied"]-tag["wiped"]-stored-tag["on_brushes"]["flat"]
    residual=dict(total=stats["balance_error"],donor=donor_error)
    assert abs(residual["total"])<3e-5*max(1.,stats["supplied"]),residual
    assert abs(donor_error)<3e-5*max(1.,tag["supplied"]),residual
    aligned=dict(total=stats["last_stroke"],tracer=tag,balance=residual,
                 routes=dict(zip(TRANSFER_KINDS,np.bincount(trace["kind"],weights=trace["volume"],
                                                            minlength=len(TRANSFER_KINDS)).tolist())))
    if crop is None: return aligned,None,None,None
    power=np.array(observed,dtype=float)
    thresholds=[command["points"][1][0],command["points"][-2][0]]
    during=power[(power[:,0]>=thresholds[0])&(power[:,0]<=thresholds[1]),1]
    aligned["sampled_contact"]=dict(mean=float(during.mean()),minimum=int(during.min()),maximum=int(during.max()))
    new_depth=np.asarray(brush.surface("amount",crop)).reshape(crop[3],crop[2]).copy()
    old_depth=np.asarray(brush.surface("tracer",crop)).reshape(crop[3],crop[2])
    material=(new_depth-old_depth)*brush.config["canvas"]["ground_map"]["paint_unit_um"]
    assert material.min()>-.0001
    return aligned, image_at(brush,crop).copy(), np.maximum(0,material), old_depth


def replay(context,case,value,wipe="Wipe left"):
    doc,load,path,next_strokes,width,span,rect,target=context
    with Engine(doc) as brush:
        lib=brush.lib
        field,height=coat(brush,case,rect[3])
        assert lib.seed_old_coat(brush.handle,field,field.size,case=="thin wet")
        brush.tracer_in_use=True
        before=np.asarray(brush.surface("tracer",rect)).reshape(rect[3],rect[2]).copy()
        backdrop=image_at(brush,rect).copy()
        seeded=field[:rect[3],:rect[2]]
        prior_height=np.asarray(brush.surface("free_surface_um",rect),dtype=float)
        existing=dict(mean_coat_um=float(seeded.mean(dtype=float)*doc["canvas"]["ground_map"]["paint_unit_um"]),
                      covered=float((seeded>0).mean()),relative_head_shift_um=height,
                      surface_p10_p90_um=np.percentile(prior_height,[10,90]).tolist())
        boot=hashlib.sha256(before).hexdigest()
        lib.test_relative_tooth(brush.handle,value)
        start(brush,load,wipe,target)
        lib.test_head_shift(brush.handle,brush.brushes["flat"],height)
        first,rgb,new,old=act(brush,path,rect)
        if case!="thin wet":
            assert first["tracer"]["last_picked_up"]==0.
            np.testing.assert_array_equal(old,before)
        left,right=span
        yy,x=alignment(new[:,left:right],width)
        centered=new[:,left:right][yy,x]
        measurements={}
        for name in ("body","late"):
            local,xrange=sample_phase(centered,span,name)
            measurements[name]=shape(local,width)
        first.update(new_paint=measurements,old_height_abs_change=float(abs(old-before).sum(dtype=float)),
                     rgb_sha256=hashlib.sha256(rgb).hexdigest(),coatprefix=boot,initial_surface=existing)
        lib.test_head_shift(brush.handle,brush.brushes["flat"],0.)
        prints=[act(brush,action,None)[0] for action in next_strokes]
    return dict(first=first,prints=prints),rgb,backdrop


def board(images,output):
    width=next(iter(images.values()))[0].shape[1]
    sheet=Image.new("RGB",(width,101*2*len(SURFACES)),"#faf8f4")
    draw=ImageDraw.Draw(sheet)
    keys=[(case,m) for case in SURFACES for m in ("stock","relative 180")]
    for index,key in enumerate(keys):
        rgb,before=images[key]
        y=index*101
        draw.text((5,y+2),f"{key[0]} / {key[1]}",fill="black")
        sheet.paste(Image.fromarray(rgb[20:80]),(0,y+17))
        sheet.paste(Image.fromarray(before[20:41,30:330]),(0,y+78))
    sheet.save(output)


def bind(lib):
    arr = np.ctypeslib.ndpointer(np.float32, flags="C_CONTIGUOUS")
    lib.seed_old_coat.argtypes = [ct.c_void_p, arr, ct.c_size_t, ct.c_int]
    lib.seed_old_coat.restype = ct.c_bool
    lib.test_head_shift.argtypes = [ct.c_void_p, ct.c_int, ct.c_double]
    lib.test_head_shift.restype = None
    lib.test_relative_tooth.argtypes = [ct.c_void_p, ct.c_double]
    lib.test_relative_tooth.restype = None


def controls(lib):
    rows = []
    context = setup("prepared")
    for case in ("bare", "thin wet", "built filled"):
        for name, scale in (("stock", 0.), ("relative 180", 180.)):
            observed, _, _ = replay(context, case, scale, wipe="Loaded")
            rows.append(dict(layer=case, tooth=name, **observed))
    doc = json.loads((ROOT / "studies/artist-flat.json").read_text())
    shared = None
    receivers = []
    for name, scale in (("stock", 0.), ("relative 180", 180.)):
        with Engine(doc) as brush:
            for action in doc["actions"][:4]:
                brush.apply(action)
            signature = tuple(hashlib.sha256(brush.surface(field)).hexdigest()
                              for field in ("amount", "mobile", "tracer"))
            signature += (hashlib.sha256(brush.hair_states("flat").tobytes()).hexdigest(),)
            if shared is None:
                shared = signature
            assert signature == shared
            lib.test_relative_tooth(brush.handle, scale)
            strokes = [act(brush, a, None)[0] for a in (doc["actions"][4], *receiver_actions(doc))]
            receivers.append(dict(tooth=name, strokes=strokes))
    return dict(kernel=NATIVE_ID, loaded=rows, shared_wet_prefix=shared, crossing=receivers)


def main(args):
    rows = []
    output = args.output
    output.mkdir(parents=True, exist_ok=True)
    with kernel(ABI, [*HOOKS, *(FINE if args.fine else [])]) as lib:
        bind(lib)
        if args.controls:
            save(output / "controls.json", controls(lib))
            return
        layers, rules = SURFACES, RULES
        if args.frozen:
            layers = ("bare", "thin set", "built filled")
            rules = (("stock", 0.), ("relative 180", 180.), ("frozen 180", -180.))
        elif args.fine:
            layers = ("bare", "thin wet", "built filled")
            rules = (("stock", 0.), ("relative 180", 180.))
        for support in args.support:
            context = setup(support)
            images = {}
            for layer in layers:
                prefix = None
                for name, scale in rules:
                    record, rgb, background = replay(context, layer, scale)
                    first = record["first"]
                    prefix = prefix or first["coatprefix"]
                    assert first["coatprefix"] == prefix
                    rows.append(dict(support=support, layer=layer, tooth=name, **record))
                    images[(layer, name)] = (rgb, background)
                    print(support, layer, name, first["total"]["deposited"],
                          first["new_paint"]["late"]["mean_um"], flush=True)
            if not (args.frozen or args.fine):
                board(images, output / f"{support}.png")
    name = "snapshot.json" if args.frozen else "fine.json" if args.fine else "comparison.json"
    save(output / name, dict(kernel=NATIVE_ID, rows=rows))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--support", nargs="+", choices=("prepared", "smooth"), default=("prepared", "smooth"))
    parser.add_argument("--output", type=Path, default=OUT)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--controls", action="store_true", help="replay loaded strokes and a common wet crossing")
    mode.add_argument("--frozen", action="store_true", help="compare reading the surface at each tap and before contact")
    mode.add_argument("--fine", action="store_true", help="use half movement steps on the selected surfaces")
    main(parser.parse_args())
