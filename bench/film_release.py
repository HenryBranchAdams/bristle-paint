"""Test lateral recoil and direct delivery when local wet-film drag changes."""
import argparse
import ctypes as ct
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

import group_inventory as inventory
import group_release as recoil
from coat_pulses import FINE
from contact_delivery import extend_body, gesture, start
from flick_loading import stocks
from group_release_replay import profile
from material_grid import regrid
from relief_displacement import kernel
from second_pull import study
from wet_tile import Engine, NATIVE_ID

GROUP = "            float grip = force * film * (.27f + .95f * pickup);"
WIDTH = "            float cross = a.u * b.width * .5f * splay + a.compression + a.deflection;"
BED = "    void wet_bundles(Brush &b, const Pose &p,"
INTERPOLATION = """
    float release_film_at(float x, float y, float t) const {
        float cx=std::clamp(x*pixels_per_unit-.5f,0.f,float(w-1));
        float cy=std::clamp(y*pixels_per_unit-.5f,0.f,float(h-1));
        int ix=int(cx), iy=int(cy), right=std::min(w-1,ix+1), below=std::min(h-1,iy+1);
        float top=blend(mobile_depth(canvas[size_t(iy)*w+ix],t),
                        mobile_depth(canvas[size_t(iy)*w+right],t),cx-ix);
        float bottom=blend(mobile_depth(canvas[size_t(below)*w+ix],t),
                           mobile_depth(canvas[size_t(below)*w+right],t),cx-ix);
        return blend(top,bottom,cy-iy);
    }
"""
DRIVER = """
                    if (trial_film_mode) {
                        // Use the last supporting tip positions. Sample in
                        // material units so refinement doesn't move the probe.
                        float tx=0, ty=0;
                        int count=0;
                        for (size_t j=start; j<=end; ++j) {
                            if (hairs[j].supported()) {
                                tx+=hairs[j].x;
                                ty+=hairs[j].y;
                                ++count;
                            }
                        }
                        if (count) {
                            tx/=count;
                            ty/=count;
                        } else {
                            tx=x;
                            ty=y;
                        }
                        const float arm=.045f*b.width;
                        float ahead=release_film_at(tx+arm*ux,ty+arm*uy,last_sample_time);
                        float behind=release_film_at(tx-arm*ux,ty-arm*uy,last_sample_time);
                        // Vary drag with the depth step borne by the group.
                        float depth_step=std::abs(ahead-behind);
                        if (trial_film_mode == 3 || trial_film_mode == 5) {
                            // A steady wake provides constant drag. Only a
                            // change beyond the locally sustained drag loads
                            // the stick-slip spring.
                            float average=0;
                            for (size_t j=start; j<=end; ++j)
                                average+=hairs[j].group_film_average;
                            average/=float(end-start+1);
                            float adjusted=blend(average,depth_step,-std::expm1(-advance/(.36f*b.width)));
                            for (size_t j=start; j<=end; ++j)
                                hairs[j].group_film_average=adjusted;
                            drive *= .03f + 6.0f*ease((depth_step-average)/.16f);
                        } else {
                            drive *= .08f + 4.1f*ease(depth_step/.21f);
                        }
                    }
"""


def hooks():
    out = []
    for anchor, code in recoil.group_hooks(True):
        if "group_strain = 0" in code:
            code = code.replace("group_unload = 0;", "group_unload = 0, group_film_average = 0, group_flow = 1;")
        if anchor == GROUP:
            code = code.replace("                    const float limit = trial_trip", DRIVER + "                    const float limit = trial_trip")
            code = code.replace("ease((.68f-film)/.24f);",
                "(trial_film_mode >= 4 ? .40f+.60f*ease((.68f-film)/.24f) : ease((.68f-film)/.24f));")
        if "trial_relief = false" in code:
            code = code.replace("    int trial_yields = 0;", "    int trial_yields = 0, trial_film_mode = 0;")
        if "if (trial_snap > 0) wanted *= trial_gain;" in code:
            code = code.replace("        float tip_budget", """        if (trial_film_mode >= 4)
            wanted *= a.group_flow;
        float tip_budget""")
        if "float drive_shift = 0;" in code:
            code = code.replace("if (trial_snap > 0 && trial_hold_force", "if (trial_film_mode < 2 && trial_snap > 0 && trial_hold_force")
        if "nominal += drive_shift" in code or "gap += a.group_unload" in code:
            code = code.replace("if (trial_snap > 0)", "if (trial_film_mode < 2 && trial_snap > 0)")
        out.append((anchor, code))
    return out + [(BED, INTERPOLATION + BED), (WIDTH, WIDTH + """
            if (trial_film_mode >= 2 && trial_film_mode < 4)
                cross += std::copysign(.22f*b.width*a.group_unload, a.u);
    """), ("            start = end + 1;\n        }\n    }", """            start = end + 1;
        }
        if (trial_film_mode >= 4) {
            std::vector<float> stock(hairs.size()), demand(hairs.size()), receiving(hairs.size());
            for (size_t i=0; i<hairs.size(); ++i) {
                Hair &a=hairs[i];
                stock[i]=a.supported() ? a.tip.amount+a.skin.amount : 0.f;
                demand[i]=stock[i]*(1.f-a.group_unload);
                receiving[i]=stock[i] * ease(1.f-5.f*a.group_unload);
                a.group_flow=1.f;
            }
            // Restrict compensation to nearby still-open tips. The adjustment
            // acts on demand, so each receiver uses its own finite pigment.
            constexpr int reach=5;
            for (int i=0; i<int(hairs.size()); ++i) {
                if (p.pressure <= 0 || unloading > .02f || stock[i]==0.f)
                    continue;
                float held=stock[i]*hairs[i].group_unload;
                float total=0;
                for (int j=std::max(0,i-reach); j<=std::min(int(hairs.size())-1,i+reach); ++j)
                    if (j!=i) total+=receiving[j]*(reach+1-std::abs(i-j));
                if (total>0)
                    for (int j=std::max(0,i-reach); j<=std::min(int(hairs.size())-1,i+reach); ++j)
                        if (j!=i)
                            demand[j]+=held*receiving[j]*(reach+1-std::abs(i-j))/total;
            }
            for (size_t i=0; i<hairs.size(); ++i) {
                if (p.pressure>0 && unloading<=.02f && stock[i]>0)
                    hairs[i].group_flow=std::min(2.25f,demand[i]/stock[i]);
            }
        }
    }"""), ("            tip_share = std::min(1.f, tip_budget / wanted);",
            """            if (trial_film_mode >= 4)
                tip_budget *= a.group_flow;
            tip_share = std::min(1.f, tip_budget / wanted);""")]


CORE_ABI = recoil.ABI + """
extern "C" void bp_trial_film_mode(Engine *e, int mode) { e->trial_film_mode = mode; }
"""
ABI = CORE_ABI + inventory.ABI
MODES = {
    "current": (0., 0, 0),
    "relief": (.37, 1, 0),
    "film-normal": (.46, 0, 1),
    "film-slide": (.55, 0, 2),
    "film-slide-adaptive": (.55, 0, 3),
    "film-flow": (.95, 0, 4),
    "film-flow-adaptive": (.95, 0, 5),
}


def configure(lib):
    lib.bp_trial_group_release.argtypes = (ct.c_void_p, ct.c_float, ct.c_float, ct.c_float,
                                          ct.c_int, ct.c_int, ct.c_int, ct.c_float)
    lib.bp_trial_group_release.restype = None
    lib.bp_trial_group_yields.argtypes = (ct.c_void_p,)
    lib.bp_trial_group_yields.restype = ct.c_int
    lib.bp_trial_film_mode.argtypes = (ct.c_void_p, ct.c_int)
    lib.bp_trial_film_mode.restype = None


def select(lib, brush, mode, gain=1.):
    amplitude, surface, film = MODES[mode]
    lib.bp_trial_film_mode(brush.handle, film)
    lib.bp_trial_group_release(brush.handle, amplitude, .51, .20, 0, surface, 1, gain)


def prepare(support, *, finer_material, load_mode):
    wipe, fraction, pressure = inventory.CASES[load_mode]
    doc, _ = study(.86, support)
    doc.pop("leveling")
    profile(doc)
    extend_body(doc)
    if finer_material:
        doc = regrid(doc, 8)
    load = doc["actions"][0]
    width = doc["brushes"]["flat"]
    actions = [gesture(action, pressure) for action in doc["actions"][1:4]]
    with Engine(doc) as brush:
        brush.apply(dict(load, amount=fraction))
        amount = stocks(brush).sum()
    return doc, load, wipe, amount, actions, width


def measure(lib, data, mode, *, keep_active):
    doc, load, wipe, amount, actions, width = data
    with Engine(doc) as brush:
        start(brush, load, wipe, amount)
        select(lib, brush, mode)
        rows, images = [], []
        for i, action in enumerate(actions):
            if i > 0 and not keep_active:
                select(lib, brush, "current")
            row, image = inventory.pull(brush, action, i, width, True, True)
            row["events"] = lib.bp_trial_group_yields(brush.handle)
            rows.append(row)
            images.append(image)
        return rows, images


def run(args):
    args.output.mkdir(parents=True,exist_ok=True)
    context = [*hooks(), *inventory.HOOKS, *(FINE if args.fine else [])]
    report, images = {}, {}
    with kernel(ABI, context) as lib:
        configure(lib)
        for support in args.support:
            for load_mode in args.load:
                data = prepare(support, finer_material=args.grid, load_mode=load_mode)
                name = f"{support}/{data[2]}"
                report[name] = {}
                images[name] = {}
                for mode in args.modes:
                    rows, rgb = measure(lib, data, mode, keep_active=args.active_receivers)
                    report[name][mode] = dict(pulls=rows)
                    images[name][mode]=rgb[0]
                    first=rows[0]
                    print(name,mode,"late",sum(first["depositing_store_late"].values()),"total",
                          first["deposit"],"run",first["final"]["runs"]["median"],
                          "coverage",first["final"]["substantial_fraction"],"events",first["events"],
                          [row["deposit"] for row in rows[1:]],flush=True)
    for key, arms in images.items():
        width=next(iter(arms.values())).shape[1]
        item=96*(2 if args.grid else 1)
        plate=Image.new("RGB",(width,len(arms)*(item+16)),"#f8f4ee")
        labels=ImageDraw.Draw(plate)
        for i,(name,rgb) in enumerate(arms.items()):
            pos=i*(item+16)
            labels.text((5,pos+2),name,fill="#2a2017")
            plate.paste(Image.fromarray(rgb[:item]),(0,pos+16))
        plate.save(args.output/(key.replace("/","-")+".png"))
    (args.output/"comparison.json").write_text(json.dumps(dict(native=NATIVE_ID,grid=args.grid,fine=args.fine,
        active_receivers=args.active_receivers,cases=report),indent=2)+"\n")


if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--support",nargs="+",default=["prepared","smooth"],choices=("prepared","smooth"))
    p.add_argument("--load",nargs="+",type=int,default=[1,2],choices=(0,1,2))
    p.add_argument("--modes", nargs="+", default=["current", "film-slide", "film-flow"], choices=MODES)
    p.add_argument("--fine",action="store_true")
    p.add_argument("--grid",action="store_true")
    p.add_argument("--active-receivers", action="store_true", help="keep the trial enabled on the second and third pulls")
    run(p.parse_args())
